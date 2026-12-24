"""The Delve — the board, and the rules that govern it.

ONE source of truth. `board.json` holds everything: rooms, party, monsters,
items, whose turn it is, AP, fights, bouts, rulings, the Hand's actions
and the log. Both the table server and SnarkGirl's DM CLI go through this
module, so a rule exists in exactly one place and the browser owns nothing but
preferences.

Every write goes through `transaction()`. The server and the CLI are separate
PROCESSES, so a threading lock alone loses writes; the lock file does not.

Every mutation bumps `version`. Clients long-poll on it.
"""
import contextlib, json, os, re, threading, time

import party as P
import plain

LOCK = threading.RLock()

# ---------------------------------------------------------------- costs
COST = {
    'weigh': 1,      # their 2 cents on a finding, for or against
    'lookup': 1,     # what do the docs say?
    'raise': 1,
    'unlock': 1,     # send a teammate to an old comment
    'summon': 2,     # call somebody in from the tavern, halfway through
    'grant': 0,      # let a teammate use something from the pack, or not
    'scroll': 0,     # an old comment that only the Hand can judge
    'run': 1,
    'test': 1,       # and ends your turn - find out for real whether a monster is one
    'banish': 0,     # free, on anything standing - not everything is worth a fight
    'item': 0,       # free - loot is for when you need it
    'call': 0,       # free - saying what you believe must never cost a turn
    'endturn': 0,
    'say': 0,
    'steer': 0,
    'auto': 0,       # let SnarkGirl take the Hand's turns, or stop her
    'choose': 0,     # click an answer to something SnarkGirl asked
    'depart': 0,     # leave the tavern with a party
}
TURN_ENDERS = {'test': 'testing'}      # and what the log calls it
ALIVE = ('lurking', 'wounded')
TALK = ('say', 'steer')
# What SnarkGirl may do in the Hand's seat. Not `run` (their own words, on their
# machine), not `choose` (answering her own questions), and never the ending.
AUTO_MAY = ('weigh', 'lookup', 'banish', 'call', 'test', 'raise', 'item', 'unlock', 'grant', 'endturn')
BITE = {'low': 1, 'med': 2, 'high': 3}      # HP an ambush costs, and what a kill gives back
SCORE = ('an opinion, or made up', 'makes sense, with nothing to show for it', 'points at the code', 'settles it')    # 0 to 3: what an argument is worth, on either side
LOOKS = 2                        # findings SnarkGirl may add on her own turn, so she does not drown out the party
RESTLESS = 2                     # rounds a monster is left alone before it goes for whoever found it
SEVS = {'high': 'high', 'critical': 'high', 'med': 'med', 'medium': 'med',
        'major': 'med', 'low': 'low', 'minor': 'low'}
STANCES = {'back': '\U0001F44D', 'refute': '\U0001F6D1', 'build': '\U0001F9E9'}
MONSTER_NEEDS = ('name', 'ttl', 'why', 'ev', 'file', 'by', 'sev')
LINK = re.compile(r'\[\[(m|p|file):([^|\]]+)\|([^\]]+)\]\]')      # [[m:4|The Wyrm]], which the board draws as a link
NUMBER = re.compile(r'(?<![\w/&])(?<!PR )(?<!issue )(?<!Issue )(?<!request )#(\d+)\b')      # #4, unless it says PR or issue


class Refused(Exception):
    """The board says no, with a reason the player can read."""


def blank(pr=None):
    return {
        'version': 0, 'status': 'open', 'keeper': False, 'auto': None,
        'hands': {},                       # who last made a move from outside the browser, and when
        'ending': None, 'stage': 'delve',
        'quest': None, 'tavern': None, 'place': None, 'round': 1, 'turn': 'hand', 'phase': None,
        'pr': pr or {}, 'rooms': [], 'files': {}, 'party': [], 'monsters': [],
        'items': {}, 'eng': {}, 'bouts': {}, 'verdicts': {}, 'sign': {},
        'log': [], 'actions': [], 'progress': [], 'visited': [], 'runs': [],
        'chests': [],                      # old review comments nobody resolved; see chests.py
        'visit': None,                     # going back to a PR: what is different since last time; see visits.py
        'campaign': None,                  # which one, what came before, what comes after; see campaign.py
        'advice': {},                      # what SnarkGirl would put in the review, and leave out; only the Hand decides
        'mail': [],                        # what the Hand asked a teammate by name, unanswered
        'open': [],                        # raises and runs still waiting on SnarkGirl
    }


# ---------------------------------------------------------------- storage
def _retry(fn, tries=60):
    """Windows refuses to open or replace a file another process is touching."""
    for i in range(tries):
        try:
            return fn()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.02)


@contextlib.contextmanager
def _file_lock(path, timeout=20):
    """An OS lock, so it is released even if the holder is killed."""
    with open(path + '.lock', 'a+b') as fh:
        deadline = time.time() + timeout
        while True:
            try:
                if os.name == 'nt':
                    import msvcrt
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() > deadline:
                    raise TimeoutError('the board is locked by another process')
                time.sleep(0.01)
        try:
            yield
        finally:
            if os.name == 'nt':
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fh, fcntl.LOCK_UN)


def load(path):
    if not os.path.exists(path):
        return blank()

    def read():
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    st = _retry(read)
    for k, v in blank().items():       # a board from an older build still opens
        st.setdefault(k, v)
    return st


def save(path, st):
    """Write the board. Outside of creating a new one, use transaction()."""
    recount(st)
    st['version'] = st.get('version', 0) + 1
    st['at'] = time.time()
    tmp = '%s.%d.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(st, fh)
    _retry(lambda: os.replace(tmp, path))   # atomic - never half a file
    return st


@contextlib.contextmanager
def transaction(path):
    """Load, mutate, save - with nobody else writing in between.

    If the body raises (a refusal, say) nothing is saved.
    """
    with LOCK, _file_lock(path):
        st = load(path)
        yield st
        save(path, st)


# ---------------------------------------------------------------- helpers
def member(st, who):
    for p in st['party']:
        if p['id'] == who:
            return p
    return None


def hand(st):
    return member(st, 'hand') or {'ap': 0, 'apmax': 5}


def monster(st, mid):
    for m in st['monsters']:
        if str(m.get('id')) == str(mid):
            return m
    return None


def need_monster(st, mid):
    m = monster(st, mid)
    if not m:
        raise Refused('There is no monster with the id %s.' % mid)
    return m


def no_numbers(st, *texts):
    """The player sees names. A bare #4 means nothing to them, and on GitHub it links to issue 4."""
    for n in NUMBER.findall(' '.join(str(t or '') for t in texts)):
        m = monster(st, n)
        if m:
            raise Refused('Nobody can see that number. Use the name: [[m:%s|%s]] in a message, just %s anywhere else. '
                          'If you mean the real one, write "PR #%s" or "issue #%s".' % (n, m['name'], m['name'], n, n))


def for_the_author(st, *texts):
    """Everything said about a finding is posted on the PR, under the player's name, and its author has never seen this board."""
    no_numbers(st, *texts)
    text = ' '.join(str(t or '') for t in texts)
    hit = LINK.search(text)
    hit = hit.group(0) if hit else next((m['name'] for m in st['monsters'] if ' ' in m['name'] and m['name'] in text), None) or plain.hit(st, text)
    if hit:
        raise Refused('The PR author will read this, and has never seen the board. Say it without "%s".' % hit)


def alive(m):
    return bool(m) and m.get('st') in ALIVE


def cornered(m):
    return alive(m) and m.get('hp', 1) <= 0


def banished(st, m):
    return (st['verdicts'].get(str(m['id'])) or {}).get('v') == 'banished'


def live_monsters(st):
    return [m for m in st['monsters'] if alive(m) and not banished(st, m)]


def unsigned(st, m):
    """Who still has to sign: the finder, the Hand, and SnarkGirl - who checks rather than trusts.

    When the finder is down, any teammate still standing can stand in for them.
    When SnarkGirl found it, she cannot also be the one who checked: a teammate has to.
    """
    s, by = st['sign'].get(str(m['id']), {}), m.get('by') or 'sg'
    out = [w for w in ('hand', 'sg') if w not in s]
    if by not in s and by not in ('hand', 'sg'):
        others = mates(st)
        if not down(member(st, by)):
            out.insert(0, by)
        elif others and not any(p['id'] in s for p in others):
            out.insert(0, 'a teammate who is still standing')
    if by == 'sg' and mates(st) and not any(w not in ('hand', 'sg') for w in s):
        out.insert(0, 'a teammate who checked it')
    return out


# ---------------------------------------------------------------- hit points
def down(p):
    """Out of HP, or sent home. A board from before there was any HP has nobody down."""
    return bool(p) and (bool(p.get('home')) or p.get('hp', 1) <= 0)


def seated(st):
    """Teammates with a seat at the table. Going down keeps it; being sent home does not."""
    return [p for p in st['party'] if p['id'] != 'hand' and not p.get('home')]


def mates(st):
    """Teammates still on their feet."""
    return [p for p in st['party'] if p['id'] != 'hand' and not down(p)]


def last_stand(st):
    """The Hand is down, or nobody is left beside them: settle what is there, then finish.

    Worked out, never stored, so a potion can still turn it around.
    """
    crew = seated(st)
    return down(member(st, 'hand')) or bool(crew and all(down(p) for p in crew))


