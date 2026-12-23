"""The Delve — a stack of PRs, played as one adventure.

Every PR in the stack is a chapter, bottom to top, and every chapter is an
ordinary delve with its own board, worktree and review. This file only knows
the order, and what one chapter hands to the next: the party and how hurt they
are, the pack, and what was already found. After the last PR comes the finale:
the whole stack as one diff, for bugs no single PR shows.

A campaign is <home>/campaigns/<id>.json. What a chapter left behind is copied
into it when that chapter is finished, so removing the delve loses nothing.
"""
import json, os, time

import board as B
import delve

STACK = 'refs/snarkdelve/stack/%s'
KNOWN = 'KNOWN FROM EARLIER CHAPTERS. Do not raise these again, unless this PR makes one worse or settles one that was left open:'


# ---------------------------------------------------------------- finding the stack
def chain(prs, number, lo=None, hi=None):
    """The PRs from bottom to top through `number`. Refuses to guess where a stack splits."""
    by_no, by_head, above = {p['number']: p for p in prs}, {p['headRefName']: p for p in prs}, {}
    for p in prs:
        above.setdefault(p['baseRefName'], []).append(p)
    for n in (number, lo, hi):
        if n is not None and n not in by_no:
            raise B.Refused('PR #%d is not open, or comes from a fork.' % n)
    top = by_no[hi or number]
    seen = {top['number']}
    while hi is None:
        up = above.get(top['headRefName'], [])
        if len(up) > 1:
            raise B.Refused('The stack splits after #%d: %s. Say which way with --to, using the last PR you want.' % (
                top['number'], ', '.join('#%d %s' % (p['number'], p['title'][:60]) for p in up)))
        if not up or up[0]['number'] in seen:
            break
        top = up[0]
        seen.add(top['number'])
    out = [top]
    while out[0]['number'] != lo and out[0]['baseRefName'] in by_head and by_head[out[0]['baseRefName']] not in out:
        out.insert(0, by_head[out[0]['baseRefName']])
    if not {number, lo or number} <= {p['number'] for p in out}:
        raise B.Refused('Those PRs are not in one stack: %s.' % ' > '.join('#%d' % p['number'] for p in out))
    return out


def stack(repo, number, lo=None, hi=None):
    prs = json.loads(delve.run('gh', 'pr', 'list', '--repo', repo, '--state', 'open', '--limit', '1000', '--json',
                               'number,title,headRefName,baseRefName,isCrossRepository'))
    return chain([p for p in prs if not p.get('isCrossRepository')], number, lo, hi)


# ---------------------------------------------------------------- keeping it
def folder():
    return os.path.join(delve.home(), 'campaigns')


def path(cid):
    return os.path.join(folder(), cid + '.json')


def load(cid):
    def read():
        with open(path(cid), encoding='utf-8') as fh:
            return json.load(fh)
    return B._retry(read)


def save(c):
    os.makedirs(folder(), exist_ok=True)
    tmp = '%s.%d.tmp' % (path(c['id']), os.getpid())
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(c, fh, indent=1)
    B._retry(lambda: os.replace(tmp, path(c['id'])))


def ids():
    return sorted(f[:-5] for f in os.listdir(folder()) if f.endswith('.json')) if os.path.isdir(folder()) else []


def parts(c):
    """The chapters, then the finale."""
    return c['chapters'] + [c['finale']]


def find(ref=None):
    """A campaign by id or by any PR in it. With no ref, the only unfinished one."""
    every = [load(i) for i in ids()]
    if ref is None:
        hits = [c for c in every if current(c)]
    else:
        ref = str(ref).lstrip('#')
        hits = [c for c in every if c['id'] == ref or any(str(p['number']) == ref for p in c['chapters'])]
    if len(hits) != 1:
        raise B.Refused('%s campaign%s. There %s: %s.' % (
            'No single' if every else 'No', '' if ref is None else ' has #%s in it' % ref,
            'is' if len(every) == 1 else 'are', ', '.join(c['id'] for c in every) or 'none yet'))
    return hits[0]


def current(c):
    """The part to play now, or None when it is all done."""
    return next((p for p in parts(c) if not p.get('done') and not p.get('skipped')), None)


def session(repo, number):
    return ('%s-%s' % (repo.replace('/', '-'), number)).lower()


