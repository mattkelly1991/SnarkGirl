"""The Delve — SnarkGirl's side of the table.

Her moves go through board.py exactly like the Hand's do, so there is no
back door and no second copy of the rules. Every command bumps the version,
which the browser is already long-polling on, so the board updates live.

    python dm.py wake                      # block until the Hand acts
    python dm.py -s 4671 wake              # say which delve, if several are open
    python dm.py read delver Foo.cs Bar.cs # the files they really opened; coverage is counted from this
    python dm.py say delver "..." --one "..." --room Foo.cs --ap 2
    python dm.py quest quest.json          # the notice, and the models on offer
    python dm.py who                       # the party: lens, stats, model
    python dm.py cast oracle=<model> ranger=<model> delver=<model>
    python dm.py say sg "Want a ticket?" --offer "Draft it" --offer "No thanks"
    python dm.py add-monster monsters.json
    python dm.py chest 3                   # an old review comment, in full, and how to check it
    python dm.py crack 3 ranger treasure --proof "..."   # treasure | spectre | scroll; a mimic is add-monster with "chest": 3
    python dm.py second 3 oracle treasure --why "..."    # somebody else checked, without knowing the first answer
    python dm.py stuck 3 ranger --why "..."              # could not tell; it stays shut
    python dm.py want ranger tonic --why "..."   # a teammate asks for something from the pack; --for oracle
    python dm.py look                      # everyone is back: your own turn to look, before the huddle
    python dm.py huddle                    # scatter is over; they hear each other
    python dm.py take 4 ranger refute "..."   # back | refute | build
    python dm.py propose 4 ranger "how" --why "..."   # rather test it than argue
    python dm.py hit 4 1 --by hand --defence "..." --back 0   # answer the Hand; both sides scored 0 to 3
    python dm.py hit 4 2 --by delver --say "..." --back 1     # leave out --defence when it spoke for itself
    python dm.py flee 4 --by delver --why "..."
    python dm.py tested 4 real --how "..." --cmd "..." --out log.txt --shot after.png
    python dm.py looked 4 backs --what "..." --src https://... --quote "..."   # backs | against | silent; --for ranger if they asked
    python dm.py sign 4 --by sg
    python dm.py slay 4 --by delver --loot loot.json
    python dm.py progress "reading the worktree" --who delver
    python dm.py progress "back with 2 findings" --who delver --done
    python dm.py do moves.json             # [["say", "sg", "..."], ["hand-back"]]
    python dm.py play weigh 4 --text "..."   # only while the Hand has Auto on
    python dm.py advise 4 keep --why "..."   # what Finish shows next to it: keep | skip | yours. c3 for a false positive
    python dm.py rest "..."                 # the delve is over: hand the seat back
    python dm.py hand-back
    python dm.py show                      # --monster 4 numbers its exchanges
    python dm.py retract 4 2 --why "..."   # exchange 2 did not hold up; give the HP back
    python dm.py later 4 fixed --pr 4696 --why "..."   # campaign: a later PR already fixes it. Or: later 4 open --why
    python dm.py park 4 --why "..."        # a test nobody here can run
    python dm.py amend 4 --ttl "..." --why "..." --because "..."   # the card was wrong; the review is written from it
    python dm.py amend 4 --cleared "..." --because "..."   # it fled, and the reason was badly put
    python dm.py amend 4 --because "..."  # it was disputed, and it stands as written
    python dm.py take-over                 # from a called-back SnarkGirl

Starting, resuming, finishing and removing delves is delve.py's job.
"""
import argparse, json, os, shutil, sys, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B
import crew
import delve
import jobs
import keeper
import party


def blob(v):
    """A file path or inline JSON."""
    if not v:
        return None
    if os.path.exists(v):
        with open(v, encoding='utf-8') as fh:
            return json.load(fh)
    try:
        return json.loads(v)
    except ValueError as e:
        raise B.Refused('That is neither a file nor valid JSON: %s' % e)


def wake(sid, once):
    """Block until the Hand acts, then print everything they sent.

    The cursor is on disk, so re-arming neither replays an action nor skips one
    that landed while nobody was listening.
    """
    keeper.remember(sid)
    cursor = os.path.join(delve.folder(sid), '.wake-cursor')
    try:
        with open(cursor) as fh:
            since = int(fh.read())
    except (OSError, ValueError):
        since = 0
    os.chdir(delve.home())             # this can wait for hours, and must not hold the plugin's folder
    fails = 0
    while True:
        try:
            with urllib.request.urlopen('%s/d/%s/inbox?since=%d%s' % (
                    delve.BASE, sid, since, '&keeper=1' if os.environ.get('DELVE_KEEPER') else ''), timeout=40) as r:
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


