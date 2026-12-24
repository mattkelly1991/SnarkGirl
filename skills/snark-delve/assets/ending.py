"""The Delve — the ending: the board, turned into a review.

Two documents come out of one board:
  report()  everything, as a markdown file for the user
  review()  what the user chose to say, as a GitHub PR review: findings that sit
            on a changed line become inline comments, the rest goes in the body

The board's preview calls the same functions, so what the user reads before
pressing the button is exactly what gets sent.
"""
import json, os, re, subprocess, time

import board as B
import delve
import plain

SEV = {'high': 'CRITICAL', 'med': 'MAJOR', 'low': 'MINOR'}
EVENTS = ('COMMENT', 'REQUEST_CHANGES', 'APPROVE')
STANCE = {'back': 'agrees', 'refute': 'disagrees', 'build': 'adds', 'test': 'asked for a test'}


def unping(t):
    """GitHub notifies whoever follows an at-sign, so prose never carries one."""
    return re.sub(r'@(?=\w)', '', str(t or ''))


def prose(t):
    return ' '.join(unping(B.LINK.sub(r'\3', str(t or ''))).split())


def outside(st, t, this=None):
    """prose() for the PR author, who has never seen the board: a monster is called by what is wrong, and the game stays out.

    Boards from before arguments were checked on the way in still have it in them. See plain.py.
    """
    def call(m):
        return 'this finding' if m is this else '\u201c%s\u201d' % m['ttl']

    def link(x):
        m = B.monster(st, x.group(2)) if x.group(1) == 'm' else None
        return call(m) if m else x.group(3)

    def number(x):
        m = B.monster(st, x.group(1))
        return call(m) if m else x.group(0)

    t = B.NUMBER.sub(number, B.LINK.sub(link, str(t or '')))
    for m in sorted(st['monsters'], key=lambda m: -len(m['name'])):
        if ' ' in m['name']:                # a one-word name could be any word
            t = t.replace(m['name'], call(m))
    return prose(plain.clean(st, t))


def names(st):
    out = {p['id']: p['n'] for p in st['party']}
    out.update(sg='SnarkGirl', hand='The Hand')
    return out


def where(m):
    return '`%s%s`' % (m.get('file'), ':%s' % m['no'] if m.get('no') else '')


def fenced(text):
    text = str(text or '')
    f = '`' * max(3, 1 + max([len(x) for x in re.findall('`+', text)] + [0]))
    return [f, text, f, '']


def reworded(a):
    return '- **Reworded in round %d:** %s It used to say: %s' % (a['round'], prose(a['because']), ' / '.join(
        prose(a['was'][k]) for k in ('sev', 'ttl', 'why', 'ev', 'cleared') if k in a['was']))


DOCS = {'backs': 'the documentation agrees', 'against': 'the documentation says otherwise', 'silent': 'the documentation does not say'}


def source(d):
    return '' if not d.get('src') else ' [Source](<%s>)' % d['src'] if B.WEB.match(d['src']) else ' Source: `%s`' % d['src']


def argument(st, m, public=False):
    """Who said what about it, in order.

    The public one leaves out who said it, the commands (lab scripts are only on
    this machine) and whatever was said about wording that has since been corrected.
    """
    who, L = names(st), []

    def line(w, text, stance=None):
        if public:
            return '- %s%s' % (stance[:1].upper() + stance[1:] + ': ' if stance else '', text)
        return '- **%s%s** %s' % (who.get(w, w), '' if stance else ':', '(%s): %s' % (stance, text) if stance else text)
    say = (lambda t: outside(st, t, m)) if public else prose
    for t in m.get('takes', []):
        if not (public and t.get('old')):
            L.append(line(t['who'], say(t['text']), STANCE[t['stance']]))
    for b in st['bouts'].get(str(m['id']), []):
        if public and b.get('old'):
            continue
        if b.get('withdrawn'):
            if not public:
                L.append('- **%s, withdrawn:** %s (%s)' % (who.get(b['by'], b['by']), prose(b['claim']), prose(b['withdrawn'])))
            continue
        if b.get('claim'):
            L.append(line(b['by'], say(b['claim'])))
        if b.get('defence'):
            L.append('- **In its defence:** %s' % say(b['defence']))
    for d in m.get('looks', []):
        if not (public and d.get('old')):
            L.append('- **Looked up** (%s) %s%s%s' % (DOCS[d['verdict']], say(d['what']), ' \u201c%s\u201d' % prose(d['quote']) if d.get('quote') else '', source(d)))
    for t in m.get('tests', []):
        L += ['- **Tested** (%s) %s' % ({'real': 'reproduced', 'false': 'did not reproduce'}.get(t['verdict'], 'not settled'), say(t['how']))]
        if t.get('cmd') and not public:
            L += ['', *fenced(t['cmd'])]
    for a in m.get('amended', []):
        if a['was']:
            L += [] if public else [reworded(a)]
        elif not (public and a.get('old')):
            L.append('- **Checked again, and it stands:** %s' % say(a['because']))
    return L


