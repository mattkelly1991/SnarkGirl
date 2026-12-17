"""The Delve — the board, and the rules that govern it.

ONE source of truth. `board.json` holds everything: rooms, party, monsters,
items, whose turn it is, AP, engagements, bouts, rulings and the log. Both the
table server and SnarkGirl's DM CLI go through this module, so a rule exists in
exactly one place and the browser owns nothing but preferences.

Every mutation bumps `version`. Clients long-poll on it.
"""
import json, os, threading, time

LOCK = threading.RLock()

# ---------------------------------------------------------------- costs
COST = {
    'engage': 2,     # and ends your turn - the only committing action
    'strike': 1,
    'help': 1,
    'raise': 1,
    'scout': 1,
    'run': 1,
    'flee': 1,
    'banish': 1,
    'item': 0,       # free - loot is for when you need it
    'call': 0,       # free - saying what you believe must never cost a turn
    'endturn': 0,
    'say': 0,
    'steer': 0,
}
TURN_ENDERS = {'engage'}
ALIVE = ('lurking', 'wounded')


def blank(pr=None):
    return {
        'version': 0, 'round': 1, 'turn': 'hand',
        'pr': pr or {}, 'rooms': [], 'files': {}, 'party': [], 'monsters': [],
        'items': {}, 'eng': {}, 'bouts': {}, 'verdicts': {}, 'sign': {},
        'log': [], 'pending': [], 'progress': [],
    }


def load(path):
    with LOCK:
        if not os.path.exists(path):
            return blank()
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)


def save(path, st):
    with LOCK:
        st['version'] = st.get('version', 0) + 1
        st['at'] = time.time()
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(st, fh)
        os.replace(tmp, path)          # atomic - a reader never sees a half file
        return st


# ---------------------------------------------------------------- helpers
def hand(st):
    for p in st['party']:
        if p['id'] == 'hand':
            return p
    return {'ap': 0, 'apmax': 5}


def monster(st, mid):
    for m in st['monsters']:
        if str(m.get('id')) == str(mid):
            return m
    return None


def alive(m):
    return m and m.get('st') in ALIVE


def live_monsters(st):
    return [m for m in st['monsters']
            if alive(m) and (st['verdicts'].get(str(m['id'])) or {}).get('v') != 'banished']


def engaged_by_hand(st):
    for mid, who in st.get('eng', {}).items():
        if who == 'hand' and alive(monster(st, mid)):
            return monster(st, mid)
    return None


def note(st, who, text, **extra):
    e = {'who': who, 'text': text, 'round': st['round'], 'at': time.time()}
    e.update(extra)
    st['log'].append(e)
    return e


# ---------------------------------------------------------------- the rules
class Refused(Exception):
    """The board says no, with a reason the player can read."""


def apply(st, act):
    """Apply one action from the Hand. Raises Refused with a human reason.

    This is the ONLY place the Hand's rules live. The browser sends intent;
    it does not decide whether the intent is legal.
    """
    kind = act.get('kind')
    me = hand(st)
    cost = COST.get(kind, 1)

    # --- turn ownership -------------------------------------------------
    if kind in ('say', 'steer'):
        pass                                   # always allowed, costs nothing
    elif st['turn'] != 'hand':
        raise Refused("It is not your turn. You can still steer her.")

    # --- per-action legality --------------------------------------------
    if kind == 'engage':
        m = monster(st, act.get('monster'))
        if not m:
            raise Refused("There is nothing there.")
        if not alive(m):
            raise Refused("Already dead. Save your AP." if m['st'] == 'slain'
                          else "It already fled. Nothing to hit.")
        busy = engaged_by_hand(st)
        if busy:
            raise Refused("You are already fighting %s. Finish it, flee, or banish it."
                          % busy['name'])
        if me['ap'] < cost:
            raise Refused("Opening a fight costs %d AP - you have %d. End the turn."
                          % (cost, me['ap']))

    elif kind in ('strike', 'help', 'flee', 'banish'):
        m = monster(st, act.get('monster'))
        if not m or not alive(m):
            raise Refused("It is already down.")
        if st['eng'].get(str(m['id'])) != 'hand':
            raise Refused("You are not in that fight.")
        if kind == 'help' and m.get('hand'):
            raise Refused("Nobody can help with this one - it only takes damage "
                          "from a live run. Asking would waste the AP.")

    elif kind == 'item':
        k = act.get('item')
        if k not in st['items']:
            raise Refused("That is not in your pack.")

    elif kind == 'call':
        m = monster(st, act.get('monster'))
        if not m:
            raise Refused("There is nothing there.")
        if m.get('hp', 1) > 0:
            raise Refused("%s still has answers. Corner it first." % m['name'])

    if kind not in ('say', 'steer') and me['ap'] < cost:
        raise Refused("Not enough AP for that - you have %d, it costs %d." % (me['ap'], cost))

    # --- commit ----------------------------------------------------------
    me['ap'] -= cost
    act['spent'] = cost

    if kind == 'engage':
        m = monster(st, act['monster'])
        st['eng'][str(m['id'])] = 'hand'
        note(st, 'hand', 'Engaged %s - committing the rest of the turn to it.' % m['name'],
             icon='⚔️', monster=m['id'])

    elif kind == 'strike':
        m = monster(st, act['monster'])
        st['bouts'].setdefault(str(m['id']), []).append(
            {'claim': act.get('claim', ''), 'defence': None, 'dmg': None, 'by': 'hand'})
        note(st, 'hand', act.get('claim', ''), icon='\U0001F5E1️', monster=m['id'])

    elif kind == 'flee':
        m = monster(st, act['monster'])
        st['eng'].pop(str(m['id']), None)
        note(st, 'hand', 'Broke off %s - it keeps its %d HP. No reward, no loss.'
             % (m['name'], m.get('hp', 0)), icon='\U0001F3F3️', monster=m['id'])

    elif kind == 'banish':
        m = monster(st, act['monster'])
        st['eng'].pop(str(m['id']), None)
        st['verdicts'][str(m['id'])] = {'v': 'banished', 'note': act.get('note', '')}
        note(st, 'hand', 'Banished %s.' % m['name'], icon='\U0001F525', monster=m['id'])

    elif kind == 'call':
        m = monster(st, act['monster'])
        st['sign'].setdefault(str(m['id']), {})['hand'] = 1
        note(st, 'hand', 'On record: %s is a real bug.' % m['name'],
             icon='⚖️', monster=m['id'])

    elif kind == 'item':
        it = st['items'][act['item']]
        if it.get('kind') == 'potion' and it.get('ap'):
            me['ap'] = min(me['apmax'], me['ap'] + int(it['ap']))
        it['qty'] = it.get('qty', 1) - 1
        if it['qty'] <= 0:
            st['items'].pop(act['item'], None)
        note(st, 'hand', 'Used %s.' % it.get('n', act['item']), icon=it.get('ic', '\U0001F9EA'))

    elif kind == 'endturn':
        return end_turn(st, why=act.get('why'))

    # --- a committing action, or running dry, ends the turn --------------
    if kind in TURN_ENDERS:
        return end_turn(st, why='engaged', keep_ap=True)
    if me['ap'] <= 0 and kind not in ('say', 'steer'):
        return end_turn(st, why='out of AP', keep_ap=True)
    return st