def health(p):
    return '' if 'hp' not in p else '  SENT HOME' if p.get('home') else '  DOWN' if B.down(p) else '  HP %s/%s' % (p['hp'], p['hpmax'])


def who(st):
    """What each teammate needs to be launched with."""
    for p in st['party']:
        if p['id'] != 'hand' and not p.get('home'):
            print('%s (%s)  model: %s  AP %s/%s%s\n  %s\n  lens: %s\n  voice: "%s"\n' % (
                p['n'], p['id'], p.get('model') or "SnarkGirl's own", p['ap'], p['apmax'], health(p),
                'best at ' + party.best(p), p.get('lens', p['blurb']), p.get('intro', '')))
            for x in st['mail']:
                if x['to'] == p['id']:
                    print('  THE HAND ASKED THEM: %s\n' % x['text'])


def exchanges(st, mid):
    """One monster's argument so far, numbered for `retract`."""
    m = B.need_monster(st, mid)
    print('[id %s] %s  %s/%s\n  %s\n  %s' % (m['id'], m['name'], m['hp'], m['max'], m['ttl'], m['why']))
    for i, b in enumerate(st['bouts'].get(str(m['id']), []), 1):
        print('  %d. %s, %s HP%s: %s' % (i, b['by'], b.get('took', b.get('dmg')),
                                         ', WITHDRAWN' if b.get('withdrawn') else '', b['claim'][:300]))


