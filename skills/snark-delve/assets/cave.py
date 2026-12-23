"""The Delve — build the cave from mechanical facts only.

Gathers the terrain for a PR: the diff rendered as rooms, per-file history,
commit sequence, CI state and review threads. It does NOT read the code for
defects — SnarkGirl is the DM and must not arrive holding a review opinion.

`delve.py new` calls build() and saves what it returns. The board starts with no
monsters, which is correct: nothing has been found yet. SnarkGirl adds them with
`dm.py add-monster` as play proceeds.
"""
import json, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B
import party as P

SETTLES = 'Find out whether they run, or skip.'
# (tracked file that proves the toolchain, icon, title, command, what it settles)
RUNS = [
    (r'\.slnx?$', '\U0001F3D7️', 'Build the solution', 'dotnet build "{f}"',
     'Settles every will-it-compile claim at once.'),
    (r'\.slnx?$', '\U0001F9EA', 'Run the .NET tests', 'dotnet test "{f}"', SETTLES),
    (r'(^|/)package\.json$', '\U0001F3D7️', 'Build it the way prod does',
     'cd "{d}" && npm ci && npm run build', 'Settles every build-path claim at once.'),
    (r'(^|/)package\.json$', '\U0001F9EA', 'Run the npm tests', 'cd "{d}" && npm test', SETTLES),
    (r'(^|/)(pyproject\.toml|pytest\.ini)$', '\U0001F9EA', 'Run the Python tests',
     'cd "{d}" && python -m pytest', SETTLES),
    (r'(^|/)go\.mod$', '\U0001F9EA', 'Run the Go tests', 'cd "{d}" && go test ./...', SETTLES),
    (r'(^|/)Cargo\.toml$', '\U0001F9EA', 'Run the Rust tests', 'cd "{d}" && cargo test', SETTLES),
]


def sh(cmd, cwd=None):
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                              encoding='utf-8', errors='replace').stdout
    except OSError:
        return ''


def parse_diff(text):
    """Render a unified diff as rooms: ordered lines with new-file numbers.

    Hunk headers say how many lines follow, so a removed line that starts with
    "-- " is never mistaken for a file header. Deleted, renamed and binary
    files are rooms too: an invisible one would make the coverage count a lie.
    """
    files, order, cur, newno, old, new = {}, [], None, 0, 0, 0
    for ln in text.split('\n'):
        if cur and (old > 0 or new > 0):
            if ln.startswith('\\'):            # "\ No newline at end of file"
                continue
            t = {'+': 'add', '-': 'del'}.get(ln[:1], 'ctx')
            files[cur]['lines'].append({'t': t, 'n': '' if t == 'del' else newno, 'c': ln[1:]})
            if t != 'add':
                old -= 1
            if t != 'del':
                new -= 1
                newno += 1
        elif ln.startswith('diff --git '):
            m = re.search(r' "?b/(.+?)"?$', ln)
            cur = m.group(1) if m else ln[11:]
            files[cur] = {'path': cur, 'lines': []}
            order.append(cur)
        elif cur and ln.startswith('@@'):
            m = re.match(r'@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))?', ln)
            old = int(m.group(1) if m.group(1) is not None else 1)
            new = int(m.group(3) if m.group(3) is not None else 1)
            newno = int(m.group(2))
            files[cur]['lines'].append({'t': 'hunk', 'n': '', 'c': ln})
        elif cur and re.match(r'deleted file|new file|rename |Binary files', ln):
            files[cur]['lines'].append({'t': 'hunk', 'n': '', 'c': ln})
    return files, order


def history(repo_dir, path, base=None, below=None):
    """Scars only: how travelled the ground is, and what was fixed here BEFORE this PR.

    Excludes the PR's own commits — the worktree sits at the PR head, so a plain
    git log would hand the DM this PR's own messages back as 'history'.
    """
    rev = [below or 'origin/' + base] if below or base else []
    log = sh(['git', 'log', '--no-merges', '--format=%h%x09%an%x09%s', *rev, '--', path],
             cwd=repo_dir)
    rows = [l.split('\t', 2) for l in log.split('\n') if l.count('\t') >= 2]
    fixes = ['%s %s' % (h, s) for h, _, s in rows[:40]
             if re.search(r'\b(fix|hotfix|revert|regression)\b', s, re.I)]
    return {'commits': len(rows), 'authors': len({a for _, a, _ in rows}), 'fixes': fixes[:6]}


def runs(worktree):
    """Commands worth offering the Hand, from what the repo is actually built with."""
    names = sorted(sh(['git', 'ls-files'], cwd=worktree).split('\n'), key=lambda n: n.count('/'))
    out = []
    for pat, ic, title, cmd, why in RUNS:
        hit = next((n for n in names if re.search(pat, n)), None)
        if hit:
            out.append({'ic': ic, 't': title, 'd': why,
                        'cmd': cmd.format(f=hit, d=os.path.dirname(hit) or '.')})
    return out


