"""The Delve — tests for the rules, the storage, sessions, the server and the ending.

    python -m unittest test_delve        # from this directory, no dependencies
"""
import http.server, io, json, os, shutil, subprocess, sys, tempfile, threading, time, unittest
from unittest import mock
import urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import board as B
import campaign
import cave
import chests
import crew
import delve
import dm
import ending
import heroes
import jobs
import lab
import keeper
import party as P
import plain
import visits

F = 'src/Foo.cs'


def table(**mon):
    st = B.blank({'number': 1, 'title': 'fix: ping @someone', 'sha': 'abc123456', 'head': 'abc123456' + 'f' * 31,
                  'author': 'x', 'repo': 'me/app'})
    st['party'] = json.loads(json.dumps(P.assemble([(i, None) for i in ('oracle', 'ranger', 'delver')])))
    st['files'] = {F: {'path': F, 'lines': [{'t': 'ctx', 'n': 10, 'c': 'using X;'},
                                            {'t': 'add', 'n': 11, 'c': 'var x = 1;'}]},
                   'src/Dark.cs': {'path': 'src/Dark.cs', 'lines': []}}
    st['rooms'] = [{'f': f, 'short': f.split('/')[-1], 'adds': 1, 'dels': 0, 'n': 0, 'commits': 0}
                   for f in st['files']]
    B.add_monster(st, monster(**mon))
    return st


def monster(**kw):
    m = dict(name='The Wyrm', ttl='it breaks', why='because', ev='var x = 1;', file=F,
             by='oracle', sev='high', hp=2, no=11)
    m.update(kw)
    return m


def do(st, kind, **kw):
    if kind == 'weigh':
        kw.setdefault('claim', 'is this right?')
    return B.apply(st, dict(kind=kind, **kw))


def talk(st):
    """On to the huddle, with SnarkGirl's look in between."""
    if st['phase'] == 'scatter':
        B.look(st)
    B.huddle(st)


def back(st):
    if B.skipped_look(st):
        B.look(st)
    B.hand_back(st)


class Rules(unittest.TestCase):
    def refused(self, needle, fn, *a, **kw):
        with self.assertRaises(B.Refused) as e:
            fn(*a, **kw)
        self.assertIn(needle, str(e.exception))

    def cornered(self):
        st = table()
        do(st, 'weigh', monster=1)
        B.damage(st, 1, 2, 'delver', '`x` is null', 'ow', back=1)
        st['turn'] = 'hand'
        return st

    def test_two_cents_on_anything_without_picking_a_fight(self):
        st = self.cornered()
        B.add_monster(st, monster(name='Two'))
        ap = B.hand(st)['ap']
        self.refused('Say what you think', do, st, 'weigh', monster=2, claim=' ')
        do(st, 'weigh', monster=2)
        do(st, 'weigh', monster=1, claim='the caller holds the lock, so it is fine')      # a cornered one, and in its favour
        self.assertEqual((st['turn'], B.hand(st)['ap'], st['eng']), ('hand', ap - 2, {}))
        hp = B.hand(st)['hp']
        B.damage(st, 2, 1, 'hand', defence='guarded at Foo.cs:12', back=3)
        B.flee(st, 1, 'sg', 'the caller holds the lock')
        self.assertEqual((B.hand(st)['hp'], B.unanswered(st)), (hp - 1, []), 'one at most, however good the answer')
        B.hand(st)['ap'] = 0
        self.refused('Not enough AP', do, st, 'weigh', monster=2)

    def test_looking_it_up(self):
        st = table()
        do(st, 'lookup', monster=1, how='is it safe to call twice?')
        self.assertEqual((st['turn'], st['open'][0]['kind']), ('hand', 'lookup'), 'the turn goes on')
        self.refused('already being looked up', do, st, 'lookup', monster=1)
        B.settle(st)
        self.assertTrue(st['open'], 'talking is not looking it up')
        self.refused('what the docs say', B.settle, st, 1)
        self.refused('Still waiting on you: #1 lookup', B.hand_back, st)
        page = 'https://example.com/docs(8)'
        self.refused('the sentence on it', B.looked, st, 1, 'against', 'fine in 8.0', page)
        self.refused('Quote the sentence', B.looked, st, 1, 'against', 'fine in 8.0', page, 'x' * 501)
        for bad in ('C:/Users/me/x.md', '/etc/x', '~/x', 'javascript:alert(1)', 'https://a b', 'file:///x'):
            self.refused('able to open it', B.looked, st, 1, 'against', 'fine', bad, 'q')
        self.refused('Say it without', B.looked, st, 1, 'silent', 'the Ranger looked')
        B.looked(st, 1, 'against', 'fine in 8.0', page, 'Safe to call twice.')
        self.assertEqual((st['open'], st['monsters'][0]['hp'], st['monsters'][0]['looks'][0]['by']), ([], 2, 'hand'))
        self.assertIn('docs say otherwise', B.disputed(st, st['monsters'][0])[0])
        r = ending.review(st, [1])
        self.assertIn('(the documentation says otherwise) fine in 8.0 \u201cSafe to call twice.\u201d [Source](<%s>)' % page, json.dumps(r, ensure_ascii=False))
        B.amend(st, 1, 'still wrong in 7.0', ttl='it breaks in 7.0')
        self.assertEqual(B.disputed(st, st['monsters'][0]), [])
        B.flee(st, 1, 'sg', 'nothing runs 7.0')
        self.assertIn([5, 'had The Wyrm looked up'], heroes.earned(st)['hand'])

    def test_finish_starts_out_the_way_she_advises(self):
        st = self.cornered()
        text = ending.report(st)
        self.assertEqual(ending.default_picks(st), [])
        self.assertEqual([m['id'] for m in B.unadvised(st)], [1])
        self.refused('Say why', B.advise, st, 1, 'skip')
        B.advise(st, '1', 'skip', 'nobody would act on it')
        self.assertEqual((B.unadvised(st), ending.default_picks(st), ending.report(st)), ([], [], text), 'her reasons stay out of the file')
        B.advise(st, 1, 'keep', 'worth asking')
        self.assertEqual(ending.default_picks(st), [1])
        self.assertIn('Question', json.dumps(ending.review(st)))
        st['monsters'][0]['st'] = 'slain'
        self.assertEqual(ending.default_picks(st), [1], 'no word on it now, and it was signed')
        B.advise(st, 1, 'skip', 'small')
        self.assertEqual(ending.default_picks(st), [])
        B.advise(st, 1, 'yours')
        self.assertEqual(ending.default_picks(st), [1])
        st['monsters'][0]['st'] = 'wounded'
        B.advise(st, 1, 'skip', 'nobody would act on it')
        self.assertNotIn('nobody would act', json.dumps(ending.review(st, [1])))
        B.amend(st, 1, 'narrower', ttl='it breaks on Tuesdays')
        self.assertIsNone(B.advised(st, 1), 'that was about the old words')
        B.advise(st, 1, 'yours')
        self.assertEqual(B.unadvised(st), [])
        B.flee(st, 1, 'sg', 'guarded')
        self.assertEqual([m['id'] for m in B.unadvised(st)], [1], 'it is something else now')
        do(st, 'raise', claim='x', file=F)
        B.add_monster(st, monster(name='Two', by='hand'))
        do(st, 'banish', monster=2, note='x')
        self.refused('either way', B.advise, st, 2, 'keep', 'x')

    def test_a_teammate_or_snarkgirl_can_have_it_looked_up_without_a_click(self):
        st = table()
        B.looked(st, 1, 'backs', 'as it says', 'docs/api.md', 'Never call twice.', who='ranger')
        B.looked(st, 1, 'silent', 'not in the reference or the changelog')
        self.assertEqual([d['by'] for d in st['monsters'][0]['looks']], ['ranger', 'sg'])
        do(st, 'lookup', monster=1)
        B.park(st, 1, 'needs the terminal')
        self.assertEqual(B.pressing(st), [])
        do(st, 'banish', monster=1)
        self.assertEqual(st['open'], [])
        self.refused('banished', B.looked, st, 1, 'silent', 'x')

    def test_a_refusal_changes_nothing(self):
        st = table()
        before = json.dumps(st)
        self.refused('Say what you think', do, st, 'weigh', monster=1, claim='')
        self.refused('knows how to', do, st, 'engage', monster=1)
        self.refused('knows how to', do, st, 'cheat')
        self.assertEqual(before, json.dumps(st))

    def test_everything_the_hand_says_reaches_the_log(self):
        st = table()
        for kind, kw in (('say', {'text': 'hi'}), ('raise', {'claim': 'odd', 'file': F, 'line': 11}),
                         ('run', {'cmd': 'make'})):
            n = len(st['log'])
            do(st, kind, **kw)
            self.assertEqual(len(st['log']), n + 1, kind)
        self.assertEqual([a['id'] for a in st['actions']], [1, 2, 3])

    def test_steer_works_out_of_turn(self):
        st = table()
        st['turn'] = 'party'
        do(st, 'steer', text='look left')
        self.assertEqual(st['log'][-1]['text'], 'look left')

    def test_banished_stays_gone(self):
        st = table()
        do(st, 'weigh', monster=1)
        st['turn'] = 'hand'
        do(st, 'banish', monster=1, note='meh')
        self.refused('stays gone', do, st, 'weigh', monster=1)
        self.refused('off the board', B.damage, st, 1, 1, 'delver')

    def test_anything_can_be_banished_for_free(self):
        st = self.cornered()
        B.add_monster(st, monster(name='Untouched'))
        B.add_monster(st, monster(name='Theirs'))
        B.add_monster(st, monster(name='In the lab'))
        st['eng'] = {'3': 'delver'}
        do(st, 'test', monster=4)
        st['turn'], B.hand(st)['ap'] = 'hand', 0
        for i in (1, 2, 3, 4):
            do(st, 'banish', monster=i, note='not worth it')
        self.assertEqual((st['turn'], B.live_monsters(st), st['open'], st['eng']), ('hand', [], [], {}))
        self.refused('stays gone', do, st, 'call', monster=1)

    def test_on_auto_she_can_banish_with_a_reason(self):
        st = table()
        st['auto'] = {'since': 1, 'at': 1}
        self.refused('why it is not worth it', B.play, st, 'banish', monster=1)
        B.play(st, 'banish', monster=1, note='a matter of taste')
        self.assertEqual(st['verdicts']['1'], {'v': 'banished', 'note': 'a matter of taste', 'auto': True})
        self.assertIn('a matter of taste', st['log'][-1]['text'])

    def test_a_kill_needs_zero_hp_and_every_signature(self):
        st = table()
        self.refused('not cornered', B.slay, st, 1, 'sg')
        self.refused('not cornered', B.sign, st, 1, 'sg')
        st = self.cornered()
        self.refused('Only the Hand', B.sign, st, 1, 'hand')
        B.sign(st, 1, 'sg')
        self.refused('oracle, hand', B.slay, st, 1, 'sg')
        do(st, 'call', monster=1)
        self.refused('oracle', B.slay, st, 1, 'sg')
        B.sign(st, 1, 'oracle')
        B.slay(st, 1, 'sg', loot={'id': 'p', 'n': 'Tonic', 'kind': 'potion', 'ap': 2})
        self.assertEqual(st['monsters'][0]['st'], 'slain')
        self.assertIn('p', st['items'])

    def test_the_hands_argument_must_be_answered(self):
        st = table()
        do(st, 'weigh', monster=1)
        st['turn'] = 'hand'
        self.refused('owes the Hand', B.hand_back, st)
        B.damage(st, 1, 1, 'delver', 'mine', 'no', back=0)
        self.assertIsNone(st['bouts']['1'][0]['defence'], 'a teammate must not take the reply')
        B.damage(st, 1, 0, 'hand', defence='it is clamped', back=0)
        self.assertEqual(st['bouts']['1'][0]['defence'], 'it is clamped')
        self.assertEqual((st['log'][-1]['who'], st['log'][-1]['text']), ('sg', 'it is clamped'), 'she says it, not the Hand')
        back(st)

    def test_hand_only_monsters_ignore_reading(self):
        st = table(hand=1)
        self.refused('live run', B.damage, st, 1, 1, 'delver')
        B.damage(st, 1, 1, 'hand', 'the build failed')

    def test_half_filled_monsters_are_refused(self):
        st = table()
        self.refused('missing: ttl, ev, file, by', B.add_monster, st,
                     {'name': 'X', 'why': 'y', 'sev': 'MED', 'room': F, 'found_by': 'oracle'})
        self.assertEqual(B.add_monster(st, monster(sev='CRITICAL', file='Foo.cs'))['sev'], 'high')

    def test_monsters_pin_by_line_number(self):
        self.assertEqual(table()['monsters'][0]['line'], 1)

    def test_accessories_are_not_spent(self):
        st = table()
        st['items'] = {'c': {'n': 'Compass', 'kind': 'accessory'}, 'p': {'n': 'Tonic', 'kind': 'potion', 'ap': 2}}
        self.refused('worn, not spent', do, st, 'item', item='c')
        B.hand(st)['ap'] = 1
        do(st, 'item', item='p')
        self.assertEqual((B.hand(st)['ap'], list(st['items'])), (3, ['c']))

    def test_party_ap_is_spent_and_regained(self):
        st = table()
        B.spend(st, 'oracle', 4)
        self.refused('has 0 AP', B.spend, st, 'oracle', 1)
        do(st, 'endturn')
        self.assertEqual(B.member(st, 'oracle')['ap'], 1)

    def test_coverage_is_what_they_really_read(self):
        st = table()
        self.assertEqual(B.unexplored(st), ['src/Dark.cs'])
        self.refused('Nope.cs', B.read, st, 'oracle', ['Dark.cs', 'Nope.cs'])
        self.assertEqual(B.unexplored(st), ['src/Dark.cs'], 'all or nothing')
        self.refused('not a teammate', B.read, st, 'hand', ['Dark.cs'])
        B.read(st, 'oracle', ['Dark.cs'])
        self.assertEqual((B.unexplored(st), B.member(st, 'oracle')['read']), ([], ['Dark.cs']))

    def test_nobody_is_told_what_they_are_bad_at(self):
        st = table()
        st['pr']['worktree'] = '/x'
        text = crew.brief(st, B.member(st, 'oracle'), 'go', False)
        self.assertIn('best at HIST', text)
        for stat in ('CODE', 'BLAST', 'DATA', 'WARD'):
            self.assertNotIn(stat, text)


class Huddle(unittest.TestCase):
    refused = Rules.refused

    def scatter(self):
        st = table()
        do(st, 'endturn')
        B.add_monster(st, monster(name='Fresh', by='ranger'))
        return st

    def test_a_scatter_finding_must_be_heard_before_the_turn_goes_back(self):
        st = self.scatter()
        self.refused('Call the huddle', B.take, st, 2, 'oracle', 'back', 'yes')
        self.refused('weighed in on Fresh', B.hand_back, st)
        talk(st)
        self.refused('weighed in on Fresh', B.hand_back, st)
        self.refused('Somebody else', B.take, st, 2, 'ranger', 'back', 'I am right')
        self.refused('Say why', B.take, st, 2, 'oracle', 'refute', ' ')
        B.take(st, 2, 'oracle', 'refute', 'dev already fixed it')
        back(st)
        self.assertEqual((st['turn'], st['phase']), ('hand', None))

    def test_older_and_refuted_findings_do_not_block(self):
        st = self.scatter()
        talk(st)
        B.flee(st, 2, 'oracle', 'proven fine')
        B.add_monster(st, monster(name='Born of the huddle', by='delver'))
        back(st)

    def test_progress_keeps_one_lane_each(self):
        st = self.scatter()
        B.progress(st, 'reading', 'oracle')
        B.progress(st, 'walking', 'ranger')
        self.assertEqual([s['st'] for s in st['progress']], ['run', 'run'])
        B.progress(st, 'back', 'oracle', 'done')
        self.assertEqual([s['st'] for s in st['progress']], ['done', 'run', 'done'])

    def test_cast(self):
        st = table()
        B.cast(st, 'oracle', 'some-model')
        self.assertIn('The Oracle (some-model)', ending.report(st))
        self.refused('not a teammate', B.cast, st, 'hand', 'x')


QUEST = {'name': 'The Q', 'what': 'a', 'why': 'b', 'pools': {'solid': [{'model': 'm1', 'label': 'M1'}, {'model': 'm2', 'label': 'M2'}]}}


class Waiting(unittest.TestCase):
    refused = Rules.refused

    def test_a_teammate_asked_by_name_has_to_answer(self):
        st = table()
        do(st, 'say', text='all good?', to=['all'])
        self.assertEqual(st['mail'], [], 'SnarkGirl answers for the table')
        do(st, 'say', text='why there?', to=['ranger', 'sg'])
        st['turn'] = 'party'
        self.refused('The Ranger, to "why there?"', B.hand_back, st)
        p = B.member(st, 'ranger')
        st['pr']['worktree'] = 'w'
        for again in (False, True):
            self.assertIn('why there?', crew.brief(st, p, 'go', again))
        self.assertNotIn('why there?', crew.brief(st, B.member(st, 'oracle'), 'go', False))

    def test_a_raise_stays_open_until_it_is_ruled_on(self):
        st = table()
        do(st, 'raise', file=F, line=11, idx=1, claim='odd')
        self.assertEqual([(o['id'], o['idx']) for o in st['open']], [(1, 1)])
        st['turn'] = 'party'
        self.refused('Still waiting on you: #1 raise', B.hand_back, st)
        B.add_monster(st, monster(by='delver'))
        self.assertTrue(st['open'], "a teammate's finding is not a ruling")
        B.add_monster(st, monster(by='hand'))
        self.assertFalse(st['open'])

    def test_with_two_open_she_has_to_say_which(self):
        st = table()
        do(st, 'raise', file=F, claim='a')
        do(st, 'run', cmd='make')
        B.settle(st)
        self.assertEqual(len(st['open']), 2)
        self.refused('Nothing with the id 9', B.settle, st, 9)
        B.settle(st, 1)
        self.assertEqual([o['kind'] for o in st['open']], ['run'])

    def test_a_question_is_answered_once_on_any_turn(self):
        st = table()
        e = B.note(st, 'sg', 'Want a ticket?')
        B.ask(st, e, ['Draft it', 'No'])
        st['turn'] = 'party'
        self.refused('not asking', do, st, 'choose', offer=7, pick=0)
        self.refused('not one of', do, st, 'choose', offer=1, pick=2)
        do(st, 'choose', offer=1, pick=0)
        a = st['actions'][-1]
        self.assertEqual((a['text'], a['about'], e['chosen']), ('Draft it', 'Want a ticket?', 0))
        self.refused('already answered', do, st, 'choose', offer=1, pick=1)


