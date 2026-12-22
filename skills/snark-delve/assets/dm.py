"""The Delve — SnarkGirl's side of the table.

Her moves go through board.py exactly like the Hand's do, so there is no
back door and no second copy of the rules. Every command bumps the version,
which the browser is already long-polling on, so the board updates live.

    python dm.py wake                      # block until the Hand acts
    python dm.py -s 4671 wake              # say which delve, if several are open
    python dm.py roll delver CODE Foo.cs   # a perception check, from the head SHA
    python dm.py say delver "..." --one "..." --room Foo.cs --ap 2
    python dm.py quest quest.json          # the notice, and the models on offer
    python dm.py who                       # the party: lens, stats, model
    python dm.py cast oracle=<model> ranger=<model> delver=<model>
    python dm.py add-monster monsters.json
    python dm.py huddle                    # scatter is over; they hear each other
    python dm.py take 4 ranger refute "..."   # back | refute | build
    python dm.py hit 4 1 --by hand --defence "..."            # answer the Hand
    python dm.py hit 4 2 --by delver --say "..." --defence "..."
    python dm.py flee 4 --by delver --why "..."
    python dm.py sign 4 --by sg
    python dm.py slay 4 --by delver --loot loot.json
    python dm.py progress "reading the worktree" --who delver
    python dm.py progress "back with 2 findings" --who delver --done
    python dm.py hand-back
    python dm.py show

Starting, resuming, finishing and removing delves is delve.py's job.
"""
import argparse, json, os, sys, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B
import delve


def blob(v):
    """A file path or inline JSON."""
    if not v:
        return None
    if os.path.exists(v):
        with open(v, encoding='utf-8') as fh:
            return json.load(fh)
    return json.loads(v)


def wake(sid, once):
    """Block until the Hand acts, then print everything they sent.

    The cursor is on disk, so re-arming neither replays an action nor skips one
    that landed while nobody was listening.
    """
    cursor = os.path.join(delve.folder(sid), '.wake-cursor')
    try:
        with open(cursor) as fh:
            since = int(fh.read())
    except (OSError, ValueError):
        since = 0
    fails = 0
    while True:
        try:
            with urllib.request.urlopen('%s/d/%s/inbox?since=%d' % (delve.BASE, sid, since), timeout=40) as r:
                got = json.load(r)
            fails = 0
        except OSError as e:
            fails += 1
            if once or fails > 5:
                sys.exit('table not answering at %s: %s\n`delve.py resume` starts it.' % (delve.BASE, e))
            time.sleep(2)
            continue
        if got['actions']:
            for act in got['actions']:
                print('ACTION #%s %s' % (act['id'], act['kind']))
                for k, v in act.items():
                    if k not in ('id', 'kind', 'at', 'spent') and v not in (None, '', []):
                        print('  %s: %s' % (k, v if isinstance(v, str)
                                            else json.dumps(v, ensure_ascii=False)))
            with open(cursor, 'w') as fh:
                fh.write(str(got['n']))
            return
        if once:
            print('(idle, since=%d)' % since)
            return


def who(st):
    """What each teammate needs to be launched with."""
    for p in st['party']:
        if p['id'] != 'hand':
            print('%s (%s)  model: %s  AP %s/%s\n  %s\n  lens: %s\n  voice: "%s"\n' % (
                p['n'], p['id'], p.get('model') or "SnarkGirl's own", p['ap'], p['apmax'],
                '  '.join('%s %s' % tuple(s) for s in p['stats']), p.get('lens', p['blurb']), p.get('intro', '')))


def show(st):
    up = B.live_monsters(st)
    print('PR #%s %s' % (st['pr'].get('number'), st['pr'].get('title')))
    if st['stage'] == 'tavern':
        print('in the tavern. ' + ('waiting for the Hand to pick a party.' if st['quest']
                                   else 'the Hand is waiting for `dm.py quest`.'))
    print('round %s | turn: %s%s | v%s' % (
        st['round'], st['turn'], ' (%s)' % st['phase'] if st['phase'] else '', st['version']))
    print('AP  ' + '  '.join('%s %s/%s' % (p['id'], p['ap'], p['apmax']) for p in st['party']))
    print('%d standing, %d slain, %d fled, %d rooms unexplored' % (
        len(up),
        sum(1 for m in st['monsters'] if m['st'] == 'slain'),
        sum(1 for m in st['monsters'] if m['st'] == 'fled'),
        len(B.unexplored(st))))
    for m in st['monsters']:
        mark = ('[dead]' if m['st'] == 'slain' else '[fled]' if m['st'] == 'fled'
                else '[banished]' if B.banished(st, m) else '[CORNERED]' if B.cornered(m) else '')
        eng = ' <ENGAGED>' if st['eng'].get(str(m['id'])) else ''
        sgn = st['sign'].get(str(m['id']), {})
        print('  #%-4s %-30s %s/%s %s%s%s' % (
            m['id'], m['name'][:30], m['hp'], m['max'], mark, eng,
            (' signed:' + ','.join(sgn)) if sgn else ''))
    for m in B.unheard(st):
        print('  !! nobody else has weighed in on #%s %s' % (m['id'], m['name']))
    for m in B.unanswered(st):
        print('  !! %s owes the Hand an answer' % m['name'])


