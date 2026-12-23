"""The Delve — sessions: start one, come back to it, finish it, throw it away.

    python delve.py new 4671 --clone D:/code/app      # a PR number or its URL
    python delve.py list
    python delve.py check                             # finished ones: did the PR move, was anything fixed
    python delve.py resume 4671                       # and print where we left off
    python delve.py resume 4671 --reopen              # keep playing a finished one
    python delve.py campaign 3280 --clone D:/repo     # the whole stack that PR is in, as one adventure
    python delve.py next                              # its next chapter; --skip leaves one out
    python delve.py heroes                            # what everyone has earned so far
    python delve.py finish 4671                       # save the review as markdown
    python delve.py finish 4671 --post COMMENT        # ...and post it to the PR
    python delve.py remove 4671
    python delve.py stop                              # close the table server

Everything about a delve lives in one folder, <home>/<owner>-<repo>-<pr>/, plus
a git worktree beside the user's clone. Home is ~/.snarkgirl/delves, or
DELVE_HOME. Saved reviews go to <home>/reviews and outlive the delve.
"""
import argparse, json, os, re, shutil, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import board as B

PORT = int(os.environ.get('DELVE_PORT', '8744'))
BASE = 'http://127.0.0.1:%d' % PORT


def home():
    return os.path.abspath(os.environ.get('DELVE_HOME')
                           or os.path.join(os.path.expanduser('~'), '.snarkgirl', 'delves'))


def folder(sid):
    return os.path.join(home(), sid)


def board_path(sid):
    return os.path.join(folder(sid), 'board.json')


def ids():
    if not os.path.isdir(home()):
        return []
    return sorted(d for d in os.listdir(home()) if os.path.exists(board_path(d)))


def find(ref=None):
    """A session by id or PR number. With no ref, the only unfinished one."""
    every = ids()
    if ref is None:
        hits = [s for s in every if B.load(board_path(s))['status'] == 'open']
        what = 'Say which delve'
    else:
        ref = str(ref).lstrip('#').lower()
        hits = [s for s in every if s == ref] or [s for s in every if s.endswith('-' + ref)]
        what = 'No single delve matches "%s"' % ref
    if len(hits) != 1:
        raise B.Refused('%s. There %s: %s.' % (what, 'is' if len(every) == 1 else 'are',
                                               ', '.join(every) or 'none yet'))
    return hits[0]


def summary(sid):
    st = B.load(board_path(sid))
    count = lambda s: sum(1 for m in st['monsters'] if m['st'] == s)
    return {'id': sid, 'pr': {k: st['pr'].get(k) for k in ('number', 'title', 'repo', 'sha')},
            'visit': (st['visit'] or {}).get('n', 1), 'status': st['status'], 'stage': st['stage'], 'place': st['place'], 'round': st['round'], 'turn': st['turn'],
            'standing': len(B.live_monsters(st)), 'slain': count('slain'), 'fled': count('fled'),
            'rooms': len(st['rooms']), 'unexplored': len(B.unexplored(st)),
            'at': st.get('at', 0), 'ending': st['ending'], 'url': '%s/d/%s/' % (BASE, sid)}


def summaries():
    return sorted((summary(s) for s in ids()), key=lambda s: -s['at'])


# ---------------------------------------------------------------- git and gh
def run(*cmd, cwd=None):
    if cmd[0] == 'git':                # our worktrees never check submodules out, so git must not go looking for them
        cmd = ('git', '-c', 'submodule.recurse=false', *cmd[1:])
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
    except OSError as e:
        raise B.Refused('Could not run %s: %s' % (cmd[0], e))
    if r.returncode:
        raise B.Refused('%s failed: %s' % (' '.join(c for c in cmd if c not in ('-c', 'submodule.recurse=false'))[:80], (r.stderr or r.stdout).strip()[-400:]))
    return r.stdout.strip()


def ref_name(number):
    return 'refs/snarkdelve/pr%s' % number


