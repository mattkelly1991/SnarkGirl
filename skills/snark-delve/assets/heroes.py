"""The Delve — what everyone keeps between delves.

EXP belongs to the class, not to the model playing it, and to the Hand. It is
worked out from the finished board and nothing else, so nobody can hand it out,
and it pays for being right rather than for being loud:

  a kill, for whoever found it and whoever landed evidence that stood
  a refutation of something that then fled
  a test somebody called for, when it settled the matter, or having it looked up
  clearing your own finding
  being attacked by something that was never real
  opening an old review comment, and most of all showing that the reviewer was wrong
  being there at the end

Finding something pays nothing by itself. Nothing SnarkGirl plays on Auto counts
for the Hand. Perks are small, and none of them touches what counts as real.

heroes.json keeps what each delve paid, by delve, so finishing one twice cannot
pay twice. It outlives the delves themselves.
"""
import json, os

import board as B
import delve
import party as P

KILL = {'low': 10, 'med': 20, 'high': 30}
ASSIST, REFUTED, SETTLED, OWNED_UP, THERE, WRONGED, OPENED, DEBUNKED = 5, 10, 10, 5, 10, 10, 10, 20
RANKS = [(1, 'Newcomer'), (3, 'Regular'), (5, 'Veteran'), (8, 'Legend')]
HEART_AT = (2, 5, 8)             # one more HP at each
FEW = {1: .5, 2: .25, 3: .1}     # what a small party earns on top, by its size
KIT_AT = 3                       # a teammate gets one more AP, which is more time; the Hand brings a draught


def level(xp):
    """2 at 50, 3 at 150, 4 at 300, 5 at 500, and so on."""
    n = 1
    while xp >= 25 * n * (n + 1):
        n += 1
    return n


def rank(lv):
    return [name for at, name in RANKS if lv >= at][-1]


def sheet(xp):
    lv = level(xp)
    return {'xp': xp, 'lv': lv, 'rank': rank(lv), 'floor': 25 * lv * (lv - 1), 'next': 25 * lv * (lv + 1)}


# ---------------------------------------------------------------- what a delve was worth
def played_for_them(st, m, b=None):
    """Did SnarkGirl do this in the Hand's seat? With b, that argument; without, raising the monster itself."""
    if b:
        return b['by'] == 'hand' and (b.get('auto') or any(
            e.get('auto') and e.get('monster') == m['id'] and e['text'].endswith(b['claim']) for e in st['log']))
    raised = [bool(a.get('auto')) for a in st['actions'] if a['kind'] == 'raise' and a.get('file') == m['file']]
    return m['by'] == 'hand' and bool(raised) and all(raised)


def earned(st):
    """{who: [[points, why], ...]}, from the board alone."""
    out = {p['id']: [] for p in st['party']}

    def pay(who, n, why):
        if who in out:
            out[who].append([n, why])

    ordered = {str(a.get('monster')) for a in st['actions'] if a['kind'] == 'test' and not a.get('auto')}
    for m in st['monsters']:
        mid, name = str(m['id']), m['name']
        if m['st'] == 'slain':
            if not played_for_them(st, m):
                # an old comment that is still right was somebody else's find
                pay(m['by'], *((ASSIST, 'proved an old comment right: %s' % name) if m.get('chest') is not None else (KILL[m['sev']], 'found %s' % name)))
            for who in dict.fromkeys(b['by'] for b in st['bouts'].get(mid, [])
                                     if b.get('took', b.get('dmg')) and not b.get('withdrawn') and not played_for_them(st, m, b)):
                if who != m['by']:
                    pay(who, ASSIST, 'helped bring down %s' % name)
        if m['st'] == 'fled':
            if 'paid' in (m.get('caught') or {}):
                pay(m['caught']['who'], WRONGED, 'saw through %s, which was never real' % name)
            for who in dict.fromkeys(t['who'] for t in m.get('takes', []) if t['stance'] == 'refute'):
                pay(who, REFUTED, 'was right about %s' % name)
            if any(e.get('beat') == 'flee' and e.get('monster') == m['id'] and e['who'] == m['by'] for e in st['log']):
                pay(m['by'], OWNED_UP, 'cleared their own %s' % name)
        if any(t['verdict'] != 'unclear' for t in m.get('tests', [])):
            for who in dict.fromkeys(e['who'] for e in st['log'] if e.get('test') == m['id']):
                pay(who, SETTLED, 'called for the test that settled %s' % name)
            if mid in ordered:
                pay('hand', SETTLED, 'had %s tested' % name)
        if m['st'] in ('slain', 'fled'):
            for who in dict.fromkeys(d['by'] for d in m.get('looks', []) if d['verdict'] != 'silent'):
                pay(who, ASSIST, 'had %s looked up' % name)
    for c in st.get('chests', []):
        if c.get('carried'):               # paid for on the last visit
            continue
        if c['state'] == 'open' and c['is'] in ('treasure', 'spectre') and not c.get('fought'):
            wrong = c['is'] == 'spectre'           # a false positive caught is worth a real bug
            pay(c['opener'], DEBUNKED if wrong else OPENED, 'caught %s being wrong on %s' % (c['who'], B.spot(c)) if wrong else 'opened the chest on %s' % B.spot(c))
            pay(c['second'], OPENED if wrong else ASSIST, 'came to the same answer on %s' % B.spot(c))
        for who in c.get('caught', []) if c['state'] == 'open' and c['is'] == 'spectre' else []:
            pay(who, DEBUNKED, 'caught %s being wrong on %s' % (c['who'], B.spot(c)))
    if st['round'] > 1:
        for p in st['party']:
            if not B.down(p) and p.get('joined', 0) < st['round']:
                pay(p['id'], THERE, 'saw it through')
    size = len(B.seated(st))               # going down, or being called in late, makes a party no smaller
    for who, rows in out.items():
        more = round(sum(n for n, _ in rows) * FEW.get(size, 0))
        if more:
            rows.append([more, 'a party of only %d' % size])
    return {who: rows for who, rows in out.items() if rows}