class Auto(unittest.TestCase):
    refused = Rules.refused

    def test_she_plays_by_the_same_rules_and_leaves_her_mark(self):
        st = table()
        self.refused('Auto is off', B.play, st, 'endturn')
        do(st, 'auto', on=True)
        self.refused('Turn Auto off', do, st, 'weigh', monster=1)
        do(st, 'say', text='go on then')
        for kind, kw in (('run', {'cmd': 'x'}), ('choose', {'offer': 1, 'pick': 0}), ('auto', {'on': False}), ('say', {'text': 'x'})):
            self.refused('Not on auto', B.play, st, kind, **kw)
        B.play(st, 'weigh', monster=1, claim='hm?')
        self.assertTrue(st['log'][-1]['auto'])
        self.assertEqual((st['turn'], B.hand(st)['ap']), ('hand', 4))
        B.damage(st, 1, 2, 'hand', defence='fine', back=0)
        B.play(st, 'endturn')
        self.refused('not your turn', B.play, st, 'endturn')
        back(st)
        B.play(st, 'call', monster=1)
        self.assertEqual(st['sign']['1'], {'hand': 'auto'})
        B.sign(st, 1, 'oracle')
        B.sign(st, 1, 'sg')
        B.slay(st, 1, 'sg')
        self.assertIn('Signed by The Hand, ', ending.report(st))
        self.assertNotIn('on auto', ending.report(st))
        self.refused('Say it without', B.play, st, 'weigh', monster=1, claim='as the Ranger said')

    def test_only_the_hand_or_the_end_turns_it_off(self):
        st = table(hp=3)
        do(st, 'auto', on=True)
        for _ in range(3):
            B.play(st, 'endturn')
            back(st)
            self.refused('Auto stays on', B.rest, st, 'I think I am done')
        do(st, 'auto', on=False)
        self.refused('took their turns back', B.play, st, 'endturn')
        do(st, 'auto', on=True)
        st['visited'] = [r['f'] for r in st['rooms']]
        self.refused('Auto stays on', B.rest, st, 'something still stands')
        st['monsters'][0]['hp'] = 0
        self.assertEqual([m['id'] for m in B.undecided(st)], [1])
        self.refused('Still up: The Wyrm', B.rest, st, 'only a judgement call is left')
        B.play(st, 'call', monster=1)
        for w in ('oracle', 'sg'):
            B.sign(st, 1, w)
        B.slay(st, 1, 'sg')
        self.refused('have not said about: The Wyrm', B.rest, st, 'done')
        B.advise(st, 1, 'skip', 'right, but small')
        B.rest(st, 'done')
        self.assertIsNone(st['auto'])
        st = table()
        do(st, 'auto', on=True)
        B.hand(st)['hp'] = 0
        self.refused('Still up', B.rest, st, 'the last stand')
        B.play(st, 'banish', monster=1, note='a matter of taste')
        B.rest(st, 'the last stand')

    def test_a_parked_test_is_no_reason_to_leave_one(self):
        st = table()
        do(st, 'test', monster=1)
        B.park(st, 1, 'needs a headset')
        self.assertEqual([m['id'] for m in B.undecided(st)], [1])
        st['monsters'][0].update(hp=0, st='wounded')
        st['sign']['1'] = {'hand': 1, 'sg': 1, 'oracle': 1}
        B.slay(st, 1, 'sg')
        self.assertEqual(st['open'], [])
        B.tested(st, 1, 'real', 'ran it on a headset', out='boom')
        self.assertEqual(len(st['monsters'][0]['tests']), 1, 'the result can still come in')


class HitPoints(unittest.TestCase):
    refused = Rules.refused

    def hp(self, st, who):
        return B.member(st, who)['hp']

    def test_fighting_hurts_whoever_does_it_and_only_a_kill_pays(self):
        st = table(sev='med')
        do(st, 'weigh', monster=1)
        B.damage(st, 1, 0, 'hand', defence='it is guarded', back=0)
        self.assertEqual((self.hp(st, 'hand'), st['bouts']['1'][0]['bite']), (8, 0), 'a weak answer hurts nobody')
        B.damage(st, 1, 2, 'ranger', '`x` is null', 'line 12 guards it', back=3)
        self.assertEqual((self.hp(st, 'ranger'), self.hp(st, 'oracle')), (4, 5))
        for w in ('oracle', 'sg'):
            B.sign(st, 1, w)
        st['turn'] = 'hand'
        do(st, 'call', monster=1)
        B.slay(st, 1, 'sg')
        potion = next(iter(st['items'].values()))
        self.assertEqual((potion['hp'], potion['kind']), (2, 'potion'))
        st = table(sev='high')
        do(st, 'weigh', monster=1)
        B.flee(st, 1, 'sg', 'the caller checks')
        self.assertEqual((self.hp(st, 'hand'), st['items']), (8, {}), 'no kill, no reward')

    def test_items(self):
        st = table()
        st['items'] = {'p': {'n': 'Tonic', 'kind': 'potion', 'hp': 3}, 'a': {'n': 'Mail', 'kind': 'accessory', 'armor': 1, 'worn': 'hand'}}
        self.refused('waste', do, st, 'item', item='p')
        self.refused('nobody called', do, st, 'item', item='p', to='bard')
        B.member(st, 'ranger')['hp'] = 0
        do(st, 'item', item='p', to='ranger')
        self.assertEqual((self.hp(st, 'ranger'), 'p' in st['items']), (3, False))
        self.refused('Already wearing', do, st, 'item', item='a')
        do(st, 'item', item='a', to='ranger')
        m = st['monsters'][0]
        self.assertEqual([B.hurt(st, 'ranger', 3, m), B.hurt(st, 'ranger', 1, m), B.hurt(st, 'hand', 3, m)], [2, 1, 3])
        for bad in ({'n': 'x', 'hp': 9}, {'n': 'x', 'armor': 5}, {'n': 'x', 'ap': '2'}):
            self.refused('', B.spoils, m, bad)

    def test_a_monster_left_alone_attacks_whoever_found_it(self):
        st = table()                                              # found by the oracle in round 1
        for want in (5, 4, 3):
            st['turn'] = 'hand'
            do(st, 'endturn')
            self.assertEqual(self.hp(st, 'oracle'), want)
        B.damage(st, 1, 0, 'delver', 'what about this?', 'no', back=0)
        st['turn'] = 'hand'
        do(st, 'endturn')
        self.assertEqual(self.hp(st, 'oracle'), 3, 'somebody dealt with it')
        for n in range(4):
            B.add_monster(st, monster(name='Extra %d' % n))
        st['round'] += 5
        B.prowl(st)
        self.assertEqual(self.hp(st, 'oracle'), 1, 'at most 2 in one round')

    def test_a_fallen_teammate_does_not_hold_up_the_table(self):
        st = table(sev='high')
        do(st, 'say', text='hello?', to=['oracle'])
        do(st, 'endturn')
        B.add_monster(st, monster(name='Fresh', by='ranger'))
        for who in ('oracle', 'delver'):
            B.hurt(st, who, 99, st['monsters'][0])
        self.assertFalse(B.last_stand(st), 'the ranger still stands')
        self.refused('land it as sg', B.damage, st, 1, 1, 'oracle', 'one more')
        back(st)                                           # nobody else can weigh in, and the oracle cannot answer
        st['monsters'][0]['hp'] = 0
        for w in ('sg',):
            B.sign(st, 1, w)
        do(st, 'call', monster=1)
        self.refused('still standing', B.slay, st, 1, 'sg')
        B.sign(st, 1, 'ranger')
        B.slay(st, 1, 'sg')

    def test_the_last_stand(self):
        st = table()
        B.add_monster(st, monster(name='Other', hp=3))
        B.member(st, 'hand')['hp'] = 1
        do(st, 'weigh', monster=1)
        st['items'] = {'p': {'n': 'Tonic', 'kind': 'potion', 'hp': 2}}
        B.damage(st, 1, 2, 'hand', defence='fair', back=0)
        B.hurt(st, 'hand', 1, st['monsters'][1])
        self.assertTrue(B.last_stand(st))
        self.assertIn('last stand', st['log'][-1]['text'])
        back(st)
        for kind, kw in (('endturn', {}), ('weigh', {'monster': 2}), ('lookup', {'monster': 2}), ('test', {'monster': 2}), ('raise', {'claim': 'x', 'file': F})):
            self.refused('last stand', do, st, kind, **kw)
        do(st, 'call', monster=1)
        B.hand(st)['ap'] = 0
        do(st, 'banish', monster=2, note='not worth it')
        self.assertEqual(st['turn'], 'hand')
        do(st, 'item', item='p')
        self.assertFalse(B.last_stand(st), 'a potion turns it around')
        do(st, 'endturn')
        for p in st['party'][:-1]:
            p['hp'] = 0
        st['turn'] = 'hand'
        self.assertTrue(B.last_stand(st), 'alone counts too')

    def test_falling_as_the_round_ends_does_not_start_another(self):
        st = table()
        for p in st['party'][:2] + st['party'][-1:]:
            p['hp'] = 1
        st['monsters'][0].update(by='hand', moved=-5)
        do(st, 'endturn')
        self.assertEqual((B.last_stand(st), st['turn']), (True, 'hand'))

    def test_a_delve_from_before_hp_goes_on_without_it(self):
        st = table()
        for p in st['party']:
            del p['hp'], p['hpmax']
        do(st, 'weigh', monster=1)
        B.damage(st, 1, 2, 'hand', defence='fair', back=0)
        st['round'] += 9
        B.prowl(st)
        self.assertFalse(B.last_stand(st))
        for w in ('oracle', 'sg'):
            B.sign(st, 1, w)
        st['turn'] = 'hand'
        do(st, 'call', monster=1)
        B.slay(st, 1, 'sg')
        self.assertEqual(st['items'], {})


class CalledIn(unittest.TestCase):
    refused = Rules.refused

    def table(self):
        st = table()
        st['tavern'] = {'pools': {'solid': [{'model': 'm', 'label': 'M'}]}}
        return st

    def test_into_a_free_seat(self):
        st = self.table()
        for bad, kw in (('already with you', {'who': 'ranger'}), ('Nobody called', {'who': 'x'}), ('behind the bar', {'who': 'warden', 'model': 'z'})):
            self.refused(bad, do, st, 'summon', **dict({'model': 'm'}, **kw))
        do(st, 'summon', who='warden', model='m', text='who may open this?', heroes={'warden': heroes.sheet(150)})
        w = B.member(st, 'warden')
        self.assertEqual((w['hp'], w['apmax'], B.hand(st)['ap'], st['party'][-1]['id'], st['turn']), (9, 6, 3, 'hand', 'hand'))
        self.assertNotIn('heroes', st['actions'][-1])
        self.assertEqual(st['mail'][0]['to'], 'warden')
        do(st, 'endturn')
        st['pr']['worktree'] = '/x'
        text = crew.brief(st, w, 'go', False)
        self.assertTrue('JUST BEEN CALLED IN' in text and 'who may open this?' in text and 'it breaks' in text)
        self.assertNotIn('JUST BEEN', crew.brief(st, B.member(st, 'ranger'), 'go', False))

    def test_a_full_table_swaps_wounds_and_all(self):
        st = self.table()
        do(st, 'summon', who='warden', model='m')
        B.hand(st)['ap'] = 5
        self.refused('Say who goes home', do, st, 'summon', who='bard', model='m')
        B.member(st, 'oracle').update(hp=2)                        # 2 of 5, and it found the only monster
        st['eng']['1'] = 'oracle'
        do(st, 'summon', who='bard', model='m', swap='oracle')
        self.assertEqual((B.member(st, 'bard')['hp'], len(B.seated(st)), st['eng']), (3, 4, {}))
        self.assertNotIn('oracle', [p['id'] for p in B.mates(st)])
        st['monsters'][0]['hp'] = 0
        for w in ('sg', 'ranger'):
            B.sign(st, 1, w)
        do(st, 'call', monster=1)
        B.slay(st, 1, 'sg')
        self.assertIn('found The Wyrm', [w for _, w in heroes.earned(st)['oracle']], 'what they found is still theirs')
        self.assertNotIn('oracle', [p['id'] for p in campaign.left_behind(st)['party']])
        B.hand(st)['ap'] = 5
        B.member(st, 'delver')['hp'] = 0
        self.refused('keeps the seat', do, st, 'summon', who='oracle', model='m', swap='delver')
        do(st, 'summon', who='oracle', model='m', swap='bard')     # and back again
        self.assertEqual([p['id'] for p in st['party']].count('oracle'), 1)

    def test_it_cannot_undo_the_last_stand_or_happen_on_auto(self):
        st = self.table()
        do(st, 'auto', on=True)
        self.refused('Not on auto', B.play, st, 'summon', who='bard', model='m')
        do(st, 'auto', on=False)
        for p in B.seated(st):
            p['hp'] = 0
        self.refused('last stand', do, st, 'summon', who='bard', model='m')

    def test_a_small_party_earns_more(self):
        def party_of(n):
            st = table()
            st['party'] = P.assemble([(c, None) for c in ('oracle', 'ranger', 'delver', 'bard')[:n]])
            st['monsters'][0]['st'] = 'slain'
            return sum(n for n, _ in heroes.earned(st)['oracle'])
        self.assertEqual([party_of(n) for n in (1, 2, 3, 4)], [45, 38, 33, 30])


class Asking(unittest.TestCase):
    refused = Rules.refused

    def table(self):
        st = table()
        st['items'] = {'t': {'n': 'Tonic', 'kind': 'potion', 'hp': 2}, 'g': {'n': 'Gold', 'kind': 'potion', 'ap': 1}}
        B.member(st, 'ranger').update(hp=3, ap=2)
        return st

    def test_the_hand_says_yes_or_no_on_any_turn(self):
        st = self.table()
        do(st, 'endturn')
        self.refused('Say what for', B.ask_item, st, 'ranger', 't', ' ')
        self.refused('a waste', B.ask_item, st, 'oracle', 't', 'thirsty')
        B.ask_item(st, 'ranger', 't', 'one more fight')
        self.refused('already asked', B.ask_item, st, 'ranger', 't', 'please')
        B.ask_item(st, 'oracle', 'g', 'the ranger needs time', to='ranger')
        do(st, 'grant', req=1, ok=True)
        self.assertEqual((B.member(st, 'ranger')['hp'], 't' in st['items'], st['turn']), (5, False, 'party'))
        self.refused('Nobody is waiting', do, st, 'grant', req=1, ok=True)
        do(st, 'grant', req=2, ok=False)
        self.assertIn('g', st['items'])
        self.assertEqual(B.requests(st), [])
        st['turn'] = 'hand'
        do(st, 'item', item='g', to='ranger')
        self.assertEqual(B.member(st, 'ranger')['ap'], 4, 'AP can go to a teammate')

    def test_on_auto_snarkgirl_answers(self):
        st = self.table()
        B.ask_item(st, 'ranger', 't', 'one more fight')
        self.refused('Auto is off', B.play, st, 'grant', req=1, ok=True)
        do(st, 'auto', on=True)
        B.play(st, 'grant', req=1, ok=True)
        self.assertTrue(st['log'][-1]['auto'])
        self.assertEqual(B.member(st, 'ranger')['hp'], 5)

    def test_they_are_told_what_would_help(self):
        st = self.table()
        st['pr']['worktree'] = '/x'
        self.assertIn('IN THE PACK', crew.brief(st, B.member(st, 'ranger'), 'go', False))
        st['items'] = {}
        self.assertNotIn('IN THE PACK', crew.brief(st, B.member(st, 'ranger'), 'go', False))


class HerLook(unittest.TestCase):
    """SnarkGirl hunts too, and has more to prove than anyone."""
    refused = Rules.refused

    def looking(self, *read, **kw):
        st = table()
        do(st, 'endturn')
        for who in read:
            B.read(st, who, ['Foo.cs'])
        B.look(st)
        B.add_monster(st, monster(name='Hers', by='sg', **kw))
        return st, st['monsters'][-1]

    def test_her_turn_comes_after_theirs_and_before_the_huddle(self):
        st = table()
        self.refused('once a round', B.look, st)
        do(st, 'endturn')
        self.refused('look first', B.huddle, st)
        self.refused('own look', B.hand_back, st)
        self.refused('still out', B.add_monster, st, monster(by='sg'))
        for who in ('oracle', 'ranger', 'delver'):
            B.read(st, who, ['Dark.cs'])
        B.look(st)
        self.refused('once a round', B.look, st)
        for n in range(B.LOOKS):
            B.add_monster(st, monster(name='N%d' % n, by='sg', file='Dark.cs'))
        self.refused('enough for one look', B.add_monster, st, monster(by='sg', file='Dark.cs'))
        self.refused('weighed in on N0', B.hand_back, st)
        B.huddle(st)
        B.add_monster(st, monster(name='A connection', by='sg'))
        self.assertNotIn('caught', st['monsters'][-1], 'only her look can surprise anyone')
        st = table()
        do(st, 'endturn')
        B.member(st, 'hand')['hp'] = 0
        B.hand_back(st)                                           # the last stand waits for nobody

    def test_she_only_looks_where_somebody_came_back_empty_handed(self):
        st = table()                                              # the oracle found something in Foo.cs
        B.read(st, 'ranger', ['Dark.cs'])                         # last round does not count
        do(st, 'endturn')
        for who in ('oracle', 'ranger', 'delver'):
            B.read(st, who, ['Foo.cs'])
        B.damage(st, 1, 0, 'delver', 'what if?', 'no', back=0)            # in a fight
        B.look(st)
        self.assertEqual([(p['id'], f) for p, f in B.empty_handed(st)], [('ranger', [F])])
        self.refused('not yours to raise', B.add_monster, st, monster(by='sg', file='Dark.cs'))
        B.add_monster(st, monster(name='Hers', by='sg'))
        self.refused('not yours to raise', B.add_monster, st, monster(by='sg'))

    def test_the_one_who_missed_it_is_in_that_fight_now(self):
        st, m = self.looking('ranger', 'delver', sev='med')
        self.assertEqual((m['caught'], st['eng']['2']), ({'who': 'ranger', 'hp': 2}, 'ranger'))
        self.assertEqual(B.member(st, 'ranger')['hp'], 5)
        st['pr']['worktree'] = '/x'
        self.assertIn('YOU ARE IN A FIGHT', crew.brief(st, B.member(st, 'ranger'), 'go', True))
        self.assertNotIn('YOU ARE IN A FIGHT', crew.brief(st, B.member(st, 'delver'), 'go', True))
        B.huddle(st)
        B.take(st, 2, 'delver', 'back', 'I see it too')
        self.refused('weighed in on Hers', B.hand_back, st)       # they have to answer in person
        B.take(st, 2, 'ranger', 'refute', 'guarded upstream')
        B.hand_back(st)
        do(st, 'weigh', monster=2)                               # the player can still have a say
        self.assertEqual(st['eng']['2'], 'ranger')
        st = table()
        do(st, 'endturn')
        B.read(st, 'ranger', ['Foo.cs'])
        B.member(st, 'ranger')['hp'] = 2
        B.look(st)
        B.add_monster(st, monster(by='sg', sev='high'))
        self.assertEqual(B.member(st, 'ranger')['hp'], 1, 'never the last one')

    def test_a_spectre(self):
        st, m = self.looking('ranger', sev='med')
        B.damage(st, 2, 0, 'ranger', 'it is guarded', 'see `x`', back=2)
        st['round'] += 5
        B.prowl(st)
        self.assertEqual((B.member(st, 'ranger')['hp'], m['caught']['hp']), (2, 3), 'it goes on hunting them, not the player')
        B.flee(st, 2, 'ranger', 'guarded upstream')
        self.assertEqual((B.member(st, 'ranger')['hp'], st['eng']), (7, {}))
        self.assertEqual([(i['n'], i['hp'], i['qty']) for i in st['items'].values()], [('Jar of Ectoplasm', 2, 1)])
        self.assertIn('was a spectre', st['log'][-1]['text'])
        self.assertIn([10, 'saw through Hers, which was never real'], heroes.earned(st)['ranger'])
        m.update(st='lurking')
        B.flee(st, 2, 'sg', 'again')
        self.assertEqual(sum(i['qty'] for i in st['items'].values()), 1, 'once')
        st = table()                                              # their own finding is another matter
        B.flee(st, 1, 'oracle', 'my mistake')
        self.assertEqual((st['items'], st['log'][-1]['text'][:13]), ({}, 'The Wyrm fled'))

    def test_a_delve_from_before_hp_has_fights_but_no_wounds(self):
        st = table()
        for p in st['party']:
            del p['hp'], p['hpmax']
        do(st, 'endturn')
        B.read(st, 'ranger', ['Foo.cs'])
        B.look(st)
        B.add_monster(st, monster(by='sg'))
        self.assertEqual(st['eng'], {'2': 'ranger'})
        B.flee(st, 2, 'sg', 'fine')
        self.assertNotIn('hp', B.member(st, 'ranger'))

    def test_a_real_one_is_not(self):
        st, m = self.looking('ranger', sev='med')
        B.huddle(st)
        self.refused('Somebody else has to prove it', B.damage, st, 2, 1, 'sg', 'I am right')
        B.damage(st, 2, 2, 'oracle', 'it really leaks, see `x`')
        B.sign(st, 2, 'sg')
        st['turn'] = 'hand'
        do(st, 'call', monster=2)
        self.refused('a teammate who checked it', B.slay, st, 2, 'sg')
        B.sign(st, 2, 'oracle')
        B.slay(st, 2, 'sg')
        self.assertEqual(B.member(st, 'ranger')['hp'], 5)
        self.assertFalse(any('never real' in why for _, why in heroes.earned(st)['ranger']))