def new(pr, clone, below=None, whole=None):
    import cave
    m = re.search(r'(?:/pull/|^#?)(\d+)', str(pr))
    if not m:
        raise B.Refused('"%s" is not a PR number or a PR URL.' % pr)
    number = int(m.group(1))
    clone = os.path.abspath(run('git', 'rev-parse', '--show-toplevel', cwd=clone))
    repo = json.loads(run('gh', 'repo', 'view', '--json', 'nameWithOwner', cwd=clone))['nameWithOwner']
    url = re.search(r'github\.com/([^/]+/[^/]+)/pull/', str(pr))
    if url and url.group(1).lower() != repo.lower():
        raise B.Refused('That PR is in %s, but %s is a clone of %s.' % (url.group(1), clone, repo))
    label = '%d-stack' % number if whole else str(number)       # the finale sits next to the top PR's own delve
    sid = ('%s-%s' % (repo.replace('/', '-'), label)).lower()
    if os.path.exists(board_path(sid)):
        old = B.load(board_path(sid))
        if old['status'] != 'finished' or whole:
            raise B.Refused('There is already a delve for #%d, and it is not finished. Resume it, or remove it first.' % number)
        import visits
        return visits.again(sid, old)
    tree = '%s-delve-%s' % (clone, label)
    if os.path.exists(tree):
        raise B.Refused('%s already exists and is not mine to reuse.' % tree)

    run('git', 'fetch', 'origin', '+pull/%d/head:%s' % (number, ref_name(label)), cwd=clone)
    run('git', 'worktree', 'add', '--detach', tree, ref_name(label), cwd=clone)
    try:
        st, brief = cave.build(number, repo, tree, below, whole)
        st['pr'].update(clone=clone, worktree=tree, ref=label, finale=bool(whole))
        import chests
        chests.bring_commits(st)
        os.makedirs(folder(sid), exist_ok=True)
        with open(os.path.join(folder(sid), 'terrain.txt'), 'w', encoding='utf-8') as fh:
            fh.write(brief)
        B.save(board_path(sid), st)
    except BaseException:
        drop_tree(clone, tree, label, force=True)       # do not leave half a delve behind
        raise
    return sid, brief


def drop_lab(clone, lab):
    """Only ever a throwaway copy, so it goes even if a test left its git broken. See lab.py."""
    if os.path.isdir(lab):
        try:
            run('git', 'worktree', 'remove', '--force', lab, cwd=clone)
        except B.Refused:
            if not lab.endswith('-lab'):
                raise
            B._retry(lambda: shutil.rmtree(lab, onerror=_writable))
    run('git', 'worktree', 'prune', cwd=clone)


def _writable(fn, path, _):
    os.chmod(path, 0o700)
    fn(path)


def drop_tree(clone, tree, number, force=False):
    drop_lab(clone, tree + '-lab')
    if os.path.isdir(tree):
        run('git', 'worktree', 'remove', *(['--force'] if force else []), tree, cwd=clone)
    run('git', 'worktree', 'prune', cwd=clone)
    run('git', 'update-ref', '-d', ref_name(number), cwd=clone)


def restore_tree(st):
    """The worktree can vanish between sessions. The ref keeps its commit alive."""
    pr = st['pr']
    if os.path.isdir(pr['worktree']):
        return False
    run('git', 'worktree', 'prune', cwd=pr['clone'])
    run('git', 'worktree', 'add', '--detach', pr['worktree'], pr['head'], cwd=pr['clone'])
    return True


def moved(st):
    """What happened to the PR while nobody was playing, or None."""
    pr = st['pr']
    try:
        now = json.loads(run('gh', 'pr', 'view', str(pr['number']), '--repo', pr['repo'],
                             '--json', 'headRefOid,state'))
    except (B.Refused, ValueError):
        return 'Could not reach GitHub to check whether the PR has moved.'
    out = []
    if now['state'] != 'OPEN':
        out.append('The PR is %s now.' % now['state'].lower())
    if now['headRefOid'] != pr['head']:
        out.append('The PR has new commits (%s, this delve is on %s). Findings here are about '
                   'the older code.' % (now['headRefOid'][:9], pr['sha']))
    return ' '.join(out) or None


def reopen(sid):
    with B.transaction(board_path(sid)) as st:
        st['status'] = 'open'


def remove(sid, force=False):
    """Delete the session, its worktree and its ref. Saved reviews stay."""
    st = B.load(board_path(sid))
    pr = st['pr']
    if st['status'] == 'open' and st['monsters'] and not force:
        raise B.Refused('%s is unfinished: %d standing, %d slain. Finish it first, or remove it '
                        'with --force to lose them.' % (sid, len(B.live_monsters(st)),
                        sum(1 for m in st['monsters'] if m['st'] == 'slain')))
    import jobs
    going = [r for r in jobs.every(sid) if r['state'] == 'running']
    if going and not force:
        raise B.Refused('Something is still running for %s: %s' % (sid, '; '.join(r['kind'] for r in going)))
    for r in going:
        jobs.stop(r)
    if os.path.isdir(pr['clone']):
        drop_tree(pr['clone'], pr['worktree'], pr.get('ref', pr['number']), force)
    B._retry(lambda: shutil.rmtree(folder(sid)))


# ---------------------------------------------------------------- the server
def stamp():
    """Changes when the skill is updated, so an old server is never reused."""
    return max(os.stat(os.path.join(HERE, f)).st_mtime_ns for f in os.listdir(HERE) if f.endswith('.py'))