def start(number, clone, lo=None, hi=None):
    """Set a campaign up. Delves of its PRs that already exist become chapters as they are."""
    clone = os.path.abspath(delve.run('git', 'rev-parse', '--show-toplevel', cwd=clone))
    repo = json.loads(delve.run('gh', 'repo', 'view', '--json', 'nameWithOwner', cwd=clone))['nameWithOwner']
    prs = stack(repo, number, lo, hi)
    if len(prs) < 2:
        raise B.Refused('#%d is not part of a stack. Delve it on its own.' % number)
    taken = {p['number']: i for i in ids() for p in load(i)['chapters']}
    for p in prs:
        if p['number'] in taken:
            raise B.Refused('#%d is already in the campaign %s.' % (p['number'], taken[p['number']]))
    c = {'id': session(repo, prs[0]['number']), 'repo': repo, 'clone': clone, 'at': time.time(), 'base': prs[0]['baseRefName'],
         'chapters': [{'number': p['number'], 'title': p['title'], 'sid': session(repo, p['number'])} for p in prs],
         'finale': {'number': prs[-1]['number'], 'title': 'The whole stack', 'sid': session(repo, '%d-stack' % prs[-1]['number'])}}
    for p in c['chapters']:
        if p['sid'] in delve.ids():
            st = B.load(delve.board_path(p['sid']))
            if st['status'] == 'finished':
                p['done'] = left_behind(st)
    save(c)
    return c


def forget(c):
    """Drop the campaign. The delves in it stay."""
    for p in c['chapters']:
        try:
            delve.run('git', 'update-ref', '-d', STACK % p['number'], cwd=c['clone'])
        except B.Refused:
            pass                           # the clone may be gone
    os.remove(path(c['id']))


# ---------------------------------------------------------------- from one chapter to the next
def left_behind(st):
    """All that later chapters need from a finished one."""
    end = st['ending'] or {}
    told = end.get('told')

    def was_told(m):
        """Is it in the posted review? Older delves did not write down what was picked, but a kill was in by default."""
        return bool(end.get('url')) and (m['st'] == 'slain' if told is None else m['id'] in told)
    return {
        'at': end.get('at', time.time()), 'url': end.get('url'), 'md': end.get('md'), 'round': st['round'],
        'fled': sum(1 for m in st['monsters'] if m['st'] == 'fled'),
        'party': [{k: p[k] for k in ('id', 'model', 'hp', 'hpmax') if k in p} for p in st['party'] if not p.get('home')],
        'items': st['items'],
        'found': [dict({k: m.get(k) for k in ('id', 'name', 'ttl', 'file', 'no', 'sev', 'st', 'later')}, told=was_told(m))
                  for m in st['monsters'] if m['st'] == 'slain' or (B.cornered(m) and not B.banished(st, m))]}


def record(sid, st):
    """A delve was finished. If it is a chapter, remember what it leaves behind."""
    for cid in ids():
        if any(p['sid'] == sid for p in parts(load(cid))):
            with B._file_lock(path(cid)):
                c = load(cid)
                for p in parts(c):
                    if p['sid'] == sid:
                        p['done'] = left_behind(st)
                        p.pop('skipped', None)
                save(c)
            if not current(c):
                write_up(c)
            return c


def known(c, part):
    """What earlier chapters found, whether or not it was posted."""
    out = []
    for p in parts(c):
        if p is part:
            break
        out += [dict(f, pr=p['number']) for f in (p.get('done') or {}).get('found', [])]
    return out


def context(c, part):
    """What a chapter's board carries about the campaign it is in."""
    n = next(i for i, p in enumerate(parts(c)) if p is part)
    before = [p for p in parts(c)[:n] if p.get('done')]
    later = {}
    if n < len(c['chapters']):
        for a, b in zip(c['chapters'][n:], c['chapters'][n + 1:]):
            for f in delve.run('git', 'diff', '--name-only', '%s...%s' % (STACK % a['number'], STACK % b['number']), cwd=c['clone']).split('\n'):
                if f:
                    later.setdefault(f, []).append(b['number'])
    return {'id': c['id'], 'n': n + 1, 'of': len(parts(c)), 'known': known(c, part), 'later': later,
            'carry': {k: before[-1]['done'][k] for k in ('party', 'items')} if before else None}


def briefing(ctx, c, part):
    L = ['', '=== THE CAMPAIGN: %s ===' % ('the finale' if part is c['finale'] else 'chapter %d of %d' % (ctx['n'], len(c['chapters'])))]
    for i, p in enumerate(parts(c), 1):
        L.append('  %s %s' % ('>' if p is part else ' ', '%d. #%d %s%s' % (i, p['number'], p['title'],
                 ' (done)' if p.get('done') else ' (skipped)' if p.get('skipped') else '')))
    if part is c['finale']:
        L.append('This is every PR in the stack as one diff. Look only for what no single PR shows: two chapters that disagree, '
                 'something added in one and dropped in another, an order that breaks when they merge one at a time.')
    if ctx['known']:
        L.append(KNOWN)
        L += ['  ' + line(f) for f in ctx['known']]
    return '\n'.join(L)


