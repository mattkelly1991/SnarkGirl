"""The Delve — the table server. One process, every session.

  GET  /                      the lobby: every delve, resume or remove
  GET  /sessions              the same, as JSON
  POST /remove                {id} throw a delve away
  POST /reopen                {id} keep playing a finished one
  GET  /health   POST /stop   used by delve.py

  GET  /d/<id>/               the board
  GET  /d/<id>/state          the whole board
  GET  /d/<id>/events?since=N LONG POLL: until version > N
  POST /d/<id>/act            one Hand action, through board.py's rules
  GET  /d/<id>/inbox?since=N  LONG POLL for SnarkGirl: until action id > N exists
  POST /d/<id>/preview        {picks, note, event} what finishing would produce
  POST /d/<id>/finish         {picks, note, post} the ending

Nothing about a delve lives in this process, so it can be killed and restarted
without losing anything. Start it with `delve.py`, which knows if it is current.
"""
import json, os, sys, threading, time, http.server, socketserver
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B
import delve
import ending

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = delve.PORT
STAMP = delve.stamp()
PAGE_FILES = ('board.js', 'tavern.js', 'tavern.css')
TYPES = {'.css': 'text/css; charset=utf-8', '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8'}
POLL_TIMEOUT = 25                # seconds before a long poll returns empty-handed
HEARD = {}                       # session id -> when SnarkGirl was last on the line


def wait_for(path, probe):
    """Hold a long poll open until probe(board) is truthy, or give up.

    dm.py writes from its own process, so the file's mtime is the only signal
    every writer shares. The stat comes before the read: a write landing between
    them looks new again next time, instead of being missed.
    """
    deadline, last = time.time() + POLL_TIMEOUT, None
    while True:
        m = os.stat(path).st_mtime_ns
        if m != last:
            last = m
            got = probe(B.load(path))
            if got:
                return got
        if time.time() >= deadline:
            return None
        time.sleep(0.1)


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, body, ctype, code=200):
        try:
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            # the board is edited live - never let a browser cache any of it
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            pass                           # the tab went away mid-poll; fine

    def _json(self, obj, code=200):
        self._send(json.dumps(obj).encode('utf-8'), 'application/json', code)

    def _file(self, name):
        with open(os.path.join(HERE, name), 'rb') as fh:
            self._send(fh.read(), TYPES[os.path.splitext(name)[1]])

    def _local(self):
        """Only our own pages may talk to the table.

        Any website can aim a request at localhost, `run` ends in a shell and
        `finish` posts to GitHub. The Host check stops DNS rebinding; the Origin
        check stops cross-site posts. No Origin means a local tool like dm.py.
        """
        ok = ('127.0.0.1:%d' % PORT, 'localhost:%d' % PORT)
        origin = self.headers.get('Origin')
        return self.headers.get('Host') in ok and \
            (origin is None or origin in ['http://' + h for h in ok])

    def _route(self):
        """(session id or None, the rest of the path, query)"""
        u = urlparse(self.path)
        bits = u.path.split('/', 3)
        if bits[1] == 'd' and len(bits) == 4:
            return bits[2], bits[3], parse_qs(u.query)
        return None, u.path, parse_qs(u.query)

    def _board(self, sid, st):
        """The board plus one live fact: is SnarkGirl actually at the table?"""
        quiet = time.time() - HEARD.get(sid, 0)
        return dict(st, listening=quiet < 5, quiet=quiet)

    # ------------------------------------------------------------- GET
    def do_GET(self):
        if not self._local():
            return self._json({'error': 'not from here'}, 403)
        sid, path, q = self._route()
        if sid is None:
            if path == '/':
                return self._file('lobby.html')
            if path == '/sessions':
                return self._json(delve.summaries())
            if path == '/health':
                return self._json({'app': 'delve', 'stamp': STAMP, 'home': delve.home()})
            return self._json({'error': 'no such page'}, 404)

        if path in PAGE_FILES:
            return self._file(path)
        if sid not in delve.ids():
            return self._json({'error': 'no such delve'}, 404)
        if path == '':
            return self._file('board.html')
        file = delve.board_path(sid)
        try:
            since = int((q.get('since') or ['-1'])[0])
        except ValueError:
            return self._json({'error': 'since must be a number'}, 400)

        try:
            if path == 'state':
                return self._json(self._board(sid, B.load(file)))
            if path == 'events':
                st = wait_for(file, lambda st: st['version'] > since and st)
                return self._json(self._board(sid, st or {'version': since, 'idle': True}))
            if path == 'inbox':
                def new(st):
                    return [a for a in st['actions'] if a['id'] > since]
                stop = threading.Event()

                def on_the_line():
                    while not stop.is_set():
                        HEARD[sid] = time.time()
                        stop.wait(1)
                threading.Thread(target=on_the_line, daemon=True).start()
                try:
                    acts = wait_for(file, new) or []
                finally:
                    stop.set()
                return self._json({'actions': acts, 'n': acts[-1]['id'] if acts else since})
        except FileNotFoundError:
            return self._json({'error': 'this delve was removed'}, 404)
        return self._json({'error': 'no such page'}, 404)

    # ------------------------------------------------------------- POST
    def do_POST(self):
        if not self._local():
            return self._json({'error': 'not from here'}, 403)
        try:
            msg = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
        except ValueError:
            msg = None
        if not isinstance(msg, dict):
            return self._json({'error': 'bad json'}, 400)
        sid, path, _ = self._route()
        try:
            if path == '/stop':
                self._json({'ok': True})
                return threading.Thread(target=self.server.shutdown, daemon=True).start()
            if path in ('/remove', '/reopen'):
                sid = msg.get('id')
            if sid not in delve.ids():
                return self._json({'error': 'no such delve'}, 404)
            if path == '/remove':
                delve.remove(sid, force=bool(msg.get('force')))
                return self._json({'ok': True})
            if path == '/reopen':
                delve.reopen(sid)
                return self._json({'ok': True})
            file = delve.board_path(sid)
            if path == 'act':
                with B.transaction(file) as st:
                    B.apply(st, msg)
                return self._json({'ok': True, 'board': self._board(sid, st)})
            if path == 'preview':
                st = B.load(file)
                return self._json({
                    'md': ending.report(st, msg.get('note', '')),
                    'review': ending.review(st, msg.get('picks'), msg.get('note', ''),
                                            msg.get('event') or 'COMMENT'),
                    'picks': ending.default_picks(st)})
            if path == 'finish':
                done = ending.finish(sid, msg.get('picks'), msg.get('note', ''), msg.get('post'))
                return self._json({'ok': True, 'ending': done,
                                   'board': self._board(sid, B.load(file))})
        except B.Refused as e:
            # a refusal is a legitimate answer, not a server error
            out = {'refused': str(e)}
            if path in ('act', 'finish'):
                out['board'] = self._board(sid, B.load(delve.board_path(sid)))
            return self._json(out)
        return self._json({'error': 'no such endpoint'}, 404)


class Server(socketserver.ThreadingTCPServer):
    # on Windows this flag lets a SECOND server share the port and split traffic
    allow_reuse_address = os.name != 'nt'
    daemon_threads = True


if __name__ == '__main__':
    try:
        srv = Server(('127.0.0.1', PORT), H)
    except OSError as e:
        sys.exit('port %d is taken (%s). Set DELVE_PORT to use another.' % (PORT, e))
    with srv:
        srv.serve_forever()