def end_turn(st, why=None, keep_ap=False):
    me = hand(st)
    st['round'] += 1
    me['ap'] = min(me['apmax'], me['ap'] + 1)
    st['turn'] = 'party'
    note(st, 'hand', 'Turn ended%s. Round %d.' % (' - ' + why if why else '', st['round']),
         icon='\U0001F3C1')
    return st


def hand_back(st):
    st['turn'] = 'hand'
    return st


# ---------------------------------------------------------------- DM moves
def damage(st, mid, n, by, text=None, defence=None):
    """Land evidence on a monster. 0 HP is CORNERED, never automatically slain."""
    m = monster(st, mid)
    if not m:
        return st
    m['hp'] = max(0, m.get('hp', 0) - int(n))
    if defence is not None:
        b = st['bouts'].setdefault(str(mid), [])
        if b and b[-1].get('defence') is None:
            b[-1]['defence'] = defence
            b[-1]['dmg'] = int(n)
        else:
            b.append({'claim': '', 'defence': defence, 'dmg': int(n), 'by': by})
    if text:
        note(st, by, text, monster=m['id'], dmg=int(n))
    return st


def flee(st, mid, by, why=None):
    """Proven not to be an issue. No loot, no penalty, no loss."""
    m = monster(st, mid)
    if m:
        m['st'] = 'fled'
        if why:
            m['why'] = why
        st['eng'].pop(str(mid), None)
        note(st, by, '%s fled - no kill, no loss.' % m['name'], icon='\U0001F32B️',
             monster=m['id'], beat='flee')
    return st


def slay(st, mid, by, loot=None):
    """Only legal once the signatures are in. A kill is a claim about reality."""
    m = monster(st, mid)
    if not m:
        return st
    s = st['sign'].get(str(mid), {})
    if 'hand' not in s:
        raise Refused("%s has no signature from the Hand. It stays cornered." % m['name'])
    m['st'] = 'slain'
    m['hp'] = 0
    st['eng'].pop(str(mid), None)
    if loot:
        k = loot.get('id') or loot.get('n')
        st['items'][k] = loot
        m['loot'] = k
    note(st, by, '%s is slain - %d signed.' % (m['name'], len(s)),
         icon='\U0001F480', monster=m['id'], beat='kill', loot=m.get('loot'))
    return st


def add_monster(st, m):
    m.setdefault('st', 'lurking')
    m.setdefault('hp', m.get('max', 3))
    m.setdefault('max', m.get('hp', 3))
    if not m.get('id'):
        m['id'] = max([int(x.get('id', 0)) for x in st['monsters']] + [0]) + 1
    if m.get('anchor') and m.get('line') is None:
        for i, L in enumerate(st['files'].get(m.get('file'), {}).get('lines', [])):
            if m['anchor'] in L['c']:
                m['line'], m['no'] = i, L['n']
                break
    st['monsters'].append(m)
    for r in st['rooms']:
        if r['f'] == m.get('file'):
            r['n'] = sum(1 for x in st['monsters'] if x.get('file') == r['f'] and alive(x))
    return st


def sign(st, mid, who):
    st['sign'].setdefault(str(mid), {})[who] = 1
    return st


def progress(st, text, who='sg', state='run'):
    st['progress'].append({'t': text, 'who': who, 'st': state, 'at': time.time()})
    return st
