"""The Delve — old review comments, and GitHub's side of them.

Every unresolved review thread on the PR starts out as a sealed chest, whoever
wrote it. Nobody knows what is inside until a teammate checks the code; the
rules for that are in board.py. This file fetches the threads, and resolves the
ones the player picks. That happens on their click and nowhere else: dm.py and
the called-back SnarkGirl have no way to do it.
"""
import json, subprocess, time

import board as B
import delve

THREADS = '''query($o:String!,$n:String!,$pr:Int!,$after:String){repository(owner:$o,name:$n){pullRequest(number:$pr){
reviewThreads(first:100,after:$after){totalCount pageInfo{hasNextPage endCursor} nodes{id isResolved isOutdated path line
comments(first:20){totalCount nodes{author{login} body url createdAt originalCommit{oid}}}}}}}}'''
ONE = 'query($id:ID!){node(id:$id){... on PullRequestReviewThread{isResolved comments{totalCount}}}}'
RESOLVE = 'mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}'
KNOWN = {'copilot-pull-request-reviewer': 'Copilot', 'claude': 'Claude', 'github-advanced-security': 'CodeQL'}


def fetch(sh, repo, number):
    """Every review thread on the PR as GitHub has it, or None when that could not be read."""
    owner, name = repo.split('/')
    out, after = [], None
    while True:
        said = sh(['gh', 'api', 'graphql', '-f', 'query=' + THREADS, '-f', 'o=' + owner, '-f', 'n=' + name, '-F', 'pr=%s' % number,
                   *(['-f', 'after=' + after] if after else [])])
        try:
            got = json.loads(said)['data']['repository']['pullRequest']['reviewThreads']
        except (ValueError, KeyError, TypeError):
            return None
        out += [t for t in got['nodes'] if t['comments']['nodes']]
        if not got['pageInfo']['hasNextPage']:
            return out
        after = got['pageInfo']['endCursor']


def writer(c):
    login = (c['author'] or {}).get('login') or 'somebody'
    return KNOWN.get(login, login)


def chest(t):
    cs = t['comments']['nodes']
    return {'tid': t['id'], 'url': cs[0]['url'], 'who': writer(cs[0]), 'file': t['path'], 'no': t['line'], 'when': cs[0]['createdAt'][:10],
            'commit': (cs[0].get('originalCommit') or {}).get('oid'), 'outdated': t['isOutdated'], 'n': t['comments']['totalCount'],
            'said': [{'who': writer(c), 'text': c['body'][:4000]} for c in cs]}


def adopt(ours, threads):
    """Find the thread each of our own old findings became. Resolved or not, it still has to be checked."""
    for t in threads:
        for c in ours:
            if not c.get('tid') and c['ask'] in t['comments']['nodes'][0]['body'] and c['file'] == t['path']:
                x = chest(t)
                c.update({k: x[k] for k in ('tid', 'url', 'no', 'when', 'outdated', 'n')}, said=c['said'] + x['said'][1:], said_fixed=t['isResolved'])
                break


def sync(st, threads):
    """Bring the chests up to date with GitHub. Returns how many are new."""
    new = 0
    adopt([c for c in st['chests'] if c.get('ours')], threads)
    have = {c['tid']: c for c in st['chests'] if c['tid']}
    open_now = {t['id']: t for t in threads if not t['isResolved']}
    for tid, c in have.items():
        if tid in open_now:
            c['said_fixed'] = False
            if c['state'] == 'sealed':
                now = chest(open_now[tid])
                c.update({k: now[k] for k in ('n', 'no', 'outdated')}, said=c['said'][:1] + now['said'][1:] if c.get('ours') else now['said'])
        elif c['state'] == 'open':
            c.setdefault('resolved', time.time())
        elif c.get('ours'):
            c['said_fixed'] = True                    # they say so, which is a reason to look, not to stop looking
        else:
            c['state'] = 'gone'                       # somebody else resolved it
    ours = [m['ttl'] for m in st['monsters'] if not m.get('chest')]
    for tid, t in open_now.items():
        # a delve that was posted and reopened should not find its own review lying around
        if tid in have or ((st['ending'] or {}).get('url') and any(x in t['comments']['nodes'][0]['body'] for x in ours)):
            continue
        c = dict(chest(t), id=max([x['id'] for x in st['chests']] + [0]) + 1, state='sealed')
        B.pin(st, c)
        st['chests'].append(c)
        new += 1
    return new


def bring_commits(st):
    """The code as it was when each comment was written, so "was this ever true" can be answered."""
    clone = st['pr']['clone']
    for oid in {c['commit'] for c in st['chests'] if c['state'] == 'sealed' and c.get('commit')}:
        for cmd in (('cat-file', '-e', oid + '^{commit}'), ('fetch', 'origin', oid)):
            try:
                delve.run('git', *cmd, cwd=clone)
                break
            except B.Refused:
                pass
        else:
            for c in st['chests']:
                if c.get('commit') == oid:
                    c['commit'] = None                # force-pushed away


# ---------------------------------------------------------------- the player's click
def gh(query, tid):
    try:
        r = subprocess.run(['gh', 'api', 'graphql', '-f', 'query=' + query, '-f', 'id=' + tid], capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=60)
        data = json.loads(r.stdout or '{}')
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        raise B.Refused('GitHub did not answer (%s).' % e)
    if r.returncode or data.get('errors'):
        raise B.Refused('GitHub said no: %s' % ('; '.join(e.get('message', '') for e in data.get('errors') or []) or r.stderr.strip())[:300])
    return data['data']


def resolve(sid, picks):
    """Resolve these threads on GitHub, as the player. Returns what went wrong, one sentence each."""
    path, wrong, done = delve.board_path(sid), [], []
    st = B.load(path)
    can = {c['id']: c for c in st['chests'] if B.settled(c)}
    if not picks or not set(picks) <= set(can):
        raise B.Refused('Only old comments that turned out to be settled can be resolved.')
    for i in picks:
        c = can[i]
        try:
            now = gh(ONE, c['tid'])['node']
            if not now:
                raise B.Refused('It is gone from GitHub.')
            if not now['isResolved']:
                if now['comments']['totalCount'] != c['n']:
                    raise B.Refused('Somebody has replied since. Read that first.')
                gh(RESOLVE, c['tid'])
            done.append(i)
        except B.Refused as e:
            wrong.append('%s on %s: %s' % (c['who'], c['file'].split('/')[-1], e))
    if done:
        with B.transaction(path) as st:
            for c in st['chests']:
                if c['id'] in done:
                    c['resolved'] = time.time()
            B.note(st, 'hand', 'Resolved %d old comment%s on GitHub.' % (len(done), '' if len(done) == 1 else 's'), icon='✅')
    return wrong
