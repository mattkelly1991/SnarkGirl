"""The Delve — build the cave from mechanical facts only.

Gathers the terrain for a PR: the diff rendered as rooms, per-file history,
commit sequence, CI state and review threads. It does NOT read the code for
defects — SnarkGirl is the DM and must not arrive holding a review opinion.

    python cave.py 4671 --repo Nakamir-Code/Nakamir

Writes <out>/data.js for board.html, and prints a terrain briefing for the DM.
Monsters are injected separately at <out>/monsters.json (written as play
proceeds); if absent the board simply starts empty, which is correct — nothing
has been found yet.
"""
import argparse, json, os, re, subprocess, sys

PARTY = [
    {'id': 'oracle', 'n': 'The Oracle', 'ic': '\U0001F52E', 'col': '#c9a6ff', 'tag': 'historian',
     'stats': [['HIST', 18], ['NOSE', 15], ['BLAST', 10], ['CODE', 8]], 'ap': 4, 'apmax': 4,
     'roll': 'not yet rolled',
     'blurb': 'Reads the past. Huge on recurrence and institutional memory, weak on live logic.'},
    {'id': 'ranger', 'n': 'The Ranger', 'ic': '\U0001F3F9', 'col': '#7ddb8f', 'tag': 'outrider',
     'stats': [['BLAST', 18], ['CODE', 12], ['NOSE', 11], ['HIST', 8]], 'ap': 5, 'apmax': 5,
     'roll': 'not yet rolled',
     'blurb': 'Walks the perimeter. Best in the party at what a change breaks elsewhere.'},
    {'id': 'delver', 'n': 'The Delver', 'ic': '\U0001F526', 'col': '#e8b44a', 'tag': 'point',
     'stats': [['CODE', 17], ['NOSE', 13], ['BLAST', 9], ['HIST', 7]], 'ap': 6, 'apmax': 6,
     'roll': 'not yet rolled',
     'blurb': 'Goes in first, reads fast. Deep on logic, shallow on consequence.'},
    {'id': 'hand', 'n': 'You', 'ic': '✋', 'col': '#ff9f45', 'tag': 'the Hand',
     'stats': [['HANDS', 20], ['TASTE', 20]], 'ap': 5, 'apmax': 5, 'roll': 'your turn',
     'blurb': 'The only one who can run it, settle a wager, or rule on what ships.'},
]


def sh(cmd, cwd=None):
    try:
        return subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), capture_output=True,
                              text=True, encoding='utf-8', errors='replace').stdout
    except Exception:
        return ''


def parse_diff(text):
    """Render a unified diff as rooms: ordered lines with new-file numbers."""
    files, cur, newno, order = {}, None, 0, []
    for ln in text.split('\n'):
        if ln.startswith('diff --git'):
            cur = None
        elif ln.startswith('+++ b/'):
            cur = ln[6:]
            if cur not in files:
                files[cur] = {'path': cur, 'lines': []}
                order.append(cur)
        elif cur and ln.startswith('@@'):
            m = re.search(r'\+(\d+)', ln)
            newno = int(m.group(1)) if m else 0
            files[cur]['lines'].append({'t': 'hunk', 'n': '', 'c': ln})
        elif cur is not None and ln[:1] in (' ', '+', '-'):
            t = {' ': 'ctx', '+': 'add', '-': 'del'}[ln[0]]
            n = '' if t == 'del' else newno
            if t != 'del':
                newno += 1
            files[cur]['lines'].append({'t': t, 'n': n, 'c': ln[1:]})
    return files, order


