"""The Delve — the lab: somewhere to find out instead of arguing.

    python lab.py -s 4570 probe                    # what this machine and repo can test with
    python lab.py -s 4570 open                     # a throwaway copy of the PR
    python lab.py -s 4570 open --merged            # ...with the base branch merged in
    python lab.py -s 4570 open --at 1a2b3c4        # ...or as it was at some other commit
    python lab.py -s 4570 run --monster 6 -- npm test
    python lab.py -s 4570 close                    # throw it away
    python lab.py -s 4570 remember --need "VPN=db.internal:5432" --start "..." --url "..."

Tests build, install and write files, so they get their own worktree,
<clone>-delve-<pr>-lab. The user's clone is never touched, and the party can
keep reading the PR while something is running.

`run` is for the test the Hand asked for. It waits and prints the output, but the
test does not depend on it: it is a job (jobs.py), so if the terminal goes away it
finishes anyway, and `dm.py show` tells whoever comes next where the result is.

Nothing here knows about one particular project. probe() reports what it finds;
what a repo needs beyond that (a VPN, a container, how to start it) is written
down once with `remember`, per repo, in <home>/setup/. Never put a secret there:
name the variable or the login, not its value.
"""
import argparse, json, os, re, shutil, socket, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import board as B
import delve
import jobs

TOOLS = ['git', 'gh', 'dotnet', 'node', 'npm', 'pnpm', 'yarn', 'python', 'uv', 'go', 'cargo', 'java', 'mvn', 'gradle',
         'ruby', 'php', 'docker', 'make', 'adb', 'xcodebuild']
LOOKS_LIKE = [      # (tracked file, what it tells you)
    (r'(^|/)playwright\.config\.', 'Playwright tests'), (r'(^|/)cypress\.config\.', 'Cypress tests'),
    (r'E2E.*\.csproj$', '.NET end-to-end tests'), (r'Tests?\b.*\.csproj$', '.NET tests'),
    (r'(^|/)(vitest|jest)\.config\.', 'JavaScript tests'), (r'(^|/)(pytest\.ini|conftest\.py)$', 'Python tests'),
    (r'_test\.go$', 'Go tests'), (r'(^|/)Cargo\.toml$', 'Rust tests (cargo test)'),
    (r'(^|/)(docker-)?compose[^/]*\.ya?ml$', 'containers it can start'), (r'launchSettings\.json$', '.NET app that can run locally'),
    (r'(^|/)\.env\.(example|sample|template)$', 'the settings it expects'), (r'(^|/)package\.json$', 'npm scripts'),
]


def path(st):
    return st['pr']['worktree'] + '-lab'


def setup_file(repo):
    return os.path.join(delve.home(), 'setup', repo.replace('/', '-').lower() + '.json')