class Testing(unittest.TestCase):
    refused = Rules.refused

    def asked(self, **kw):
        st = table(**kw)
        do(st, 'test', monster=1, how='try it')
        return st

    def test_only_the_hand_can_order_one_and_it_takes_evidence(self):
        st = table()
        self.refused('did not ask', B.tested, st, 1, 'real', 'ran it', out='boom')
        st = self.asked()
        self.assertEqual((st['turn'], st['round'], st['eng']), ('party', 2, {}), 'it ends the turn, and needs no fight')
        st['turn'] = 'hand'
        self.refused('already being tested', do, st, 'test', monster=1)
        self.refused('attach what it showed', B.tested, st, 1, 'real', 'ran it')
        B.settle(st)
        self.assertTrue(st['open'], 'talking does not end a test')
        st['turn'] = 'party'
        self.refused('Still waiting on you: #1 test', B.hand_back, st)

    def test_a_teammate_can_call_for_one(self):
        st = table()
        do(st, 'endturn')
        B.add_monster(st, monster(name='Fresh', by='ranger'))
        talk(st)
        self.refused('Say how', B.propose, st, 2, 'oracle', '')
        self.refused('not a teammate', B.propose, st, 2, 'hand', 'x')
        B.propose(st, 2, 'ranger', 'run it')
        self.refused('weighed in on Fresh', B.hand_back, st)          # calling for a test of your own is not a second opinion
        B.propose(st, 2, 'oracle', 'run it twice', 'quicker than reading')
        back(st)
        m = B.monster(st, 2)
        self.assertEqual((m['settle'], m['wants'], m['hp']), ('run it twice', ['ranger', 'oracle'], 2))
        self.assertIn('asked for a test', '\n'.join(ending.argument(st, m)))
        do(st, 'test', monster=2)
        self.refused('already being tested', B.propose, st, 2, 'oracle', 'again')
        B.tested(st, 2, 'real', 'boom', out='x')
        self.assertNotIn('wants', m)

    def test_a_parked_test_waits_without_blocking(self):
        st = self.asked()
        self.refused('`park` it', B.settle, st, 1)
        B.park(st, 1, 'needs a terminal')
        back(st)
        self.assertEqual(len(st['open']), 1)
        B.tested(st, 1, 'real', 'boom', out='x')
        self.assertEqual((st['open'], st['monsters'][0]['hp']), ([], 0))

    def test_withdrawn_evidence_gives_back_exactly_what_it_took(self):
        st = table(hp=3)
        B.damage(st, 1, 2, 'ranger', 'expired uploads, line 4')
        B.damage(st, 1, 3, 'oracle', 'and `this`')                      # only 1 HP was left to take
        B.sign(st, 1, 'sg')
        self.refused('2 exchanges', B.retract, st, 1, 3, 'x')
        B.retract(st, 1, 2, 'it does not hold')
        self.assertEqual((st['monsters'][0]['hp'], st['sign'].get('1')), (1, None))
        self.refused('already withdrawn', B.retract, st, 1, 2, 'again')
        B.retract(st, 1, 1, 'nor this')
        self.assertEqual((st['monsters'][0]['hp'], st['monsters'][0]['st']), (3, 'lurking'))
        self.assertIn('withdrawn:** expired uploads, line 4 (nor this)', ending.report(st))
        self.assertNotIn('expired uploads', json.dumps(ending.review(st, picks=[1])))
        st = self.asked()
        B.damage(st, 1, 1, 'ranger', 'weak')
        B.tested(st, 1, 'real', 'boom', out='x')
        B.retract(st, 1, 1, 'wrong reason')
        self.assertEqual(st['monsters'][0]['hp'], 0, 'the test still proved it')

    def test_what_happened_outranks_the_argument(self):
        st = self.asked(hand=1)
        B.tested(st, 1, 'real', 'the page went blank', out='TypeError')
        self.assertTrue(B.cornered(st['monsters'][0]))
        st['monsters'][0]['tests'][0]['cmd'] = 'python mine.py'
        self.assertIn('mine.py', ending.report(st))
        self.assertNotIn('mine.py', json.dumps(ending.review(st)))
        self.assertIn('**Tested** (reproduced) the page went blank', '\n'.join(ending.argument(st, st['monsters'][0])))
        st = self.asked()
        B.tested(st, 1, 'false', 'tried it ten ways', out='ok')
        self.assertEqual((st['monsters'][0]['st'], st['open']), ('fled', []))
        self.assertIn('tried it ten ways', ending.report(st))
        st = self.asked()
        B.tested(st, 1, 'unclear', 'needs a real account')
        self.assertEqual(st['monsters'][0]['hp'], 2)


class Tavern(unittest.TestCase):
    refused = Rules.refused

    def tavern(self):
        st = table()
        st.update(stage='tavern', party=[dict(P.HAND)], place=P.place(st['rooms']),
                  tavern={'classes': P.CLASSES, 'suggest': P.suggest(st['rooms'], st['files'], {}), 'pools': {}})
        return st

    def test_from_the_notice_to_the_door(self):
        st = self.tavern()
        self.refused('still in the tavern', do, st, 'raise', file=F, claim='x')
        go = lambda *ids, model='m1': do(st, 'depart', level='solid', party=[{'id': i, 'model': model} for i in ids])
        self.refused('behind the bar', go, 'warden')
        self.refused('missing: why', B.quest, st, {'name': 'x', 'what': 'y'})
        self.refused('pools', B.quest, st, dict(QUEST, pools={'epic': [1]}))
        self.refused('drink here', B.quest, st, dict(QUEST, suggest=[{'id': 'wizard'}]))
        B.quest(st, dict(QUEST, suggest=[{'id': 'bard', 'why': 'words'}]))
        self.assertEqual((st['tavern']['suggest'][0]['id'], len(st['tavern']['suggest'])), ('bard', 7))
        do(st, 'say', text='what is it?')
        self.refused('1 to 4', go)
        self.refused('different people', go, 'warden', 'warden')
        self.refused('different people', go, 'hand')
        self.refused('behind the bar', go, 'warden', model='gpt-9')
        go('warden', 'bard')
        self.assertEqual([p['id'] for p in st['party']], ['warden', 'bard', 'hand'])
        self.assertEqual((st['stage'], st['party'][0]['model']), ('delve', 'm1'))
        self.refused('already set out', go, 'delver')
        self.assertEqual((st['round'], st['turn'], st['phase']), (1, 'party', 'scatter'), 'the party opens round 1')
        back(st)
        do(st, 'raise', file=F, claim='x')
        do(st, 'endturn')
        self.assertEqual((st['round'], st['turn']), (2, 'party'))

    def test_a_party_of_one_has_nobody_to_huddle_with(self):
        st = self.tavern()
        B.quest(st, dict(QUEST))
        do(st, 'depart', party=[{'id': 'delver', 'model': 'm1'}])
        B.add_monster(st, monster(by='delver'))
        back(st)

    def test_every_class_is_best_at_its_own_thing(self):
        tops = [max(c['stats'], key=lambda s: s[1])[0] for c in P.CLASSES]
        self.assertEqual(sorted(tops), sorted(P.STATS))
        for c in P.CLASSES:
            self.assertEqual([s[0] for s in c['stats']], P.STATS)

    def rooms(self, *specs):
        rooms = [{'f': f, 'short': f.split('/')[-1], 'adds': n, 'dels': 0} for f, n, _ in specs]
        return rooms, {f: {'lines': [{'t': 'add', 'n': 1, 'c': c}]} for f, _, c in specs}

    def test_the_place_ignores_lockfiles(self):
        where = lambda *s: P.place(self.rooms(*s)[0])['id']
        self.assertEqual(where(('a.py', 5, ''), ('package-lock.json', 9000, '')), 'cellar')
        self.assertEqual(where(('a.py', 300, '')), 'cave')
        self.assertEqual(where(*[('%d.py' % i, 1, '') for i in range(30)]), 'dungeon')
        self.assertEqual(where(('a.py', 9000, '')), 'lair')

    def test_suggestions_follow_the_ground(self):
        first = lambda n, *s: [x['id'] for x in P.suggest(*self.rooms(*s), {})[:n]]
        self.assertEqual(first(1, ('src/AuthController.cs', 40, 'CheckPermission(token)')), ['warden'])
        self.assertEqual(first(1, ('db/migrations/004.sql', 40, 'ALTER TABLE x')), ['alchemist'])
        self.assertEqual(first(1, ('docs/guide.md', 40, 'words'), ('a.css', 9, 'x')), ['bard'])
        self.assertIn('trickster', first(2, ('src/math.py', 40, 'return a + b')))


class Report(unittest.TestCase):
    def test_every_state_and_room_is_accounted_for(self):
        st = table()
        for n, kw in enumerate(('open', 'fled', 'gone')):
            B.add_monster(st, monster(name=kw, ttl='%s @team' % kw, ev='a ``` b'))
        st['monsters'][0].update(st='slain', hp=0)
        st['sign']['1'] = {'hand': 1, 'sg': 1}
        B.flee(st, 3, 'delver', 'guarded upstream')
        st['verdicts']['4'] = {'v': 'banished', 'note': 'cosmetic'}
        md = ending.report(st)
        for want in ('Confirmed (1)', 'Open questions (0)', 'Unresolved (1)', 'guarded upstream',
                     'cosmetic', 'Signed by The Hand, SnarkGirl', '1 of 2 files', '`src/Dark.cs`', '````'):
            self.assertIn(want, md)
        self.assertNotIn('@', md)


class Diff(unittest.TestCase):
    def test_deleted_files_and_tricky_lines(self):
        files, order = cave.parse_diff('\n'.join([
            'diff --git a/a.sql b/a.sql', '--- a/a.sql', '+++ b/a.sql', '@@ -1,2 +1,2 @@',
            '--- a comment', '+++ b/not-a-file', ' same',
            'diff --git a/gone.cs b/gone.cs', 'deleted file mode 100644', '--- a/gone.cs',
            '+++ /dev/null', '@@ -1 +0,0 @@', '-bye', '\\ No newline at end of file',
            'diff --git a/pic.png b/pic.png', 'Binary files a/pic.png and b/pic.png differ', '']))
        self.assertEqual(order, ['a.sql', 'gone.cs', 'pic.png'])
        self.assertEqual([(L['t'], L['n']) for L in files['a.sql']['lines']],
                         [('hunk', ''), ('del', ''), ('add', 1), ('ctx', 2)])
        self.assertEqual([L['t'] for L in files['gone.cs']['lines']], ['hunk', 'hunk', 'del'])


class Review(unittest.TestCase):
    def table(self):
        st = table()
        for name, kw in (('Loose', {'no': 99}), ('Asking', {}), ('Lead', {}), ('Gone', {})):
            B.add_monster(st, monster(name=name, ttl=name, **kw))
        for i in (0, 1):
            st['monsters'][i].update(st='slain', hp=0)
        st['monsters'][2]['hp'] = 0
        st['verdicts']['5'] = {'v': 'banished', 'note': 'x'}
        return st

    def test_changed_lines_go_inline_and_the_rest_in_the_body(self):
        self.assertEqual(ending.default_picks(self.table()), [1, 2], 'only what everyone signed')
        r = ending.review(self.table(), picks=[1, 2, 3], note='Nice work @bob')
        self.assertEqual([(c['path'], c['line'], c['side']) for c in r['comments']],
                         [(F, 11, 'RIGHT'), (F, 11, 'RIGHT')])
        self.assertIn('CRITICAL: Loose', r['body'])
        self.assertIn('2 confirmed issues and 1 open question.', r['body'])
        self.assertTrue(r['comments'][1]['body'].startswith('**Question: Asking**'))
        self.assertEqual(len(r['commit_id']), 40)
        self.assertNotIn('@', json.dumps(r))
        self.assertNotIn('Gone', json.dumps(r))

    def test_leads_are_opt_in_and_banished_stays_out(self):
        st = self.table()
        self.assertNotIn('Lead', json.dumps(ending.review(st)))
        self.assertIn('**Question: Lead**', json.dumps(ending.review(st, picks=[4])))
        for bad in ({'picks': [5]}, {'event': 'LGTM'}):
            with self.assertRaises(B.Refused):
                ending.review(st, **bad)


def git(cwd, *a):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *a], cwd=cwd,
                          check=True, capture_output=True, text=True).stdout.strip()


class Home(unittest.TestCase):
    """A throwaway DELVE_HOME."""

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp())
        self.home = os.path.join(self.dir, 'home')
        p = mock.patch.dict(os.environ, DELVE_HOME=self.home)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.dir, True)

    def put(self, sid='me-app-1', st=None):
        os.makedirs(delve.folder(sid))
        B.save(delve.board_path(sid), st or table())
        return sid