def groups(st):
    up = B.live_monsters(st)
    return {
        'slain': [m for m in st['monsters'] if m['st'] == 'slain'],
        'cornered': [m for m in up if B.cornered(m)],
        'standing': [m for m in up if not B.cornered(m)],
        'fled': [m for m in st['monsters'] if m['st'] == 'fled' and not B.banished(st, m)],
        'banished': [m for m in st['monsters'] if B.banished(st, m)],
    }


def cleared(ms, say=prose):
    return ['- **%s** %s: %s' % (say(m['ttl']), where(m), say(m.get('cleared') or m['why']))
            for m in ms]


def coverage(st, public=False):
    dark = B.unexplored(st)
    L = ['## Coverage', '', '%d of %d files %s.' % (len(st['rooms']) - len(dark), len(st['rooms']), 'reviewed' if public else 'entered'), '']
    if dark:
        L += ['**%s:**' % ('Not reviewed' if public else 'Unexplored'), ''] + ['- `%s`' % f for f in dark] + ['']
    return L


# ---------------------------------------------------------------- the file
def report(st, note=''):
    pr, g, who = st['pr'], groups(st), names(st)

    def full(m):
        L = ['### %s: %s' % (SEV.get(m['sev'], m['sev']), prose(m['ttl'])), '',
             where(m), '', prose(m['why']), ''] + fenced(m.get('ev')) + argument(st, m)
        if m.get('later'):
            L += ['', '%s: %s' % ('Fixed later in the stack, in #%d' % m['later']['pr'] if m['later']['v'] == 'fixed'
                                  else 'Still there at the top of the stack', prose(m['later']['why']))]
        if m['st'] == 'slain':
            L += ['', 'Signed by %s.' % ', '.join(
                who.get(w, w) for w in st['sign'].get(str(m['id']), {}))
                + (' The wording changed after that.' if any(a['signed'] for a in m.get('amended', [])) else '')]
        return L + ['']

    def section(title, ms, why=None):
        L = ['## %s (%d)' % (title, len(ms)), ''] + ([why, ''] if ms and why else [])
        for m in ms:
            L += full(m)
        return L

    out = ['# The Delve: PR #%s' % pr.get('number'), '',
           '%s (head `%s`, %d rounds)' % (prose(pr.get('title')), pr.get('sha'), st['round']), '']
    if st['visit']:
        out += ['Visit %d. The last one was at `%s`%s.' % (st['visit']['n'], st['visit']['before']['sha'], ': %s' % st['visit']['before']['url'] if st['visit']['before']['url'] else ''), '']
    played = ['%s (%s)' % (p['n'], p['model']) for p in st['party'] if p.get('model')]
    if played:
        out += ['Reviewed with %s.' % ', '.join(played), '']
    if note.strip():
        out += [unping(note.strip()), '']
    out += section('Confirmed', g['slain'])
    out += section('Open questions', g['cornered'], 'No defence left, but not everyone has signed.')
    out += section('Unresolved', g['standing'],
                   'Raised and not settled. Treat these as leads, not findings.')
    out += ['## Checked and cleared (%d)' % len(g['fled']), '']
    for m in g['fled']:
        out += cleared([m]) + ['  ' + reworded(a) for a in m.get('amended', []) if a['was']]
    out += ['']
    if any(c['state'] != 'gone' for c in st['chests']):
        out += ['## Old review comments (%d)' % sum(c['state'] != 'gone' for c in st['chests']), '']
        for c in st['chests']:
            what = {'treasure': 'already fixed', 'spectre': 'FALSE POSITIVE, %s was wrong' % unping(c['who']), 'mimic': 'still applies', 'moot': 'not a problem now', 'empty': 'not a problem now',
                    'scroll': {'keep': 'you still want it', 'drop': 'you let it go'}.get(c.get('choice'), 'yours to decide')}.get(c.get('is'), 'not checked')
            if c['state'] != 'gone':
                out += ['- **%s%s** [%s](%s) on %s: %s %s' % (what, ', resolved' if c.get('resolved') else '', unping(c['who']), c['url'], where(c),
                                                              prose(c['said'][0]['text'])[:200], '(%s)' % prose(c['proof']) if c.get('proof') else '')]
        out += ['']
    if g['banished']:
        out += ['## Not worth fixing (%d)' % len(g['banished']), '']
        out += ['- **%s** %s: %s' % (prose(m['ttl']), where(m), prose(
            st['verdicts'][str(m['id'])].get('note')) or 'no reason given') for m in g['banished']] + ['']
    return '\n'.join(out + coverage(st))