def setup(repo):
    try:
        with open(setup_file(repo), encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def remember(repo, need=(), start=None, url=None, note=None):
    s = setup(repo)
    for n in need:
        name, _, check = n.partition('=')
        if not re.fullmatch(r'[^\s:/]+:\d+', check):
            raise B.Refused('Write a need as name=host:port, something only reachable when it is on. Got "%s".' % n)
        s['needs'] = [x for x in s.get('needs', []) if x['name'] != name] + [{'name': name, 'check': check}]
    for k, v in (('start', start), ('url', url), ('note', note)):
        if v:
            s[k] = v
    os.makedirs(os.path.dirname(setup_file(repo)), exist_ok=True)
    with open(setup_file(repo), 'w', encoding='utf-8') as fh:
        json.dump(s, fh, indent=2)
    return s


def reachable(check, timeout=3):
    host, port = check.rsplit(':', 1)
    try:
        socket.create_connection((host, int(port)), timeout).close()
        return True
    except OSError:
        return False


def browsers():
    """Can this machine drive a browser from a script? [how, ...]"""
    out, ask = [], lambda *c: subprocess.run(c, capture_output=True, text=True, timeout=60)
    launch = ("from playwright.sync_api import sync_playwright as s\nwith s() as p:\n"
              " for how in ({}, {'channel':'chrome'}, {'channel':'msedge'}):\n"
              "  try: b=p.chromium.launch(**how); print(how.get('channel','chromium')); b.close(); break\n"
              "  except Exception: pass")
    try:
        r = ask(sys.executable, '-c', launch)
        if r.stdout.strip():
            out.append('Playwright for Python, with %s' % r.stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        pass
    npx = shutil.which('npx')
    if npx:
        try:
            if ask(npx, '--no-install', 'playwright', '--version').returncode == 0:
                out.append('Playwright for Node')
        except (OSError, subprocess.TimeoutExpired):
            pass
    return out


def probe(st):
    tree, repo, L = st['pr']['worktree'], st['pr']['repo'], []
    L.append('TOOLS: ' + ', '.join(t for t in TOOLS if shutil.which(t)))
    b = browsers()
    L.append('BROWSER: ' + ('; '.join(b) or 'nothing scriptable found. A browser tool of your own (Playwright MCP) counts too.'))
    if shutil.which('docker'):
        up = subprocess.run(['docker', 'info'], capture_output=True).returncode == 0
        L.append('DOCKER: ' + ('running' if up else 'installed, but not running'))
    names = delve.run('git', 'ls-files', cwd=tree).split('\n')
    L.append('IN THE REPO:')
    for rx, what in LOOKS_LIKE:
        hits = [n for n in names if re.search(rx, n)]
        if hits:
            hits.sort(key=lambda n: (n.count('/'), n))
            L.append('  %s: %s%s' % (what, ', '.join(hits[:3]), ' and %d more' % (len(hits) - 3) if len(hits) > 3 else ''))
    s = setup(repo)
    L.append('REMEMBERED ABOUT %s:%s' % (repo, '' if s else ' nothing yet. `remember` what you learn.'))
    for k in ('start', 'url', 'note'):
        if s.get(k):
            L.append('  %s: %s' % (k, s[k]))
    for n in s.get('needs', []):
        L.append('  needs %s: %s' % (n['name'], 'ON' if reachable(n['check']) else 'NOT REACHABLE (%s)' % n['check']))
    lab = path(st)
    L.append('LAB: ' + (lab if os.path.isdir(lab) else 'closed'))
    return '\n'.join(L)


NO_RECURSE = {'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'submodule.recurse', 'GIT_CONFIG_VALUE_0': 'false'}


def test(st, sid, mid, argv, limit=30):
    """Start the test the Hand asked for. It belongs to the delve from here on."""
    m = B.need_monster(st, mid)
    if not B.testing(st, m):
        raise B.Refused('The Hand did not ask for %s to be tested.' % m['name'])
    if not os.path.isdir(path(st)):
        raise B.Refused('Open the lab first.')
    if not argv:
        raise B.Refused('Say what to run, after --.')
    if jobs.running(jobs.last(sid, 'test', monster=m['id'])):
        raise B.Refused('A test of %s is already going.' % m['name'])
    # a git command inside the test must not wander into submodules the lab never checked out
    rec = jobs.start(sid, 'test', [shutil.which(argv[0]) or argv[0], *argv[1:]], path(st), env=dict(os.environ, **NO_RECURSE),
                     limit=limit * 60, monster=m['id'], round=st['round'])
    with B.transaction(delve.board_path(sid)) as st:
        o = B.testing(st, B.monster(st, mid))
        if o:
            o.pop('parked', None)
    return rec


def open_lab(st, merged=False, at=None):
    """A fresh copy at the PR head, or at another commit. Returns what happened, conflicts included."""
    pr, lab = st['pr'], path(st)
    close_lab(st)
    delve.run('git', 'worktree', 'add', '--detach', lab, at or pr['head'], cwd=pr['clone'])
    if not merged:
        return 'lab open at %s: %s' % (at or 'the PR head', lab)
    delve.run('git', 'fetch', 'origin', pr['base'], cwd=pr['clone'])
    base = delve.run('git', 'rev-parse', 'FETCH_HEAD', cwd=pr['clone'])      # each worktree has its own FETCH_HEAD
    r = subprocess.run(['git', '-c', 'user.name=delve', '-c', 'user.email=delve@localhost', '-c', 'commit.gpgsign=false', '-c', 'submodule.recurse=false',
                        'merge', '--no-edit', '--no-verify', base], cwd=lab, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if r.returncode == 0:
        return 'lab open with %s merged in: %s' % (pr['base'], lab)
    bad = delve.run('git', 'diff', '--name-only', '--diff-filter=U', cwd=lab)
    if not bad:
        raise B.Refused('Could not merge %s: %s' % (pr['base'], (r.stderr or r.stdout).strip()[-400:]))
    return ('lab open with %s merged in, WITH CONFLICTS: %s\n%s\nThese need a choice before anything that uses them will '
            'build. Say in the result how you resolved them.' % (pr['base'], lab, bad))


def close_lab(st):
    delve.drop_lab(st['pr']['clone'], path(st))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser()
    ap.add_argument('-s', '--session')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('probe')
    o = sub.add_parser('open'); o.add_argument('--merged', action='store_true')
    o.add_argument('--at', metavar='COMMIT', help='the code as it was there, such as before the PR')
    t = sub.add_parser('run', help='the test the Hand asked for')
    t.add_argument('--monster', required=True); t.add_argument('--minutes', type=float, default=30)
    t.add_argument('argv', nargs=argparse.REMAINDER, metavar='-- command')
    sub.add_parser('close')
    r = sub.add_parser('remember')
    r.add_argument('--need', action='append', default=[], metavar='NAME=HOST:PORT')
    r.add_argument('--start'); r.add_argument('--url'); r.add_argument('--note')
    a = ap.parse_args()
    try:
        sid = delve.find(a.session)
        st = B.load(delve.board_path(sid))
        if a.cmd in ('open', 'close') and any(r['kind'] == 'test' for r in jobs.busy(sid)):
            raise B.Refused('A test is still running in the lab. `dm.py show` says which.')
        if a.cmd == 'probe':
            print(probe(st))
        elif a.cmd == 'open':
            if a.merged and a.at:
                raise B.Refused('Either --merged or --at.')
            print(open_lab(st, a.merged, a.at))
        elif a.cmd == 'run':
            r = jobs.wait([test(st, sid, a.monster, a.argv[1:] if a.argv[:1] == ['--'] else a.argv, a.minutes)])[0]
            print(jobs.output(r))
            print(jobs.describe(r) + '\nNow record it: dm.py tested %s real|false|unclear --out "%s" ...' % (a.monster, r['out'].replace('\\', '/')))
        elif a.cmd == 'close':
            close_lab(st)
            print('lab closed.')
        else:
            print(json.dumps(remember(st['pr']['repo'], a.need, a.start, a.url, a.note), indent=2))
    except B.Refused as e:
        sys.exit('REFUSED: %s' % e)


if __name__ == '__main__':
    main()