# ---------------------------------------------------------------- moves
def do_say(st, a):
    if a.ap:
        B.spend(st, a.who, a.ap)
    if a.room:
        B.visit(st, a.room)
    B.note(st, a.who, a.text, one=a.one, room=a.room, kind='turn')
    return 'said.'


def do_roll(st, a):
    r = B.roll(st, a.who, a.stat, a.room)
    return '%s: %s\n  seed %s' % (a.who, r['text'], r['seed'])


def do_add(st, a):
    data = blob(a.json)
    done = []
    for m in data if isinstance(data, list) else [data]:
        B.add_monster(st, m)
        done.append('added #%s %s%s' % (
            m['id'], m['name'],
            '' if m['line'] is not None else ' (no diff line matched - check `no` or `anchor`)'))
    return '\n'.join(done)


def do_cast(st, a):
    for pair in a.who:
        who, _, model = pair.partition('=')
        if not model:
            raise B.Refused('Write it as who=model.')
        B.cast(st, who, model)
    return 'cast.'


MOVES = {
    'quest': lambda st, a: B.quest(st, blob(a.json)) and 'the notice is up.',
    'cast': do_cast,
    'huddle': lambda st, a: B.huddle(st) and 'they are talking.',
    'take': lambda st, a: B.take(st, a.monster, a.who, a.stance, a.text) and 'heard.',
    'say': do_say,
    'roll': do_roll,
    'add-monster': do_add,
    'hit': lambda st, a: B.damage(st, a.monster, a.n, a.by, a.text, a.defence) and 'hit.',
    'flee': lambda st, a: B.flee(st, a.monster, a.by, a.why) and 'fled - no kill, no loss.',
    'sign': lambda st, a: B.sign(st, a.monster, a.by) and 'signed by %s.' % a.by,
    'slay': lambda st, a: B.slay(st, a.monster, a.by, blob(a.loot)) and 'slain.',
    'progress': lambda st, a: B.progress(st, a.text, a.who, 'done' if a.done else 'run') and 'noted.',
    'hand-back': lambda st, a: B.hand_back(st) and "turn is the Hand's.",
}


def parser():
    ap = argparse.ArgumentParser()
    ap.add_argument('-s', '--session', help='PR number or delve id; optional when only one is open')
    sub = ap.add_subparsers(dest='cmd', required=True)

    w = sub.add_parser('wake', help='block until the Hand acts')
    w.add_argument('--once', action='store_true', help='make one 25s poll, then give up')

    r = sub.add_parser('roll', help='a perception check')
    r.add_argument('who'); r.add_argument('stat'); r.add_argument('room')

    s = sub.add_parser('say'); s.add_argument('who'); s.add_argument('text')
    s.add_argument('--one', default=''); s.add_argument('--room', default='')
    s.add_argument('--ap', type=int, default=0, help='AP this teammate spent')

    am = sub.add_parser('add-monster')
    am.add_argument('json', help='file or inline JSON (object or list)')

    h = sub.add_parser('hit'); h.add_argument('monster'); h.add_argument('n', type=int)
    h.add_argument('--by', required=True); h.add_argument('--defence')
    h.add_argument('--say', dest='text')

    f = sub.add_parser('flee'); f.add_argument('monster')
    f.add_argument('--by', required=True); f.add_argument('--why', required=True)

    sg = sub.add_parser('sign'); sg.add_argument('monster'); sg.add_argument('--by', default='sg')

    sl = sub.add_parser('slay'); sl.add_argument('monster')
    sl.add_argument('--by', default='sg'); sl.add_argument('--loot', help='file or inline JSON')

    pr = sub.add_parser('progress'); pr.add_argument('text'); pr.add_argument('--who', default='sg')
    pr.add_argument('--done', action='store_true', help='this teammate is finished')

    qu = sub.add_parser('quest', help='put up the notice'); qu.add_argument('json', help='file or inline JSON')
    sub.add_parser('who', help='the party, as launch notes')
    c = sub.add_parser('cast', help='record who is playing whom')
    c.add_argument('who', nargs='+', metavar='who=model')
    sub.add_parser('huddle', help='end the scatter; the party hears each other')
    t = sub.add_parser('take', help="answer a teammate's finding")
    t.add_argument('monster'); t.add_argument('who')
    t.add_argument('stance', choices=list(B.STANCES)); t.add_argument('text')

    sub.add_parser('hand-back', help='give the turn back to the Hand')
    sub.add_parser('show', help='print the board')
    return ap


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8', errors='replace')
    a = parser().parse_args()
    try:
        sid = delve.find(a.session)
        if a.cmd == 'wake':
            return wake(sid, a.once)
        if a.cmd == 'show':
            return show(B.load(delve.board_path(sid)))
        if a.cmd == 'who':
            return who(B.load(delve.board_path(sid)))
        with B.transaction(delve.board_path(sid)) as st:
            if st['status'] != 'open':
                raise B.Refused('%s is finished. `delve.py resume %s --reopen` to keep playing.' % (sid, sid))
            done = MOVES[a.cmd](st, a)
    except B.Refused as e:
        sys.exit('REFUSED: %s' % e)
    print(done)


if __name__ == '__main__':
    main()