# ---------------------------------------------------------------- keeping it
def path():
    return os.path.join(delve.home(), 'heroes.json')


def _read():
    def read():
        with open(path(), encoding='utf-8') as fh:
            return json.load(fh)
    return B._retry(read) if os.path.exists(path()) else None


def _write(paid):
    tmp = '%s.%d.tmp' % (path(), os.getpid())
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(paid, fh, indent=1)
    B._retry(lambda: os.replace(tmp, path()))


def _key(sid, st):
    """Every visit to a PR is a delve of its own."""
    n = (st.get('visit') or {}).get('n', 1)
    return sid if n == 1 else '%s#%d' % (sid, n)


def _pay(paid, sid, st):
    """Never lowers anybody: delving a PR again can only improve on last time."""
    sid = _key(sid, st)
    for who, rows in earned(st).items():
        mine = paid.setdefault(who, {})
        mine[sid] = max(mine.get(sid, 0), sum(n for n, _ in rows))


def _open():
    """The ledger. The first time, it is filled from the finished delves that are still here."""
    paid = _read()
    if paid is None:
        paid = {}
        for sid in delve.ids():
            st = B.load(delve.board_path(sid))
            if st['status'] == 'finished':
                _pay(paid, sid, st)
        os.makedirs(delve.home(), exist_ok=True)
        _write(paid)
    return paid


def everyone():
    """{who: their sheet}. Somebody who never came along is not in it."""
    try:
        paid = _read()
        if paid is None:
            os.makedirs(delve.home(), exist_ok=True)
            with B._file_lock(path()):
                paid = _open()
        return {who: dict(sheet(sum(mine.values())), delves=len(mine)) for who, mine in paid.items()}
    except (OSError, ValueError, AttributeError):       # a broken ledger is no reason not to play
        return {}


def bank(sid, st):
    """Pay out a finished delve. Returns {who: {got, why, lv, was}} for the ending to show."""
    os.makedirs(delve.home(), exist_ok=True)
    with B._file_lock(path()):
        paid = _open()
        before = {who: sum(n for s, n in mine.items() if s != _key(sid, st)) for who, mine in paid.items()}
        _pay(paid, sid, st)
        _write(paid)
    return {who: {'got': sum(n for n, _ in rows), 'why': rows, 'was': level(before.get(who, 0)),
                  'lv': level(sum(paid[who].values()))} for who, rows in earned(st).items()}


def outfit(st, known):
    """Setting out: everyone brings what they have learned."""
    for p in st['party']:
        grow(p, known.get(p['id']))
        if p['id'] == 'hand' and p['lv'] >= KIT_AT:
            st['items']['flask'] = {'n': 'Your Old Flask', 'ic': '\U0001F9C9', 'kind': 'potion', 'hp': 2,
                                    'use': 'Drink it for 2 HP. You never leave without it.', 'from': 'your own pocket'}


def grow(p, me):
    """What somebody's level gives them, on top of their class."""
    me = me or sheet(0)
    p.update(lv=me['lv'], rank=me['rank'])
    more = sum(1 for at in HEART_AT if me['lv'] >= at)
    p['hp'] += more
    p['hpmax'] += more
    if me['lv'] >= KIT_AT and p['id'] != 'hand':
        p['ap'] += 1
        p['apmax'] += 1
    return p


def regulars(known):
    """All seven as they would walk in now, for the party page."""
    return [grow({k: v for k, v in c.items() if k not in ('lens', 'intro')}, known.get(c['id'])) for c in P.CLASSES]