def show(st, sid):
    up = B.live_monsters(st)
    if keeper.running(sid) and not keeper.ME:
        print('A CALLED-BACK SNARKGIRL HAS THE TABLE since %s. Wait for her, or `dm.py take-over`.' % keeper.since(sid))
    print('PR #%s %s' % (st['pr'].get('number'), st['pr'].get('title')))
    if st['visit']:
        v = st['visit']
        print('VISIT %d. Last time was %s%s. Changed since: %s' % (v['n'], v['before']['sha'], ', and the history was rewritten' if v['rewritten'] else '',
                                                                  ', '.join(v['changed']) or 'nothing in the PR itself'))
    if st['campaign']:
        import campaign
        print('CAMPAIGN %s, part %d of %d%s' % (st['campaign']['id'], st['campaign']['n'], st['campaign']['of'],
                                                ': an old finale, the whole stack as one diff' if st['pr'].get('finale') else ''))
        for f in st['campaign']['known']:
            print('  known: ' + campaign.line(f))
    if st['stage'] == 'tavern':
        print('in the tavern. ' + ('waiting for the Hand to pick a party.' if st['quest']
                                   else 'the Hand is waiting for `dm.py quest`.'))
    print('round %s | turn: %s%s | v%s' % (
        st['round'], st['turn'], ' (%s)' % st['phase'] if st['phase'] else '', st['version']))
    if st['auto']:
        print('AUTO IS ON since round %s: you play the Hand%s.' % (
            st['auto']['since'], '. The delve is over: `advise` on what is left, then `rest`' if B.over(st) else ''))
        if B.undecided(st):
            print('  !! decide, do not leave it to them: %s. Call it, banish it, or let it flee' % ', '.join('[id %s] %s' % (m['id'], m['name']) for m in B.undecided(st)))
    print('AP  ' + '  '.join('%s %s/%s%s' % (p['id'], p['ap'], p['apmax'], health(p)) for p in st['party']))
    if B.last_stand(st):
        print('LAST STAND: no new round and no new fights. Help the Hand settle what is left, then it is time to finish.')
    print('%d standing, %d slain, %d fled, %d rooms unexplored' % (
        len(up),
        sum(1 for m in st['monsters'] if m['st'] == 'slain'),
        sum(1 for m in st['monsters'] if m['st'] == 'fled'),
        len(B.unexplored(st))))
    for m in st['monsters']:
        mark = ('[dead]' if m['st'] == 'slain' else '[fled]' if m['st'] == 'fled'
                else '[banished]' if B.banished(st, m) else '[CORNERED]' if B.cornered(m) else '')
        eng = ' <FIGHTING %s>' % st['eng'][str(m['id'])] if st['eng'].get(str(m['id']), 'hand') != 'hand' else ''
        sgn = st['sign'].get(str(m['id']), {})
        print('  [id %s] %-30s %s/%s %s%s%s' % (
            m['id'], m['name'][:30], m['hp'], m['max'], mark, eng,
            (' signed:' + ','.join(sgn)) if sgn else ''))
    for o in B.pressing(st):
        print('  !! #%d %s is waiting on you: %s' % (o['id'], o['kind'], o['text'][:80]))
    for o in st['open']:
        if o.get('parked'):
            print('  !! %s [id %s] is parked: %s' % ('the test of' if o['kind'] == 'test' else 'looking up', o['monster'], o['parked'][:100]))
    for r in jobs.busy(sid):
        print('  .. %s' % jobs.describe(r))
    for r in jobs.unposted(st, sid):
        print('  !! NOT ON THE BOARD YET, %s' % jobs.describe(r))
    for m in B.live_monsters(st):
        if 'hp' in B.hand(st) and B.restless(st, m) and st['round'] + 1 - m.get('moved', st['round']) >= B.RESTLESS:
            print('  !! [id %s] %s goes for %s when this round ends, unless somebody deals with it' % (m['id'], m['name'], B.prey(st, m)))
    for m in st['monsters']:
        if B.unchecked(st, m):
            print('  !! [id %s] %s: its file changes again in %s. Is it fixed there? `git show %s:%s`, then `later`' % (
                m['id'], m['name'], ', '.join('PR #%d' % n for n in B.unchecked(st, m)), 'refs/snarkdelve/stack/%d' % B.unchecked(st, m)[-1], m['file']))
    for k, it in st['items'].items():
        print('  [item %s] %s x%s: %s' % (k, it.get('n', k), it.get('qty', 1), it.get('use', '')))
    for e in B.requests(st):
        print('  .. %s asked for [item %s]%s' % (e['who'], e['req']['item'], ': `play grant %d`, or add `--text no`' % e['req']['id'] if st['auto'] else ', and the Hand has not said'))
    for c in st['chests']:
        if c['state'] in ('sealed', 'claimed'):
            print('  [chest %s] %s on %s, %s: %s' % (c['id'], c['who'], B.spot(c), 'the Hand sent %s to open it' % c['sent'] if c.get('sent') else
                  'needs a second opinion' if c['state'] == 'claimed' else 'sealed' + (', and they marked it resolved' if c.get('said_fixed') else ''), ' '.join(c['said'][0]['text'].split())[:90]))
    for mid, w in st['eng'].items():
        if w != 'hand':
            print('  !! %s is held in a fight with [id %s] %s: their next brief starts with settling it' % (w, mid, B.monster(st, mid)['name']))
    for x in st['mail']:
        print('  !! %s owes the Hand an answer to: %s' % (x['to'], x['text'][:80]))
    for m in B.unfought(st):
        print('  !! [id %s] %s made its case, and nobody has answered it: %s' % (m['id'], m['name'], m['voice']['case'][:200]))
    if any(B.deserves_voice(st, m) for m in st['monsters']) and not keeper.ME:
        print('  .. could speak for themselves: %s. `crew.py --rouse`' % ', '.join('[id %s]' % m['id'] for m in st['monsters'] if B.deserves_voice(st, m)))
    for m in B.live_monsters(st):
        if m.get('mute'):
            print('  .. [id %s] could not speak. Make its case yourself' % m['id'])
    for m in B.unheard(st):
        print('  !! nobody else has weighed in on [id %s] %s' % (m['id'], m['name']))
    for m in st['monsters']:
        for d in B.disputed(st, m)[:1]:
            print('  !! [id %s] %s was argued against, and its card has not changed since. `amend` it: %s' % (m['id'], m['name'], d[:200]))
    for m in B.unanswered(st):
        print('  !! %s owes the Hand an answer' % m['name'])
    if B.unadvised(st):
        print('  .. Finish has no word from you yet on: %s. `advise`' % ', '.join('[id %s]' % m['id'] for m in B.unadvised(st)))