def hurt(st, who, n, m):
    """m deals n damage. Worn armor takes 1 off, but never all of it. Returns what got through."""
    p = member(st, who)
    if not p or 'hp' not in p or down(p):
        return 0
    if n > 1 and any(it.get('armor') and it.get('worn') == who for it in st['items'].values()):
        n -= 1
    was, n = last_stand(st), min(n, p['hp'])
    p['hp'] -= n
    if down(p):
        text = 'Went down fighting %s.' % m['name']
        if who != 'hand':
            text += ' Back to the tavern. What they found stays.'
            progress(st, 'back at the tavern', who, 'done')
        note(st, who, text, icon='\U0001F494', monster=m['id'], beat='down')
        if last_stand(st) and not was:
            note(st, 'sg', 'This is the last stand. Call what is cornered, banish what is not worth it, and finish. '
                 'Or drink something, if you have it.', icon='\U0001F56F\ufe0f')
    return n


def engaged(st, p):
    """In a fight already: held by a monster, or they traded blows with one this round."""
    return p['id'] in st['eng'].values() or any(
        e['who'] == p['id'] and e['round'] == st['round'] and 'dmg' in e for e in st['log'])


def empty_handed(st):
    """[(teammate, files)]: what somebody read this round without finding anything in it.

    The only ground SnarkGirl may look at herself. She checks what was passed
    over; she does not come in with a review of her own.
    """
    out = []
    for p in mates(st):
        found = {m['file'] for m in st['monsters'] if m['by'] == p['id']}
        files = [f for f, r in p.get('seen', {}).items() if r == st['round'] and f not in found]
        if files and not engaged(st, p):
            out.append((p, files))
    return out


def ambush(st, m):
    """An attack of opportunity on whoever walked past it, and now they are in that fight, like it or not.

    It never takes their last HP: so far this is only what SnarkGirl thinks.
    """
    p = max((p for p, files in empty_handed(st) if m['file'] in files), key=lambda p: p.get('hp', 0))
    n = hurt(st, p['id'], min(BITE[m['sev']], p['hp'] - 1), m) if p.get('hp', 0) > 1 else 0
    m['caught'] = {'who': p['id'], 'hp': n}
    st['eng'][str(m['id'])] = p['id']
    note(st, 'sg', '%s had just been through %s and walked right past %s. It attacks%s, and now they are in a fight.' % (
        p['n'], m['file'].split('/')[-1], m['name'], ' for %d HP' % n if n else ''), icon='\U0001F5E1\ufe0f', monster=m['id'], beat='ambush', prey=p['id'])


def unmask(st, m):
    """It was never real, so whoever it attacked had missed nothing. Returns what to say about it, or ''."""
    c = m.get('caught')
    if not c or 'paid' in c:
        return ''
    p = member(st, c['who'])
    c['paid'] = c['hp'] + sum(b.get('bite') or 0 for b in st['bouts'].get(str(m['id']), []) if b['by'] == p['id'])
    was = p.get('hp', 0)
    if 'hp' in p:
        p['hp'] = min(p['hpmax'], was + c['paid'])
    n = BITE[m['sev']]
    gift(st, 'ectoplasm-%d' % n, ectoplasm(n), m['name'])
    return '%s had missed nothing. The wounds fade%s, and it leaves something behind.' % (
        p['n'], ' (%d HP back%s)' % (p['hp'] - was, '' if was else ', and back in the fight') if p.get('hp', 0) > was else '')


def prowl(st):
    """A monster nobody deals with goes for whoever found it. This is what stops a delve from going on forever."""
    hits = {}
    for m in live_monsters(st):
        if restless(st, m) and st['round'] - m.get('moved', st['round']) >= RESTLESS:
            who = prey(st, m)
            if hits.get(who, 0) < 2 and hurt(st, who, 1, m):       # a crowded board hurts, but not all at once
                hits[who] = hits.get(who, 0) + 1
                if (m.get('caught') or {}).get('who') == who and 'paid' not in m['caught']:
                    m['caught']['hp'] += 1         # this fades too, if it turns out to be a spectre
                note(st, 'sg', '%s was left alone too long and went for %s. 1 HP.' % (
                    m['name'], 'you' if who == 'hand' else member(st, who)['n']), icon='\U0001F43E', monster=m['id'])


def prey(st, m):
    who = m['caught']['who'] if m.get('caught') else m['by']
    p = member(st, who)
    return who if p and not down(p) else 'hand'


def restless(st, m):
    return not cornered(m) and not testing(st, m)


def unanswered(st):
    """Monsters that still owe the Hand a reply."""
    return [m for m in live_monsters(st)
            if any(b.get('by') == 'hand' and b.get('defence') is None
                   for b in st['bouts'].get(str(m['id']), []))]


def find_room(st, ref):
    """A room by full path or bare file name; None when absent or ambiguous."""
    hits = [r for r in st['rooms'] if r['f'] == ref] or \
           [r for r in st['rooms'] if r['short'].lower() == str(ref or '').lower()]
    return hits[0] if len(hits) == 1 else None


def visit(st, ref):
    r = find_room(st, ref)
    if r and r['f'] not in st['visited']:
        st['visited'].append(r['f'])


def unexplored(st):
    seen = set(st['visited']) | {m.get('file') for m in st['monsters']}
    return [r['f'] for r in st['rooms'] if r['f'] not in seen]


def recount(st):
    for r in st['rooms']:
        r['n'] = sum(1 for m in live_monsters(st) if m.get('file') == r['f'])


def note(st, who, text, **extra):
    e = {'who': who, 'text': text, 'round': st['round'], 'at': time.time()}
    e.update(extra)
    st['log'].append(e)
    return e


# ---------------------------------------------------------------- the rules
def offered(st):
    """Every model SnarkGirl put behind the bar, plus whatever somebody here is already playing on."""
    return {m['model'] for pool in (st['tavern'] or {}).get('pools', {}).values() for m in pool} | {
        p.get('model') for p in carried(st) + [p for p in st['party'] if p['id'] != 'hand']}


def usable(st, key, who):
    """The item, if it would do this person any good."""
    it, to = st['items'].get(key), member(st, who)
    if not it:
        raise Refused('That is not in your pack.')
    if not to or to.get('home'):
        raise Refused('There is nobody called that here.')
    if it.get('kind') == 'accessory' and not it.get('armor'):
        raise Refused('%s is worn, not spent. It is already working.' % it.get('n', 'That'))
    if it.get('armor') and it.get('worn') == to['id']:
        raise Refused('Already wearing it.')
    if it.get('hp') and to.get('hp', 0) >= to.get('hpmax', 0) and not (it.get('ap') and to['ap'] < to['apmax']):
        raise Refused('That would be a waste. Already at full health.')
    return it


def use(st, key, who):
    """Spend it on somebody, or put it on them. Returns what happened."""
    it, to = st['items'][key], member(st, who)
    name, text = 'you' if who == 'hand' else to['n'], 'Used %s.' % it.get('n', key)
    if it.get('armor'):
        it['worn'] = who
        return '%s is on %s now.' % (it.get('n', key), name)
    if it.get('ap'):
        was, to['ap'] = to['ap'], min(to['apmax'], to['ap'] + int(it['ap']))
        text += ' %d AP for %s.' % (to['ap'] - was, name)
    if it.get('hp') and 'hp' in to:
        was, to['hp'] = to['hp'], min(to['hpmax'], to['hp'] + it['hp'])
        text += ' %d HP for %s.%s' % (to['hp'] - was, name, '' if was else ' Back in the fight.')
    it['qty'] = it.get('qty', 1) - 1
    if it['qty'] <= 0:
        st['items'].pop(key, None)
    return text


def request(st, rid):
    return next((e for e in st['log'] if rid and (e.get('req') or {}).get('id') == rid), None)


def requests(st):
    """What teammates have asked for and nobody has answered, while it is still there to have."""
    return [e for e in st['log'] if e.get('req') and e['req'].get('ok') is None and e['req']['item'] in st['items']]


def ask_item(st, who, key, why, to=None):
    """A teammate wants something from the pack. It is the Hand's pack, so the Hand says yes or no."""
    p, to = member(st, who), to or who
    if not p or who == 'hand' or down(p):
        raise Refused('Only a teammate who is still standing can ask.')
    if not str(why or '').strip():
        raise Refused('Say what for.')
    it = usable(st, key, to)
    if any(e['req']['item'] == key and e['req']['to'] == to for e in requests(st)):
        raise Refused('Somebody already asked for that.')
    n = 1 + sum(1 for e in st['log'] if e.get('req'))
    return note(st, who, 'May %s have %s? %s' % ('I' if to == who else 'you' if to == 'hand' else member(st, to)['n'], it.get('n', key), why),
                icon='\U0001F64B', req={'id': n, 'item': key, 'to': to})


