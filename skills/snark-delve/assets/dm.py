"""The Delve — SnarkGirl's side of the table.

Her moves go through board.py exactly like the Hand's do, so there is no
back door and no second copy of the rules. Every command bumps the version,
which the browser is already long-polling on, so the board updates live.

    python dm.py wake                      # long-poll: block until the Hand acts
    python dm.py say delver "..." --one "..."
    python dm.py add-monster monsters.json
    python dm.py hit 4 2 --by delver --defence "..." --say "..."
    python dm.py flee 4 --by delver --why "..."
    python dm.py sign 4 --by sg
    python dm.py slay 4 --by delver --loot loot.json
    python dm.py progress "reading the worktree" --who delver
    python dm.py hand-back
    python dm.py show
"""
import argparse, json, os, sys, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, 'board.json')
PORT = os.environ.get('DELVE_PORT', '8744')
BASE = 'http://127.0.0.1:%s' % PORT


def out():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


def edit(fn):
    """Read-modify-write under the board lock, then nudge the server to re-poll."""
    with B.LOCK:
        st = B.load(BOARD)
        st = fn(st) or st
        B.save(BOARD, st)
    # the server watches the file's version; poke it so waiters wake immediately
    try:
        urllib.request.urlopen(BASE + '/state', timeout=2).read()
    except Exception:
        pass
    return st


def main():
    out()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)

    w = sub.add_parser('wake', help='long-poll until the Hand acts')
    w.add_argument('--since', type=int, default=0)
    w.add_argument('--rounds', type=int, default=1, help='how many polls to make')

    s = sub.add_parser('say'); s.add_argument('who'); s.add_argument('text')
    s.add_argument('--one', default=''); s.add_argument('--room', default='')

    am = sub.add_parser('add-monster'); am.add_argument('json', help='file or inline JSON (object or list)')

    h = sub.add_parser('hit'); h.add_argument('monster'); h.add_argument('n', type=int)
    h.add_argument('--by', default='delver'); h.add_argument('--defence'); h.add_argument('--say', dest='text')

    f = sub.add_parser('flee'); f.add_argument('monster')
    f.add_argument('--by', default='delver'); f.add_argument('--why')

    sg = sub.add_parser('sign'); sg.add_argument('monster'); sg.add_argument('--by', default='sg')

    sl = sub.add_parser('slay'); sl.add_argument('monster')
    sl.add_argument('--by', default='sg'); sl.add_argument('--loot', help='file or inline JSON')

    pr = sub.add_parser('progress'); pr.add_argument('text')
    pr.add_argument('--who', default='sg'); pr.add_argument('--state', default='run')

    sub.add_parser('hand-back', help='give the turn back to the Hand')
    sub.add_parser('show', help='print the board')

    a = ap.parse_args()

    def blob(v):
        if not v:
            return None
        if os.path.exists(v):
            return json.load(open(v, encoding='utf-8'))
        return json.loads(v)

    if a.cmd == 'wake':
        since = a.since
        for _ in range(a.rounds):
            try:
                r = json.loads(urllib.request.urlopen(
                    '%s/inbox?since=%d' % (BASE, since), timeout=40).read())
            except Exception as e:
                print('table not answering: %s' % e)
                return
            for act in r.get('actions', []):
                bits = [str(act.get(k)) for k in ('claim', 'text', 'name', 'cmd')
                        if act.get(k)]
                print('ACTION #%s %s %s' % (act.get('id'), act.get('kind'),
                                            ' | '.join(bits)[:140]))
            since = r.get('n', since)
            if r.get('actions'):
                return
        print('(idle, since=%d)' % since)
        return

    if a.cmd == 'show':
        st = B.load(BOARD)
        up = B.live_monsters(st)
        print('round %s | turn: %s | v%s' % (st['round'], st['turn'], st['version']))
        print('hand AP %s/%s' % (B.hand(st).get('ap'), B.hand(st).get('apmax')))
        print('%d standing, %d slain, %d fled' % (
            len(up),
            sum(1 for m in st['monsters'] if m['st'] == 'slain'),
            sum(1 for m in st['monsters'] if m['st'] == 'fled')))
        for m in st['monsters']:
            mark = {'slain': '[dead]', 'fled': '[fled]'}.get(m['st'], '')
            eng = ' <ENGAGED>' if st['eng'].get(str(m['id'])) else ''
            sgn = st['sign'].get(str(m['id']), {})
            print('  #%-4s %-30s %s/%s %s%s%s' % (
                m['id'], m['name'][:30], m['hp'], m['max'], mark, eng,
                (' signed:' + ','.join(sgn)) if sgn else ''))
        return

    if a.cmd == 'say':
        edit(lambda st: B.note(st, a.who, a.text, one=a.one, room=a.room, kind='turn') and st)
        print('said.')
    elif a.cmd == 'add-monster':
        data = blob(a.json)
        ms = data if isinstance(data, list) else [data]
        edit(lambda st: [B.add_monster(st, m) for m in ms] and st)
        print('added %d monster(s).' % len(ms))
    elif a.cmd == 'hit':
        edit(lambda st: B.damage(st, a.monster, a.n, a.by, text=a.text, defence=a.defence))
        print('hit.')
    elif a.cmd == 'flee':
        edit(lambda st: B.flee(st, a.monster, a.by, why=a.why))
        print('fled - no kill, no loss.')
    elif a.cmd == 'sign':
        edit(lambda st: B.sign(st, a.monster, a.by))
        print('signed by %s.' % a.by)
    elif a.cmd == 'slay':
        try:
            edit(lambda st: B.slay(st, a.monster, a.by, loot=blob(a.loot)))
            print('slain.')
        except B.Refused as e:
            print('REFUSED: %s' % e)
    elif a.cmd == 'progress':
        edit(lambda st: B.progress(st, a.text, a.who, a.state))
        print('noted.')
    elif a.cmd == 'hand-back':
        edit(B.hand_back)
        print('turn is the Hand\'s.')


if __name__ == '__main__':
    main()