# ---------------------------------------------------------------- the PR review
def on_a_changed_line(st, m):
    """GitHub only takes inline comments on lines that are in the diff."""
    if st['pr'].get('finale'):           # our diff is the whole stack, GitHub's is only the top PR
        return False
    lines = st['files'].get(m.get('file'), {}).get('lines', [])
    i = m.get('line')
    return i is not None and i < len(lines) and lines[i]['t'] in ('add', 'ctx')


def default_picks(st):
    """What SnarkGirl would keep. Where she has not said: what everyone signed, and what was cleared.

    board.js ticks the same ones when Finish opens. The player has the last word on each.
    """
    g = groups(st)

    def want(ref, otherwise):
        v = (B.advised(st, ref) or {}).get('v')
        return v == 'keep' if v in ('keep', 'skip') else otherwise
    return [m['id'] for k in ('slain', 'cornered', 'standing', 'fled') for m in g[k]
            if not debunked(st, m) and want(m['id'], k in ('slain', 'fled'))] + [
                'c%s' % c['id'] for c in false_positives(st) if want('c%s' % c['id'], True)]


def link(c):
    return '[%s](%s)' % ('What the last review asked' if c.get('ours') else unping(c['who']) + '\u2019s comment', c['url'])


def fixed_since(st):
    """What the last review asked for, and somebody has seen to be fixed."""
    return [c for c in st['chests'] if c.get('ours') and c['state'] == 'open' and c['is'] == 'treasure']


def false_positives(st):
    """Old review comments that were shown to be wrong. Worth telling the author, before somebody fixes what is not broken."""
    return [c for c in st['chests'] if c['state'] == 'open' and c['is'] == 'spectre' and not c.get('carried')]


def debunked(st, m):
    """It is in the list of false positives already."""
    return m['st'] == 'fled' and m.get('chest') is not None and B.need_chest(st, m['chest']) in false_positives(st)


def disputed(st):
    """Findings that would be posted with a claim somebody argued against, and that nobody has gone back to."""
    return {m['id']: d for m in st['monsters'] for d in [B.disputed(st, m)] if d}


def review(st, picks=None, note='', event='COMMENT'):
    if event not in EVENTS:
        raise B.Refused('A review is one of: %s.' % ', '.join(EVENTS))
    picks = default_picks(st) if picks is None else picks
    g = groups(st)
    known = {m['id'] for m in g['slain'] + g['cornered'] + g['standing'] + g['fled']} | {'c%s' % c['id'] for c in false_positives(st)}
    if not set(picks) <= known:
        raise B.Refused('Only findings still on the board can go in the review.')

    def write(m):
        say = lambda t: outside(st, t, m)
        head = '**%s: %s**' % (SEV.get(m['sev'], m['sev']) if m['st'] == 'slain' else 'Question', say(m['ttl']))
        L = [head, '', say(m['why']), ''] + fenced(m.get('ev'))
        talk = argument(st, m, public=True)
        if talk:
            L += ['<details><summary>How we got there</summary>', ''] + talk + ['', '</details>', '']
        return L

    comments, body = [], []
    if note.strip():
        body += [unping(note.strip()), '']
    chosen = [m for m in g['slain'] + g['cornered'] + g['standing'] if m['id'] in picks]
    fixed = [m for m in chosen if (m.get('later') or {}).get('v') == 'fixed']
    chosen = [m for m in chosen if m not in fixed]
    old = [(m, B.need_chest(st, m['chest'])) for m in chosen if m.get('chest') is not None]
    chosen = [m for m in chosen if m.get('chest') is None]
    bugs = sum(1 for m in chosen if m['st'] == 'slain')
    asks = len(chosen) - bugs
    say = lambda n, one, many: '%d %s' % (n, one if n == 1 else many)
    if st['visit']:
        v = st['visit']['before']
        body += ['Follow-up to %s at `%s`.' % ('[the last review](%s)' % v['url'] if v['url'] else 'the last review', v['sha']), '']
    body += ['%s and %s.' % (say(bugs, 'confirmed issue', 'confirmed issues'),
                             say(asks, 'open question', 'open questions')), '']
    for m in chosen:
        if on_a_changed_line(st, m):
            comments.append({'path': m['file'], 'line': int(m['no']), 'side': 'RIGHT',
                             'body': '\n'.join(write(m)).strip()})
        else:
            body += [where(m), ''] + write(m)
    if fixed_since(st):
        body += ['## Fixed since the last review', ''] + ['- %s %s: %s' % (outside(st, c['ask']), where(c), outside(st, c['proof'])) for c in fixed_since(st)] + ['']
    if old:                                # already said on the PR, so point at it instead of saying it twice
        body += ['## Earlier comments that still apply', '']
        for m, c in old:
            body += ['- **%s%s** %s: %s%s. %s' % ('' if m['st'] == 'slain' else 'Question: ', outside(st, m['ttl'], m), where(m),
                                                              link(c), ', which is marked resolved' if c.get('said_fixed') else '', outside(st, m['why'], m))]
        body += ['']
    wrong = [c for c in false_positives(st) if 'c%s' % c['id'] in picks]
    if wrong:
        body += ['## Earlier comments that do not hold up', '', 'Checked against the code, and there is nothing to fix.', '']
        body += ['- %s on %s: %s' % (link(c), where(c), outside(st, c['proof'])) for c in wrong] + ['']
    if fixed:
        body += ['## Fixed later in this stack', '', 'Worth knowing if these PRs do not merge together.', '']
        body += ['- **%s** %s: fixed in #%d. %s' % (outside(st, m['ttl'], m), where(m), m['later']['pr'], outside(st, m['later']['why'], m))
                 for m in fixed] + ['']
    fine = [m for m in g['fled'] if m['id'] in picks]
    if fine:
        body += ['## Checked and cleared', ''] + cleared(fine, lambda t: outside(st, t)) + ['']
    body += coverage(st, public=True) + ['AI-assisted review at `%s`.' % st['pr'].get('sha')]
    return {'commit_id': st['pr'].get('head'), 'event': event,
            'body': '\n'.join(body), 'comments': comments}