def summon(st, act):
    """Somebody comes in halfway. Into a free seat fresh, or into somebody's place, wounds and all."""
    import heroes                          # it imports us, so not at the top
    out = member(st, act['swap']) if act.get('swap') else None
    p = P.assemble([(act['who'], act['model'])])[0]
    heroes.grow(p, (act.pop('heroes', None) or {}).get(p['id']))
    p['joined'] = st['round']
    if 'hp' not in hand(st):
        p.pop('hp'), p.pop('hpmax')
    elif out:                              # or a hurt party could be swapped for a fresh one forever
        p['hp'] = max(1, -(-p['hpmax'] * out['hp'] // out['hpmax']))
    if out:
        out['home'] = True
        for mid in [k for k, v in st['eng'].items() if v == out['id']]:
            del st['eng'][mid]
        st['mail'] = [x for x in st['mail'] if x['to'] != out['id']]
        for c in st['chests']:
            if c.get('sent') == out['id']:
                del c['sent']
        for it in st['items'].values():
            if it.get('worn') == out['id']:
                it['worn'] = 'hand'
    old = member(st, p['id'])              # they were here before, and what they read still counts
    if old:
        p['seen'] = old.get('seen', {})
    st['party'] = [x for x in st['party'] if x['id'] not in (p['id'], 'hand')] + [p, hand(st)]
    note(st, 'hand', 'Called in %s%s.%s' % (p['n'], ' for %s' % out['n'] if out else '', ' ' + act['text'] if act.get('text') else ''),
         icon='\U0001F514', to=[p['id']])
    if act.get('text'):
        st['mail'].append({'id': act['id'], 'to': p['id'], 'text': act['text']})


def _check(st, act, kind):
    """Raise Refused unless this action is legal right now."""
    def said(k):
        return str(act.get(k) or '').strip()

    if st['status'] != 'open':
        raise Refused('This delve is finished. Reopen it to keep playing.')
    if act.get('auto'):
        if not st['auto']:
            raise Refused('Auto is off. The Hand took their turns back.')
        if kind not in AUTO_MAY:
            raise Refused('Not on auto. That one is for the Hand: %s.' % kind)
    if kind in TALK:
        if not said('text'):
            raise Refused('Say something first.')
        return
    if kind == 'auto':
        if st['stage'] == 'tavern':
            raise Refused('Pick a party first. Then she can play for you.')
        if bool(act.get('on')) == bool(st['auto']):
            raise Refused('Auto is already %s.' % ('on' if st['auto'] else 'off'))
        return
    if kind == 'choose':
        e = offer(st, act.get('offer'))
        if not e:
            raise Refused('She is not asking that.')
        if e.get('chosen') is not None:
            raise Refused('You already answered that one.')
        if act.get('pick') not in range(len(e['offers'])):
            raise Refused('That is not one of the answers.')
        return
    if kind == 'grant':
        e = request(st, act.get('req'))
        if not e or e['req'].get('ok') is not None:
            raise Refused('Nobody is waiting for that.')
        if act.get('ok'):
            usable(st, e['req']['item'], e['req']['to'])
        return
    if kind == 'depart':
        if st['stage'] != 'tavern':
            raise Refused('You have already set out.')
        picks = act.get('party')
        if not isinstance(picks, list) or not 1 <= len(picks) <= P.MAX_PARTY:
            raise Refused('A party is 1 to %d teammates.' % P.MAX_PARTY)
        who = [p.get('id') for p in picks]
        if len(set(who)) != len(who) or not set(who) <= set(P.BY_ID):
            raise Refused('Pick different people from the regulars.')
        if not {p.get('model') for p in picks} <= offered(st):
            raise Refused('SnarkGirl does not have that model behind the bar.')
        return
    if st['stage'] == 'tavern':
        raise Refused('You are still in the tavern. Pick a party and set out first.')
    if st['turn'] != 'hand':
        raise Refused('It is not your turn. You can still steer her.')
    if st['auto'] and not act.get('auto'):
        raise Refused('SnarkGirl is playing your turns. Turn Auto off to take over.')
    if last_stand(st) and kind not in ('call', 'banish', 'item', 'scroll'):
        raise Refused('This is the last stand. Call it, banish it, heal somebody, or finish. '
                      'Anything else you want to say can go at the top of the review.')

    if kind in ('weigh', 'lookup', 'banish', 'call', 'test'):
        m = monster(st, act.get('monster'))
        if not m:
            raise Refused('There is nothing there.')
        if m['st'] == 'slain':
            raise Refused('Already dead. Save your AP.')
        if m['st'] == 'fled':
            raise Refused('It already fled. Nothing to hit.')
        if banished(st, m):
            raise Refused('You banished %s. It stays gone.' % m['name'])

        if kind == 'call':
            if not cornered(m):
                raise Refused('%s still has answers. Corner it first.' % m['name'])
        elif kind == 'test':
            if testing(st, m):
                raise Refused('%s is already being tested.' % m['name'])
        elif kind == 'lookup':
            if looking(st, m):
                raise Refused('%s is already being looked up.' % m['name'])
        elif kind == 'weigh':
            if not said('claim'):
                raise Refused('Say what you think: what is wrong with it, or why is it fine?')
        elif act.get('auto') and not said('note'):
            raise Refused('Say why it is not worth it. The Hand gets to read that.')

    elif kind in ('unlock', 'scroll'):
        c = need_chest(st, act.get('chest'))
        if kind == 'scroll':
            if c.get('is') != 'scroll' or c.get('choice'):
                raise Refused('There is nothing to decide about that one.')
            if act.get('pick') not in ('keep', 'drop'):
                raise Refused('Keep it, or let it go.')
        elif c['state'] != 'sealed' or c.get('sent'):
            raise Refused('Somebody is already on that one.' if c['state'] != 'open' else 'That one is already open.')
        elif act.get('to') == 'hand' or not member(st, act.get('to')) or down(member(st, act['to'])):
            raise Refused('Pick a teammate who is still standing.')

    elif kind == 'raise':
        if not said('claim'):
            raise Refused('Say what you think is wrong.')
        if act.get('file') not in st['files']:
            raise Refused('That file is not in this diff.')
    elif kind == 'run':
        if not said('cmd'):
            raise Refused('Type a command to run.')
    elif kind == 'item':
        usable(st, act.get('item'), act.get('to') or 'hand')

    elif kind == 'summon':
        who, out = act.get('who'), member(st, act.get('swap')) if act.get('swap') else None
        if who not in P.BY_ID:
            raise Refused('Nobody called that drinks here.')
        if any(p['id'] == who for p in seated(st)):
            raise Refused('%s is already with you.' % P.BY_ID[who]['n'])
        if act.get('model') not in offered(st):
            raise Refused('SnarkGirl does not have that model behind the bar.')
        if act.get('swap'):
            if not out or out['id'] == 'hand' or out.get('home'):
                raise Refused('They are not with you.')
            if down(out):
                raise Refused('%s went down here, and keeps the seat.' % out['n'])
        elif len(seated(st)) >= P.MAX_PARTY:
            raise Refused('The table seats %d. Say who goes home instead.' % P.MAX_PARTY)

    ap = hand(st)['ap']
    if ap < COST[kind]:
        raise Refused('Not enough AP for that - you have %d, it costs %d.' % (ap, COST[kind]))


def apply(st, act):
    """Apply one action from the Hand. Raises Refused with a human reason.

    This is the ONLY place the Hand's rules live. The browser sends intent;
    it does not decide whether the intent is legal.
    """
    kind = act.get('kind')
    if kind not in COST:
        raise Refused('Nobody at this table knows how to "%s".' % kind)
    _check(st, act, kind)

    me = hand(st)
    spent = COST[kind]
    me['ap'] -= spent
    act['spent'] = spent
    act['id'] = max([a['id'] for a in st['actions']] + [0]) + 1
    act['at'] = time.time()
    st['actions'].append(act)
    m = monster(st, act.get('monster'))
    mid = str(m['id']) if m else None

    if kind in TALK:
        to = act.get('to') or ['all']
        note(st, 'hand', act['text'], to=to, msg=act['id'])
        for w in to:
            if w != 'hand' and member(st, w):
                st['mail'].append({'id': act['id'], 'to': w, 'text': act['text']})

    elif kind == 'depart':
        st['party'] = P.assemble([(p['id'], p['model']) for p in act['party']])
        import heroes                  # it imports us, so not at the top
        heroes.outfit(st, act.pop('heroes', None) or {})
        rejoin(st)
        st['stage'], st['level'] = 'delve', act.get('level')
        note(st, 'hand', 'Set out for the %s with %s.' % (st['place']['n'], ', '.join(
            p['n'] for p in st['party'] if p['id'] != 'hand')), icon='\U0001F6AA')
        st['turn'], st['phase'] = 'party', 'scatter'      # a round is the party, then the Hand

    elif kind == 'auto':
        st['auto'] = {'since': st['round'], 'at': act['at']} if act.get('on') else None
        note(st, 'hand', 'Auto on. SnarkGirl plays my turns.' if act.get('on') else 'Auto off. I have it from here.',
             icon='\U0001F916')

    elif kind == 'choose':
        e = offer(st, act['offer'])
        e['chosen'] = act['pick']
        act['text'], act['about'] = e['offers'][act['pick']], e.get('one') or e['text']
        note(st, 'hand', act['text'], icon='\u2611\ufe0f')

    elif kind == 'weigh':
        m['moved'] = st['round']
        st['bouts'].setdefault(mid, []).append(
            {'claim': act['claim'], 'defence': None, 'dmg': None, 'by': 'hand', **({'auto': True} if act.get('auto') else {})})
        note(st, 'hand', act['claim'], icon='\U0001FA99', monster=m['id'], room='on ' + m['name'])

    elif kind == 'lookup':
        m['moved'] = st['round']
        await_ruling(st, act, act.get('how') or 'What do the docs say?', monster=m['id'])
        note(st, 'hand', 'Look up %s.%s' % (m['name'], ' ' + act['how'] if act.get('how') else ' What do the docs say?'),
             icon='\U0001F4D6', monster=m['id'])

    elif kind == 'raise':
        visit(st, act['file'])
        await_ruling(st, act, act['claim'], file=act['file'], line=act.get('line'), idx=act.get('idx'))
        note(st, 'hand', act['claim'], icon='\U0001F47E',
             room='%s:%s' % (act['file'].split('/')[-1], act.get('line')))

    elif kind == 'run':
        await_ruling(st, act, act['cmd'])
        note(st, 'hand', 'Run it: %s' % act['cmd'], icon='⚗️')

    elif kind == 'unlock':
        c = need_chest(st, act['chest'])
        c['sent'] = act['to']
        note(st, 'hand', 'Sent %s to open the chest %s left on %s.' % (member(st, act['to'])['n'], c['who'], spot(c)),
             icon='\U0001F5DD\ufe0f', to=[act['to']])

    elif kind == 'scroll':
        c = need_chest(st, act['chest'])
        c['choice'] = act['pick']
        note(st, 'hand', '%s what %s asked on %s.' % ('Still wants' if act['pick'] == 'keep' else 'Let go of', c['who'], spot(c)), icon='\U0001F4DC')

    elif kind == 'banish':
        st['eng'].pop(mid, None)
        st['open'] = [o for o in st['open'] if str(o.get('monster')) != mid]      # nobody needs that answer now
        st['verdicts'][mid] = {'v': 'banished', 'note': act.get('note', ''), **({'auto': True} if act.get('auto') else {})}
        note(st, 'hand', 'Banished %s.%s' % (m['name'], ' ' + act['note'] if act.get('note') else ''), icon='\U0001F525', monster=m['id'])

    elif kind == 'test':
        await_ruling(st, act, act.get('how') or 'Find out for real.', monster=m['id'])
        note(st, 'hand', 'Test %s for real.%s' % (m['name'], ' ' + act['how'] if act.get('how') else ''),
             icon='\U0001F9EA', monster=m['id'])

    elif kind == 'call':
        st['sign'].setdefault(mid, {})['hand'] = 'auto' if act.get('auto') else 1     # never passed off as theirs
        note(st, 'hand', 'On record: %s is a real bug.' % m['name'],
             icon='⚖️', monster=m['id'])

    elif kind == 'item':
        it = st['items'][act['item']]
        act['name'] = it.get('n', act['item'])
        note(st, 'hand', use(st, act['item'], act.get('to') or 'hand'), icon=it.get('ic', '\U0001F9EA'))

    elif kind == 'grant':
        e = request(st, act['req'])
        r, it = e['req'], st['items'].get(e['req']['item'], {})
        r['ok'], act['name'], act['to'] = bool(act.get('ok')), it.get('n', r['item']), e['who']
        note(st, 'hand', 'Go on then. ' + use(st, r['item'], r['to']) if r['ok'] else 'Not now, %s. We keep %s.' % (member(st, e['who'])['n'], act['name']),
             icon=it.get('ic', '\U0001F9EA'), to=[e['who']])

    elif kind == 'summon':
        summon(st, act)

    elif kind == 'endturn':
        return end_turn(st, why=act.get('why'))

    # --- a committing action, or running dry, ends the turn --------------
    if kind in TURN_ENDERS:
        return end_turn(st, why=TURN_ENDERS[kind])
    if spent and me['ap'] <= 0:
        return end_turn(st, why='out of AP')
    return st


def play(st, kind, **what):
    """SnarkGirl takes one action in the Hand's seat. Same rules, and every trace says so."""
    n = len(st['log'])
    for_the_author(st, what.get('claim') if kind == 'weigh' else '')      # the player's own words are never refused
    apply(st, dict(what, kind=kind, auto=True))
    for e in st['log'][n:]:
        if e['who'] == 'hand':
            e['auto'] = True
    return st


def over(st):
    """Every monster is slain, banished or fled, and there is nowhere left to look, or nobody left to do it."""
    return not live_monsters(st) and (last_stand(st) or not unexplored(st))


def undecided(st):
    """What is left once there is nothing more to find out about it, only something to decide."""
    return [m for m in live_monsters(st) if last_stand(st) or cornered(m) or (testing(st, m) or {}).get('parked')]


def rest(st, why):
    """The delve has run its course, so the seat goes back to the Hand. Until then Auto is theirs to turn off, not hers."""
    if not st['auto']:
        raise Refused('Auto is already off.')
    if not over(st):
        left = live_monsters(st)
        raise Refused('Auto stays on until the Hand turns it off or the delve is over. %s' % (
            'Still up: %s. Each one ends slain, banished or fled, and that is yours to decide.' % ', '.join(m['name'] for m in left) if left else
            'There are rooms nobody has entered: `play endturn` and let the party go again.'))
    if unadvised(st):
        raise Refused('Finish is ticked the way you `advise`, and you have not said about: %s.' % ', '.join(m['name'] for m in unadvised(st)))
    st['auto'] = None
    note(st, 'sg', why, one='Auto is off. Your seat, your turn.', kind='turn')
    return st


def end_turn(st, why=None):
    """The Hand goes last, so this closes the round. Everyone gains 1 AP, up to their cap."""
    st['round'] += 1
    for p in st['party']:
        p['ap'] = min(p['apmax'], p['ap'] + 1)
    st['turn'] = 'party'
    st['phase'] = 'scatter'
    st['progress'] = []
    note(st, 'hand', 'Turn ended%s. Round %d begins with the party.' % (' - ' + why if why else '', st['round']),
         icon='\U0001F3C1')
    prowl(st)
    if last_stand(st):                     # there is no next round to send anybody into
        st['turn'], st['phase'] = 'hand', None
    return st


def await_ruling(st, act, text, **where):
    """The Hand asked for something only SnarkGirl can settle. It stays open until she does."""
    st['open'].append(dict(where, id=act['id'], kind=act['kind'], text=text, at=act['at']))


def propose(st, mid, who, how, why=''):
    """A teammate says: stop arguing, go and look. The Hand decides whether to.

    It counts as an answer to somebody else's finding, because it is one.
    """
    m = need_monster(st, mid)
    if not member(st, who) or who == 'hand':
        raise Refused('%s is not a teammate at this table.' % who)
    if not alive(m) or banished(st, m):
        raise Refused('%s is already off the board.' % m['name'])
    if testing(st, m):
        raise Refused('%s is already being tested.' % m['name'])
    if not str(how or '').strip():
        raise Refused('Say how to test it, and what would settle it.')
    for_the_author(st, why or how)
    m['settle'], m['moved'] = how, st['round']
    m['wants'] = [w for w in m.get('wants', []) if w != who] + [who]
    if m.get('by') != who and st['phase'] == 'huddle':
        m.setdefault('takes', []).append({'who': who, 'stance': 'test', 'text': why or how, 'round': st['round']})
    note(st, who, "Let's not argue about %s, let's test it. %s" % (m['name'], ' '.join(x for x in (why, how) if x)),
         icon='\U0001F9EA', monster=m['id'], test=m['id'])
    return m


def doubts(m):
    """What was said against a finding that its card has not answered yet."""
    out = ['disputed: ' + t['text'] for t in m.get('takes', []) if t['stance'] == 'refute' and not t.get('seen')]
    out += ['the docs say otherwise: ' + d['what'] for d in m.get('looks', []) if d['verdict'] == 'against' and not d.get('seen')]
    return out + ['did not reproduce: ' + t['how'] for t in m.get('tests', [])[-1:] if t['verdict'] == 'false' and not t.get('seen')]


def disputed(st, m):
    """doubts(), plus evidence that was withdrawn. Only for findings that could still be posted."""
    if m['st'] == 'fled' or banished(st, m):
        return []
    return doubts(m) + ['withdrawn: %s (%s)' % (b['claim'], b['withdrawn'])
                        for b in st['bouts'].get(str(m['id']), []) if b.get('withdrawn') and not b.get('seen')]


def amend(st, mid, because, **new):
    """The card says what is true now, not what somebody first thought. The review is written from it.

    With nothing new to say, this puts on record why the finding stands as written.
    """
    m = need_monster(st, mid)
    if banished(st, m):
        raise Refused('%s is banished. Nobody will be told about it.' % m['name'])
    done = st['ending'] or {}
    if done.get('url') and done.get('head') == st['pr'].get('head'):
        raise Refused('The review is already posted: %s' % done['url'])
    if not str(because or '').strip():
        raise Refused('Say what changed your mind.')
    new = {k: v for k, v in new.items() if str(v or '').strip()}
    if 'cleared' in new and m['st'] != 'fled':
        raise Refused('%s has not fled, so there is no reason to correct.' % m['name'])
    if 'sev' in new:
        new['sev'] = SEVS.get(str(new['sev']).lower())
        if not new['sev']:
            raise Refused('Severity is high, med or low.')
    if new and all(m.get(k) == v for k, v in new.items()):
        raise Refused('That is what it already says.')
    if not new and not disputed(st, m):
        raise Refused('Nobody has disputed it. Say what changes.')
    for_the_author(st, new.get('ttl'), new.get('why'), new.get('cleared'), '' if new else because)
    m.setdefault('amended', []).append({
        'because': because, 'was': {k: m.get(k) for k in new}, 'round': st['round'], 'at': time.time(),
        'signed': bool(new and st['sign'].get(str(m['id'])))})
    # what was said about the old words is history, and does not belong under the new ones
    for x in m.get('takes', []) + m.get('tests', []) + m.get('looks', []) + st['bouts'].get(str(m['id']), []) + m['amended'][:-1]:
        if x.get('defence', '') is not None:           # an argument still waiting for its answer is not history
            x['seen'] = True
            if new:
                x['old'] = True
    m.update(new)
    if new:
        st.get('advice', {}).pop(str(m['id']), None)       # that was about the old words
        if not (m.get('voice') or {}).get('used'):
            m.pop('voice', None)                           # and so was its defence
    note(st, 'sg', '%s: %s' % ('Reworded %s' % m['name'] if new else '%s stands as written' % m['name'], because),
         icon='\u270f\ufe0f', monster=m['id'])
    return m


def carried(st):
    """Who walked out of the last chapter, or was here on the last visit."""
    return carry(st).get('party', [])


def carry(st):
    return (st['visit'] or {}).get('carry') or (st['campaign'] or {}).get('carry') or {}


def rejoin(st):
    """Into the next chapter: the pack comes along, and everyone is fully healed. HP is there to end one delve, not the campaign."""
    if carried(st):
        st['items'] = dict(json.loads(json.dumps(carry(st)['items'])), **st['items'])
        for it in st['items'].values():
            if it.get('armor') and not member(st, it.get('worn')):
                it['worn'] = 'hand'


def later(st, mid, verdict, why, pr=None):
    """Does a later PR in the stack already fix this? The author should hear that instead of the bug."""
    m, c = need_monster(st, mid), st['campaign'] or {}
    ahead = sorted({n for ns in c.get('later', {}).values() for n in ns})
    if not c:
        raise Refused('This delve is not part of a campaign.')
    if verdict not in ('fixed', 'open'):
        raise Refused('It is either fixed later, or still open.')
    if verdict == 'fixed' and pr not in ahead:
        raise Refused('Say which later PR fixes it: %s.' % (', '.join('#%d' % n for n in ahead) or 'there is none'))
    if not str(why or '').strip():
        raise Refused('Say what you saw there.')
    for_the_author(st, why)
    m['later'] = dict({'v': verdict, 'why': why}, **({'pr': pr} if verdict == 'fixed' else {}))
    note(st, 'sg', '%s: %s' % ('%s is fixed later, in PR #%s' % (m['name'], pr) if verdict == 'fixed'
                               else '%s is still there at the top of the stack' % m['name'], why), icon='\u23ed\ufe0f', monster=m['id'])
    return m


def stands(st, ref):
    """What she was judging when she gave her advice. When this changes, the advice is out of date."""
    if str(ref).startswith('c'):
        c = need_chest(st, str(ref)[1:])
        return c.get('is') if c['state'] == 'open' else None
    m = need_monster(st, ref)
    return None if banished(st, m) else 'cornered' if cornered(m) else 'up' if alive(m) else m['st']


def advised(st, ref):
    a = st.get('advice', {}).get(str(ref))
    return a if a and a['on'] == stands(st, ref) else None


def advise(st, ref, v, why=''):
    """SnarkGirl's word on whether it belongs in the review. Finish starts out ticked this way, and the review never mentions it."""
    ref = str(ref)
    on = stands(st, ref)
    if on is None or (ref.startswith('c') and on != 'spectre'):
        raise Refused('That will not be in the review either way.')
    if v not in ('keep', 'skip', 'yours'):
        raise Refused('keep, skip, or yours when it really is their call.')
    if v != 'yours' and not str(why or '').strip():
        raise Refused('Say why, in a few words. They decide, so give them something to decide with.')
    no_numbers(st, why)
    st.setdefault('advice', {})[ref] = {'v': v, 'why': why or '', 'on': on}
    return st


def unadvised(st):
    """What Finish would list without a word from her."""
    return [m for m in st['monsters'] if stands(st, m['id']) in ('slain', 'cornered', 'fled') and not advised(st, m['id'])]


def unchecked(st, m):
    """The later PRs that touch this finding's file, when nobody has looked yet whether one fixes it."""
    if m['st'] == 'fled' or banished(st, m) or m.get('later'):
        return []
    return ((st['campaign'] or {}).get('later') or {}).get(m.get('file'), [])


def looking(st, m):
    return next((o for o in st['open'] if o['kind'] == 'lookup' and str(o['monster']) == str(m['id'])), None)


DOCS = {'backs': 'The docs back this up.', 'against': 'The docs say otherwise.', 'silent': 'The docs do not say.'}


def looked(st, mid, verdict, what, src='', quote='', who=None):
    """What the documentation says, with the place and the words. Memory is not a source, whoever's it is.

    It moves no HP by itself: it says how something is meant to work, and somebody
    still has to say what that means for this code.
    """
    m = need_monster(st, mid)
    if banished(st, m):
        raise Refused('%s is banished. Nobody needs to know.' % m['name'])
    if verdict not in DOCS:
        raise Refused('A look-up ends in one of: %s.' % ', '.join(DOCS))
    src, quote = str(src or '').strip(), ' '.join(str(quote or '').split())
    if not str(what or '').strip():
        raise Refused('Say what that means for this finding, and for which version. If the docs do not say, say where you looked.')
    if verdict != 'silent' and not (src and quote):
        raise Refused('Give the page and the sentence on it that says so: `--src`, `--quote`. If there is none, it is `silent`.')
    if src and not WEB.match(src) and (re.match(r'[A-Za-z]:|[\\/~]|\w+:', src) or ' ' in src):
        raise Refused('The source is a web address, or a file in this repo. The PR author has to be able to open it.')
    if len(quote) > 500:
        raise Refused('Quote the sentence that settles it, not the page.')
    if who and not member(st, who):
        raise Refused('%s is not at this table.' % who)
    for_the_author(st, what)
    asked = looking(st, m)
    if asked:
        by = next((a for a in st['actions'] if a['id'] == asked['id']), {})
        who = who or ('sg' if by.get('auto') else 'hand')
        st['open'] = [o for o in st['open'] if o is not asked]
    m['moved'] = st['round']
    m.setdefault('looks', []).append({'verdict': verdict, 'what': what, 'src': src, 'quote': quote, 'by': who or 'sg',
                                      'round': st['round'], 'at': time.time()})
    progress(st, '')
    note(st, 'sg', '%s %s%s' % (DOCS[verdict], what, ' \u201c%s\u201d' % quote if quote else ''), icon='\U0001F4D6', monster=m['id'], src=src)
    return m


WEB = re.compile(r'https?://[^\s<>]+$')


def testing(st, m):
    return next((o for o in st['open'] if o['kind'] == 'test' and str(o['monster']) == str(m['id'])), None)


VERDICTS = {'real': 'It happened.', 'false': 'It did not happen.', 'unclear': 'That did not settle it.'}


def tested(st, mid, verdict, how, cmd='', out='', shots=(), was=None):
    """The result of a test the Hand asked for. What a run shows outranks what anyone argued.

    real: it happened, so there is nothing left to prove. false: it was given
    every chance and did not. unclear: nothing changes, but it is on the record.
    """
    m = need_monster(st, mid)
    asked = testing(st, m)
    # a result can come in after its request was closed; it still has to reach the review
    if not asked and not any(a['kind'] == 'test' and str(a.get('monster')) == str(m['id']) for a in st['actions']):
        raise Refused('The Hand did not ask for %s to be tested.' % m['name'])
    if verdict not in VERDICTS:
        raise Refused('A test ends in one of: %s.' % ', '.join(VERDICTS))
    if not str(how or '').strip() or (verdict != 'unclear' and not (out or shots)):
        raise Refused('Say what was done, and attach what it showed: output, a screenshot, or both.')
    for_the_author(st, how)
    if verdict == 'false' and m.get('chest') is not None and was not in ('wrong', 'fixed', 'unknown'):
        raise Refused('%s said this first. Was that wrong all along, or fixed since? `--was wrong`, `fixed` or `unknown`.' % need_chest(st, m['chest'])['who'])
    st['open'] = [o for o in st['open'] if o is not asked]
    m.pop('wants', None)
    m['moved'] = st['round']
    m.setdefault('tests', []).append({'verdict': verdict, 'how': how, 'cmd': cmd, 'out': out[-6000:],
                                      'shots': list(shots), 'round': st['round'], 'at': time.time()})
    progress(st, '')
    if verdict == 'false' and alive(m):
        return flee(st, mid, 'sg', 'Tested for real: %s' % how, was)
    if verdict == 'real' and m['st'] != 'slain':              # even one that fled: it happened
        dealt, m['hp'], m['st'] = m['hp'], 0, 'wounded'
        m.pop('cleared', None)
        if m.get('chest') is not None:
            need_chest(st, m['chest']).update({'is': 'mimic', 'proof': None})
        note(st, 'sg', 'Tested for real: it happened. %s' % how, icon='\U0001F9EA', monster=m['id'], dmg=dealt, beat='hit')
    else:
        note(st, 'sg', '%s %s' % (VERDICTS[verdict], how), icon='\U0001F9EA', monster=m['id'])
    return st


def park(st, mid, why):
    """Nobody here can run it, or look it up. It waits, in plain sight, without holding up the turn."""
    m = need_monster(st, mid)
    o = next((o for o in (testing(st, m), looking(st, m)) if o and not o.get('parked')), None)
    if not o:
        raise Refused('Nobody is waiting for %s to be tested or looked up.' % m['name'])
    if not str(why or '').strip():
        raise Refused('Say what it is waiting for.')
    o['parked'] = why
    note(st, 'sg', '%s %s has to wait: %s' % ('The test of' if o['kind'] == 'test' else 'Looking up', m['name'], why),
         icon='\U0001F9EA' if o['kind'] == 'test' else '\U0001F4D6', monster=m['id'])


def pressing(st):
    """What is open and can be dealt with now. What is parked is neither forgotten nor in the way."""
    return [o for o in st['open'] if not o.get('parked')]


def settle(st, re=None):
    """SnarkGirl answered. With one thing open it is that one; with several she says which."""
    if re is None:
        quick = [o for o in st['open'] if o['kind'] not in ('test', 'lookup')]     # those end with a result
        if len(quick) == 1:
            st['open'].remove(quick[0])
    elif not any(o['id'] == re for o in st['open']):
        raise Refused('Nothing with the id %s is waiting on you.' % re)
    elif any(o['id'] == re and o['kind'] == 'test' for o in st['open']):
        raise Refused('A test ends with its result: `tested`. If nobody here can run it, `park` it.')
    elif any(o['id'] == re and o['kind'] == 'lookup' for o in st['open']):
        raise Refused('A look-up ends with what the docs say: `looked`. If nobody here can reach them, `park` it.')
    else:
        st['open'] = [o for o in st['open'] if o['id'] != re]
    for s in st['progress']:
        if s['who'] == 'sg':
            s['st'] = 'done'


def offer(st, oid):
    return next((e for e in st['log'] if oid and e.get('offer') == oid), None)


def ask(st, e, offers):
    """Turn a log line into a question the Hand can answer with a click."""
    if st['stage'] == 'tavern':
        raise Refused('The tavern has nowhere to click an answer. Just ask.')
    if not 1 <= len(offers) <= 4:
        raise Refused('Offer 1 to 4 answers.')
    e['offer'] = 1 + sum(1 for x in st['log'] if x.get('offer'))
    e['offers'] = offers


def quest(st, q):
    """The barkeep's half of the tavern: the notice, and which models are on offer."""
    if st['stage'] != 'tavern':
        raise Refused('The party has already set out.')
    missing = [k for k in ('name', 'what', 'why') if not str(q.get(k) or '').strip()]
    if missing:
        raise Refused('The notice is missing: %s.' % ', '.join(missing))
    pools = {k: v for k, v in (q.get('pools') or {}).items() if v}
    if not pools or not set(pools) <= {'quick', 'solid', 'legendary'}:
        raise Refused('pools needs at least one of quick, solid, legendary.')
    for pool in pools.values():
        if not all(isinstance(m, dict) and 'model' in m and m.get('label') for m in pool):
            raise Refused('Every model needs a "model" id and a "label".')
    for k, known in (('suggest', [x.get('id') for x in q.get('suggest') or []]),
                     ('intros', list(q.get('intros') or {}))):
        if not set(known) <= set(P.BY_ID):
            raise Refused('%s names somebody who does not drink here.' % k)
    st['quest'] = {k: q.get(k) for k in ('name', 'what', 'why', 'goals')}
    tav = st['tavern']
    tav['pools'], tav['intros'] = pools, q.get('intros') or {}
    if q.get('suggest'):               # her picks first, then the rest as they were
        mine = {x['id'] for x in q['suggest']}
        tav['suggest'] = q['suggest'] + [x for x in tav['suggest'] if x['id'] not in mine]
    return st


# ---------------------------------------------------------------- chests: old review comments
INSIDE = {'treasure': 'It was already fixed.', 'spectre': 'It was never true.', 'scroll': 'It is a matter of opinion.'}


SHOWS = re.compile(r'`[^`]+`|[\w.-]+\.\w+:\d+|\bline \d+|\b[0-9a-f]{7,40}\b', re.I)      # a quote, a place, or a commit


def show_it(st, what, proof):
    """Whether a reviewer was right is not a matter of opinion, so the answer has to point at the code."""
    if not str(proof or '').strip():
        raise Refused('Say what in the code shows it. "Not sure" leaves it shut: `stuck`.')
    if what in ('treasure', 'spectre') and not SHOWS.search(proof):
        raise Refused('Point at the code that shows it: a file and line, a commit, or a quote in backticks.')
    if what == 'spectre':                  # the review tells the PR author, so that nobody fixes what is not broken
        for_the_author(st, proof)


def need_chest(st, cid):
    c = next((c for c in st['chests'] if str(c['id']) == str(cid)), None)
    if not c or c['state'] == 'gone':
        raise Refused('There is no chest with the id %s.' % cid)
    return c


def spot(c):
    return c['file'].split('/')[-1] + (':%s' % c['no'] if c.get('no') else '')


def settled(c):
    """May the player resolve it on GitHub? Only when it is fixed, was never true, or they let it go."""
    return c['state'] == 'open' and bool(c.get('tid')) and not c.get('said_fixed') and not c.get('resolved') and (
        c['is'] in ('treasure', 'spectre', 'moot', 'empty') or (c['is'] == 'scroll' and c.get('choice') == 'drop'))


def crack(st, cid, who, what, proof):
    """A teammate checked an old comment against the code. A mimic is not opened here: it comes in as a monster.

    Treasure and spectres need a second teammate. A scroll goes to the Hand.
    """
    c = need_chest(st, cid)
    p = member(st, who)
    if not p or who == 'hand' or down(p):
        raise Refused('Only a teammate who is still standing can open it.')
    if what not in INSIDE:
        raise Refused('Still a problem? Then it is a mimic: `add-monster` with "chest": %s. Otherwise it is one of: %s.' % (cid, ', '.join(INSIDE)))
    if c['state'] != 'sealed':
        raise Refused('That one is not sealed.')
    show_it(st, what, proof)
    c.pop('sent', None)
    c.update({'is': what, 'opener': who, 'proof': proof, 'state': 'open' if what == 'scroll' else 'claimed'})
    # what they found stays between them and SnarkGirl until somebody else has checked without knowing it
    note(st, who, 'Looked into the chest %s left on %s. %s' % (c['who'], spot(c), INSIDE[what] + ' ' + proof if what == 'scroll' else
                                                               'I have an answer. Somebody else checks it before I say.'),
         icon='\U0001F4DC' if what == 'scroll' else '\U0001F5DD\ufe0f')
    return c


def second(st, cid, who, what, why):
    """Somebody else checks it too, without being told the first answer. Only if both say the same does it open."""
    c = need_chest(st, cid)
    others = [p['id'] for p in mates(st) if p['id'] != c.get('opener')]
    if c['state'] != 'claimed':
        raise Refused('Nobody is waiting for a second opinion on that one.')
    if who not in others and not (who == 'sg' and not others):
        raise Refused('It takes a teammate other than %s, still standing.' % member(st, c['opener'])['n'])
    show_it(st, what, why)
    if what != c['is']:
        c.setdefault('tried', []).append({'who': c.pop('opener'), 'is': c.pop('is'), 'proof': c.pop('proof'), 'no': who, 'said': what, 'why': why})
        c['state'] = 'sealed'
        t = c['tried'][-1]
        note(st, who, 'Checked it too, and we do not agree, so the chest on %s shuts again. %s said %s: %s I say %s: %s' % (
            spot(c), member(st, t['who'])['n'], t['is'], t['proof'], what, why), icon='\U0001F512')
        return c
    c.update(state='open', second=who, seconded=why)
    if c['is'] == 'treasure':
        gift(st, 'old-gold', {'n': 'Old Gold', 'ic': '\U0001FA99', 'kind': 'potion', 'ap': 1, 'use': 'Spend it for +1 AP. Somebody fixed this and never said so.'}, spot(c))
    else:
        gift(st, 'ectoplasm-2', ectoplasm(2), spot(c))
    note(st, who, 'Checked it too, and says the same. The chest on %s is open: %s %s' % (
        spot(c), 'treasure, already fixed.' if c['is'] == 'treasure' else 'a false positive. %s was wrong.' % c['who'], why), icon='\U0001F381' if c['is'] == 'treasure' else '\U0001F47B', beat='chest',
         **({'wrong': c['who']} if c['is'] == 'spectre' else {}))
    return c


def stuck(st, cid, who, why):
    """They looked and could not tell. It stays shut, and that is an honest answer."""
    c = need_chest(st, cid)
    if c['state'] != 'sealed':
        raise Refused('That one is not sealed.')
    if not member(st, who) or not str(why or '').strip():
        raise Refused('Say who looked, and what stopped them.')
    c.pop('sent', None)
    c.setdefault('tried', []).append({'who': who, 'why': why})
    note(st, who, 'Could not tell what is in the chest on %s. %s' % (spot(c), why), icon='\U0001F512')
    return c


def disprove(st, m, by, why, was):
    """An old comment that was taken for real, and did not hold up after all. Returns what to say when the reviewer was wrong."""
    c = need_chest(st, m['chest'])
    c.update({'is': {'wrong': 'spectre', 'fixed': 'treasure'}.get(was, 'moot'), 'proof': why, 'fought': True})
    if was != 'wrong' or c.get('caught'):
        return ''
    # whoever showed it; if SnarkGirl made the call, whoever had argued it was wrong
    c['caught'] = [by] if by != 'hand' and member(st, by) else list(dict.fromkeys(t['who'] for t in m.get('takes', []) if t['stance'] == 'refute'))
    p = member(st, c['opener'])
    if p and c.get('bite') and 'hp' in p:
        p['hp'] = min(p['hpmax'], p['hp'] + c['bite'])
    gift(st, 'ectoplasm-2', ectoplasm(2), m['name'])
    return 'That is a false positive caught: %s was wrong. The bite fades, and it leaves something behind.' % c['who']


def gift(st, key, item, source):
    it = st['items'].setdefault(key, dict(item, qty=0, **{'from': source}))
    it['qty'] = it.get('qty', 1) + 1


def ectoplasm(n):
    return {'n': 'Jar of Ectoplasm', 'ic': '\U0001F47B', 'kind': 'potion', 'hp': n,
            'use': 'All that is left of something that was never there. %d HP for you, or anyone in the party.' % n}


def mimic(st, m):
    """The old comment is still right. It bites whoever opened it, but never takes their last HP."""
    c = need_chest(st, m['chest'])
    c.pop('sent', None)
    c.update({'state': 'open', 'is': 'mimic', 'opener': m['by'], 'monster': m['id']})
    p = member(st, m['by'])
    n = hurt(st, m['by'], min(BITE[m['sev']], p['hp'] - 1), m) if p and m['by'] != 'hand' and p.get('hp', 0) > 1 else 0
    c['bite'] = n
    note(st, 'sg', 'The chest %s left on %s was a mimic%s. That comment is still right.' % (
        c['who'], spot(c), ', and it bit %s for %d HP' % (p['n'], n) if n else ''), icon='\U0001F9F0', monster=m['id'], beat='mimic')


def look(st):
    """Everyone is back from the scatter. SnarkGirl goes over what somebody read and found nothing in. See empty_handed()."""
    if st['turn'] != 'party' or st['phase'] != 'scatter':
        raise Refused('Your look comes once a round, after the scatter and before the huddle.')
    st['phase'] = 'look'
    st['progress'] = []
    return st


def skipped_look(st):
    return st['turn'] == 'party' and st['phase'] == 'scatter' and not last_stand(st)


def huddle(st):
    """The party hears each other, and what SnarkGirl found."""
    if st['turn'] != 'party':
        raise Refused('The party is not acting.')
    if skipped_look(st):
        raise Refused('Take your own look first: `look`.')
    st['phase'] = 'huddle'
    st['progress'] = []
    return st


def unheard(st):
    """Findings from this round that nobody else has answered. One that attacked somebody needs their own answer."""
    return [m for m in live_monsters(st)
            if m.get('scatter') == st['round'] and not answered(st, m)
            and any(p['id'] != m['by'] for p in mates(st))]       # with nobody else standing, there is nobody to ask


def answered(st, m):
    who = (m.get('caught') or {}).get('who')
    if who and not down(member(st, who)):
        return any(t['who'] == who for t in m.get('takes', [])) or any(b['by'] == who for b in st['bouts'].get(str(m['id']), []))
    return bool(m.get('takes'))


def take(st, mid, who, stance, text):
    """A teammate answers somebody else's finding. Free, like every opinion here."""
    m = need_monster(st, mid)
    if not member(st, who) or who == 'hand':
        raise Refused('%s is not a teammate at this table.' % who)
    if stance not in STANCES:
        raise Refused('A take is one of: %s.' % ', '.join(STANCES))
    if m.get('by') == who:
        raise Refused('%s found that one. Somebody else has to answer it.' % member(st, who)['n'])
    if st['phase'] != 'huddle':
        raise Refused('Nobody has heard that yet. Call the huddle first.')
    if not alive(m) or banished(st, m):
        raise Refused('%s is already off the board.' % m['name'])
    if not str(text or '').strip():
        raise Refused('Say why.')
    for_the_author(st, text)
    m['moved'] = st['round']
    m.setdefault('takes', []).append({'who': who, 'stance': stance, 'text': text,
                                      'round': st['round']})
    note(st, who, text, icon=STANCES[stance], monster=m['id'], stance=stance,
         room='on ' + m['name'])
    return st


def cast(st, who, model):
    """Record which model is playing a teammate, so the player can see it."""
    p = member(st, who)
    if not p or who == 'hand':
        raise Refused('%s is not a teammate at this table.' % who)
    p['model'] = model


def hand_back(st):
    owed = unanswered(st)
    if owed:
        raise Refused('%s still owes the Hand an answer. Answer it first.'
                      % ', '.join(m['name'] for m in owed))
    if pressing(st):
        raise Refused('Still waiting on you: %s.' % '; '.join(
            '#%d %s "%s"' % (o['id'], o['kind'], o['text'][:50]) for o in pressing(st)))
    mail = [x for x in st['mail'] if not down(member(st, x['to']))]
    if mail:
        raise Refused('The Hand is waiting for an answer from: %s.' % '; '.join(
            '%s, to "%s"' % (member(st, x['to'])['n'], x['text'][:60]) for x in mail))
    new = unheard(st)
    if new:
        raise Refused('Nobody else has weighed in on %s. Huddle first.'
                      % ', '.join(m['name'] for m in new))
    if not last_stand(st):
        for c in st['chests']:
            if c['state'] == 'claimed':
                raise Refused('%s needs a second opinion on the chest on %s: `second %s`.' % (member(st, c['opener'])['n'], spot(c), c['id']))
            if c['state'] == 'sealed' and c.get('sent') and not down(member(st, c['sent'])):
                raise Refused('The Hand sent %s to the chest on %s. Open it, or say why not: `stuck`.' % (member(st, c['sent'])['n'], spot(c)))
        if unfought(st):
            raise Refused('Nobody has answered the case for %s. Have its finder answer, then score both: `hit`.' % ', '.join(m['name'] for m in unfought(st)))
    if skipped_look(st):
        raise Refused('You have not taken your own look this round: `look`.')
    st['turn'] = 'hand'
    st['phase'] = None
    st['progress'] = []
    return st


# ---------------------------------------------------------------- the party's own bookkeeping
def read(st, who, files):
    """The files a teammate really opened. This is what the review's coverage is counted from."""
    p = member(st, who)
    if not p or who == 'hand':
        raise Refused('%s is not a teammate at this table.' % who)
    rooms = [find_room(st, f) for f in files]
    lost = [f for f, r in zip(files, rooms) if not r]
    if lost:
        raise Refused('Not one file of this PR, or more than one has that name: %s. Use the full path.' % ', '.join(lost))
    for r in rooms:
        visit(st, r['f'])
    p['read'] = [r['short'] for r in rooms]
    p.setdefault('seen', {}).update({r['f']: st['round'] for r in rooms})


def spend(st, who, n):
    p = member(st, who)
    if not p or who == 'hand':
        raise Refused('%s is not a teammate with AP to spend.' % who)
    if not 0 <= n <= p['ap']:
        raise Refused('%s has %d AP, not %d.' % (p['n'], p['ap'], n))
    p['ap'] -= n


# ---------------------------------------------------------------- DM moves
def deserves_voice(st, m):
    """Worth an agent of its own: it matters, or somebody doubts it. SnarkGirl speaks for the rest."""
    return (alive(m) and not banished(st, m) and not cornered(m) and not m.get('hand') and not testing(st, m)
            and not any(m.get(k) for k in ('voice', 'waking', 'mute'))
            and (m['sev'] != 'low' or any(t['stance'] == 'refute' for t in m.get('takes', []))))


def unfought(st):
    """Monsters that made their case, and nobody has answered it."""
    return [m for m in live_monsters(st) if not cornered(m) and m.get('voice') and not m['voice'].get('used')]


def speak(st, mid, case, gives_up=False, model=''):
    """A monster argues for the code, in the words of the agent that plays it. SnarkGirl scores it later; it decides nothing."""
    m = need_monster(st, mid)
    if not alive(m) or banished(st, m):
        raise Refused('%s is already off the board.' % m['name'])
    if not str(case or '').strip():
        raise Refused('It said nothing.')
    for_the_author(st, case)
    m.pop('waking', None)
    asked = next((b for b in st['bouts'].get(str(m['id']), []) if b['by'] == 'hand' and b.get('defence') is None), None)
    if gives_up and not m.get('hand'):
        took, m['hp'], m['st'] = m['hp'], 0, 'wounded'
        if asked:
            asked.update(defence=case, dmg=took, took=took, bite=0)
        m['voice'] = {'case': case, 'gives_up': True, 'model': model, 'round': st['round'], 'at': time.time(), 'used': True}
        m['moved'] = st['round']
        note(st, 'foe', 'I have no defence for this. ' + case, monster=m['id'], icon='\U0001F3F3\ufe0f')
    elif asked:
        asked['draft'] = case              # what it says to the Hand, waiting for its score
    else:
        m['voice'] = {'case': case, 'model': model, 'round': st['round'], 'at': time.time()}
        note(st, 'foe', case, monster=m['id'])
    return m


def scored(st, n, text, what):
    """The number is about the argument, never about how sure it sounds."""
    if n not in range(len(SCORE)):
        raise Refused('An argument is worth 0 to 3: %s.' % '; '.join('%d %s' % x for x in enumerate(SCORE)))
    if n >= 2 and not (SHOWS.search(str(text or '')) or 'http' in str(text or '')):
        raise Refused('%s does not point at anything, so it is worth 1 at most. For more: a file and line, a commit, a quote in backticks, or a page.' % what)


def damage(st, mid, n, by, text=None, defence=None, back=None):
    """Land evidence on a monster. 0 HP is CORNERED, never automatically slain.

    n=0 means the defence held. `by='hand'` answers the Hand's open argument.
    Both sides are scored the same way: n is what the attack was worth, back what the defence was, and that is
    the HP each costs the other. The Hand only ever loses 1, and never their last one: they are giving an opinion.
    """
    m, n = need_monster(st, mid), int(n)
    if not alive(m) or banished(st, m):
        raise Refused('%s is already off the board.' % m['name'])
    if m.get('hand') and by != 'hand' and n:
        raise Refused('%s only takes damage from a live run the Hand ordered.' % m['name'])
    if by not in ('hand', 'sg') and down(member(st, by)):
        raise Refused('%s is down. If you checked it yourself, land it as sg.' % member(st, by)['n'])
    if by == 'sg' and m['by'] == 'sg' and n and mates(st):
        raise Refused('You found %s. Somebody else has to prove it.' % m['name'])
    open_bout = next((b for b in st['bouts'].get(str(m['id']), [])
                      if b.get('by') == by and b.get('defence') is None), None)
    voice = m.get('voice') if by != 'hand' and not (m.get('voice') or {}).get('used') else None
    defence = defence or (open_bout or {}).get('draft') or (voice or {}).get('case')       # its own words, when it has any
    if defence and back is None:
        raise Refused('Score its answer too: `--back` 0 to 3. %s.' % '; '.join('%d %s' % x for x in enumerate(SCORE)))
    back = int(back or 0)
    scored(st, n, '`checked`' if by == 'hand' else text, 'That attack')       # the Hand need not cite: SnarkGirl checked it for them
    scored(st, back, defence, 'That defence')
    for_the_author(st, defence, '' if by == 'hand' else text)
    bouts = st['bouts'].setdefault(str(m['id']), [])
    if open_bout and not defence:
        raise Refused('The Hand made an argument. %s has to answer it.' % m['name'])

    if voice:
        voice['used'] = True
    took, m['hp'] = min(n, m['hp']), max(0, m['hp'] - n)
    if m['hp'] < m['max']:
        m['st'] = 'wounded'
    m['moved'] = st['round']
    if open_bout:
        open_bout.update(defence=defence, dmg=n, took=took)
    elif text or defence or n:
        open_bout = {'claim': text or 'Hit for %d.' % n, 'defence': defence or '', 'dmg': n, 'took': took, 'by': by}
        bouts.append(open_bout)
    e = {}
    if open_bout and by == 'hand' and defence and not text:          # the Hand did not say this: its own agent did, or SnarkGirl for it
        e = note(st, 'foe' if open_bout.get('draft') == defence else 'sg', defence + (' It loses %d HP.' % n if n else ''), monster=m['id'], room='on ' + m['name'],
                 by='hand', dmg=n, **({'beat': 'hit'} if n else {}))
    elif text or n:
        e = note(st, by, text or 'Hit %s for %d.' % (m['name'], n), monster=m['id'],
                 dmg=n, **({'beat': 'hit'} if n else {}))
    if open_bout:
        if by == 'hand':
            back = max(0, min(back, 1, hand(st).get('hp', 0) - 1))
        open_bout['bite'] = e['bite'] = hurt(st, by, back, m) if back else 0
    return st


def retract(st, mid, n, why):
    """Exchange n did not hold up. The monster gets back exactly what it lost to it."""
    m = need_monster(st, mid)
    bouts = st['bouts'].get(str(m['id']), [])
    if not 1 <= int(n) <= len(bouts):
        raise Refused('%s has %d exchanges. `show --monster %s` numbers them.' % (m['name'], len(bouts), m['id']))
    b = bouts[int(n) - 1]
    if b.get('withdrawn'):
        raise Refused('That one is already withdrawn.')
    if b.get('defence') is None:
        raise Refused('That argument is still waiting for an answer.')
    if not alive(m):
        raise Refused('%s is off the board.' % m['name'])
    if not str(why or '').strip():
        raise Refused('Say what was wrong with it.')
    b['withdrawn'] = why
    back = 0 if any(t['verdict'] == 'real' for t in m.get('tests', [])) else b.get('took', b.get('dmg') or 0)
    was = cornered(m)
    m['hp'] = min(m['max'], m['hp'] + back)
    if m['hp'] == m['max']:
        m['st'] = 'lurking'
    text = 'Withdrawn: %s. %s' % (b['claim'][:120] or 'an exchange', why)
    if back:
        text += ' %s gets %d HP back.' % (m['name'], back)
    if was and not cornered(m) and st['sign'].pop(str(m['id']), None):
        text += ' The signatures are off too: they were for a cornered monster.'
    note(st, 'sg', text, icon='\u21a9\ufe0f', monster=m['id'])
    return st


def flee(st, mid, by, why=None, was=None):
    """Proven not to be an issue. No loot, and what fighting it cost still hurts.

    Unless it was a spectre: SnarkGirl saw it, it attacked somebody for missing it, and it was never real.
    was: for an old review comment, whether it was 'wrong' all along, 'fixed' since, or 'unknown'.
    """
    m = need_monster(st, mid)
    if not alive(m):
        raise Refused('%s is already off the board.' % m['name'])
    if m.get('chest') is not None and was not in ('wrong', 'fixed', 'unknown'):
        raise Refused('%s said this first. Was that wrong all along, or has it been fixed since? `--was wrong`, `fixed` or `unknown`.' % need_chest(st, m['chest'])['who'])
    if not why:
        raise Refused('Say what proved it harmless - the author gets told.')
    for_the_author(st, why)
    m['st'], m['cleared'] = 'fled', why
    for b in st['bouts'].get(str(m['id']), []):
        if b.get('defence') is None:
            b.update(defence=why, dmg=0, bite=0 if b['by'] == 'hand' else hurt(st, b['by'], BITE[m['sev']], m))
    st['eng'].pop(str(m['id']), None)
    spectre = unmask(st, m)
    if m.get('chest') is not None:
        spectre = disprove(st, m, by, why, was) or spectre
    note(st, by, '%s fled. No kill, no reward. %s' % (m['name'], why) if not spectre else '%s was a spectre. It was never real. %s %s' % (m['name'], why, spectre),
         icon='\U0001F47B' if spectre else '\U0001F32B️', monster=m['id'], beat='flee')
    return st


def sign(st, mid, who):
    """Go on record. The Hand signs in the browser and nowhere else."""
    m = need_monster(st, mid)
    if who == 'hand':
        raise Refused('Only the Hand signs for the Hand.')
    if who != 'sg' and not member(st, who):
        raise Refused('%s is not at this table.' % who)
    if not cornered(m):
        raise Refused('%s is not cornered. There is nothing to sign yet.' % m['name'])
    st['sign'].setdefault(str(m['id']), {})[who] = 1
    return st


def slay(st, mid, by, loot=None):
    """Only legal once the signatures are in. A kill is a claim about reality."""
    m = need_monster(st, mid)
    if not cornered(m) or banished(st, m):
        raise Refused('%s is not cornered. It cannot be slain.' % m['name'])
    s, missing = st['sign'].get(str(m['id']), {}), unsigned(st, m)
    if missing:
        raise Refused('%s stays cornered - not signed by: %s.' % (m['name'], ', '.join(missing)))
    if 'hp' in hand(st):
        loot = spoils(m, loot)
    m['st'] = 'slain'
    st['eng'].pop(str(m['id']), None)
    st['open'] = [o for o in st['open'] if not (o.get('parked') and str(o.get('monster')) == str(m['id']))]      # decided without it
    if loot:
        k = str(loot.get('id') or loot.get('n'))
        loot.setdefault('from', m['name'])
        if k in st['items']:
            st['items'][k]['qty'] = st['items'][k].get('qty', 1) + loot.get('qty', 1)
        else:
            st['items'][k] = loot
        m['loot'] = k
    note(st, by, '%s is slain - %d signed.' % (m['name'], len(s)),
         icon='\U0001F480', monster=m['id'], beat='kill', loot=m.get('loot'))
    return st


def spoils(m, loot):
    """A kill always pays, and never more than it could have cost: that is what makes one worth finishing."""
    loot = dict(loot or {'n': 'Healing Draught', 'ic': '\u2764\ufe0f\u200d\U0001FA79'})
    for k, most in (('hp', 3), ('ap', 3), ('armor', 1)):
        if k in loot and not (isinstance(loot[k], int) and 1 <= loot[k] <= most):
            raise Refused('Loot gives 1 to %d %s.' % (most, k.upper()) if most > 1 else 'Armor takes 1 off a hit. Write "armor": 1.')
    if not any(loot.get(k) for k in ('hp', 'ap', 'armor')) and loot.get('kind') in (None, 'potion'):
        loot['hp'] = BITE[m['sev']]
        loot.setdefault('id', '%s-%d' % (loot['n'], loot['hp']))
        loot.setdefault('use', 'Drink it for %d HP. Good for you, or anyone in the party.' % loot['hp'])
    loot.setdefault('kind', 'accessory' if loot.get('armor') else 'potion')
    if loot.get('armor'):
        loot.setdefault('worn', 'hand')
        loot.setdefault('use', 'Takes 1 off every hit bigger than 1.')
    return loot


def add_monster(st, m):
    """Put a finding on the board. A half-filled one is refused, not half-drawn."""
    missing = [k for k in MONSTER_NEEDS if not str(m.get(k) or '').strip()]
    if missing:
        raise Refused('That monster is missing: %s.' % ', '.join(missing))
    if m['by'] != 'sg' and not member(st, m['by']):
        raise Refused('Nobody called %s is at this table.' % m['by'])
    for_the_author(st, m['ttl'], m['why'])
    sev = SEVS.get(str(m['sev']).lower())
    if not sev:
        raise Refused('Severity is high, med or low - not %s.' % m['sev'])
    if m['by'] == 'sg' and st['phase'] == 'scatter':
        raise Refused('The party is still out. Your turn is after theirs: `look`.')
    if m['by'] == 'sg' and st['phase'] == 'look' and sum(
            x['by'] == 'sg' and x.get('scatter') == st['round'] for x in st['monsters']) >= LOOKS:
        raise Refused('%d is enough for one look. Keep the ones that matter most.' % LOOKS)
    if m['by'] == 'sg' and st['phase'] == 'look':
        at = find_room(st, m['file'])
        if not any(at and at['f'] in files for _, files in empty_handed(st)):
            raise Refused('That is not yours to raise. You only look where somebody read a file this round, found nothing in it, '
                          'and is not in a fight already.')
    if m.get('chest') is not None and need_chest(st, m['chest'])['state'] == 'open':
        raise Refused('That chest is already open.')
    m['sev'] = sev
    m['max'] = int(m.get('max') or m.get('hp') or 3)
    m['hp'] = int(m.get('hp', m['max']))
    if not 1 <= m['hp'] <= m['max']:
        raise Refused('HP has to be between 1 and max.')
    m['id'] = max([int(x['id']) for x in st['monsters']] + [0]) + 1
    m['st'], m['moved'] = 'lurking', st['round']
    if (st['phase'] == 'scatter' and m['by'] != 'hand') or (st['phase'] == 'look' and m['by'] == 'sg'):
        m['scatter'] = st['round']         # it has to survive the huddle
    r = find_room(st, m['file'])
    if r:
        m['file'] = r['f']
        visit(st, r['f'])
    pin(st, m)
    if m['by'] == 'hand':
        settle(st, m.pop('re', None))
    st['monsters'].append(m)
    note(st, m['by'], '%s appears. %s' % (m['name'], m['ttl']), icon='\U0001F47E',
         monster=m['id'])
    if m['by'] == 'sg' and st['phase'] == 'look':
        ambush(st, m)
    if m.get('chest') is not None:
        mimic(st, m)
    return m


def pin(st, m):
    """Attach a monster to its diff line, by file line number (`no`) or `anchor` text."""
    m['line'] = None
    for i, L in enumerate(st['files'].get(m['file'], {}).get('lines', [])):
        if m.get('no'):
            hit = str(L['n']) == str(m['no'])
        else:
            hit = bool(m.get('anchor')) and m['anchor'] in L['c']
        if hit:
            m['line'], m['no'] = i, L['n']
            return


def progress(st, text, who='sg', state='run'):
    """One lane each: three people work at once, so a step only ends its owner's last."""
    for s in st['progress']:
        if s['who'] == who:
            s['st'] = 'done'
    if text:
        st['progress'].append({'t': text, 'who': who, 'st': state, 'at': time.time()})
    return st