def health():
    """Our server's vitals, or None. Something else may be living on this port."""
    try:
        with urllib.request.urlopen(BASE + '/health', timeout=2) as r:
            h = json.load(r)
            return h if isinstance(h, dict) and h.get('app') == 'delve' else None
    except (OSError, ValueError):
        return None


def stop():
    if not health():
        return False
    urllib.request.urlopen(urllib.request.Request(BASE + '/stop', b'{}'), timeout=5).read()
    for _ in range(50):
        if not health():
            return True
        time.sleep(0.1)
    raise B.Refused('The table server would not stop.')


def serve():
    """Make sure one current table server is up, and leave it running."""
    h = health()
    if h and h.get('stamp') == stamp() and h.get('home') == home():
        return
    if h:
        stop()
    os.makedirs(home(), exist_ok=True)
    kw = ({'creationflags': subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
          if os.name == 'nt' else {'start_new_session': True})
    log = os.path.join(home(), 'table.log')
    # cwd: Windows locks the folder a process runs in, and in here that would block updating the plugin
    with open(log, 'w') as fh:
        p = subprocess.Popen([sys.executable, os.path.join(HERE, 'table.py')], stdin=subprocess.DEVNULL,
                             stdout=fh, stderr=fh, env=dict(os.environ, DELVE_HOME=home()), cwd=home(), **kw)
    for _ in range(100):
        if health():
            return
        if p.poll() is not None:
            break
        time.sleep(0.1)
    with open(log) as fh:
        raise B.Refused('The table server did not start. %s' % fh.read()[-400:].strip())


# ---------------------------------------------------------------- the command line
def ago(t):
    s = max(0, time.time() - t)
    for size, unit in ((86400, 'day'), (3600, 'hour'), (60, 'minute')):
        if s >= size:
            n = int(s // size)
            return '%d %s%s ago' % (n, unit, '' if n == 1 else 's')
    return 'just now'


def print_list():
    every = summaries()
    if not every:
        print('No delves yet.')
    for s in every:
        print('%-34s %-9s round %-3d %d standing, %d slain, %d/%d rooms   %s\n    %s' % (
            s['id'], s['status'], s['round'], s['standing'], s['slain'],
            s['rooms'] - s['unexplored'], s['rooms'], ago(s['at']), s['pr']['title']))
    print('\nlobby: %s/%s' % (BASE, '' if health() else '   (closed; `resume` opens it)'))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    n = sub.add_parser('new'); n.add_argument('pr'); n.add_argument('--clone', default='.')
    sub.add_parser('list')
    k = sub.add_parser('check', help='finished delves: has the PR moved since?'); k.add_argument('delve', nargs='?')
    sub.add_parser('heroes')
    c = sub.add_parser('campaign', help='a stack of PRs; shows it if there is one already')
    c.add_argument('pr', nargs='?'); c.add_argument('--clone', default='.')
    c.add_argument('--from', dest='lo', type=int, help='the first PR to include'); c.add_argument('--to', dest='hi', type=int, help='the last one')
    c.add_argument('--forget', action='store_true', help='drop the campaign; its delves stay')
    x = sub.add_parser('next', help='open the next chapter'); x.add_argument('campaign', nargs='?')
    x.add_argument('--skip', action='store_true', help='leave the current one out')
    r = sub.add_parser('resume'); r.add_argument('delve', nargs='?')
    r.add_argument('--reopen', action='store_true')
    f = sub.add_parser('finish'); f.add_argument('delve', nargs='?')
    f.add_argument('--post', choices=['COMMENT', 'REQUEST_CHANGES', 'APPROVE'])
    f.add_argument('--note', default='', help='your own words at the top of the review')
    d = sub.add_parser('remove'); d.add_argument('delve'); d.add_argument('--force', action='store_true')
    sub.add_parser('stop')
    a = ap.parse_args()
    try:
        if a.cmd == 'new':
            sid, brief = new(a.pr, a.clone)
            import keeper
            keeper.remember(sid)
            serve()
            print(brief)
            print('\nboard: %s/d/%s/' % (BASE, sid))
            try:
                import campaign
                pr = B.load(board_path(sid))['pr']
                more = campaign.stack(pr['repo'], pr['number'])
                if len(more) > 1:
                    print('NOTE: this PR is in a stack: %s. Offer the player a campaign.' % ' > '.join('#%d' % p['number'] for p in more))
            except B.Refused as e:
                if 'splits' in str(e):
                    print('NOTE: this PR is in a stack. Offer the player a campaign. %s' % e)
            except (ValueError, KeyError):
                pass
        elif a.cmd == 'campaign':
            import campaign
            number = int(a.pr.lstrip('#')) if a.pr and a.pr.lstrip('#').isdigit() else None
            if a.pr and number is None:
                raise B.Refused('"%s" is not a PR number.' % a.pr)
            old = [i for i in campaign.ids() if number in [p['number'] for p in campaign.load(i)['chapters']]] if number else []
            if a.forget or old or not number:
                got = campaign.find(number)
                if a.forget:
                    campaign.forget(got)
                    return print('%s is forgotten. Its delves are still here.' % got['id'])
            else:
                got = campaign.start(number, a.clone, a.lo, a.hi)
            campaign.tell(got)
            print('`delve.py next` opens the next chapter.' if campaign.current(got) else 'All done. %s' % campaign.write_up(got))
        elif a.cmd == 'next':
            import campaign
            sid, brief = campaign.go_on(campaign.find(a.campaign), a.skip)
            import keeper
            keeper.remember(sid)
            serve()
            print(brief or 'It is open already. `delve.py resume %s`' % sid)
            print('\nboard: %s/d/%s/' % (BASE, sid))
        elif a.cmd == 'check':
            import visits
            for sid in [find(a.delve)] if a.delve else ids():
                old = B.load(board_path(sid))
                if old['status'] == 'finished' and not old['pr'].get('finale'):
                    got = visits.look(old)
                    print('#%s %s\n    %s%s' % (old['pr']['number'], old['pr']['title'], visits.sentence(old, got),
                                               ' `delve.py new %s` goes back in.' % old['pr']['number'] if got and got['moved'] and got['state'] == 'OPEN' else ''))
                elif a.delve:
                    print('%s is not finished. %s' % (sid, moved(old) or 'Nothing new was pushed.'))
        elif a.cmd == 'list':
            print_list()
        elif a.cmd == 'heroes':
            import heroes
            import party
            known = heroes.everyone()
            for c in [party.HAND, *party.CLASSES]:
                if c['id'] in known:
                    h = known[c['id']]
                    print('%-14s level %d %-9s %d EXP, %d to go. %d delve%s' % (
                        c['n'], h['lv'], h['rank'], h['xp'], h['next'] - h['xp'], h['delves'], '' if h['delves'] == 1 else 's'))
            if not known:
                print('Nobody has finished a delve yet.')
        elif a.cmd == 'resume':
            import dm
            sid = find(a.delve)
            if a.reopen:
                reopen(sid)
            st = B.load(board_path(sid))
            if restore_tree(st):
                print('The worktree was gone, so I put it back at %s.' % st['pr']['sha'])
            news = moved(st)
            if news:
                print('NOTE: ' + news)
            if st['status'] == 'open' and not st['pr'].get('finale'):
                import cave
                import chests
                threads = chests.fetch(cave.sh, st['pr']['repo'], st['pr']['number'])
                with B.transaction(board_path(sid)) as st:
                    fresh = chests.sync(st, threads) if threads is not None else 0
                    chests.bring_commits(st)
                if fresh:
                    print('NOTE: %d unresolved review comment%s on the PR, now on the board as chests.' % (fresh, '' if fresh == 1 else 's'))
            import keeper
            keeper.remember(sid)
            serve()
            dm.show(st, sid)
            print('\nboard: %s/d/%s/' % (BASE, sid))
        elif a.cmd == 'finish':
            import ending
            sid = find(a.delve)
            st = B.load(board_path(sid))
            wrong = {i: d for i, d in ending.disputed(st).items() if i in ending.default_picks(st)}
            if a.post and wrong:
                raise B.Refused('Not posted. These still say what they said before somebody disputed them:\n%s\n'
                                '`dm.py amend` each one, or put on record why it stands.' % '\n'.join(
                                    '  [id %s] %s\n    %s' % (i, B.monster(st, i)['name'], '\n    '.join(d)) for i, d in wrong.items()))
            done = ending.finish(sid, note=a.note, post=a.post)
            print('saved:  %s' % done['md'])
            if done.get('url'):
                print('posted: %s' % done['url'])
            for who, x in done.get('xp', {}).items():
                print('%-10s +%d EXP%s' % (who, x['got'], ', now level %d' % x['lv'] if x['lv'] > x['was'] else ''))
        elif a.cmd == 'remove':
            sid = find(a.delve)
            remove(sid, a.force)
            print('%s is gone. Saved reviews are still in %s.' % (sid, os.path.join(home(), 'reviews')))
        elif a.cmd == 'stop':
            print('table closed.' if stop() else 'no table was open.')
    except B.Refused as e:
        sys.exit('REFUSED: %s' % e)


if __name__ == '__main__':
    main()