class Sessions(Home):
    """The whole life of a delve against a real git repo. Only GitHub is faked."""

    def setUp(self):
        super().setUp()
        origin, self.clone = os.path.join(self.dir, 'origin'), os.path.join(self.dir, 'app')
        os.makedirs(origin)
        git(origin, 'init', '-q', '-b', 'main')
        self.write(origin, 'one\n')
        git(self.dir, 'clone', '-q', origin, self.clone)
        self.write(origin, 'one\ntwo\n')
        self.head = git(origin, 'rev-parse', 'HEAD')
        git(origin, 'update-ref', 'refs/pull/7/head', self.head)
        self.pr = {'headRefOid': self.head, 'state': 'OPEN'}
        real = delve.run
        fake = lambda *c, **k: real(*c, **k) if c[0] != 'gh' else json.dumps(
            {'nameWithOwner': 'Me/App'} if c[1] == 'repo' else [{'number': 7, 'title': 'T', 'headRefName': 'b7', 'baseRefName': 'main'}] if c[2] == 'list' else self.pr)
        self.sh = cave.sh

        def sh(cmd, cwd=None):
            if cmd[0] != 'gh':
                return self.sh(cmd, cwd)
            if cmd[1:3] == ['pr', 'view']:
                return json.dumps({'number': 7, 'title': 'T', 'author': {'login': 'x'}, 'baseRefName': 'main',
                                   'additions': 1, 'deletions': 0, 'changedFiles': 1,
                                   'headRefOid': self.head, 'commits': []})
            return git(self.clone, 'diff', 'origin/main', self.head) if cmd[1:3] == ['pr', 'diff'] else ''
        for target, f in ((delve, fake), (cave, sh)):
            p = mock.patch.object(target, 'run' if target is delve else 'sh', f)
            p.start()
            self.addCleanup(p.stop)

    def write(self, repo, text):
        with open(os.path.join(repo, 'a.txt'), 'w', newline='\n') as fh:
            fh.write(text)
        git(repo, 'add', '.')
        git(repo, 'commit', '-q', '-m', 'x')

    def refused(self, needle, fn, *a, **k):
        with self.assertRaises(B.Refused) as e:
            fn(*a, **k)
        self.assertIn(needle, str(e.exception))

    def test_new_resume_finish_remove(self):
        branch = git(self.clone, 'status', '--short', '--branch')
        sid, brief = delve.new('https://github.com/me/app/pull/7', self.clone)
        self.assertEqual(sid, 'me-app-7')
        self.assertIn('TERRAIN', brief)
        st = B.load(delve.board_path(sid))
        tree = st['pr']['worktree']
        self.assertEqual(git(tree, 'rev-parse', 'HEAD'), self.head)
        self.refused('already a delve', delve.new, 7, self.clone)
        self.assertEqual(delve.find('#7'), sid)

        # the worktree can go missing between sessions
        git(self.clone, 'worktree', 'remove', '--force', tree)
        self.assertTrue(delve.restore_tree(st))
        self.assertEqual(git(tree, 'rev-parse', 'HEAD'), self.head)
        self.assertIsNone(delve.moved(st))
        self.pr = {'headRefOid': 'f' * 40, 'state': 'MERGED'}
        self.assertIn('merged now', delve.moved(st))
        self.assertIn('new commits', delve.moved(st))

        with B.transaction(delve.board_path(sid)) as st:
            B.add_monster(st, monster(file='a.txt', no=2, by='sg'))
        self.refused('unfinished', delve.remove, sid)
        done = ending.finish(sid)
        delve.remove(sid)
        self.assertEqual(delve.ids(), [])
        self.assertTrue(os.path.exists(done['md']), 'saved reviews outlive the delve')
        self.assertFalse(os.path.exists(tree))
        self.assertEqual(git(self.clone, 'for-each-ref', 'refs/snarkdelve'), '')
        self.assertEqual(git(self.clone, 'status', '--short', '--branch'), branch, 'the clone is untouched')

    def test_the_command_line_does_all_of_it(self):
        """Not only the functions behind it: `new` was once shadowed by a variable, and every test still passed."""
        def cli(*argv):
            out = io.StringIO()
            with mock.patch.object(sys, 'argv', ['delve.py', *argv]), mock.patch.object(delve, 'serve'),                     mock.patch.object(sys, 'stdout', out), mock.patch.object(sys, 'stderr', out):
                out.reconfigure = lambda **k: None
                try:
                    delve.main()
                except SystemExit as e:
                    out.write(str(e))
            return out.getvalue()
        for argv, want in ((('new', '7', '--clone', self.clone), 'TERRAIN'), (('list',), 'me-app-7'), (('resume', '7'), 'in the tavern'), (('check', '7'), 'not finished'),
                           (('heroes',), 'Nobody has finished'), (('finish', '7'), 'saved:'), (('check',), 'nothing pushed'), (('new', '7', '--clone', self.clone), 'already delved'),
                           (('resume', '7', '--reopen'), 'board:'), (('campaign', '7', '--clone', self.clone), 'REFUSED'), (('next',), 'REFUSED'), (('remove', '7', '--force'), 'is gone')):
            self.assertIn(want, cli(*argv), argv)

    def test_the_lab_is_thrown_away_and_touches_nothing(self):
        sid, _ = delve.new(7, self.clone)
        st = B.load(delve.board_path(sid))
        tree, before = st['pr']['worktree'], git(self.clone, 'status', '--short', '--branch')
        self.assertIn('PR head', lab.open_lab(st))
        with open(os.path.join(lab.path(st), 'junk.txt'), 'w') as fh:
            fh.write('x')
        self.assertEqual(git(tree, 'status', '--short'), '')
        origin = os.path.join(self.dir, 'origin')
        git(origin, 'reset', '-q', '--hard', 'HEAD~1')
        self.write(origin, 'one\nnot two\n')          # the base moves on, and disagrees
        said = lab.open_lab(st, merged=True)
        self.assertIn('WITH CONFLICTS', said)
        self.assertIn('a.txt', said)
        self.assertFalse(os.path.exists(os.path.join(lab.path(st), 'junk.txt')))
        delve.remove(sid)
        self.assertEqual(len(git(self.clone, 'worktree', 'list').split('\n')), 1)
        self.assertEqual(git(self.clone, 'status', '--short', '--branch').split('...')[0], before.split('...')[0])

    def test_the_lab_runs_tests_at_any_commit_and_never_enters_submodules(self):
        git(self.clone, 'config', 'submodule.recurse', 'true')
        sub_ = os.path.join(self.dir, 'sub')
        os.makedirs(sub_)
        git(sub_, 'init', '-q', '-b', 'main')
        self.write(sub_, 'x\n')
        origin = os.path.join(self.dir, 'origin')
        git(origin, '-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', sub_, 'dep')
        git(origin, 'commit', '-q', '-m', 'sub')
        self.write(origin, 'a third version')                          # the submodule has to be on both sides of a reset
        self.head = git(origin, 'rev-parse', 'HEAD')
        git(origin, 'update-ref', 'refs/pull/7/head', self.head)
        git(self.clone, '-c', 'protocol.file.allow=always', 'pull', '-q')
        git(self.clone, '-c', 'protocol.file.allow=always', 'submodule', 'update', '-q', '--init')
        git(self.clone, 'reset', '-q', '--hard', 'HEAD~1')
        git(self.clone, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
        with mock.patch.object(cave, 'build', lambda n, r, t, *a: (dict(table(), pr={'number': 7, 'title': 'T', 'repo': 'me/app', 'base': 'main',
                                                                                 'sha': self.head[:9], 'head': self.head}), 'TERRAIN')):
            sid, _ = delve.new(7, self.clone)
        st = B.load(delve.board_path(sid))
        self.refused('did not ask', lab.test, st, sid, 1, ['git'])
        with B.transaction(delve.board_path(sid)) as st:
            do(st, 'test', monster=1)
            B.park(st, 1, 'later')
        self.refused('Open the lab', lab.test, st, sid, 1, ['git'])
        self.assertIn('HEAD~1', lab.open_lab(st, at='HEAD~1'))
        lab.open_lab(st)
        r = jobs.wait([lab.test(st, sid, 1, ['git', 'reset', '--hard', 'HEAD~1'])])[0]
        self.assertEqual(r['exit'], 0, jobs.output(r))
        self.assertEqual(git(lab.path(st), 'rev-parse', 'HEAD'), git(origin, 'rev-parse', 'HEAD~1'))
        self.assertNotIn('parked', B.load(delve.board_path(sid))['open'][0])
        os.remove(os.path.join(lab.path(st), '.git'))
        with open(os.path.join(lab.path(st), '.git'), 'w') as fh:      # a lab whose git is beyond saving still goes away
            fh.write('gitdir: /nowhere')
        lab.close_lab(st)
        self.assertFalse(os.path.exists(lab.path(st)))
        delve.remove(sid, force=True)

    def test_a_repo_remembers_what_it_needs(self):
        with self.assertRaises(B.Refused):
            lab.remember('me/app', ['VPN'])
        lab.remember('me/app', ['VPN=127.0.0.1:1'], start='make run')
        lab.remember('me/app', url='http://localhost:1')
        self.assertEqual(sorted(lab.setup('me/app')), ['needs', 'start', 'url'])
        self.assertFalse(lab.reachable('127.0.0.1:1', 0.5))

    def test_a_failed_start_leaves_nothing_behind(self):
        with mock.patch.object(cave, 'build', side_effect=B.Refused('no')):
            self.refused('no', delve.new, 7, self.clone)
        self.assertEqual(delve.ids(), [])
        self.assertEqual(len(git(self.clone, 'worktree', 'list').split('\n')), 1)
        self.assertEqual(git(self.clone, 'for-each-ref', 'refs/snarkdelve'), '')

    def test_uncommitted_work_in_the_worktree_is_not_thrown_away_quietly(self):
        sid, _ = delve.new(7, self.clone)
        tree = B.load(delve.board_path(sid))['pr']['worktree']
        open(os.path.join(tree, 'notes.txt'), 'w').close()
        self.refused('worktree remove', delve.remove, sid)
        self.assertEqual(delve.ids(), [sid])
        delve.remove(sid, force=True)
        self.assertEqual(delve.ids(), [])

    def test_the_wrong_clone_is_refused(self):
        self.refused('clone of', delve.new, 'https://github.com/other/thing/pull/7', self.clone)


class Amend(unittest.TestCase):
    """The review says what the party concluded, not what somebody first thought."""
    refused = Rules.refused

    def disputed(self):
        st = table(name='The Second Pour', ttl='retrying fails forever', why='there is no retry path')
        B.add_monster(st, monster(name='Premature Decanter', ttl='the upload returns 500'))
        do(st, 'endturn')
        talk(st)
        B.take(st, 1, 'ranger', 'refute', 'x')
        # saved before takes were checked on the way in
        st['monsters'][0]['takes'][0]['text'] = 'a retry fixes it, unlike Premature Decanter or #2, see PR #2'
        B.damage(st, 1, 2, 'delver', 'it always fails, `x`', 'hm', back=0)
        return st

    def test_the_review_uses_the_new_words_and_only_the_file_keeps_the_old(self):
        st = self.disputed()
        self.assertEqual(list(ending.disputed(st)), [1])
        B.amend(st, 1, 'the retry works', ttl='the first try fails', why='it needs a second try')
        self.assertEqual(ending.disputed(st), {})
        public, md = json.dumps(ending.review(st, picks=[1])), ending.report(st)
        self.assertIn('**Question: the first try fails**', public)
        for old in ('forever', 'no retry path', 'it always fails', 'a retry fixes it'):
            self.assertNotIn(old, public)
            self.assertIn(old, md)
        talk(st)
        B.take(st, 1, 'delver', 'refute', 'still wrong')
        self.assertEqual(ending.disputed(st), {1: ['disputed: still wrong']}, 'a new objection counts again')

    def test_a_claim_can_stand_and_a_posted_one_cannot_change(self):
        st = self.disputed()
        self.refused('Say what changed', B.amend, st, 1, ' ', ttl='x')
        self.refused('already says', B.amend, st, 1, 'x', ttl='retrying fails forever')
        self.refused('Nobody has disputed', B.amend, st, 2, 'x')
        B.sign(st, 1, 'sg')
        B.amend(st, 1, 'checked the retry, it is never reached')
        self.assertEqual(ending.disputed(st), {})
        self.assertIn('it stands:** checked the retry', json.dumps(ending.review(st, picks=[1])))
        self.assertFalse(st['monsters'][0]['amended'][0]['signed'])
        st['ending'] = {'url': 'https://gh/1', 'head': st['pr']['head']}
        self.refused('already posted', B.amend, st, 1, 'x', ttl='y')

    def test_withdrawn_evidence_and_a_failed_test_are_doubts_too(self):
        st = self.disputed()
        B.retract(st, 1, 1, 'it does not')
        self.assertEqual(len(ending.disputed(st)[1]), 2)
        st = self.disputed()
        st['turn'] = 'hand'
        do(st, 'test', monster=2)
        st['monsters'][1]['st'] = 'slain'
        B.tested(st, 2, 'false', 'fine ten times', out='ok')
        self.assertEqual(ending.disputed(st)[2], ['did not reproduce: fine ten times'])

    def test_the_author_never_reads_the_boards_names(self):
        st = self.disputed()
        public = json.dumps(ending.review(st, picks=[1]), ensure_ascii=False)
        self.assertNotIn('Premature Decanter', public)
        self.assertIn('unlike \u201cthe upload returns 500\u201d or \u201cthe upload returns 500\u201d, see PR #2', public)
        for bad in ('worse than Premature Decanter', 'as The Ranger said', 'like [[m:2|x]]', 'see #2'):
            self.refused('Say it without' if '#' not in bad else 'Use the name', B.add_monster, st, monster(why=bad))
        B.no_numbers(st, 'PR #2, issue #1, me/app#1 and #4570')
        self.refused('[[m:1|The Second Pour]]', B.no_numbers, st, 'so #1 is real')

    def test_a_cleared_reason_can_be_corrected_or_left_out(self):
        st = self.disputed()
        for bad in ("read after the Ranger's take", 'settled in the huddle', 'the Hand withdrew it', 'what the monster said'):
            self.refused('Say it without', B.flee, st, 1, 'sg', bad)
        self.refused('has not fled', B.amend, st, 1, 'x', cleared='y')
        B.flee(st, 1, 'sg', 'badly put')
        self.refused('Say it without', B.amend, st, 1, 'x', cleared='the Hand says so')
        B.amend(st, 1, 'say it for the author', cleared='the caller checks for null')
        public, md = ending.review(st)['body'], ending.report(st)
        self.assertIn('the caller checks for null', public)
        self.assertNotIn('badly put', public)
        self.assertIn('It used to say: badly put', md)
        self.assertNotIn('caller checks', ending.review(st, picks=[])['body'])
        self.assertIn('caller checks', md)
        st['verdicts']['1'] = {'v': 'banished', 'note': 'x'}
        self.refused('is banished', B.amend, st, 1, 'x', cleared='y')
        self.assertNotIn('caller checks', ending.review(st)['body'])

    def test_a_late_result_still_reaches_the_review(self):
        st = table()
        do(st, 'test', monster=1)
        st['open'] = []                                              # the request was closed without one
        B.tested(st, 1, 'real', 'the page went blank', out='boom')
        self.assertIn('the page went blank', json.dumps(ending.review(st, picks=[1])))
        B.flee(st, 1, 'sg', 'fixed upstream')
        B.tested(st, 1, 'real', 'no, it still happens', out='boom')
        self.assertTrue(B.cornered(st['monsters'][0]))


class Visits(Sessions):
    """Going back after the author pushed."""
    for _n in [n for n in dir(Sessions) if n.startswith('test_')]:
        locals()[_n] = None                                       # only the setup is wanted
    del _n

    def reviewed(self):
        """A finished first visit, with one of everything on the board."""
        sid, _ = delve.new(7, self.clone)
        path = delve.board_path(sid)
        with B.transaction(path) as st:
            st['party'] = P.assemble([('ranger', 'm'), ('oracle', 'm')])
            for name, kw in (('Asked', {}), ('Cleared', {}), ('Kept', {}), ('Dropped', {})):
                B.add_monster(st, monster(name=name, ttl='%s it' % name, file='a.txt', no=2, by='ranger', **kw))
            st['monsters'][0].update(st='slain', hp=0)
            B.flee(st, 2, 'oracle', 'fine')
            st['verdicts']['4'] = {'v': 'banished', 'note': 'meh'}
            B.member(st, 'ranger')['hp'] = 1
            st['items'] = {'t': {'n': 'Tonic', 'hp': 2, 'kind': 'potion', 'qty': 1}}
        os.makedirs(os.path.join(delve.folder(sid), 'crew'))
        with mock.patch.object(ending, 'send', return_value='https://gh/r1'):
            ending.finish(sid, post='REQUEST_CHANGES')
        return sid, path

    def push(self, text):
        origin = os.path.join(self.dir, 'origin')
        self.write(origin, text)
        self.head = self.pr['headRefOid'] = git(origin, 'rev-parse', 'HEAD')
        git(origin, 'update-ref', 'refs/pull/7/head', self.head)

    def test_the_same_commit_is_not_reviewed_twice(self):
        sid, path = self.reviewed()
        self.refused('already delved #7 at this commit: nothing pushed', delve.new, 7, self.clone)
        self.assertIn('1 untouched', visits.sentence(B.load(path), visits.look(B.load(path))))
        self.pr['state'] = 'MERGED'
        self.refused('merged now', delve.new, 7, self.clone)
        self.pr['state'] = 'OPEN'
        self.push('one\nTWO\n')
        delve.reopen(sid)
        self.refused('not finished', delve.new, 7, self.clone)

    def test_a_second_visit(self):
        sid, path = self.reviewed()
        was = B.load(path)
        self.push('one\ntwo\nthree\n')
        self.assertIn('new commits', visits.sentence(was, visits.look(was)))
        again, brief = delve.new(7, self.clone)
        self.assertEqual(again, sid)
        st = B.load(path)
        self.assertEqual((st['visit']['n'], st['visit']['before']['url'], st['pr']['head'], st['monsters'], st['round']), (2, 'https://gh/r1', self.head, [], 1))
        self.assertGreater(st['version'], was['version'], 'an open page notices')
        self.assertEqual(git(st['pr']['worktree'], 'rev-parse', 'HEAD'), self.head)
        self.assertEqual([L['c'] for L in st['files']['a.txt']['lines'] if L.get('since')], ['three'])
        c = st['chests'][0]
        self.assertEqual((len(st['chests']), c['ask'], c['state'], c['who'], B.settled(dict(c, state='open', **{'is': 'treasure'}))), (1, 'Asked it', 'sealed', visits.LAST, False))
        self.assertEqual([(k['kind'], k['again']) for k in st['visit']['known']], [('cleared', True), ('open', True), ('dropped', True)])
        self.assertIn('ASKED FOR LAST TIME', brief)
        kept = os.path.join(delve.folder(sid), 'visits', '1')
        self.assertEqual(B.load(os.path.join(kept, 'board.json'))['monsters'][0]['name'], 'Asked')
        self.assertTrue(os.path.isdir(os.path.join(kept, 'crew')) and not os.path.exists(os.path.join(delve.folder(sid), 'crew')), 'old sessions remember old code')
        self.assertEqual(delve.ids(), [sid])
        with B.transaction(path) as st:
            st['tavern']['pools'] = {'solid': [{'model': 'm', 'label': 'M'}]}
            B.apply(st, {'kind': 'depart', 'party': [{'id': w, 'model': 'm'} for w in ('ranger', 'oracle')]})
            self.assertEqual((B.member(st, 'ranger')['hp'], 't' in st['items']), (7, True))
            text = crew.brief(st, B.member(st, 'ranger'), 'go', False)
            for want in ('REVIEWED BEFORE', '- a.txt', 'THE CODE HAS CHANGED SINCE', 'Your last review asked for this, so check these first'):
                self.assertIn(want, text)
            B.crack(st, 1, 'ranger', 'treasure', 'a.txt:3 has it')
            B.second(st, 1, 'oracle', 'treasure', 'a.txt:3 yes')
            st['round'] = 2
        r = ending.review(B.load(path))['body']
        for want in ('Follow-up to [the last review](https://gh/r1)', '## Fixed since the last review', 'Asked it `a.txt`: a.txt:3 has it', '0 confirmed issues'):
            self.assertIn(want, r)
        first = heroes.everyone()['ranger']['xp']
        with mock.patch.object(ending, 'send', return_value='https://gh/r2'):
            ending.finish(sid, post='APPROVE')
        self.assertGreater(heroes.everyone()['ranger']['xp'], first, 'a visit of its own')
        self.assertEqual(heroes.everyone()['ranger']['delves'], 2)

    def test_when_it_cannot_be_built_nothing_has_changed(self):
        sid, path = self.reviewed()
        with open(path, encoding='utf-8') as fh:
            before = fh.read()
        old = git(self.clone, 'rev-parse', delve.ref_name(7))
        self.push('one\nTWO\n')
        with mock.patch.object(visits.chests, 'bring_commits', side_effect=B.Refused('no')):
            self.refused('no', delve.new, 7, self.clone)
        with open(path, encoding='utf-8') as fh:
            self.assertEqual(fh.read(), before)
        self.assertEqual((git(self.clone, 'rev-parse', delve.ref_name(7)), git(B.load(path)['pr']['worktree'], 'rev-parse', 'HEAD')), (old, old))
        self.assertFalse(os.path.exists(os.path.join(delve.folder(sid), 'visits')))


class Since(unittest.TestCase):
    def files(self, **kw):
        return {f: {'path': f, 'lines': [{'t': t, 'n': n + i, 'c': c} for i, (t, c) in enumerate(ls)]} for f, (n, ls) in kw.items()}

    def test_only_what_the_author_changed(self):
        before = self.files(a=(1, [('ctx', 'x'), ('add', 'p'), ('add', 'q')]), b=(1, [('add', 'same')]), gone=(1, [('add', 'z')]))
        # rebased: every line moved down and the context is different, and one line of the PR is new
        now = self.files(a=(90, [('ctx', 'other'), ('add', 'p'), ('add', 'NEW'), ('add', 'q')]), b=(50, [('ctx', 'k'), ('add', 'same')]), fresh=(1, [('add', 'n')]))
        self.assertEqual(visits.changed(before, now), (['a', 'fresh'], ['gone']))
        self.assertEqual([L['c'] for F in now.values() for L in F['lines'] if L.get('since')], ['NEW', 'n'])
        undone = self.files(a=(1, [('add', 'p')]))
        self.assertEqual(visits.changed(before, undone)[0], ['a'], 'taking a line out is a change too')

    def board(self):
        old = table()
        old['monsters'][0].update(st='slain', hp=0)
        old['ending'] = {'url': 'https://gh/r1', 'told': [1], 'at': 1, 'md': None}
        old['pr']['clone'] = old['pr']['worktree'] = '/x'
        chests.sync(old, [thread(5), thread(6)])
        old['chests'][0].update({'state': 'open', 'is': 'spectre', 'opener': 'ranger', 'second': 'oracle', 'proof': 'Foo.cs:1'})
        return old

    def back(self, threads, change=False):
        old, st = self.board(), table()
        st['monsters'], st['tavern'] = [], {}
        if change:
            st['files'][F]['lines'][1]['c'] = 'var x = 2;'
        with mock.patch.object(visits, 'history', return_value=(['abc fix'], False)):
            return visits.fill(st, old, threads)

    def test_marked_resolved_is_only_a_claim(self):
        mine = thread(1, '**CRITICAL: it breaks**\n\nbecause', isResolved=True)
        mine['comments']['nodes'].append(dict(mine['comments']['nodes'][0], author={'login': 'dev'}, body='Fixed in abc.'))
        st = self.back([mine, thread(5), thread(6)])
        c = st['chests'][0]
        self.assertEqual((c['tid'], c['said_fixed'], c['state'], [x['who'] for x in c['said']]), ('T1', True, 'sealed', [visits.LAST, 'dev']))
        self.assertIn('a claim, not a fix', crew.about_chest(c))
        chests.sync(st, [mine, thread(5), thread(6)])
        self.assertEqual((c['state'], len(st['chests'])), ('sealed', 3), 'and it does not go away when the board is refreshed')
        B.look(dict(st, turn='party', phase='scatter'))
        st.update(turn='party', phase='scatter')
        B.add_monster(st, monster(name='Still', ttl='it still breaks', by='ranger', chest=1))
        st['monsters'][0].update(st='slain', hp=0)
        r = ending.review(st)['body']
        self.assertIn('[What the last review asked](https://gh/c1), which is marked resolved', r)

    def test_what_was_opened_last_time_stays_open_until_something_changes(self):
        st = self.back([thread(5), thread(6)])
        c = next(c for c in st['chests'] if c['tid'] == 'T5')
        self.assertEqual((c['state'], c['carried'], ending.false_positives(st)), ('open', True, []), 'the author was told already')
        self.assertFalse(any('caught' in w for rows in heroes.earned(st).values() for _, w in rows), 'and it was paid for')
        self.assertTrue(B.settled(c))
        st = self.back([thread(5), thread(6)], change=True)
        self.assertEqual([c['state'] for c in st['chests']], ['sealed'] * 3)


class Stacks(unittest.TestCase):
    refused = Rules.refused

    def prs(self, *pairs):
        return [{'number': n, 'title': 'T%d' % n, 'headRefName': 'b%d' % n, 'baseRefName': 'b%d' % on if on else 'main'} for n, on in pairs]

    def test_the_whole_stack_from_anywhere_in_it(self):
        prs = self.prs((3, 2), (1, 0), (2, 1), (9, 0))
        get = lambda *a, **k: [p['number'] for p in campaign.chain(prs, *a, **k)]
        for n in (1, 2, 3):
            self.assertEqual(get(n), [1, 2, 3])
        self.assertEqual(get(9), [9])
        self.assertEqual((get(2, lo=2), get(1, hi=2)), ([2, 3], [1, 2]))
        self.refused('not in one stack', get, 9, hi=3)
        self.refused('not open', get, 7)

    def test_it_never_guesses_at_a_split(self):
        prs = self.prs((1, 0), (2, 1), (3, 1), (4, 3))
        self.refused('splits after #1: #2 T2, #3 T3', campaign.chain, prs, 1)
        self.assertEqual([p['number'] for p in campaign.chain(prs, 1, hi=4)], [1, 3, 4])
        self.assertEqual([p['number'] for p in campaign.chain(prs, 4)], [1, 3, 4])
        self.assertEqual(len(campaign.chain(self.prs((1, 2), (2, 1)), 1)), 2, 'a loop ends')


class Campaign(Home):
    """Two PRs on top of each other, in a real git repo. Only GitHub is faked."""

    def setUp(self):
        super().setUp()
        self.origin, self.clone = os.path.join(self.dir, 'origin'), os.path.join(self.dir, 'app')
        os.makedirs(self.origin)
        git(self.origin, 'init', '-q', '-b', 'main')
        self.write('a.txt', 'one\n')
        git(self.dir, 'clone', '-q', self.origin, self.clone)
        self.heads = {}
        for n, name, text in ((1, 'a.txt', 'one\ntwo\n'), (2, 'a.txt', 'one\nTWO\n'), (3, 'b.txt', 'b\n')):
            git(self.origin, 'checkout', '-q', '-b', 'b%d' % n)
            self.write(name, text)
            self.heads[n] = git(self.origin, 'rev-parse', 'HEAD')
            git(self.origin, 'update-ref', 'refs/pull/%d/head' % n, self.heads[n])
        git(self.origin, 'checkout', '-q', 'main')
        self.write('c.txt', 'main moved on\n')
        base = lambda n: 'b%d' % (n - 1) if n > 1 else 'main'
        real, realsh = delve.run, cave.sh

        def fake(*c, **k):
            if c[0] != 'gh':
                return real(*c, **k)
            return json.dumps({'nameWithOwner': 'Me/App'} if c[1] == 'repo' else [
                {'number': n, 'title': 'T%d' % n, 'headRefName': 'b%d' % n, 'baseRefName': base(n)} for n in self.heads])

        def sh(cmd, cwd=None):
            if cmd[0] != 'gh':
                return realsh(cmd, cwd)
            n = int(cmd[3]) if cmd[1] == 'pr' else 0
            if cmd[1:3] == ['pr', 'view']:
                return json.dumps({'number': n, 'title': 'T%d' % n, 'author': {'login': 'x'}, 'baseRefName': base(n), 'additions': 1,
                                   'deletions': 0, 'changedFiles': 1, 'headRefOid': self.heads[n], 'commits': []})
            return git(self.origin, 'diff', '%s...%s' % (base(n), self.heads[n])) if cmd[1:3] == ['pr', 'diff'] else ''
        for target, name, f in ((delve, 'run', fake), (cave, 'sh', sh)):
            p = mock.patch.object(target, name, f)
            p.start()
            self.addCleanup(p.stop)

    def write(self, name, text):
        with open(os.path.join(self.origin, name), 'w', newline='\n') as fh:
            fh.write(text)
        git(self.origin, 'add', '.')
        git(self.origin, 'commit', '-q', '-m', 'x')

    def refused(self, needle, fn, *a, **k):
        with self.assertRaises(B.Refused) as e:
            fn(*a, **k)
        self.assertIn(needle, str(e.exception))

    def set_out(self, sid, *who, **kw):
        with B.transaction(delve.board_path(sid)) as st:
            st['tavern']['pools'] = {'solid': [{'model': 'm', 'label': 'M'}]}
            B.apply(st, {'kind': 'depart', 'party': [{'id': w, 'model': kw.get('model', 'm')} for w in who]})
        return st

    def test_from_the_first_chapter_to_the_last(self):
        c = campaign.start(2, self.clone)
        self.assertEqual([p['number'] for p in c['chapters']], [1, 2, 3])
        self.refused('already in the campaign', campaign.start, 3, self.clone)
        one, brief = campaign.go_on(c)
        self.assertIn('chapter 1 of 3', brief)
        self.assertEqual(campaign.go_on(c), (one, None), 'pressing it twice is harmless')
        self.set_out(one, 'ranger', 'oracle')
        with B.transaction(delve.board_path(one)) as st:
            self.assertEqual(st['campaign']['later'], {'a.txt': [2], 'b.txt': [3]})
            for name, no in (('The Fixed One', 2), ('The Open One', 1)):
                B.add_monster(st, monster(name=name, ttl=name[4:], file='a.txt', no=no, by='ranger'))
            for m in st['monsters']:
                m.update(st='slain', hp=0)
            self.assertEqual(B.unchecked(st, st['monsters'][0]), [2])
            self.refused('which later PR', B.later, st, 1, 'fixed', 'x', 9)
            self.refused('Say it without', B.later, st, 1, 'fixed', 'the Hand saw it', 2)
            B.later(st, 1, 'fixed', 'it is upper case there', 2)
            B.later(st, 2, 'open', 'nothing touches it')
            B.member(st, 'ranger')['hp'], B.member(st, 'oracle')['hp'] = 0, 4
            st['items'] = {'p': {'n': 'Tonic', 'hp': 2, 'kind': 'potion', 'qty': 1}, 'a': {'n': 'Mail', 'armor': 1, 'worn': 'oracle', 'kind': 'accessory'}}
        r = ending.review(B.load(delve.board_path(one)))
        self.assertIn('fixed in #2. it is upper case there', r['body'])
        self.assertIn('1 confirmed issue ', r['body'])
        self.assertEqual([x['line'] for x in r['comments']], [1])
        ending.finish(one)
        delve.remove(one)                                         # what it left behind is safe

        two, brief = campaign.go_on(campaign.load(c['id']))
        self.assertEqual(two, 'me-app-2')
        self.assertIn('Fixed One (confirmed there, not posted) (fixed in PR #2)', brief)
        with open(os.path.join(delve.folder(two), 'terrain.txt'), encoding='utf-8') as fh:
            self.assertIn(campaign.KNOWN, fh.read())
        st = self.set_out(two, 'ranger', 'bard')
        hp = {p['id']: p['hp'] for p in st['party']}
        self.assertEqual(hp, {'ranger': 7, 'bard': 6, 'hand': 8}, 'everyone is healed, even who went down')
        self.assertEqual((st['items']['p']['n'], st['items']['a']['worn']), ('Tonic', 'hand'))
        self.assertIn(campaign.KNOWN, crew.brief(st, st['party'][0], 'go', False))
        self.refused('already being played', campaign.go_on, c, skip=True)
        ending.finish(two)

        self.assertIn('how it fits with the PRs below', brief)
        self.refused('This campaign is finished', campaign.go_on, c, skip=True)       # leaves #3 out, and that was the last
        c = campaign.load(c['id'])
        self.assertIsNone(campaign.current(c))
        with open(os.path.join(delve.home(), 'reviews', 'me-app-1-campaign.md'), encoding='utf-8') as fh:
            md = fh.read()
        for want in ('through 3 PRs', 'Fixed later, in #2', 'Skipped.'):
            self.assertIn(want, md)
        self.assertNotIn('whole stack', md)
        self.refused('finished', campaign.go_on, c)
        campaign.forget(c)
        self.assertEqual(git(self.clone, 'for-each-ref', 'refs/snarkdelve/stack'), '')
        self.assertIsNone(campaign.trail_of(B.load(delve.board_path(two))), 'its delves live on')

    def test_old_campaigns_keep_a_finale_only_if_it_was_played(self):
        c = campaign.start(1, self.clone)
        for p in c['chapters']:
            p['done'] = {'round': 1, 'fled': 0, 'found': [], 'party': [], 'items': {}}
        c['finale'] = {'number': 3, 'title': 'The whole stack', 'sid': 'me-app-3-stack'}
        campaign.save(c)
        self.assertIsNone(campaign.current(c), 'over, and nobody is sent into it')
        self.assertEqual(len(campaign.trail(c)['parts']), 3)
        c['finale']['done'] = dict(c['chapters'][0]['done'], url='https://gh/1')
        self.assertEqual([p['finale'] for p in campaign.trail(c)['parts']], [False, False, False, True])
        self.assertIn('The whole stack together', campaign.report(c))

    def test_a_delve_from_before_the_campaign_counts(self):
        sid, _ = delve.new(1, self.clone)
        self.set_out(sid, 'ranger')
        with B.transaction(delve.board_path(sid)) as st:
            for p in st['party']:
                p.pop('hp'), p.pop('hpmax')                       # from before there was HP, too
        c = campaign.start(1, self.clone)
        self.assertEqual(campaign.go_on(c), (sid, None))
        self.assertEqual(B.load(delve.board_path(sid))['campaign']['n'], 1, 'joined where it was')
        campaign.forget(c)
        ending.finish(sid)
        c = campaign.start(1, self.clone)
        self.assertEqual([t['state'] for t in campaign.trail(c)['parts']], ['done', 'ahead', 'ahead'])
        two, _ = campaign.go_on(c)
        st = self.set_out(two, 'ranger')
        self.assertEqual(B.member(st, 'ranger')['hp'], 7)

    def test_it_knows_what_the_author_was_told(self):
        def told():
            return [f['told'] for f in campaign.left_behind(B.load(path))['found']]
        sid, _ = delve.new(1, self.clone)
        path = delve.board_path(sid)
        self.set_out(sid, 'ranger')
        with B.transaction(path) as st:
            for n in range(3):
                B.add_monster(st, monster(name='M%d' % n, file='a.txt', no=2, by='ranger'))
                st['monsters'][n]['hp'] = 0
            st['monsters'][0]['st'] = 'slain'
        ending.finish(sid)
        self.assertEqual(told(), [False] * 3, 'saving is not telling')
        delve.reopen(sid)
        with mock.patch.object(ending, 'send', return_value='https://gh/1'):
            ending.finish(sid, picks=[1, 2], post='COMMENT')
        self.assertEqual(told(), [True, True, False])
        delve.reopen(sid)
        ending.finish(sid)
        self.assertEqual(told(), [True, True, False], 'saving again does not take it back')
        with B.transaction(path) as st:
            del st['ending']['told']
        self.assertEqual(told(), [True, False, False], 'from before it was written down')

    def test_the_old_party_keeps_its_models(self):
        c = campaign.start(1, self.clone)
        one, _ = campaign.go_on(c)
        self.set_out(one, 'ranger')
        ending.finish(one)
        two, _ = campaign.go_on(c)
        with B.transaction(delve.board_path(two)) as st:
            st['tavern']['pools'] = {'solid': [{'model': 'new', 'label': 'N'}]}
            B.apply(st, {'kind': 'depart', 'party': [{'id': 'ranger', 'model': 'm'}]})


def thread(n, body='It leaks.', **kw):
    return dict({'id': 'T%d' % n, 'isResolved': False, 'isOutdated': False, 'path': F, 'line': 11, 'comments': {'totalCount': 1, 'nodes': [
        {'author': {'login': 'copilot-pull-request-reviewer'}, 'body': body, 'url': 'https://gh/c%d' % n, 'createdAt': '2026-12-01T00:00:00Z',
         'originalCommit': {'oid': 'a' * 40}}]}}, **kw)


class Chests(Home):
    refused = Rules.refused

    def table(self, n=2):
        st = table()
        chests.sync(st, [thread(i + 1) for i in range(n)])
        return st

    def test_they_follow_github(self):
        st = self.table()
        c = st['chests'][0]
        self.assertEqual((c['who'], c['state'], c['line'], B.spot(c)), ('Copilot', 'sealed', 1, 'Foo.cs:11'))
        self.assertEqual(chests.sync(st, [thread(1, 'It leaks. Edited.'), thread(3), thread(4, isResolved=True)]), 1)
        self.assertEqual([(c['id'], c['state']) for c in st['chests']], [(1, 'sealed'), (2, 'gone'), (3, 'sealed')])
        self.assertIn('Edited', st['chests'][0]['said'][0]['text'])
        st['ending'] = {'url': 'https://gh/1'}
        self.assertEqual(chests.sync(st, [thread(1), thread(3), thread(5, '**CRITICAL: it breaks**')]), 0, 'its own review is not a chest')
        pages = iter([{'nodes': [thread(1)], 'pageInfo': {'hasNextPage': True, 'endCursor': 'x'}}, {'nodes': [thread(2)], 'pageInfo': {'hasNextPage': False}}])
        got = chests.fetch(lambda cmd: json.dumps({'data': {'repository': {'pullRequest': {'reviewThreads': next(pages)}}}}), 'me/app', 1)
        self.assertEqual(len(got), 2)
        self.assertIsNone(chests.fetch(lambda cmd: '', 'me/app', 1))

    def test_treasure_takes_proof_and_two_teammates(self):
        st = self.table()
        do(st, 'unlock', chest=1, to='ranger')
        self.refused('already on that one', do, st, 'unlock', chest=1, to='oracle')
        do(st, 'endturn')
        st['pr']['worktree'] = '/x'
        self.assertIn('SENT YOU TO CHECK', crew.brief(st, B.member(st, 'ranger'), 'go', False))
        text = crew.brief(st, B.member(st, 'oracle'), 'go', False)
        self.assertTrue('OLD REVIEW COMMENTS' in text and 'SENT YOU' not in text)
        B.look(st)
        self.refused('sent The Ranger', B.hand_back, st)
        self.refused('Not sure', B.crack, st, 1, 'ranger', 'treasure', ' ')
        self.refused('it is a mimic', B.crack, st, 1, 'ranger', 'mimic', 'x')
        self.refused('Point at the code', B.crack, st, 1, 'ranger', 'treasure', 'it looks fixed to me')
        B.crack(st, 1, 'ranger', 'treasure', 'fixed in 4ab12c7')
        self.refused('second opinion', B.hand_back, st)
        text = crew.brief(st, B.member(st, 'oracle'), 'go', True)
        self.assertIn('CHECK THIS OLD REVIEW COMMENT TOO', text)
        for leak in ('4ab12c7', 'fixed in'):
            self.assertNotIn(leak, text + json.dumps(st['log']), 'the second one checks blind')
        self.refused('other than', B.second, st, 1, 'ranger', 'treasure', 'Foo.cs:1')
        self.refused('other than', B.second, st, 1, 'sg', 'treasure', 'Foo.cs:1')
        self.refused('Point at the code', B.second, st, 1, 'oracle', 'treasure', 'agreed')
        B.second(st, 1, 'oracle', 'spectre', 'never true, see Foo.cs:9')
        self.assertIn('fixed in 4ab12c7', st['log'][-1]['text'], 'both answers come out once both are in')
        self.assertEqual((st['chests'][0]['state'], st['items']), ('sealed', {}))
        B.crack(st, 1, 'ranger', 'treasure', 'fixed on line 80')
        B.second(st, 1, 'delver', 'treasure', '`if (x)` was added')
        self.assertEqual((st['items']['old-gold']['ap'], B.settled(st['chests'][0])), (1, True))
        B.crack(st, 2, 'oracle', 'spectre', 'the caller checks, Foo.cs:3')
        B.second(st, 2, 'ranger', 'spectre', 'Foo.cs:3 checks')
        self.assertIn('Copilot was wrong', st['log'][-1]['text'])
        B.hand_back(st)
        got = heroes.earned(st)
        self.assertEqual([sum(n for n, _ in got[w]) for w in ('ranger', 'oracle', 'delver')], [33, 33, 17], 'with a tenth on top, for a party of three')
        r = ending.review(st)['body']
        self.assertIn('do not hold up', r)
        self.assertIn('[Copilot\u2019s comment](https://gh/c2) on `src/Foo.cs:11`: the caller checks, Foo.cs:3', r)
        self.assertNotIn('do not hold up', ending.review(st, picks=[])['body'])
        self.assertNotIn('gh/c1', r, 'what was fixed is no news to them')

    def test_a_mimic_bites_and_is_not_said_twice(self):
        st = self.table(1)
        do(st, 'endturn')
        B.add_monster(st, monster(name='The Lid', ttl='it still leaks', by='ranger', sev='med', chest=1))
        self.assertEqual((B.member(st, 'ranger')['hp'], st['chests'][0]['is'], B.settled(st['chests'][0])), (5, 'mimic', False))
        self.refused('already open', B.add_monster, st, monster(by='oracle', chest=1))
        m = st['monsters'][1]
        m.update(st='slain', hp=0)
        self.assertIn([5, 'proved an old comment right: The Lid'], heroes.earned(st)['ranger'])
        r = ending.review(st)
        self.assertEqual(r['comments'], [])
        self.assertIn('**it still leaks** `src/Foo.cs:11`: [Copilot\u2019s comment](https://gh/c1)', r['body'])
        self.assertIn('0 confirmed issues', r['body'])
        m.update(st='wounded', hp=1)
        self.refused('Copilot said this first', B.flee, st, 2, 'oracle', 'the caller checks')
        B.flee(st, 2, 'oracle', 'the caller checks', 'wrong')
        self.assertEqual((st['chests'][0]['is'], B.settled(st['chests'][0]), list(st['items'])), ('spectre', True, ['ectoplasm-2']))
        self.assertEqual(B.member(st, 'ranger')['hp'], 7, 'the bite fades')
        self.assertIn([20, 'caught Copilot being wrong on Foo.cs:11'], heroes.earned(st)['oracle'])
        r = ending.review(st)['body']
        self.assertEqual((r.count('the caller checks'), 'Checked and cleared' in r), (1, False), 'said once')
        self.assertIn('Copilot was wrong', ending.report(st))

    def test_a_test_can_catch_a_false_positive_too(self):
        st = self.table(1)
        do(st, 'endturn')
        B.add_monster(st, monster(name='The Lid', ttl='it still leaks', by='ranger', chest=1))
        B.huddle(st) if st['phase'] == 'look' else talk(st)
        B.take(st, 2, 'delver', 'refute', 'it is guarded')
        B.hand_back(st)
        do(st, 'test', monster=2)
        before = json.dumps(st)
        self.refused('Copilot said this first', B.tested, st, 2, 'false', 'ran it', out='ok')
        self.assertEqual(json.dumps(st), before)
        B.tested(st, 2, 'false', 'ran it ten times', out='ok', was='wrong')
        self.assertIn([20, 'caught Copilot being wrong on Foo.cs:11'], heroes.earned(st)['delver'], 'who had argued it was wrong')
        self.assertIn('false positive', st['log'][-1]['text'])

    def test_scrolls_are_for_the_hand_and_cannot_tell_is_an_answer(self):
        st = self.table()
        do(st, 'endturn')
        B.crack(st, 1, 'ranger', 'scroll', 'only a naming preference')
        B.stuck(st, 2, 'oracle', 'the old commit is gone')
        self.assertEqual(st['chests'][1]['state'], 'sealed')
        back(st)
        self.refused('nothing to decide', do, st, 'scroll', chest=2, pick='drop')
        self.assertFalse(B.settled(st['chests'][0]))
        do(st, 'scroll', chest=1, pick='drop')
        self.assertTrue(B.settled(st['chests'][0]))
        self.assertIn('you let it go', ending.report(st))
        self.assertNotIn('naming preference', json.dumps(ending.review(st)))

    def test_only_settled_ones_are_resolved_and_not_over_a_reply(self):
        st = self.table(3)
        for c, n in zip(st['chests'], (1, 1, 1)):
            c.update({'state': 'open', 'is': 'treasure', 'opener': 'ranger', 'second': 'oracle', 'proof': 'x'})
        st['chests'][2]['is'] = 'mimic'
        sid = self.put(st=st)
        calls = []

        def gh(query, tid):
            calls.append((query.split('(')[0], tid))
            return {'node': {'isResolved': False, 'comments': {'totalCount': 2 if tid == 'T2' else 1}}}
        with mock.patch.object(chests, 'gh', gh):
            for bad in ([], [3], [9]):
                self.refused('settled', chests.resolve, sid, bad)
            self.assertEqual(calls, [])
            wrong = chests.resolve(sid, [1, 2])
        self.assertEqual(calls, [('query', 'T1'), ('mutation', 'T1'), ('query', 'T2')])
        self.assertIn('replied since', wrong[0])
        st = B.load(delve.board_path(sid))
        self.assertEqual([bool(c.get('resolved')) for c in st['chests']], [True, False, False])


class Heroes(Home):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(heroes.FEW, clear=True)               # the small-party bonus has a test of its own
        p.start()
        self.addCleanup(p.stop)

    def board(self):
        st = table(sev='med')                                     # the oracle's, slain
        B.add_monster(st, monster(name='Mirage', by='ranger'))    # refuted, and it fled
        B.add_monster(st, monster(name='Own Goal', by='delver'))  # its finder cleared it
        B.add_monster(st, monster(name='Loud', by='ranger', sev='high'))   # just standing there
        do(st, 'test', monster=1)
        talk(st)
        B.take(st, 2, 'oracle', 'refute', 'guarded')
        B.take(st, 4, 'oracle', 'refute', 'wrong, as it turns out')
        B.damage(st, 1, 1, 'delver', 'boom')
        B.damage(st, 1, 1, 'ranger', 'weak')
        B.retract(st, 1, 2, 'it does not hold')
        B.tested(st, 1, 'real', 'boom', out='x')
        B.flee(st, 2, 'sg', 'guarded')
        B.flee(st, 3, 'delver', 'my mistake')
        st['monsters'][0]['st'] = 'slain'
        return st

    def test_it_pays_for_being_right(self):
        got = {w: sum(n for n, _ in rows) for w, rows in heroes.earned(self.board()).items()}
        self.assertEqual(got, {'oracle': 20 + 10 + 10, 'delver': 5 + 5 + 10, 'ranger': 10, 'hand': 10 + 10})

    def test_auto_earns_the_hand_nothing(self):
        st = table()
        do(st, 'auto', on=True)
        B.play(st, 'weigh', monster=1, claim='hm?')
        B.damage(st, 1, 2, 'hand', defence='fair', back=0)
        B.play(st, 'endturn')
        st['turn'], st['monsters'][0]['tests'] = 'hand', [{'verdict': 'real'}]
        st['actions'].append({'id': 9, 'kind': 'test', 'monster': 1, 'auto': True})
        st['monsters'][0]['st'] = 'slain'
        self.assertEqual(heroes.earned(st)['hand'], [[10, 'saw it through']])
        del st['bouts']['1'][0]['auto']                           # boards from before it was marked
        self.assertEqual(len(heroes.earned(st)['hand']), 1)
        B.play(st, 'raise', claim='odd', file=F, line=11)
        B.add_monster(st, monster(by='hand', name='Raised'))
        st['monsters'][1]['st'] = 'slain'
        self.assertEqual(len(heroes.earned(st)['hand']), 1)
        do(st, 'auto', on=False)
        st['turn'] = 'hand'
        do(st, 'raise', claim='mine', file=F, line=11)
        self.assertIn([30, 'found Raised'], heroes.earned(st)['hand'])

    def test_it_is_banked_once_and_outlives_the_delve(self):
        sid = self.put(st=self.board())
        first = ending.finish(sid)
        self.assertEqual((first['xp']['oracle']['got'], heroes.everyone()['oracle']['xp']), (40, 40))
        delve.reopen(sid)
        ending.finish(sid)
        self.assertEqual(heroes.everyone()['oracle']['xp'], 40)
        shutil.rmtree(delve.folder(sid))
        self.put('me-app-2', self.board())
        x = ending.finish('me-app-2')['xp']['oracle']
        self.assertEqual((x['was'], x['lv']), (1, 2))
        self.assertEqual((heroes.everyone()['oracle']['xp'], heroes.everyone()['oracle']['delves']), (80, 2))

    def test_delves_finished_before_there_was_exp_count(self):
        st = self.board()
        st['status'] = 'finished'
        self.put(st=st)
        self.put('me-app-2')
        self.assertEqual(heroes.everyone()['oracle'], dict(heroes.sheet(40), delves=1))

    def test_a_broken_ledger_stops_nothing(self):
        sid = self.put(st=self.board())
        with open(heroes.path(), 'w') as fh:
            fh.write('{oops')
        self.assertEqual(heroes.everyone(), {})
        self.assertNotIn('xp', ending.finish(sid))
        self.assertEqual(B.load(delve.board_path(sid))['status'], 'finished')
        with open(heroes.path()) as fh:
            self.assertEqual(fh.read(), '{oops', 'left for somebody to rescue')

    def test_levels_and_what_they_bring(self):
        self.assertEqual([heroes.level(x) for x in (0, 49, 50, 149, 150, 300, 500)], [1, 1, 2, 2, 3, 4, 5])
        st = table()
        heroes.outfit(st, {'oracle': heroes.sheet(500), 'hand': heroes.sheet(150)})
        o, r, h = (B.member(st, w) for w in ('oracle', 'ranger', 'hand'))
        self.assertEqual(((o['hp'], o['rank']), r['hp'], h['hp'], st['items']['flask']['hp']), ((7, 'Veteran'), 7, 9, 2))
        self.assertEqual((o['ap'], o['apmax'], r['apmax']), (5, 5, 5))


class Plain(unittest.TestCase):
    """Reviews are posted under the player's own name. The game stays home."""
    refused = Rules.refused
    GAME = r"(?i)delver|ranger|oracle|warden|alchemist|trickster|\bbard|snark|the hand\b|delve|monster|cornered|huddle|scatter|slain|\bcards?\b|the board|the party|teammate|on auto|unexplored|entered"

    def table(self, *lines, **mon):
        st = table(**mon)
        st['party'] = P.assemble([(c['id'], None) for c in P.CLASSES])
        st['files'][F]['lines'] += [{'t': 'add', 'n': 20 + i, 'c': c} for i, c in enumerate(lines)]
        return st

    def test_nobody_and_nothing_from_the_game_gets_through(self):
        """An old board: all of this was saved before anything was checked."""
        st = self.table()
        B.add_monster(st, monster(name='The Cut Tripwire', no=99))
        st['monsters'][1].update(ttl='SnarkGirl saw it leak', why='The Hand asked why. It is cornered.')
        B.add_monster(st, monster(name='The Mirage', ttl='it is fine'))
        for m in st['monsters'][:2]:
            m.update(st='slain', hp=0)
            for c in P.CLASSES + [{'id': 'hand', 'n': 'The Hand'}, {'id': 'sg', 'n': 'SnarkGirl'}]:
                n, short = c['n'], c['n'].replace('The ', '')
                said = ['%s found the sharpest loss, and I checked it' % (n if c['id'] == 'hand' else short), 'Independently derived before seeing the card, as %s said.' % n,
                        "The card's claim holds after the huddle. Verified by %s." % n, "%s's huddle take on The Cut Tripwire was right." % n]
                m.setdefault('takes', []).extend({'who': c['id'], 'stance': x, 'text': t, 'round': 1} for x, t in zip(ending.STANCE, said))
                m.setdefault('tests', []).append({'verdict': 'real', 'how': '%s ran it and the monster is real' % n, 'at': 1})
                st['bouts'].setdefault(str(m['id']), []).append(
                    {'by': c['id'], 'claim': 'The party agreed with %s in the scatter.' % n, 'defence': 'The claim stands; the card is cornered.', 'dmg': 1})
        st['monsters'][2].update(st='fled', cleared="Read after the Trickster's huddle take. Take it off the board.")
        r = ending.review(st)
        posted = '\n'.join([r['body']] + [c['body'] for c in r['comments']])
        self.assertNotRegex(posted, self.GAME)
        for want in ('- Agrees: This review found the sharpest loss, and I checked it', '- Disagrees: Independently derived before seeing the finding, as this review said.',
                     '- **In its defence:** The claim stands; there is no defence left.', 'The claim holds after the second look.', '- Asked for a test: ', '- **Tested** (reproduced) This review ran it',
                     '1 of 2 files reviewed.', '**Not reviewed:**', 'AI-assisted review at `abc123456`.'):
            self.assertIn(want, posted)
        md = ending.report(st)
        for want in ('**The Warden** (agrees): Warden found', '**The Hand:** The party agreed', 'the card is cornered', 'files entered', 'Unexplored'):
            self.assertIn(want, md, 'the local file keeps it all')

    def test_real_things_keep_their_names(self):
        st = self.table()
        for t in ('It breaks on Oracle, but not on Postgres.', 'the Oracle driver returns null', 'The Oracle optimizer is slow, and the scatter plot is empty', 'Oracle 19c and the Oracle database', 'uses Apache Ranger policies',
                  '`The Warden found it` and Oracle.ManagedDataAccess', 'https://x.io/Trickster/found', 'src/Ranger.cs and Warden::Manager', 'a third party found it',
                  'even by hand, on the other hand', 'a credit card number', 'the round trip takes 3 ms', 'the dashboard found nothing', 'rounded-corner icons'):
            self.assertEqual(plain.clean(st, t), t)
            B.for_the_author(st, t)

    def test_a_word_the_pr_uses_gets_the_benefit_of_the_doubt(self):
        ui = self.table('<Card title="x" />', 'using Oracle.Client;', 'class Board {}')
        for t in ('This leaves the card open.', 'the card says Expired', 'Nothing is left on the board.', 'Oracle found no rows', 'Closing the card loses it.'):
            self.assertEqual(plain.clean(ui, t), t)
        self.assertEqual(plain.clean(ui, "The card's claim holds; the card is cornered."), 'The claim holds; there is no defence left.')
        self.assertEqual(plain.clean(ui, 'The Oracle found it, and Oracle was right.'), 'This review found it, and this review was right.')
        self.assertEqual(plain.clean(self.table(), 'The Warden and the Ranger agree. Closes both cards.'), 'This review agree. Closes both findings.')

    def test_it_is_refused_on_the_way_in(self):
        st = self.table(hp=9)
        do(st, 'test', monster=1)
        talk(st)
        bad = 'Trickster found it'
        for fn in (lambda: B.take(st, 1, 'ranger', 'back', bad), lambda: B.damage(st, 1, 1, 'ranger', bad),
                   lambda: B.damage(st, 1, 1, 'ranger', 'x', 'the card is cornered', back=0), lambda: B.tested(st, 1, 'real', bad, out='x')):
            before = json.dumps(st)
            self.refused('Say it without', fn)
            self.assertEqual(json.dumps(st), before)
        B.take(st, 1, 'ranger', 'refute', 'the Oracle driver never returns null')
        self.refused('Say it without', B.amend, st, 1, 'the Warden checked')
        B.tested(st, 1, 'unclear', 'no setup')
        self.refused('Say it without', B.propose, st, 1, 'ranger', 'run it', 'as the Bard said')
        st['turn'] = 'hand'
        do(st, 'weigh', claim='Ranger, is the card right?', monster=1)      # the player says what they like

    def test_what_nobody_can_be_sure_about_is_shown_to_the_player(self):
        st = self.table()
        st['monsters'][0].update(st='slain', hp=0, takes=[{'who': 'bard', 'stance': 'back', 'text': 'It breaks on Oracle, and expires the card. Costs 3 HP.', 'round': 1}],
                                 ev='SnarkGirl checked this')
        got = ending.leftovers(st, ending.review(st))
        for want in ('on Oracle', 'the card', '3 HP', 'SnarkGirl'):
            self.assertTrue(any(want in g for g in got), (want, got))
        st['monsters'][0].update(takes=[], ev='var x = 1;')
        self.assertEqual(ending.leftovers(st, ending.review(st)), [], 'a clean review has nothing to show')


class Ending(Home):
    def test_chat_cannot_post_a_disputed_claim(self):
        sid = self.put()
        with B.transaction(delve.board_path(sid)) as st:
            st['monsters'][0].update(st='slain', hp=0, takes=[{'who': 'ranger', 'stance': 'refute', 'text': 'no', 'round': 1}])
        r = subprocess.run([sys.executable, os.path.join(HERE, 'delve.py'), 'finish', '1', '--post', 'COMMENT'],
                           capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, PATH=''))
        self.assertIn('Not posted', r.stderr)
        self.assertEqual(B.load(delve.board_path(sid))['status'], 'open')

    def test_a_refused_post_leaves_the_delve_open(self):
        sid = self.put()
        with mock.patch.object(ending, 'send', side_effect=B.Refused('GitHub said no')):
            with self.assertRaises(B.Refused):
                ending.finish(sid, post='APPROVE')
        self.assertEqual(B.load(delve.board_path(sid))['status'], 'open')

    def test_posting_happens_once(self):
        sid = self.put()
        with mock.patch.object(ending, 'send', return_value='https://gh/1') as send:
            self.assertEqual(ending.finish(sid, post='COMMENT')['url'], 'https://gh/1')
            st = B.load(delve.board_path(sid))
            self.assertEqual((st['status'], st['actions'][-1]['kind']), ('finished', 'finish'))
            with self.assertRaises(B.Refused):
                do(st, 'say', text='wait')
            delve.reopen(sid)
            with self.assertRaises(B.Refused) as e:
                ending.finish(sid, post='COMMENT')
            self.assertIn('already posted', str(e.exception))
            self.assertEqual(ending.finish(sid)['url'], 'https://gh/1', 'saving again keeps the link')
            self.assertEqual(send.call_count, 1)

    def test_somebody_elses_server_is_left_alone(self):
        for body in (b'{"ok": true}', b'[1]', b'hello', b'{"app": "delve", "stamp": 1}'):
            r = mock.MagicMock()
            r.__enter__.return_value.read.return_value = body
            with mock.patch.object(delve.urllib.request, 'urlopen', return_value=r) as opened:
                self.assertEqual(bool(delve.health()), b'delve' in body)
                if b'delve' not in body:
                    self.assertFalse(delve.stop())
                    self.assertTrue(all('/stop' not in str(c) for c in opened.call_args_list))

    def test_nothing_that_stays_running_sits_in_the_plugin_folder(self):
        with mock.patch.object(delve, 'health', side_effect=[None, {'app': 'delve'}]), \
                mock.patch.object(delve.subprocess, 'Popen') as opened:
            delve.serve()
        self.assertEqual(opened.call_args.kwargs['cwd'], delve.home())
        with mock.patch.object(jobs.subprocess, 'Popen') as opened:
            jobs._spawn(['x'])
        self.assertEqual(opened.call_args.kwargs['cwd'], delve.home())

    def test_find_needs_to_be_sure(self):
        self.put('me-app-1')
        self.assertEqual(delve.find(), 'me-app-1')
        self.put('me-lib-1')
        for ref in (None, '1', '9'):
            with self.assertRaises(B.Refused):
                delve.find(ref)
        self.assertEqual(delve.find('me-lib-1'), 'me-lib-1')