def build(pr, repo, worktree, below=None, whole=None):
    """The starting board for a PR, and the terrain briefing for the DM.

    below: the ref this PR is stacked on, for its history. whole: a campaign, to
    take every PR in it as one diff; `pr` is then the top one.
    """
    R = ['--repo', repo]
    meta = json.loads(sh(['gh', 'pr', 'view', str(pr), *R, '--json',
                          'number,title,author,baseRefName,additions,deletions,'
                          'changedFiles,headRefOid,commits,body']) or '{}')
    if not meta:
        raise B.Refused('Could not read PR %s. Is gh authenticated?' % pr)
    head = sh(['git', 'rev-parse', 'HEAD'], cwd=worktree).strip()
    if head != meta['headRefOid']:
        raise B.Refused('The PR moved while it was being fetched (%s, now %s). Try again.'
                        % (head[:9] or 'nothing', meta['headRefOid'][:9]))

    if whole:
        subprocess.run(['git', 'fetch', 'origin', whole['base']], cwd=worktree, capture_output=True)
        fork = sh(['git', 'merge-base', 'FETCH_HEAD', 'HEAD'], cwd=worktree).strip()
        files, order = parse_diff(sh(['git', 'diff', '--no-ext-diff', '--no-color', '--src-prefix=a/', '--dst-prefix=b/', fork, 'HEAD'],
                                     cwd=worktree) if fork else '')
        lines = [L['t'] for f in files.values() for L in f['lines']]
        meta.update(title='The whole stack: %s' % ' > '.join('#%d' % p['number'] for p in whole['chapters']), baseRefName=whole['base'],
                    additions=lines.count('add'), deletions=lines.count('del'), changedFiles=len(files),
                    body='\n'.join('#%d %s' % (p['number'], p['title']) for p in whole['chapters']))
    else:
        files, order = parse_diff(sh(['gh', 'pr', 'diff', str(pr), *R]))
    if not files:
        raise B.Refused('There is no diff to walk into. GitHub refuses very large ones.')

    # terrain the DM is allowed to know: scars, CI, threads, commit sequence
    hist = {p: history(worktree, p, meta['baseRefName'], below) for p in order}
    rooms = [{'f': p, 'short': p.split('/')[-1], 'n': 0, 'commits': hist[p]['commits'],
              'adds': sum(1 for L in files[p]['lines'] if L['t'] == 'add'),
              'dels': sum(1 for L in files[p]['lines'] if L['t'] == 'del')} for p in order]
    rooms.sort(key=lambda r: -(r['adds'] + r['dels']))

    st = B.blank({'number': meta['number'], 'title': meta['title'],
                  'author': meta['author']['login'], 'sha': meta['headRefOid'][:9], 'head': meta['headRefOid'],
                  'adds': meta['additions'], 'dels': meta['deletions'],
                  'nfiles': meta['changedFiles'], 'base': meta['baseRefName'],
                  'repo': repo})
    st.update(files=files, rooms=rooms, party=[dict(P.HAND)], runs=runs(worktree),
              stage='tavern', place=P.place(rooms))
    st['tavern'] = {'classes': P.CLASSES, 'means': P.MEANS, 'max': P.MAX_PARTY,
                    'suggest': P.suggest(rooms, files, hist), 'pools': {}, 'intros': {},
                    'ci': 'nothing', 'threads': None}

    brief = []
    say = brief.append
    say('cave built: %d rooms, no monsters yet, head %s' % (len(rooms), st['pr']['sha']))
    if len(rooms) != meta['changedFiles']:
        say('WARNING: the PR changes %d files but the diff only shows %d. '
              'Say so in the review.' % (meta['changedFiles'], len(rooms)))
    say('\n=== TERRAIN BRIEFING (facts only — do NOT review the code) ===')
    say('PR #%(number)s  %(title)s  by %(author)s  +%(adds)s/-%(dels)s' % st['pr'])
    say('PLACE: %s (%d files, %d lines without lockfiles and generated code)' % (
        st['place']['n'], st['place']['files'], st['place']['lines']))
    say('\nTHE AUTHOR SAYS:\n' + ((meta.get('body') or '').strip()[:6000] or '(no description)'))
    say('\nWHO THE GROUND SUITS, from paths and history:')
    for x in st['tavern']['suggest']:
        say('  %-10s %s' % (x['id'], x['why']))
    say('\nROOMS by size:')
    for r in rooms:
        h = hist[r['f']]
        say('  %-44s +%-5d -%-4d  %d commits / %d authors' % (r['short'], r['adds'], r['dels'], h['commits'], h['authors']))
        for f in h['fixes'][:2]:
            say('      scar: %s' % f)
    say('\nCOMMIT SEQUENCE:')
    for c in meta['commits']:
        say('  %s %s' % (c['oid'][:9], c['messageHeadline']))
    say('\nCI:')
    checks = sh(['gh', 'pr', 'checks', str(pr), *R]).strip()
    if checks:
        states = [l.split('\t')[1] for l in checks.split('\n') if l.count('\t')]
        bad = sum(1 for x in states if x == 'fail')
        st['tavern']['ci'] = ('%d failing' % bad if bad else 'still running'
                              if 'pending' in states else 'all green')
    for line in (checks or 'no checks reported').split('\n'):
        say('  ' + ' '.join(line.split('\t')[:2]))

    owner, name = repo.split('/')
    threads = sh(['gh', 'api', 'graphql', '-f', 'query='
                  '{repository(owner:"%s",name:"%s"){pullRequest(number:%d){reviewThreads(first:100)'
                  '{totalCount nodes{isResolved path line comments(first:1){nodes{author{login} body}}}}}}}'
                  % (owner, name, pr)])
    try:
        rt = json.loads(threads)['data']['repository']['pullRequest']['reviewThreads']
    except (ValueError, KeyError, TypeError):
        say('\nREVIEW THREADS: could not be read')
        return st, '\n'.join(brief)
    ns = rt['nodes']
    st['tavern']['threads'] = sum(1 for n in ns if not n['isResolved'])
    say('\nREVIEW THREADS: %d (%d unresolved in the first %d)' % (
        rt['totalCount'], sum(1 for n in ns if not n['isResolved']), len(ns)))
    for n in ns:
        c = n['comments']['nodes']
        if c:
            say('  [%s] %s:%s  %s — %s' % (
                'res' if n['isResolved'] else 'open', n['path'], n['line'],
                (c[0]['author'] or {}).get('login', '?'), ' '.join(c[0]['body'].split())[:90]))

    return st, '\n'.join(brief)