def line(f):
    fix = f.get('later') or {}
    return 'PR #%s, %s:%s: %s%s%s' % (f['pr'], f['file'], f.get('no') or '?', f['ttl'],
                                      '' if f.get('told') else ' (left open there, not posted)' if f['st'] != 'slain' else ' (confirmed there, not posted)',
                                      ' (fixed in PR #%s)' % fix['pr'] if fix.get('v') == 'fixed' else '')


def go_on(c, skip=False):
    """Open the next chapter, or find it if it is open already. Returns (session id, briefing or None)."""
    with B._file_lock(path(c['id']), timeout=300):          # two people may press this at once, and it takes a while
        c = load(c['id'])
        part = current(c)
        if part and skip:
            if part['sid'] in delve.ids():
                raise B.Refused('#%d is already being played. Finish it, or remove that delve first.' % part['number'])
            part['skipped'] = True
            save(c)
            part = current(c)
        if not part:
            raise B.Refused('This campaign is finished.')
        have = part['sid'] in delve.ids()
        if have and B.load(delve.board_path(part['sid'])).get('campaign'):
            return part['sid'], None
        delve.run('git', 'fetch', 'origin', *('+pull/%d/head:%s' % (p['number'], STACK % p['number']) for p in c['chapters']), cwd=c['clone'])
        ctx, brief = context(c, part), None
        if not have:
            i = ctx['n'] - 1
            whole = part is c['finale']
            below = None if whole or not i else STACK % c['chapters'][i - 1]['number']
            sid, brief = delve.new(part['number'], c['clone'], below=below, whole=c if whole else None)
            assert sid == part['sid'], (sid, part['sid'])
        more = briefing(ctx, c, part)
        with open(os.path.join(delve.folder(part['sid']), 'terrain.txt'), 'a', encoding='utf-8') as fh:
            fh.write('\n' + more)
        with B.transaction(delve.board_path(part['sid'])) as st:
            st['campaign'] = ctx
        return part['sid'], (brief + '\n' + more) if brief else None


# ---------------------------------------------------------------- telling it
def trail(c):
    """The campaign as the pages show it."""
    here, now = delve.ids(), current(c)
    out = []
    for p in parts(c):
        d = p.get('done') or {}
        out.append({'number': p['number'], 'title': p['title'], 'finale': p is c['finale'], 'now': p is now,
                    'state': 'done' if d else 'skipped' if p.get('skipped') else 'open' if p['sid'] in here else 'ahead',
                    'link': '/d/%s/' % p['sid'] if p['sid'] in here else None, 'url': d.get('url'),
                    'slain': sum(1 for f in d.get('found', []) if f['st'] == 'slain')})
    return {'id': c['id'], 'repo': c['repo'], 'parts': out, 'over': now is None}


def trail_of(st):
    try:
        return trail(load(st['campaign']['id'])) if st.get('campaign') else None
    except (OSError, ValueError, KeyError):
        return None                        # the campaign was forgotten; the delve goes on


def trails():
    return sorted((trail(load(i)) for i in ids()), key=lambda t: t['over'])


def report(c):
    """The whole campaign as markdown, for the player. Each PR has its own review."""
    from ending import SEV, prose
    L = ['# The Delve: a campaign through %d PRs' % len(c['chapters']), '',
         ' > '.join('#%d' % p['number'] for p in c['chapters']) + ' in ' + c['repo'], '']
    for p in parts(c):
        d = p.get('done')
        L += ['## %s' % ('The whole stack together' if p is c['finale'] else '#%d %s' % (p['number'], prose(p['title']))), '']
        if not d:
            L += ['Skipped.' if p.get('skipped') else 'Not played yet.', '']
            continue
        L += ['%d rounds. %s' % (d['round'], '[Review](%s)' % d['url'] if d.get('url') else 'Not posted.'), '']
        for f in d['found']:
            fix = f.get('later') or {}
            L.append('- **%s: %s** `%s%s`%s' % (
                SEV.get(f['sev'], f['sev']) if f['st'] == 'slain' else 'Question', prose(f['ttl']), f['file'],
                ':%s' % f['no'] if f.get('no') else '',
                ' Fixed later, in #%s: %s' % (fix['pr'], prose(fix['why'])) if fix.get('v') == 'fixed' else '')
                     + ('' if f.get('told') else ' *(not posted)*'))
        L += [] if d['found'] else ['Nothing was found.']
        L += ['', '%d checked and cleared.' % d['fled'], '']
    return '\n'.join(L)


def write_up(c):
    out = os.path.join(delve.home(), 'reviews', c['id'] + '-campaign.md')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as fh:
        fh.write(report(c))
    return out


def tell(c):
    """For the terminal."""
    marks = {'done': 'done', 'skipped': 'skipped', 'open': 'OPEN', 'ahead': ''}
    for i, p in enumerate(trail(c)['parts'], 1):
        print('%s %2d. #%-6d %-60s %s' % ('>' if p['now'] else ' ', i, p['number'], p['title'][:60], marks[p['state']]))