class Keeper(Home):
    """Calling her back, with a stand-in for the agent CLI."""

    def setUp(self):
        super().setUp()
        self.sid = self.put()
        self.path = delve.board_path(self.sid)
        fake = os.path.join(self.dir, 'fake.py')
        with open(fake, 'w') as fh:
            fh.write("import os,subprocess,sys\n"
                     "d=os.environ['PATH'].split(os.pathsep)[0]\n"
                     "import json; m=os.path.join(os.path.dirname(d),'moves.json')\n"
                     "json.dump([['say','sg','back & \"ready\" %PATH%']],open(m,'w'))\n"
                     "c=['pwsh','-NoProfile','-File',os.path.join(d,'delvedm.ps1')] if os.name=='nt' else [os.path.join(d,'delvedm')]\n"
                     "sys.exit(subprocess.call(c+['do',m]))\n")
        for name, val in (('cli', lambda st: ('claude', 'x')),
                          ('command', lambda n, p, st, sid, prompt: ([sys.executable, fake], prompt))):
            p = mock.patch.object(keeper, name, val)
            p.start()
            self.addCleanup(p.stop)

    def age(self, **kw):
        """Edit the board so it looks like nothing has happened for ten minutes."""
        with B.transaction(self.path) as st:
            st.update(kw)
        with open(self.path, encoding='utf-8') as fh:
            st = json.load(fh)
        st['at'] -= 600
        with open(self.path, 'w', encoding='utf-8') as fh:
            json.dump(st, fh)
        return st

    def test_she_plays_a_move_through_the_wrapper(self):
        self.age(turn='party')
        keeper.call(self.sid)
        with self.assertRaises(B.Refused):
            keeper.call(self.sid)
        r = jobs.wait([jobs.last(self.sid, 'keeper')])[0]
        self.assertEqual((r['state'], r['exit']), ('done', 0), keeper.tail(self.sid))
        st = B.load(self.path)
        self.assertEqual(st['log'][-1]['text'], 'back & "ready" %PATH%')
        self.assertTrue(st['keeper'])

    def test_stuck_only_when_something_is_waiting_and_nobody_is_there(self):
        stuck = lambda st, quiet=999: keeper.status(st, self.sid, quiet)['stuck']
        self.assertFalse(stuck(self.age()), 'your move, nothing waiting')
        st = self.age(turn='party')
        self.assertTrue(stuck(st))
        self.assertFalse(stuck(st, quiet=1), 'she is on the line')
        self.assertFalse(stuck(dict(st, at=time.time())), 'she just moved')
        self.assertFalse(stuck(dict(st, status='finished')))

    def test_the_table_only_calls_by_itself_after_the_first_click(self):
        with mock.patch.object(keeper, 'call') as call:
            self.age(turn='party')
            keeper.tick({})
            call.assert_not_called()
            self.age(keeper=True)
            keeper.tick({self.sid: time.time()})
            call.assert_not_called()
            keeper.tick({})
            call.assert_called_once()

    def test_a_call_that_got_nowhere_is_not_repeated(self):
        self.age(turn='party', keeper=True)
        jobs.wait([jobs.start(self.sid, 'keeper', [sys.executable, '-c', 'raise SystemExit(1)'], self.dir)])
        with mock.patch.object(keeper, 'call') as call:
            keeper.tick({})
            call.assert_not_called()

    def test_only_one_snarkgirl_plays_at_a_time(self):
        run = lambda *a, **env: subprocess.run([sys.executable, os.path.join(HERE, 'dm.py'), *a], capture_output=True,
                                               text=True, encoding='utf-8', env=dict(os.environ, PYTHONIOENCODING='utf-8', **env))
        r = jobs.start(self.sid, 'keeper', [sys.executable, '-c', 'import time; time.sleep(60)'], self.dir)
        self.addCleanup(jobs.stop, r)
        self.assertIn('has the table', run('say', 'sg', 'mine').stderr)
        self.assertIn('HAS THE TABLE', run('show').stdout)
        self.assertEqual(run('say', 'sg', 'hers', DELVE_KEEPER='1').returncode, 0)
        self.assertEqual(run('progress', 'reading', '--who', 'oracle').returncode, 0, 'a teammate can always report')
        self.assertIn('yours', run('take-over').stdout)
        self.assertFalse(jobs.running(r))
        self.assertEqual(run('say', 'sg', 'mine').returncode, 0)

    def test_a_terminal_that_came_back_is_not_mistaken_for_an_empty_one(self):
        jobs.wait([jobs.start(self.sid, 'keeper', [sys.executable, '-c', ''], self.dir)])
        later = time.time() + 1
        with mock.patch.object(keeper, 'call') as call:
            for terminal, called in ((later, False), (0, True)):
                self.age(turn='party', keeper=True, hands={'terminal': terminal}, actions=[{'id': 1, 'kind': 'x', 'at': later}])
                with open(self.path, encoding='utf-8') as fh:
                    st = json.load(fh)
                st['at'] = time.time() - 30                 # quiet for a bit, not for long
                with open(self.path, 'w', encoding='utf-8') as fh:
                    json.dump(st, fh)
                keeper.tick({})
                self.assertEqual(call.called, called)

    def bridge(self, answer):
        """A copilot-agent-bridge that gives this answer. Returns the prompts it got."""
        got, sid = [], self.sid

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                got.append((self.path, json.loads(self.rfile.read(int(self.headers['Content-Length'])))['text']))
                body = json.dumps(answer or {}).encode()
                self.send_response(200 if answer else 404)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        with mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID='c-1', BRIDGE_PORT=str(srv.server_port), BRIDGE_HOST='127.0.0.1'):
            keeper.remember(sid)
        keeper.WOKEN.clear()
        return got

    def test_the_real_one_is_woken_in_her_own_window(self):
        got = self.bridge({'prompted': True})
        self.age(turn='party')
        with mock.patch.object(keeper, 'call') as call:
            keeper.tick({self.sid: time.time()})
            self.assertEqual(got, [], 'she is listening')
            keeper.tick({})
            self.assertEqual(got[0][0], '/claude/c-1/prompt')
            self.assertIn('-s %s show' % self.sid, got[0][1])
            self.age()
            keeper.tick({})
            self.assertEqual(len(got), 1, 'once per silence')
            s = keeper.status(B.load(self.path), self.sid, 999)
            self.assertEqual((s['stuck'], s['window'], s['reach']), (True, 'Copilot window', True))
            self.assertIn('has not touched the board', s['said'])
            self.age(hands={'terminal': time.time() + 1})
            keeper.tick({})
            self.assertEqual(len(got), 2, 'she was back, and went quiet again')
            call.assert_not_called()                               # nobody asked for a stand-in
        keeper.bring_back(self.sid)
        self.assertEqual((len(got), jobs.last(self.sid, 'keeper')), (3, None))

    def test_nobody_takes_her_place_while_her_window_is_there(self):
        def later(seconds):
            keeper.WOKEN[self.sid] = (keeper.WOKEN[self.sid][0] - seconds, *keeper.WOKEN[self.sid][1:])
        got = self.bridge({'prompted': True})
        with mock.patch.object(keeper, 'call') as call:
            self.age(turn='party', keeper=True)                    # a stand-in was used before
            for n in (1, 2, 3, 3):
                keeper.tick({})
                keeper.tick({})
                self.assertEqual(len(got), n, 'three times at most')
                self.age(keeper=True)
                later(keeper.AGAIN + 1)
            call.assert_not_called()
            got = self.bridge({'prompted': False, 'reason': 'closed'})
            keeper.tick({})
            self.age(keeper=True)
            keeper.tick({})
            self.assertEqual((len(got), call.called), (1, True), 'closed, and the player has asked for one before')
            call.reset_mock()
            later(keeper.UNREACHED + 1)
            keeper.tick({})
            self.assertEqual(len(got), 2, 'she may have opened it again')
            call.reset_mock()
            self.age(keeper=False)
            keeper.tick({})
            call.assert_not_called()                               # and never without that click

    def test_the_real_one_coming_back_ends_the_stand_ins(self):
        run = lambda *a, **env: subprocess.run([sys.executable, os.path.join(HERE, 'dm.py'), *a], capture_output=True, text=True,
                                               encoding='utf-8', env=dict(os.environ, PYTHONIOENCODING='utf-8', **env))
        on = lambda: B.load(self.path)['keeper']
        self.age(keeper=True)
        run('say', 'sg', 'x', DELVE_KEEPER='1')
        run('progress', 'reading', '--who', 'oracle')
        self.assertTrue(on(), 'neither a stand-in nor a teammate is her')
        run('say', 'sg', 'back')
        self.assertFalse(on())
        self.age(keeper=True)
        run('take-over')
        self.assertFalse(on())

    def test_when_she_cannot_be_woken_it_says_what_to_do(self):
        def refused():
            with self.assertRaises(B.Refused) as e:
                keeper.bring_back(self.sid)
            return str(e.exception)
        self.age(turn='party')
        self.assertIn('Type anything in it', refused())
        self.assertEqual(keeper.window(self.sid), 'terminal')
        self.bridge(None)
        self.assertIn('too old to wake her', refused())
        self.bridge({'prompted': False, 'reason': 'closed'})
        self.assertIn('is closed', refused())
        got = self.bridge({'prompted': False, 'reason': 'busy'})
        self.assertIn('working on it right now', refused())
        keeper.tick({})
        keeper.tick({})
        self.assertEqual(len(got), 3, 'busy is no answer, so ask again')

    def test_a_teammate_or_a_stand_in_is_not_mistaken_for_her(self):
        run = lambda *a, **env: subprocess.run([sys.executable, os.path.join(HERE, 'dm.py'), *a], capture_output=True, text=True, encoding='utf-8',
                                               env=dict(os.environ, PYTHONIOENCODING='utf-8', BRIDGE_PORT='1', **env))
        run('say', 'sg', 'hi', CLAUDE_CODE_SESSION_ID='hers')
        run('progress', 'reading', '--who', 'oracle', CLAUDE_CODE_SESSION_ID='theirs')
        run('say', 'sg', 'hi', CLAUDE_CODE_SESSION_ID='standin', DELVE_KEEPER='1')
        self.assertEqual(keeper.home(self.sid)['claude'], 'hers')

    def test_do_is_moves_only_and_stops_at_a_refusal(self):
        run = lambda moves: subprocess.run([sys.executable, os.path.join(HERE, 'dm.py'), 'do', json.dumps(moves)],
                                           capture_output=True, text=True, env=dict(os.environ))
        self.assertIn('only makes moves', run([['wake']]).stderr)
        self.assertIn('valid JSON', run([['add-monster', '{oops']]).stderr)
        self.assertIn('added [id 2]', run([['add-monster', monster(why='two' + chr(10) + 'lines "quoted"')]]).stdout)
        r = run([['say', 'sg', 'one'], ['sign', '1', '--by', 'hand'], ['say', 'sg', 'two']])
        self.assertIn('Move 2 (sign)', r.stderr)
        self.assertEqual(B.load(self.path)['log'][-1]['text'], 'one')


