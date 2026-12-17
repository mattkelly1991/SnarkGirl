"""The Delve — the table server.

  GET  /                 -> board.html
  GET  /state            -> the whole board
  GET  /events?since=N   -> LONG POLL: blocks until version > N, then returns the board
  POST /act              -> apply one Hand action through board.py's rules, return the board
  GET  /inbox?since=N    -> LONG POLL for SnarkGirl: blocks until a new action lands

The browser holds a connection open on /events, so a change is visible the
moment it happens with no polling. SnarkGirl holds one open on /inbox, so she
is woken by the action itself rather than by tailing a file.

The board is the only source of truth. The page renders it and owns nothing.
"""
import json, os, sys, threading, time, http.server, socketserver
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, 'board.json')
PORT = int(os.environ.get('DELVE_PORT', '8744'))

BUMP = threading.Condition()     # fires on every mutation
ACTED = threading.Condition()    # fires when the Hand acts
ACTIONS = []                     # what the Hand has done, for SnarkGirl
POLL_TIMEOUT = 25                # seconds before a long poll returns empty-handed


def st():
    return B.load(BOARD)


def commit(state):
    B.save(BOARD, state)
    with BUMP:
        BUMP.notify_all()
    return state


def watch_board():
    """Any writer wakes the browser — dm.py, a hand edit, anything.

    The server does not own the only write path, so it cannot rely on being
    told. It watches the file instead, which means every mutation reaches the
    long poll regardless of who made it.
    """
    last = None
    while True:
        try:
            m = os.path.getmtime(BOARD) if os.path.exists(BOARD) else None
            if m != last:
                last = m
                with BUMP:
                    BUMP.notify_all()
        except Exception:
            pass
        time.sleep(0.25)


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=HERE, **kw)

    def end_headers(self):
        # the board is edited live - never let a browser cache any of it
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        self.send_header('Pragma', 'no-cache')
        super().end_headers()

    def log_message(self, fmt, *args):
        try:
            line = fmt % args
        except Exception:
            return
        if '/events' not in line and '/inbox' not in line and '/state' not in line:
            print('  ', line, flush=True)

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError):
            pass                       # the tab went away mid-poll; fine

    # ------------------------------------------------------------- GET
    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        since = int((q.get('since') or ['-1'])[0])

        if u.path == '/':
            self.path = '/board.html'
            return super().do_GET()

        if u.path == '/state':
            return self._json(st())

        if u.path == '/events':
            s = st()
            if s.get('version', 0) > since:
                return self._json(s)
            deadline = time.time() + POLL_TIMEOUT
            with BUMP:
                while time.time() < deadline:
                    BUMP.wait(timeout=max(0.1, deadline - time.time()))
                    s = st()
                    if s.get('version', 0) > since:
                        return self._json(s)
            return self._json({'version': since, 'idle': True})

        if u.path == '/inbox':
            if len(ACTIONS) > since:
                return self._json({'actions': ACTIONS[since:], 'n': len(ACTIONS)})
            deadline = time.time() + POLL_TIMEOUT
            with ACTED:
                while time.time() < deadline:
                    ACTED.wait(timeout=max(0.1, deadline - time.time()))
                    if len(ACTIONS) > since:
                        return self._json({'actions': ACTIONS[since:], 'n': len(ACTIONS)})
            return self._json({'actions': [], 'n': len(ACTIONS), 'idle': True})

        return super().do_GET()

    # ------------------------------------------------------------- POST
    def do_POST(self):
        if urlparse(self.path).path != '/act':
            return self._json({'error': 'no such endpoint'}, 404)
        n = int(self.headers.get('Content-Length', 0))
        try:
            act = json.loads(self.rfile.read(n) or b'{}')
        except json.JSONDecodeError:
            return self._json({'error': 'bad json'}, 400)

        with B.LOCK:
            s = st()
            act['id'] = len(ACTIONS) + 1
            act['at'] = time.time()
            try:
                s = B.apply(s, act)
            except B.Refused as e:
                # a refusal is a legitimate answer, not a server error
                return self._json({'refused': str(e), 'board': s}, 200)
            commit(s)
            ACTIONS.append(act)

        with ACTED:
            ACTED.notify_all()
        print('  >> #%s %s %s' % (act['id'], act.get('kind'),
                                  str(act.get('claim') or act.get('text') or
                                      act.get('name') or '')[:70]), flush=True)
        return self._json({'ok': True, 'board': st()})


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == '__main__':
    if not os.path.exists(BOARD):
        B.save(BOARD, B.blank())
        print('no board.json - started an empty cave')
    threading.Thread(target=watch_board, daemon=True).start()
    print('The Delve is live -> http://127.0.0.1:%d/' % PORT)
    print('  board  %s' % BOARD)
    print('  the browser long-polls /events; SnarkGirl long-polls /inbox')
    with Server(('127.0.0.1', PORT), H) as srv:
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print('\ntable closed.')