# ---------------------------------------------------------------- moves
def do_say(st, a):
    B.no_numbers(st, a.text, a.one, *(a.offer or []))
    if a.ap:
        B.spend(st, a.who, a.ap)
    if a.room:
        B.visit(st, a.room)
    e = B.note(st, a.who, a.text, one=a.one, room=a.room, kind='turn')
    if a.doc:
        with open(a.doc, encoding='utf-8') as fh:
            e['doc'] = fh.read()
    if a.offer:
        B.ask(st, e, a.offer)
    st['mail'] = [x for x in st['mail'] if x['to'] != a.who]      # they have spoken
    if a.who == 'sg':
        B.settle(st, a.re)
    return 'said.' + ''.join('\nstill open: #%d %s' % (o['id'], o['kind']) for o in st['open'])


def do_add(st, a):
    data = blob(a.json)
    done = []
    for m in data if isinstance(data, list) else [data]:
        B.add_monster(st, m)
        done.append('added [id %s] %s%s%s' % (
            m['id'], m['name'], ' - it attacked %s for %d HP, and they are in that fight now' % (m['caught']['who'], m['caught']['hp']) if m.get('caught') else '',
            '' if m['line'] is not None else ' (no diff line matched - check `no` or `anchor`)'))
    return '\n'.join(done)


def do_quest(st, a):
    q = blob(a.json)
    if isinstance(q.get('pools'), dict):
        q['pools'] = crew.with_own(q['pools'])
    B.quest(st, q)
    return 'the notice is up.'


def do_look(st, a):
    B.look(st)
    left = B.empty_handed(st)
    if not left:
        return 'nobody came back empty-handed from a file they read, so there is nothing for you to look at. On to `huddle`, or `hand-back`.'
    return 'your turn to look, only here. Up to %d findings, `by` sg. Then `huddle`.\n%s' % (B.LOOKS, '\n'.join(
        '  %s found nothing in: %s' % (p['n'], ', '.join(files)) for p, files in left))


def do_cast(st, a):
    for pair in a.who:
        who, _, model = pair.partition('=')
        if not model:
            raise B.Refused('Write it as who=model.')
        B.cast(st, who, model)
    return 'cast.'


def do_play(st, a):
    what = {'monster': a.monster, 'claim': a.text, 'how': a.text, 'note': a.text, 'to': a.to, 'file': a.file, 'line': a.line,
            'item': a.item, 'chest': a.monster if a.kind == 'unlock' else None}
    if a.kind == 'grant':
        what = {'req': int(a.monster or 0), 'ok': a.text != 'no'}
    if a.file:
        r = B.find_room(st, a.file)
        what['file'] = r['f'] if r else a.file
        for i, L in enumerate(st['files'].get(what['file'], {}).get('lines', [])):
            if str(L['n']) == str(a.line):
                what['idx'] = i
    B.play(st, a.kind, **{k: v for k, v in what.items() if v is not None})
    return 'played %s. AP %d, turn: %s' % (a.kind, B.hand(st)['ap'], st['turn'])


def hit_back(st, a):
    p, last = B.member(st, a.by), (st['bouts'].get(str(a.monster)) or [{}])
    bite = next((b.get('bite') for b in reversed(last) if b.get('by') == a.by), 0)
    return 'hit.' + (' It hit back for %d.%s' % (bite, health(p)) if bite else '')


def do_propose(st, a):
    B.propose(st, a.monster, a.who, a.how, a.why)
    return 'proposed.'


def do_howto(st, a):
    B.need_monster(st, a.monster)['settle'] = a.text
    return 'noted.'


def do_tested(st, a):
    out = a.out or ''
    if out and os.path.exists(out):
        with open(out, encoding='utf-8', errors='replace') as fh:
            out = fh.read()
    shots = []
    for i, f in enumerate(a.shot or []):
        ext = os.path.splitext(f)[1].lower()
        if ext not in ('.png', '.jpg', '.jpeg', '.webp', '.gif'):
            raise B.Refused('%s is not a picture.' % f)
        if not os.path.exists(f):
            raise B.Refused('There is no picture at %s.' % f)
        name = 'm%s-r%d-%d-%d%s' % (a.monster, st['round'], time.time(), i, ext)
        folder = os.path.join(delve.folder(a.sid), 'shots')
        os.makedirs(folder, exist_ok=True)
        shutil.copyfile(f, os.path.join(folder, name))
        shots.append(name)
    B.tested(st, a.monster, a.verdict, a.how, a.cmdline or '', out, shots, a.was)
    return 'recorded.'