class Jobs(Home):
    """Work that has to survive the terminal it was started from."""

    def setUp(self):
        super().setUp()
        self.sid = self.put()
        self.path = delve.board_path(self.sid)

    def go(self, code, kind='crew', **kw):
        return jobs.start(self.sid, kind, [sys.executable, '-c', code], self.dir, **kw)

    def show(self):
        return subprocess.run([sys.executable, os.path.join(HERE, 'dm.py'), 'show'], capture_output=True, text=True,
                              encoding='utf-8', env=dict(os.environ, PYTHONIOENCODING='utf-8')).stdout

    def test_it_finishes_after_the_process_that_started_it_is_killed(self):
        code = ("import sys,time; sys.path.insert(0,%r); import jobs\n"
                "jobs.wait([jobs.start(%r,'crew',[sys.executable,'-c','import time; time.sleep(4); print(\"made it\")'],%r,"
                "who='oracle',round=1)])" % (HERE, self.sid, self.dir))
        terminal = subprocess.Popen([sys.executable, '-c', code], start_new_session=os.name != 'nt')
        for _ in range(100):
            if jobs.last(self.sid, 'crew'):
                break
            time.sleep(0.1)
        time.sleep(1)
        jobs.kill_tree(terminal)                                    # the whole tree, the way a closing terminal does it
        r = jobs.last(self.sid, 'crew')
        self.assertTrue(jobs.running(r))
        r = jobs.wait([r])[0]
        self.assertEqual((r['state'], r['exit'], jobs.output(r).strip()), ('done', 0, 'made it'))

    def test_every_way_it_can_end(self):
        self.assertEqual(jobs.wait([self.go('raise SystemExit(3)')])[0]['exit'], 3)
        self.assertEqual(jobs.wait([self.go('import time; time.sleep(60)', limit=1)])[0]['state'], 'late')
        r = self.go('import time; time.sleep(60)')
        jobs.stop(r)
        self.assertEqual(jobs.wait([r])[0]['state'], 'stopped')
        self.assertEqual(jobs.wait([jobs.start(self.sid, 'crew', ['no-such-thing-here'], self.dir)])[0]['state'], 'failed')
        self.assertEqual(jobs.wait([self.go('import sys; print(sys.stdin.read())', stdin='h\u00e9')])[0]['state'], 'done')
        r = self.go('')
        r = jobs.wait([r])[0]
        r.update(state='running', at=time.time() - 600)              # a runner that vanished without a word
        jobs._write(r)
        self.assertEqual(jobs.last(self.sid, 'crew')['state'], 'lost')

    def test_a_finished_report_is_listed_until_it_is_posted(self):
        jobs.wait([self.go('print("{}")', who='oracle', round=1)])
        self.assertIn("NOT ON THE BOARD YET, oracle's report: finished", self.show())
        with B.transaction(self.path) as st:
            B.note(st, 'oracle', 'just chatting', re=1)
        self.assertIn('NOT ON THE BOARD YET', self.show())
        with B.transaction(self.path) as st:
            B.note(st, 'oracle', 'here it is', kind='turn')
        self.assertNotIn('NOT ON THE BOARD YET', self.show())

    def test_a_finished_test_brings_her_back_until_it_is_recorded(self):
        with B.transaction(self.path) as st:
            do(st, 'test', monster=1)
            B.park(st, 1, 'needs the terminal')
            back(st)
        with open(os.path.join(delve.folder(self.sid), '.wake-cursor'), 'w') as fh:
            fh.write('99')
        self.assertFalse(keeper.waiting(B.load(self.path), self.sid))
        jobs.wait([self.go('print("boom")', kind='test', monster=1, round=1)])
        self.assertTrue(keeper.waiting(B.load(self.path), self.sid))
        with B.transaction(self.path) as st:
            B.tested(st, 1, 'real', 'boom', out='boom')
        self.assertEqual(jobs.unposted(B.load(self.path), self.sid), [])

    def test_a_running_job_is_not_a_reason_to_call_her(self):
        r = self.go('import time; time.sleep(60)', who='oracle', round=1)
        self.addCleanup(jobs.stop, r)
        with B.transaction(self.path) as st:
            st['turn'] = 'party'
        self.assertFalse(keeper.needed(B.load(self.path), self.sid))
        with self.assertRaises(B.Refused):
            crew.dispatch(self.sid, ['oracle'], 'go')
        with self.assertRaises(B.Refused):
            delve.remove(self.sid)


    def test_reports_are_handed_over_one_at_a_time(self):
        self.go('import time; time.sleep(4); print("slow one")', who='ranger', round=1)
        self.go('print("quick one")', who='oracle', round=1)
        back, left = crew.next_back(self.sid, [])
        self.assertEqual(([r['who'] for r in back], left), (['oracle'], ['ranger']))
        jobs.told(back[0])
        back, left = crew.next_back(self.sid, [])
        self.assertEqual(([r['who'] for r in back], left), (['ranger'], []))
        jobs.told(back[0])
        self.assertEqual(crew.next_back(self.sid, []), ([], []))
        self.assertEqual(len(crew.collect(self.sid, [])), 2, 'and all of it can be read again')


