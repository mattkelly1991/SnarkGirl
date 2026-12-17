"""The Delve - local table server.

Gives the board a real channel:
  GET  /            -> delve.html
  GET  /state.json  -> {inbox, outbox, round} (the page polls this)
  POST /act         -> append an action to inbox.jsonl, return it with an id

SnarkGirl reads inbox.jsonl, runs the turn with real agents, and appends the
result to outbox.jsonl. The page polls and renders it. No framework, no deps.
"""
import json, os, time, threading, http.server, socketserver
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
INBOX = os.path.join(HERE, 'inbox.jsonl')
OUTBOX = os.path.join(HERE, 'outbox.jsonl')
PROG = os.path.join(HERE, 'progress.jsonl')
PORT = 8744
LOCK = threading.Lock()


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return out


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=HERE, **kw)

    def end_headers(self):
        # the board is edited live - never let a browser cache it
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        self.send_header('Pragma', 'no-cache')
        super().end_headers()

    def log_message(self, fmt, *args):
        try:
            line = fmt % args
        except Exception:
            return
        if 'state.json' not in line:
            print('  ', line)

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/':
            self.path = '/delve.html'
            return super().do_GET()
        if path == '/state.json':
            with LOCK:
                return self._json({'inbox': read_jsonl(INBOX), 'outbox': read_jsonl(OUTBOX),
                                   'prog': read_jsonl(PROG)})
        return super().do_GET()

    def do_POST(self):
        if urlparse(self.path).path != '/act':
            return self._json({'error': 'no such endpoint'}, 404)
        n = int(self.headers.get('Content-Length', 0))
        try:
            act = json.loads(self.rfile.read(n) or b'{}')
        except json.JSONDecodeError:
            return self._json({'error': 'bad json'}, 400)
        with LOCK:
            # monotonic: never reuse an id, even if lines are removed
            existing = read_jsonl(INBOX)
            act['id'] = max([int(r.get('id', 0)) for r in existing] + [0]) + 1
            act['at'] = time.time()
            act['state'] = 'pending'
            with open(INBOX, 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(act) + '\n')
        print(f"  >> ACTION #{act['id']}  {act.get('kind')}: {str(act.get('label') or act.get('text'))[:70]}")
        return self._json(act)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == '__main__':
    print(f'The Delve is live -> http://127.0.0.1:{PORT}/')
    print(f'  inbox  {INBOX}')
    print(f'  outbox {OUTBOX}')
    with Server(('127.0.0.1', PORT), H) as srv:
        srv.serve_forever()