def guard(sid, a):
    """One SnarkGirl at a time. A teammate's own progress line is always welcome."""
    if keeper.ME or (a.cmd == 'progress' and a.who != 'sg') or not keeper.running(sid):
        return
    raise B.Refused('SnarkGirl was called back at %s and has the table. Wait until she is done '
                    '(`show` says so), or `dm.py take-over`.' % keeper.since(sid))


# Seconds the board needs to show a move before the next one lands on top of it.
BEAT = {'slay': 4, 'flee': 3, 'tested': 3, 'second': 2, 'looked': 2, 'add-monster': 1.5, 'hit': 1.5, 'say': 1.2, 'take': 1.2, 'propose': 1.2}
PACE = float(os.environ.get('DELVE_PACE', '60'))       # the most a whole `do` may spend on that; 0 for none


def pauses(cmds):
    """How long to wait after each move, so the player can follow. Nothing waits for the last one."""
    want = [BEAT.get(c, 0) for c in cmds[:-1]] + [0] * len(cmds[-1:])
    squeeze = min(1, PACE / sum(want)) if sum(want) else 0
    return [w * squeeze for w in want]


def move(sid, a):
    guard(sid, a)
    with B.transaction(delve.board_path(sid)) as st:
        if st['status'] != 'open':
            raise B.Refused('%s is finished. `delve.py resume %s --reopen` to keep playing.' % (sid, sid))
        a.sid = sid
        if a.cmd != 'progress' or a.who == 'sg':
            keeper.remember(sid)
            st['hands']['keeper' if keeper.ME else 'terminal'] = time.time()
            st['keeper'] = st['keeper'] and keeper.ME      # the real one is back, so no more stand-ins
        return MOVES[a.cmd](st, a)