class Foes(Home):
    refused = Rules.refused

    def board(self, **kw):
        st = table(sev='med', hp=3, **kw)
        B.speak(st, 1, 'Foo.cs:12 checks it first')
        return st

    def test_an_argument_is_worth_what_it_shows(self):
        st = table(sev='high', hp=3)
        hp = lambda w: B.member(st, w)['hp']
        self.refused('Score its answer too', B.damage, st, 1, 1, 'ranger', 'hm', 'no')
        self.refused('0 to 3', B.damage, st, 1, 4, 'ranger', '`x`')
        self.refused('0 to 3', B.damage, st, 1, -1, 'ranger', '`x`')
        self.refused('That attack does not point', B.damage, st, 1, 2, 'ranger', 'trust me')
        self.refused('That defence does not point', B.damage, st, 1, 1, 'ranger', 'hm', 'trust me', back=2)
        self.assertEqual(st['bouts'], {}, 'nothing half done')
        was = hp('ranger')
        B.damage(st, 1, 0, 'ranger', 'I feel it is wrong', 'line 12 guards it', back=3)
        self.assertEqual((hp('ranger'), st['monsters'][0]['hp']), (was - 3, 3))
        B.damage(st, 1, 2, 'ranger', 'Foo.cs:14 skips that', 'it is on purpose', back=0)
        self.assertEqual((hp('ranger'), st['monsters'][0]['hp']), (was - 3, 1), 'a critical one that argues badly does nothing')

    def test_the_player_loses_one_at_most_and_never_the_last(self):
        st = table(hp=3)
        for was, now in ((5, 4), (1, 1)):
            B.hand(st)['hp'], st['turn'], B.hand(st)['ap'] = was, 'hand', 3
            do(st, 'weigh', monster=1)
            B.damage(st, 1, 0, 'hand', defence='line 12 guards it', back=3)
            self.assertEqual(B.hand(st)['hp'], now)

    def test_it_answers_the_player_in_its_own_name(self):
        st = table(hp=3)
        do(st, 'weigh', monster=1)
        B.speak(st, 1, 'line 12 guards it')
        self.assertEqual([m['id'] for m in B.unanswered(st)], [1], 'not before it is scored')
        B.damage(st, 1, 1, 'hand', back=2)
        self.assertEqual((st['log'][-1]['who'], st['bouts']['1'][0]['defence']), ('foe', 'line 12 guards it'))

    def test_its_case_has_to_be_answered_and_is_used_once(self):
        st = self.board()
        self.assertEqual(st['log'][-1]['who'], 'foe')
        self.assertEqual(st['monsters'][0]['hp'], 3, 'talking decides nothing')
        st['turn'], st['phase'] = 'party', None
        self.refused('Nobody has answered the case for', B.hand_back, st)
        self.refused('Score its answer', B.damage, st, 1, 1, 'oracle', 'that check is skipped')
        B.damage(st, 1, 1, 'oracle', 'that check is skipped', back=2)
        self.assertEqual(st['bouts']['1'][0]['defence'], 'Foo.cs:12 checks it first')
        self.assertEqual(B.unfought(st), [])
        B.damage(st, 1, 1, 'ranger', 'and it is slow')
        self.assertEqual(st['bouts']['1'][1]['defence'], '')
        st = self.board()
        B.amend(st, 1, 'narrower', ttl='breaks on Tuesdays')
        self.assertNotIn('voice', st['monsters'][0], 'it answered the old words')

    def test_it_may_give_up_but_that_is_not_a_kill(self):
        st = table(sev='med', hp=3)
        do(st, 'weigh', monster=1)
        B.speak(st, 1, 'nothing guards it', gives_up=True)
        self.assertTrue(B.cornered(st['monsters'][0]))
        self.assertEqual((B.unanswered(st), B.unfought(st)), ([], []))
        self.refused('not signed by', B.slay, st, 1, 'sg')
        self.refused('Say it without', B.speak, table(), 1, 'the Ranger is wrong')

    def test_who_gets_a_voice_and_whose_account_pays(self):
        st = table(sev='low')
        self.assertFalse(B.deserves_voice(st, st['monsters'][0]))
        st['monsters'][0]['takes'] = [{'who': 'ranger', 'stance': 'refute', 'text': 'no'}]
        self.assertTrue(B.deserves_voice(st, st['monsters'][0]))
        m = table(sev='med')['monsters'][0]
        self.assertTrue(B.deserves_voice(st, m))
        for k in ('voice', 'mute', 'waking', 'hand'):
            self.assertFalse(B.deserves_voice(st, dict(m, **{k: 1})), k)
        pool = [{'model': x} for x in ('claude-x', 'gpt-x', 'bridge/opus')]
        st['tavern'] = {'pools': {'quick': [{'model': 'tiny'}], 'legendary': pool}}
        for mine, want in (('claude-x', 'gpt-x'), ('gpt-x', 'claude-x'), ('bridge/opus', 'bridge/opus'), ('tiny', 'tiny'), ('elsewhere', 'elsewhere'), (None, '')):
            B.member(st, 'oracle')['model'] = mine
            self.assertEqual(crew.opponent(st, m)['model'], want, mine)

    def test_the_finder_must_reply_and_the_others_hear_it(self):
        st = self.board()
        st['pr']['worktree'], st['phase'] = '/x', 'huddle'
        say = lambda w: crew.brief(st, B.member(st, w), 'go', True)
        self.assertIn('you have to reply', say('oracle'))
        self.assertNotIn('you have to reply', say('ranger'))
        self.assertIn('Foo.cs:12 checks it first', say('ranger'))
        B.member(st, 'oracle')['hp'] = 0
        self.assertIn('you have to reply', say('ranger'), 'somebody has to')

    def test_an_agent_plays_it(self):
        sid = self.put()
        path = delve.board_path(sid)
        with B.transaction(path) as st:
            st['pr']['worktree'] = self.dir
            st['monsters'][0].update(st='lurking', hp=3, max=3, waking=1)
        said, seen = [], []
        fake = lambda p, prompt, s, again, f: (seen.append((prompt, again)), ([sys.executable, '-c', 'print(%r)' % said.pop(0)], None))[1]
        with mock.patch.object(crew, 'talk', fake):
            said[:] = ['{"case": "the Ranger is wrong"}', 'so: {"gives_up": false, "case": "line 12 guards it"}']
            crew.foe(sid, 1)
            m = B.load(path)['monsters'][0]
            self.assertEqual((m['voice']['case'], 'waking' in m, len(seen)), ('line 12 guards it', False, 2))
            self.assertNotIn('Oracle', seen[0][0], 'it is not told who found it')
            self.assertTrue(seen[1][1], 'the same conversation')
            with B.transaction(path) as st:
                st['monsters'][0].pop('voice')
                st['monsters'][0]['waking'] = 1
            said[:] = ['no', 'still no']
            with self.assertRaises(B.Refused):
                crew.foe(sid, 1)
            m = B.load(path)['monsters'][0]
            self.assertEqual((m.get('mute'), 'waking' in m), (True, False), 'nobody waits for it forever')