def history(repo_dir, path, base=None):
    """Scars only: how travelled the ground is, and what was fixed here BEFORE this PR.

    Excludes the PR's own commits — the worktree sits at the PR head, so a plain
    git log would hand the DM this PR's own messages back as 'history'.
    """
    rev = ['origin/' + base] if base else []
    log = sh(['git', 'log', '--oneline', '--no-merges', *rev, '--', path], cwd=repo_dir)
    commits = [l for l in log.split('\n') if l.strip()]
    authors = {a for a in sh(['git', 'log', '--format=%an', '--', path], cwd=repo_dir).split('\n') if a.strip()}
    fixes = [c for c in commits[:40]
             if re.search(r'\b(fix|hotfix|revert|regression)\b', c, re.I)]
    return {'commits': len(commits), 'authors': len(authors), 'recent': commits[:8], 'fixes': fixes[:6]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pr', type=int)
    ap.add_argument('--repo', help='owner/name (defaults to the current directory\'s repo)')
    ap.add_argument('--worktree', help='path to the PR-head worktree (for history)')
    ap.add_argument('--out', default='.', help='where to write data.js')
    a = ap.parse_args()

    R = ['--repo', a.repo] if a.repo else []
    meta = json.loads(sh(['gh', 'pr', 'view', str(a.pr), *R, '--json',
                          'number,title,author,baseRefName,headRefName,additions,deletions,'
                          'changedFiles,state,headRefOid,body']) or '{}')
    if not meta:
        sys.exit('could not read PR %s — is gh authenticated?' % a.pr)

    diff = sh(['gh', 'pr', 'diff', str(a.pr), *R])
    files, order = parse_diff(diff)

    rooms = []
    for p in order:
        rooms.append({'f': p, 'short': p.split('/')[-1], 'n': 0,
                      'adds': sum(1 for L in files[p]['lines'] if L['t'] == 'add'),
                      'dels': sum(1 for L in files[p]['lines'] if L['t'] == 'del')})
    rooms.sort(key=lambda r: -r['adds'])

    # terrain the DM is allowed to know: scars, CI, threads, commit sequence
    hist = {}
    if a.worktree and os.path.isdir(a.worktree):
        for p in order[:12]:
            hist[p] = history(a.worktree, p, meta.get('baseRefName'))
    checks = sh(['gh', 'pr', 'checks', str(a.pr), *R]) or 'no checks reported'
    commits = sh(['gh', 'pr', 'view', str(a.pr), *R, '--json', 'commits',
                  '--jq', '.commits[].messageHeadline'])
    threads = sh(['gh', 'api', 'graphql', '-f', 'query='
                  '{repository(owner:"%s",name:"%s"){pullRequest(number:%d){reviewThreads(first:40)'
                  '{nodes{isResolved path line comments(first:2){nodes{author{login} body}}}}}}}'
                  % ((a.repo or '/').split('/')[0], (a.repo or '/').split('/')[-1], a.pr)])

    mpath = os.path.join(a.out, 'monsters.json')
    monsters = json.load(open(mpath, encoding='utf-8')) if os.path.exists(mpath) else []
    for m in monsters:
        m.setdefault('line', None)
        m.setdefault('no', '')
        if m.get('anchor') and m.get('line') is None:
            for i, L in enumerate(files.get(m.get('file'), {}).get('lines', [])):
                if m['anchor'] in L['c']:
                    m['line'], m['no'] = i, L['n']
                    break
    for r in rooms:
        r['n'] = sum(1 for m in monsters
                     if m.get('file') == r['f'] and m.get('st') not in ('fled', 'slain'))

    DATA = {'files': files, 'rooms': rooms, 'party': PARTY, 'turns': [],
            'monsters': monsters, 'items': {}, 'round': 1,
            'pr': {'number': meta['number'], 'title': meta['title'],
                   'author': meta['author']['login'], 'sha': meta['headRefOid'][:9],
                   'adds': meta['additions'], 'dels': meta['deletions'],
                   'nfiles': meta['changedFiles']}}
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, 'data.js'), 'w', encoding='utf-8').write(
        'const DATA=' + json.dumps(DATA) + ';')

    out = sys.stdout
    try:
        out.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    print('cave built: %d rooms, %d monsters, head %s' % (len(rooms), len(monsters), DATA['pr']['sha']))
    print('\n=== TERRAIN BRIEFING (facts only — do NOT review the code) ===')
    print('PR #%(number)s  %(title)s  by @%(author)s  +%(adds)s/-%(dels)s' % DATA['pr'])
    print('\nROOMS by size:')
    for r in rooms[:12]:
        h = hist.get(r['f'], {})
        print('  %-44s +%-5d -%-4d  %s' % (
            r['short'], r['adds'], r['dels'],
            ('%d commits / %d authors' % (h['commits'], h['authors'])) if h else ''))
        for f in (h.get('fixes') or [])[:2]:
            print('      scar: %s' % f)
    print('\nCOMMIT SEQUENCE:');  print('  ' + (commits.strip().replace('\n', '\n  ') or 'n/a'))
    print('\nCI:');               print('  ' + checks.strip().split('\n')[0])
    try:
        ns = json.loads(threads)['data']['repository']['pullRequest']['reviewThreads']['nodes']
        print('\nREVIEW THREADS: %d (%d unresolved)' % (len(ns), sum(1 for n in ns if not n['isResolved'])))
        for n in ns[:6]:
            c = n['comments']['nodes']
            if c:
                who = (c[0]['author'] or {}).get('login', '?')
                print('  [%s] %s:%s  %s — %s' % ('open' if not n['isResolved'] else 'res',
                      n['path'], n['line'], who, ' '.join(c[0]['body'].split())[:90]))
    except Exception:
        print('\nREVIEW THREADS: none')


if __name__ == '__main__':
    main()