MOVES = {
    'park': lambda st, a: B.park(st, a.monster, a.why) or 'parked. It no longer holds up the turn.',
    'retract': lambda st, a: B.retract(st, a.monster, a.exchange, a.why) and 'withdrawn.',
    'amend': lambda st, a: B.amend(st, a.monster, a.because, ttl=a.ttl, why=a.why, ev=a.ev, sev=a.sev, cleared=a.cleared) and 'on the card.',
    'later': lambda st, a: B.later(st, a.monster, a.verdict, a.why, a.pr) and 'noted.',
    'tested': do_tested,
    'advise': lambda st, a: B.advise(st, a.monster, a.v, a.why) and 'Finish shows it.',
    'looked': lambda st, a: B.looked(st, a.monster, a.verdict, a.what, a.src, a.quote, a.who) and 'on the card. Now say what it does to the finding: `hit`, `flee` or `amend`, if anything.',
    'howto': do_howto,
    'propose': do_propose,
    'play': do_play,
    'rest': lambda st, a: B.rest(st, a.why) and 'auto is off.',
    'quest': do_quest,
    'cast': do_cast,
    'crack': lambda st, a: B.crack(st, a.chest, a.who, a.what, a.proof) and ('it goes to the Hand.' if a.what == 'scroll' else 'now somebody else has to agree: `second`.'),
    'second': lambda st, a: 'open.' if B.second(st, a.chest, a.who, a.what, a.why)['state'] == 'open' else 'they do not agree, so it is shut again.',
    'stuck': lambda st, a: B.stuck(st, a.chest, a.who, a.why) and 'it stays shut.',
    'want': lambda st, a: B.ask_item(st, a.who, a.item, a.why, a.to) and 'asked. The Hand decides%s.' % (', and that is you: `play grant %d`, or `--text no`' % st['log'][-1]['req']['id'] if st['auto'] else ''),
    'look': do_look,
    'huddle': lambda st, a: B.huddle(st) and 'they are talking.',
    'take': lambda st, a: B.take(st, a.monster, a.who, a.stance, a.text) and 'heard.',
    'say': do_say,
    'read': lambda st, a: B.read(st, a.who, a.files) or '%d of %d files entered.' % (
        len(st['rooms']) - len(B.unexplored(st)), len(st['rooms'])),
    'add-monster': do_add,
    'hit': lambda st, a: B.damage(st, a.monster, a.n, a.by, a.text, a.defence, a.back) and hit_back(st, a),
    'flee': lambda st, a: B.flee(st, a.monster, a.by, a.why, a.was) and st['log'][-1]['text'],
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

    r = sub.add_parser('read', help='the files a teammate really opened')
    r.add_argument('who'); r.add_argument('files', nargs='+')

    s = sub.add_parser('say'); s.add_argument('who'); s.add_argument('text')
    s.add_argument('--one', default=''); s.add_argument('--room', default='')
    s.add_argument('--ap', type=int, default=0, help='AP this teammate spent')
    s.add_argument('--offer', action='append', help='an answer the Hand can click; repeat for more')
    s.add_argument('--doc', help='a file to show in full under the message, such as a draft')
    s.add_argument('--re', type=int, help='the action id this answers, when several are open')

    am = sub.add_parser('add-monster')
    am.add_argument('json', help='file or inline JSON (object or list)')

    h = sub.add_parser('hit'); h.add_argument('monster'); h.add_argument('n', type=int)
    h.add_argument('--by', required=True); h.add_argument('--defence')
    h.add_argument('--say', dest='text')
    h.add_argument('--back', type=int, help='what its defence was worth: %s' % '; '.join('%d %s' % x for x in enumerate(B.SCORE)))

    f = sub.add_parser('flee'); f.add_argument('monster')
    f.add_argument('--by', required=True); f.add_argument('--why', required=True)
    f.add_argument('--was', choices=['wrong', 'fixed', 'unknown'], help='for an old review comment: was it wrong all along, or fixed since?')

    sg = sub.add_parser('sign'); sg.add_argument('monster'); sg.add_argument('--by', default='sg')

    sl = sub.add_parser('slay'); sl.add_argument('monster')
    sl.add_argument('--by', default='sg'); sl.add_argument('--loot', help='file or inline JSON')

    pr = sub.add_parser('progress'); pr.add_argument('text'); pr.add_argument('--who', default='sg')
    pr.add_argument('--done', action='store_true', help='this teammate is finished')

    qu = sub.add_parser('quest', help='put up the notice'); qu.add_argument('json', help='file or inline JSON')
    sub.add_parser('who', help='the party, as launch notes')
    pl = sub.add_parser('play', help="on Auto: one action in the Hand's seat")
    pl.add_argument('kind', choices=B.AUTO_MAY); pl.add_argument('monster', nargs='?')
    for o in ('--text', '--to', '--file', '--line', '--item'):
        pl.add_argument(o)
    rs = sub.add_parser('rest', help='on Auto, once the delve is over: give the seat back'); rs.add_argument('why')
    po = sub.add_parser('propose', help='a teammate would rather test it than argue')
    po.add_argument('monster'); po.add_argument('who'); po.add_argument('how'); po.add_argument('--why', default='')
    ho = sub.add_parser('howto', help='the quickest real test for a monster; the player sees it under Test it')
    ho.add_argument('monster'); ho.add_argument('text')
    te = sub.add_parser('tested', help='the result of a test the Hand asked for')
    te.add_argument('--was', choices=['wrong', 'fixed', 'unknown'], help='when it is false, and an old review comment said it')
    te.add_argument('monster'); te.add_argument('verdict', choices=list(B.VERDICTS))
    te.add_argument('--how', required=True, help='what was done and what it showed, in plain words')
    te.add_argument('--cmd', dest='cmdline', help='the command, so anyone can run it again')
    te.add_argument('--out', help='its output: text, or a file holding it')
    te.add_argument('--shot', action='append', help='a screenshot; repeat for more')
    ad = sub.add_parser('advise', help='what you would put in the review, shown to the player in Finish')
    ad.add_argument('monster', help='or c3 for the false positive in chest 3'); ad.add_argument('v', choices=['keep', 'skip', 'yours']); ad.add_argument('--why', default='')
    lo = sub.add_parser('looked', help='what the documentation says about it')
    lo.add_argument('monster'); lo.add_argument('verdict', choices=list(B.DOCS))
    lo.add_argument('--what', required=True, help='what it says and what that means here, in plain words, for which version')
    lo.add_argument('--src', help='the page, or a file in the repo'); lo.add_argument('--quote', help='the sentence that says so, word for word')
    lo.add_argument('--for', dest='who', help='the teammate who wanted to know')
    c = sub.add_parser('cast', help='record who is playing whom')
    c.add_argument('who', nargs='+', metavar='who=model')
    wt = sub.add_parser('want', help='a teammate asks for something from the pack')
    wt.add_argument('who'); wt.add_argument('item'); wt.add_argument('--why', required=True); wt.add_argument('--for', dest='to')
    ch = sub.add_parser('chest', help='one old comment in full'); ch.add_argument('chest')
    ck = sub.add_parser('crack', help='a teammate checked an old comment')
    ck.add_argument('chest'); ck.add_argument('who'); ck.add_argument('what', choices=list(B.INSIDE)); ck.add_argument('--proof', required=True)
    se = sub.add_parser('second', help='another teammate checked it too')
    se.add_argument('chest'); se.add_argument('who'); se.add_argument('what', choices=[*B.INSIDE, 'mimic', 'unsure']); se.add_argument('--why', required=True)
    sk = sub.add_parser('stuck', help='they could not tell'); sk.add_argument('chest'); sk.add_argument('who'); sk.add_argument('--why', required=True)
    sub.add_parser('look', help='end the scatter; your own look at the code')
    sub.add_parser('huddle', help='end your look; the party hears each other, and you')
    t = sub.add_parser('take', help="answer a teammate's finding")
    t.add_argument('monster'); t.add_argument('who')
    t.add_argument('stance', choices=list(B.STANCES)); t.add_argument('text')

    d = sub.add_parser('do', help='make several moves from a JSON file: a list of argument lists')
    d.add_argument('json')
    sub.add_parser('hand-back', help='give the turn back to the Hand')
    sh = sub.add_parser('show', help='print the board')
    sh.add_argument('--monster', help='just this one, with its exchanges numbered')
    sub.add_parser('take-over', help='stop the called-back SnarkGirl and take the table')
    pk = sub.add_parser('park', help='a test nobody here can run: keep it, without holding up the turn')
    pk.add_argument('monster'); pk.add_argument('--why', required=True)
    rt = sub.add_parser('retract', help='withdraw an exchange that did not hold up, and give the HP back')
    rt.add_argument('monster'); rt.add_argument('exchange', type=int); rt.add_argument('--why', required=True)
    la = sub.add_parser('later', help='in a campaign: does a later PR already fix it?')
    la.add_argument('monster'); la.add_argument('verdict', choices=['fixed', 'open'])
    la.add_argument('--pr', type=int); la.add_argument('--why', required=True, help='what you saw there, for the PR author')
    an = sub.add_parser('amend', help='correct a card, or say why it stands; the review is written from it')
    an.add_argument('monster'); an.add_argument('--because', required=True, help='what changed your mind, or why it stands')
    an.add_argument('--ttl', help='the finding in one line, for the PR author')
    an.add_argument('--why', help='the explanation, for the PR author'); an.add_argument('--ev'); an.add_argument('--sev')
    an.add_argument('--cleared', help='for one that fled: what proved it harmless, for the PR author')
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
            st = B.load(delve.board_path(sid))
            return exchanges(st, a.monster) if a.monster else show(st, sid)
        if a.cmd == 'chest':
            return print(crew.about_chest(B.need_chest(B.load(delve.board_path(sid)), a.chest)))
        if a.cmd == 'take-over':
            if keeper.ME:
                raise B.Refused('You already have it.')
            keeper.remember(sid)
            with B.transaction(delve.board_path(sid)) as st:
                st['keeper'] = False
                st['hands']['terminal'] = time.time()
            if not keeper.running(sid):
                return print('nobody else has the table.')
            keeper.dismiss(sid)
            return print('the table is yours. Run `show` before you do anything.')
        if a.cmd == 'do':
            moves = blob(a.json)
            waits = pauses([str(argv[0]) if argv else '' for argv in moves])
            for n, argv in enumerate(moves, 1):
                m = parser().parse_args(
                    [json.dumps(x) if isinstance(x, (dict, list)) else str(x) for x in argv])
                if m.cmd not in MOVES:
                    raise B.Refused('Move %d: `do` only makes moves on the board, not "%s".' % (n, m.cmd))
                try:
                    done = move(sid, m)
                except B.Refused as e:
                    raise B.Refused('Move %d (%s) and everything after it was not made. %s' % (n, m.cmd, e))
                print(done, flush=True)
                time.sleep(waits[n - 1])           # outside the lock: the player can still talk
            return
        if a.cmd == 'who':
            return who(B.load(delve.board_path(sid)))
        done = move(sid, a)
    except B.Refused as e:
        sys.exit('REFUSED: %s' % e)
    print(done)


if __name__ == '__main__':
    main()