class Crew(Home):
    def test_they_go_together_and_remember_each_other(self):
        sid = self.put()
        with B.transaction(delve.board_path(sid)) as st:
            st['pr']['worktree'] = self.dir
        fake = os.path.join(self.dir, 'fake.py')
        with open(fake, 'w') as fh:
            fh.write("import sys; a=sys.argv; print(a[-2:] if '--session-id' in a else a[-1:], 'lane' in ' '.join(a))")
        real = crew.copilot
        with mock.patch.object(crew.shutil, 'which', return_value='copilot'), \
                mock.patch.object(crew, 'copilot', lambda *a: [sys.executable, fake] + real(*a)[1:]):
            one = crew.send(sid, ['oracle', 'ranger'], 'go')
            two = crew.send(sid, ['ranger'], 'huddle')
        self.assertEqual(set(one), {'oracle', 'ranger'})
        session = one['ranger'].split("'")[3]
        self.assertIn('--resume=' + session, two['ranger'])
        self.assertNotIn(session, one['oracle'])
        with self.assertRaises(B.Refused):
            crew.send(sid, ['hand'], 'go')

    def test_the_players_own_claude(self):
        sid = self.put()
        with B.transaction(delve.board_path(sid)) as st:
            st['pr']['worktree'] = self.dir
            B.cast(st, 'oracle', 'bridge/opus')
        fake = os.path.join(self.dir, 'fake.py')
        with open(fake, 'w') as fh:
            fh.write("import sys; print('own', sys.argv[1:], 'You are The Oracle' in sys.stdin.read())")
        real = crew.claude
        with mock.patch.object(crew.shutil, 'which', side_effect=lambda n: n if n == 'claude' else None), \
                mock.patch.object(crew, 'claude', lambda *a: [sys.executable, fake] + real(*a)[1:]):
            one, two = (crew.send(sid, ['oracle'], 'go')['oracle'] for _ in range(2))
            self.assertIn("'--session-id'", one)
            self.assertTrue(one.endswith('True'), 'the brief went in on stdin')
            self.assertIn("'-r'", two)
            with self.assertRaises(B.Refused) as e:
                crew.send(sid, ['ranger'], 'go')
            self.assertIn('Copilot is not installed', str(e.exception))
            self.assertEqual(crew.talk({'model': 'bridge/haiku'}, 'hi', 's', False, self.dir)[1], 'hi')
            pools = crew.with_own({'solid': [{'model': 'm1', 'label': 'M1'}]})
            self.assertEqual([m['model'] for m in pools['solid']], ['m1', 'bridge/sonnet'])
            self.assertEqual(crew.with_own(pools), pools, 'only once')

    def test_their_own_claude_is_read_only_too(self):
        argv = crew.claude('claude', 'opus', 'lane', ['d'])
        self.assertEqual(argv[argv.index('--setting-sources') + 1], '', "neither the player's settings nor the PR's")
        self.assertEqual(argv[argv.index('--permission-mode') + 1], 'default')
        for a in argv[argv.index('--allowedTools') + 1:]:
            self.assertRegex(a, r'^(Read|Grep|Glob|(Bash|PowerShell)\((lane|git (%s)):\*\))$' % '|'.join(crew.READS))
        with self.assertRaises(B.Refused):
            crew.claude('claude', 'gpt-6-luna', 'lane', [])

    def ask(self, code):
        sid = self.put()
        path = delve.board_path(sid)
        with B.transaction(path) as st:
            st['pr']['worktree'] = self.dir
            act = {'kind': 'say', 'text': 'any luck?', 'to': ['ranger']}
            B.apply(st, act)
        seen = []
        with mock.patch.object(crew, 'talk', lambda p, prompt, s, again, f: (
                seen.append((prompt, s, again)) or [sys.executable, '-c', code], None)):
            for n in range(2):
                crew.answer_mail(dict(st, mail=[{'id': act['id'], 'to': 'ranger', 'text': 'any luck?'}]), sid, act)
                self.assertEqual(crew.typing(sid), ['ranger'])
                for _ in range(100):
                    if not crew.typing(sid):
                        break
                    time.sleep(0.05)
        time.sleep(0.2)
        return B.load(path), seen

    def test_a_teammate_answers_in_person_and_remembers(self):
        st, seen = self.ask("print('A wall.')")
        self.assertEqual([(e['who'], e['text']) for e in st['log'][-2:]], [('ranger', 'A wall.')] * 2)
        self.assertEqual(st['mail'], [])
        self.assertIn('THE PLAYER SAYS TO YOU: any luck?', seen[0][0])
        self.assertIn('The Wyrm', seen[0][0])
        self.assertEqual((seen[0][1], seen[1][2]), (seen[1][1], True), 'the same conversation')

    def test_a_teammate_who_cannot_answer_keeps_the_message(self):
        st, _ = self.ask("import sys; print('oops'); sys.exit(1)")
        self.assertEqual([x['to'] for x in st['mail']], ['ranger'])
        self.assertEqual(st['log'][-1]['who'], 'hand')

    def test_a_missing_report_is_noticed(self):
        self.assertTrue(crew.reported('blah {x} {"say": "hi", "findings": []}'))
        self.assertFalse(crew.reported('Walking the {perimeter} now.'))

    def test_moves_made_together_are_spread_out(self):
        self.assertEqual(dm.pauses([]), [])
        with mock.patch.object(dm, 'PACE', 60):
            self.assertEqual(dm.pauses(['flee', 'read', 'hit', 'hand-back']), [3, 0, 1.5, 0])
            self.assertEqual(dm.pauses(['progress', 'slay']), [0, 0], 'nothing waits for the last one')
            self.assertAlmostEqual(sum(dm.pauses(['take'] * 200)), 60)
        with mock.patch.object(dm, 'PACE', 0):
            self.assertEqual(dm.pauses(['flee', 'flee']), [0, 0])

    def test_ap_is_time(self):
        self.assertEqual([crew.allowance({'ap': n}) for n in (0, 3, 6)], [180, 540, 1080])

    def test_running_over_gets_one_last_call(self):
        sid = self.put()
        with B.transaction(delve.board_path(sid)) as st:
            st['pr']['worktree'] = self.dir
        late = "import sys,time; print('wandering', flush=True); time.sleep(0 if 'Time is up' in sys.argv[-1] else 60); print(sys.argv[-1])"
        with mock.patch.object(crew, 'AT_LEAST', 1), mock.patch.object(crew, 'PER_AP', 0), \
                mock.patch.object(crew.shutil, 'which', return_value='copilot'):
            for answer, want in (('{"say": "here"}', '"here"'), ('still wandering', 'RAN OUT OF TIME')):
                with mock.patch.object(crew, 'copilot', lambda path, prompt, *a: [
                        sys.executable, '-c', late.replace('print(sys.argv[-1])', 'print(%r)' % answer), prompt]):
                    t = time.time()
                    self.assertIn(want, crew.send(sid, ['ranger'], 'answer in JSON')['ranger'])
                    self.assertLess(time.time() - t, 20)

    def test_the_pass_is_read_only(self):
        argv = crew.copilot('copilot', 'p', '', 'lane', ['d'])
        allowed = [b for a, b in zip(argv, argv[1:]) if a == '--allow-tool']
        self.assertEqual(allowed[0], 'shell(lane:*)')
        self.assertTrue(all(x[10:-1] in crew.READS for x in allowed[1:]), allowed)
        self.assertEqual(argv[argv.index('--model') + 1], 'auto')
        self.assertNotIn('--allow-all', ' '.join(argv))


class Live(Home):
    """Real processes, because that is where the races were."""
    PORT = '8791'

    def setUp(self):
        super().setUp()
        self.sid = self.put()
        self.path = delve.board_path(self.sid)
        self.env = dict(os.environ, DELVE_PORT=self.PORT, PYTHONPATH=HERE)
        self.srv = None
        self.addCleanup(self.stop)

    def start(self):
        self.srv = subprocess.Popen([sys.executable, os.path.join(HERE, 'table.py')], env=self.env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                return self.get('state')
            except OSError:
                time.sleep(0.05)
        self.fail('the table never came up')

    def stop(self):
        if self.srv:
            self.srv.kill()
            self.srv.wait()

    def url(self, p):
        return 'http://127.0.0.1:%s%s' % (self.PORT, p if p[:1] in ('/', '') else '/d/%s/%s' % (self.sid, p))

    def get(self, p):
        with urllib.request.urlopen(self.url(p), timeout=30) as r:
            return json.load(r)

    def post(self, act, to='act', **headers):
        r = urllib.request.Request(self.url(to), json.dumps(act).encode(), headers)
        with urllib.request.urlopen(r, timeout=30) as f:
            return json.load(f)

    def dm(self, *a):
        return subprocess.run([sys.executable, os.path.join(HERE, 'dm.py'), *a], env=self.env,
                              capture_output=True, text=True, encoding='utf-8')

    def test_two_processes_never_lose_a_write(self):
        code = ("import board as B\n"
                "for i in range(60):\n"
                "    with B.transaction(%r) as st: B.note(st, 'sg', 'x')\n" % self.path)
        n = len(B.load(self.path)['log'])
        ps = [subprocess.Popen([sys.executable, '-c', code], env=self.env) for _ in range(3)]
        self.assertEqual([p.wait() for p in ps], [0, 0, 0])
        self.assertEqual(len(B.load(self.path)['log']) - n, 180)

    def test_wake_sees_everything_once_across_a_restart(self):
        self.start()
        self.post({'kind': 'raise', 'file': F, 'line': 11, 'claim': 'why? 🤫', 'snip': 'var x'})
        out = self.dm('wake').stdout
        for want in ('ACTION #1 raise', F, 'why? 🤫', 'snip: var x'):
            self.assertIn(want, out)
        self.stop()
        self.start()
        self.post({'kind': 'say', 'text': 'still here'})
        out = self.dm('wake').stdout
        self.assertIn('ACTION #2 say', out)
        self.assertNotIn('ACTION #1', out)

    def test_a_dm_edit_wakes_the_browser(self):
        v = self.start()['version']
        p = subprocess.Popen([sys.executable, '-c',
                              "import time,board as B\ntime.sleep(.5)\n"
                              "with B.transaction(%r) as st: B.note(st,'sg','hey')" % self.path], env=self.env)
        t = time.time()
        self.assertEqual(self.get('events?since=%d' % v)['log'][-1]['text'], 'hey')
        self.assertLess(time.time() - t, 5)
        p.wait()

    def test_auto_moves_do_not_wake_her_and_cannot_be_faked(self):
        self.start()
        self.post({'kind': 'auto', 'on': True})
        self.assertIn('auto', self.dm('wake', '--once').stdout)
        self.assertIn('refused', self.post({'kind': 'endturn', 'auto': True}))
        self.assertIn('played endturn', self.dm('play', 'endturn').stdout)
        self.post({'kind': 'steer', 'text': 'nice'})
        out = self.dm('wake', '--once').stdout
        self.assertIn('nice', out)
        self.assertNotIn('endturn', out)

    def test_the_page_cannot_claim_exp(self):
        self.start()
        self.assertEqual(self.get('/heroes'), [])
        with B.transaction(self.path) as st:
            st.update(stage='tavern', party=[dict(P.HAND)], place=P.place(st['rooms']), tavern={'pools': {'solid': [{'model': 'm', 'label': 'M'}]}})
        b = self.post({'kind': 'depart', 'party': [{'id': 'bard', 'model': 'm'}], 'heroes': {'bard': heroes.sheet(9999)}})['board']
        self.assertEqual((b['party'][0]['lv'], b['party'][0]['hp']), (1, 6))
        self.assertNotIn('heroes', b['actions'][-1])

    def test_other_websites_cannot_act(self):
        self.start()
        for h in ({'Origin': 'https://evil.example'}, {'Host': 'evil.example'}):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.post({'kind': 'run', 'cmd': 'calc'}, **h)
            self.assertEqual(e.exception.code, 403)
            e.exception.close()
        self.assertTrue(self.post({'kind': 'say', 'text': 'x'}, Origin=self.url(''))['ok'])

    def test_the_board_knows_when_she_is_listening(self):
        self.assertFalse(self.start()['listening'])
        p = subprocess.Popen([sys.executable, os.path.join(HERE, 'dm.py'), 'wake'], env=self.env,
                             stdout=subprocess.DEVNULL)
        for _ in range(60):
            if self.get('state')['listening']:
                break
            time.sleep(0.1)
        else:
            self.fail('never noticed her')
        self.post({'kind': 'say', 'text': 'x'})
        self.assertEqual(p.wait(10), 0)

    def test_the_browser_can_finish_reopen_and_remove(self):
        self.start()
        self.assertIn('review', self.post({}, 'preview'))
        self.assertEqual(self.post({'picks': []}, 'finish')['board']['status'], 'finished')
        self.assertIn('finished', self.post({'kind': 'say', 'text': 'x'})['refused'])
        self.assertIn('finished', self.dm('say', 'sg', 'x').stderr + self.dm('-s', '1', 'say', 'sg', 'x').stderr)
        self.post({'id': self.sid}, '/reopen')
        self.assertEqual(self.get('/sessions')[0]['status'], 'open')
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.post({'id': '../..'}, '/remove')
        e.exception.close()

    def test_the_cli_refuses_out_loud(self):
        r = self.dm('sign', '1', '--by', 'hand')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('Only the Hand signs', r.stderr)


if __name__ == '__main__':
    unittest.main()
