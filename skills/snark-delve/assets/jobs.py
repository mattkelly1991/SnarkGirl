"""The Delve — work that outlives whoever started it.

A test, a teammate's turn and a called-back SnarkGirl can all take minutes, and
terminals close. So each one is a job: a small runner process that nobody's
terminal owns, and a record in <delve>/jobs/ saying what it is, where its output
goes and how it ended. Whoever is at the table next can read the record.

The runner holds an OS lock while it works. The lock goes when the runner does,
however it ends, so "is it still going" never depends on a process id that
something else may have been given since.
"""
import glob, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import board as B
import delve

STARTING = 20                    # seconds a new runner gets to take its lock
QUIET = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


# ---------------------------------------------------------------- records
def folder(sid):
    d = os.path.join(delve.folder(sid), 'jobs')
    os.makedirs(d, exist_ok=True)
    return d


def _read(path):
    def read():
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    return B._retry(read)


def _write(rec):
    tmp = '%s.%d.tmp' % (rec['path'], os.getpid())
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(rec, fh)
    B._retry(lambda: os.replace(tmp, rec['path']))


def every(sid, kind=None):
    """Oldest first, each with its state settled."""
    if not os.path.isdir(os.path.join(delve.folder(sid), 'jobs')):
        return []
    recs = [settle(_read(p)) for p in glob.glob(os.path.join(glob.escape(folder(sid)), '*.json'))]
    return sorted((r for r in recs if kind in (None, r['kind'])), key=lambda r: r['id'])


def told(rec):
    """Its report has been handed over. Only for one that has ended: until then the runner owns the record."""
    rec['told'] = True
    _write(rec)


def last(sid, kind, **match):
    hits = [r for r in every(sid, kind) if all(str(r.get(k)) == str(v) for k, v in match.items())]
    return hits[-1] if hits else None


def settle(rec):
    """running, done, stopped, late, failed, or lost: gone without saying how it ended."""
    if rec['state'] != 'running' or _held(rec['path']):
        return rec
    rec = _read(rec['path'])           # it may have finished between the two looks
    if rec['state'] == 'running' and time.time() - rec['at'] > STARTING:
        rec['state'] = 'lost'
    return rec


def _held(path):
    try:
        with B._file_lock(path, timeout=0):
            return False
    except TimeoutError:
        return True


def running(rec):
    return bool(rec) and settle(rec)['state'] == 'running'


def output(rec):
    try:
        with open(rec['out'], encoding='utf-8', errors='replace') as fh:
            return fh.read()
    except OSError:
        return ''


# ---------------------------------------------------------------- start, wait, stop
def _spawn(argv, env=None):
    """A process that is nobody's child for long, and holds none of our pipes."""
    kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
              cwd=delve.home())        # never the plugin's folder: Windows could not update it
    if os.name != 'nt':
        return subprocess.Popen(argv, start_new_session=True, **kw)
    flags = QUIET | subprocess.CREATE_NEW_PROCESS_GROUP
    try:                               # a terminal may kill everything in its job object when it closes
        return subprocess.Popen(argv, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kw)
    except OSError:
        return subprocess.Popen(argv, creationflags=flags, **kw)


def start(sid, kind, argv, cwd, env=None, stdin='', limit=None, out=None, **what):
    """Run argv on its own. The environment is inherited, never written down."""
    with B._file_lock(os.path.join(folder(sid), 'ids')):
        n = 1 + max([int(os.path.basename(p)[:-5]) for p in glob.glob(os.path.join(glob.escape(folder(sid)), '*.json'))] + [0])
        path = os.path.join(folder(sid), '%d.json' % n)
        rec = dict(what, id=n, kind=kind, argv=argv, cwd=cwd, stdin=stdin, limit=limit, state='running', exit=None,
                   at=time.time(), end=None, path=path, out=out or path[:-5] + '.txt')
        _write(rec)
    # started by a go-between that exits, so killing the terminal's process tree does not reach it
    _spawn([sys.executable, os.path.abspath(__file__), '_launch', path], env).wait(30)
    return rec


def wait(recs):
    while any(running(r) for r in recs):
        time.sleep(0.3)
    return [settle(_read(r['path'])) for r in recs]


def stop(rec, patience=20):
    """Ask the runner to stop its command, and wait until it has."""
    with open(rec['path'][:-5] + '.stop', 'w'):
        pass
    end = time.time() + patience
    while running(rec):
        if time.time() > end:
            raise B.Refused('Job %d would not stop.' % rec['id'])
        time.sleep(0.2)


def kill_tree(proc):
    if proc.poll() is None:
        if os.name == 'nt':              # a CLI is often a launcher; its children do the work
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)], capture_output=True, creationflags=QUIET)
        else:
            import signal
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        proc.wait()


def _run(path):
    with B._file_lock(path):
        rec = _read(path)
        try:
            with open(rec['out'], 'w', encoding='utf-8') as out:
                proc = subprocess.Popen(rec['argv'], cwd=rec['cwd'], stdout=out, stderr=subprocess.STDOUT,
                                        stdin=subprocess.PIPE, creationflags=QUIET,
                                        start_new_session=os.name != 'nt')
            try:
                proc.stdin.write(rec['stdin'].encode('utf-8'))
                proc.stdin.close()
            except OSError:
                pass                       # it ended without reading; its exit code says why
            state = 'done'
            while proc.poll() is None:
                if os.path.exists(path[:-5] + '.stop'):
                    state = 'stopped'
                elif rec['limit'] and time.time() - rec['at'] > rec['limit']:
                    state = 'late'
                if state != 'done':
                    kill_tree(proc)
                time.sleep(0.2)
            rec.update(state=state, exit=proc.returncode)
        except OSError as e:
            with open(rec['out'], 'a', encoding='utf-8') as out:
                out.write('could not start: %s\n' % e)
            rec['state'] = 'failed'
        rec['end'] = time.time()
        _write(rec)


# ---------------------------------------------------------------- what the table still has to hear
def busy(sid):
    return [r for r in every(sid) if r['kind'] in ('test', 'crew', 'foe') and r['state'] == 'running']


def unposted(st, sid):
    """The newest run of each test, and of each teammate this round, whose result is not on the board."""
    newest = {}
    for r in every(sid):
        if r['kind'] == 'test' or (r['kind'] == 'crew' and r['round'] == st['round']):
            newest[r['kind'], str(r.get('monster') or r.get('who'))] = r
    out = []
    for (kind, key), r in newest.items():
        if r['state'] == 'running':
            continue
        if kind == 'test':
            m = B.monster(st, key)
            heard = not m or any(t['at'] > r['at'] for t in m.get('tests', []))
        else:
            heard = any(e['who'] == key and e['at'] > (r['end'] or r['at']) and (e.get('kind') == 'turn' or e.get('stance'))
                        for e in st['log'])
        if not heard:
            out.append(r)
    return out


def describe(r):
    what = '%s [id %s]' % ('the test of' if r['kind'] == 'test' else 'the case for', r['monster']) if r['kind'] in ('test', 'foe') else "%s's report" % r.get('who')
    how = {'running': 'still going', 'done': 'finished' + (', exit %s' % r['exit'] if r['exit'] else ''), 'late': 'ran out of time',
           'stopped': 'was stopped', 'failed': 'could not start', 'lost': 'died without finishing'}[r['state']]
    return '%s: %s. %s' % (what, how, r['out'].replace('\\', '/'))


if __name__ == '__main__':
    if sys.argv[1] == '_launch':
        _spawn([sys.executable, os.path.abspath(__file__), '_run', sys.argv[2]])
    elif sys.argv[1] == '_run':
        _run(sys.argv[2])