def leftovers(st, r):
    """What in a review might still be the game. The player reads these before posting; nobody else can tell."""
    text = '\n'.join([r['body']] + [c['body'] for c in r['comments']])
    out = []
    for i, part in enumerate(re.split(r'^(`{3,}\n.*?\n`{3,})$', text, flags=re.M | re.S)):
        if i % 2:                          # quoted evidence is never rewritten, so say so when it is clearly the game
            out += [plain.hit(st, part.strip('`'))] if plain.hit(st, part.strip('`')) else []
        else:
            out += plain.doubts(st, part)
    return list(dict.fromkeys(out))


def send(pr, payload):
    """Post the review. Returns its URL, or raises Refused with GitHub's reason."""
    try:
        r = subprocess.run(['gh', 'api', '--method', 'POST', '--input', '-',
                            'repos/%s/pulls/%s/reviews' % (pr['repo'], pr['number'])],
                           input=json.dumps(payload), capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise B.Refused('Could not confirm the post (%s). Check the PR before trying again.' % e)
    if r.returncode:
        try:
            e = json.loads(r.stdout)
            why = '; '.join([e.get('message', '')] + [x if isinstance(x, str) else x.get('message', '')
                                                      for x in e.get('errors', [])])
        except (ValueError, AttributeError):
            why = r.stderr.strip()
        raise B.Refused('GitHub said no: %s' % why[:400])
    return json.loads(r.stdout)['html_url']


def finish(sid, picks=None, note='', post=None):
    """Save the markdown, optionally post the review, and close the delve."""
    path = delve.board_path(sid)
    with B.transaction(path) as st:
        if st['status'] == 'finished':
            raise B.Refused('This delve is already finished. Reopen it to change the ending.')
        if st['status'] == 'posting':
            raise B.Refused('It is already being posted.')
        old = st['ending'] or {}
        if post and old.get('url') and old.get('head') == st['pr'].get('head'):
            raise B.Refused('This was already posted: %s' % old['url'])
        payload = review(st, picks, note, post) if post else None
        text = report(st, note)
        st['status'] = 'posting' if post else 'open'
    try:
        url = send(st['pr'], payload) if post else old.get('url')
    except BaseException:
        delve.reopen(sid)
        raise
    folder = os.path.join(delve.home(), 'reviews')
    os.makedirs(folder, exist_ok=True)
    md = os.path.join(folder, '%s-%s.md' % (sid, st['pr'].get('sha')))
    with open(md, 'w', encoding='utf-8') as fh:
        fh.write(text)
    with B.transaction(path) as st:
        st['status'] = 'finished'
        st['actions'].append({'id': max([a['id'] for a in st['actions']] + [0]) + 1,
                              'kind': 'finish', 'saved': md, 'posted': url, 'at': time.time()})
        st['ending'] = {'md': md, 'url': url, 'head': st['pr'].get('head'), 'at': time.time(),
                        'told': (default_picks(st) if picks is None else picks) if post else old.get('told') if url else []}
    import campaign
    import heroes
    try:
        campaign.record(sid, st)
    except (OSError, ValueError, KeyError, TimeoutError):
        pass                               # `next` can still be told to skip it
    try:
        got = heroes.bank(sid, st)
    except (OSError, ValueError, AttributeError, TypeError):      # it is posted and saved; EXP is not worth failing over
        return st['ending']
    with B.transaction(path) as st:
        st['ending']['xp'] = got
    return st['ending']
