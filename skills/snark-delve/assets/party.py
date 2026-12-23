"""The Delve — who can come along, and where the PR takes you.

Seven classes, seven stats, and each class is the best at exactly one of them.
Stats say who to send, never who to hold back: a teammate is told what they are
best at, and nothing about what they are not.

suggest() and place() work from mechanical facts (paths, sizes, history). They
say who would find the ground familiar, never what is wrong with the code.
"""
import re

MAX_PARTY = 4
STATS = ['CODE', 'BLAST', 'HIST', 'WARD', 'DATA', 'NOSE', 'CRAFT']
MEANS = {'CODE': 'logic, line by line', 'BLAST': 'what a change breaks elsewhere',
         'HIST': 'what happened here before', 'WARD': 'trust boundaries and secrets',
         'DATA': 'state, storage and timing', 'NOSE': 'edge cases and missing tests',
         'CRAFT': 'how it reads and how it feels to use'}


def _c(id, n, ic, col, tag, ap, hp, stats, blurb, lens, intro):
    return {'id': id, 'n': n, 'ic': ic, 'col': col, 'tag': tag, 'ap': ap, 'apmax': ap, 'hp': hp, 'hpmax': hp,
            'stats': [[k, v] for k, v in zip(STATS, stats)],
            'blurb': blurb, 'lens': lens, 'intro': intro}


#                                                          CODE BLAST HIST WARD DATA NOSE CRAFT
CLASSES = [
    _c('delver', 'The Delver', '\U0001F526', '#e8b44a', 'point', 6, 7, [18, 9, 7, 10, 12, 13, 8],
       'Goes in first, reads fast. Deep on logic, shallow on consequence.',
       'Read the changed code line by line. Follow each value from where it is set to where it is used. '
       'Look for wrong conditions, wrong order, and two places that should agree and do not.',
       'I go in first. I read every line, I say what I see, and I am wrong out loud about a third of the '
       'time. Somebody else can worry about what is behind us.'),
    _c('ranger', 'The Ranger', '\U0001F3F9', '#7ddb8f', 'outrider', 5, 7, [12, 18, 8, 9, 11, 11, 10],
       'Walks the perimeter. Best in the party at what a change breaks elsewhere.',
       'Look at the files this PR did NOT touch. Find the callers, implementers, configs and consumers of '
       'what changed, and check that each one still works.',
       'You will all be staring at the diff. I will be outside it, checking who was leaning on the wall '
       'you just moved.'),
    _c('oracle', 'The Oracle', '\U0001F52E', '#c9a6ff', 'historian', 4, 5, [8, 10, 18, 11, 9, 14, 12],
       'Reads the past. Huge on recurrence and institutional memory, weak on live logic.',
       'Read the history: blame, past fixes on these lines, reverts, the order of this PR\'s commits, open '
       'review threads, CI. Has this been tried, fixed or broken here before?',
       'This ground has been dug before. It always has. I will tell you who dug it, what they buried, and '
       'whether it stayed down.'),
    _c('warden', 'The Warden', '\U0001F6E1️', '#7fa8ff', 'gatekeeper', 5, 8, [12, 11, 9, 18, 10, 13, 6],
       'Trusts nobody, including you. Follows every input to the door it opens.',
       'Find the trust boundaries. Who can call this, with what, and who checked? Follow untrusted input, '
       'identity, permissions, tenant separation, secrets and what gets logged.',
       'Who let you in? Exactly. I ask that at every door, and you would be amazed how often the answer '
       'is that nobody checked.'),
    _c('alchemist', 'The Alchemist', '\U0001F9EA', '#5ad8e0', 'keeper of state', 4, 6, [13, 10, 9, 8, 18, 12, 7],
       'Patient and precise. Knows what happens when two things occur at once.',
       'Follow the state: schemas, migrations, old records missing new fields, caches, transactions, '
       'retries, ordering, races, and what is left behind when a step fails halfway.',
       'Everything is fine until it is poured twice, or out of order, or into last year\'s bottle. I am '
       'here for the second pour.'),
    _c('trickster', 'The Trickster', '\U0001F0CF', '#ff8fc7', 'troublemaker', 6, 6, [13, 8, 6, 12, 11, 18, 9],
       'Empty strings, negative numbers, midnight on a leap day. Delighted by all of it.',
       'Break it on paper. Empty, null, zero, huge, duplicate, unicode, midnight, cancelled halfway. Then '
       'read the tests: what do they assert, what do they skip, and would they fail if the fix were removed?',
       'Oh, it works? How lovely. And if I hand it nothing? And if I hand it nothing twice? Hold my drink.'),
    _c('bard', 'The Bard', '\U0001FA95', '#ffb38a', 'critic', 5, 6, [9, 11, 12, 6, 7, 12, 18],
       'Has to live with this code afterwards, and with the people who use it.',
       'Read it as the next person will, and use it as a user will. Names that mislead, comments and docs '
       'that no longer match, errors that do not help, confusing or inaccessible interfaces, awkward APIs.',
       'Someone will sing this back in a year with no idea what it means. I would like them to at least '
       'get the words right.'),
]
BY_ID = {c['id']: c for c in CLASSES}

HAND = {'id': 'hand', 'n': 'You', 'ic': '✋', 'col': '#ff9f45', 'tag': 'the Hand',
        'stats': [['HANDS', 20], ['TASTE', 20]], 'ap': 5, 'apmax': 5, 'hp': 8, 'hpmax': 8,
        'blurb': 'The only one who can run it, settle a wager, or rule on what ships.'}


def best(p):
    """Their strongest suit, and the next one."""
    a, b = [k for k, _ in sorted(p['stats'], key=lambda s: -s[1])[:2]]
    return '%s (%s), then %s (%s)' % (a, MEANS[a], b, MEANS[b])


def assemble(picks):
    """[(class id, model), ...] -> the party, with the Hand last."""
    return [dict(BY_ID[i], model=model) for i, model in picks] + [dict(HAND)]


# ---------------------------------------------------------------- where it is
NOISE = re.compile(r'(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|.*\.lock|.*\.min\.(js|css)|'
                   r'.*\.snap|.*\.designer\.cs|.*\.g\.cs)$', re.I)
PLACES = [   # most lines, most files, then the place
    (60, 4, {'id': 'cellar', 'n': 'cellar', 'ic': '\U0001F6E2️', 'party': 2,
             'line': 'Barely below the floorboards. In and out before your drink gets warm.'}),
    (400, 12, {'id': 'cave', 'n': 'cave', 'ic': '\U0001F573️', 'party': 3,
               'line': 'A proper cave. A few turns, a few dark corners.'}),
    (1200, 35, {'id': 'dungeon', 'n': 'dungeon', 'ic': '\U0001F5DD️', 'party': 3,
                'line': 'Somebody built this one on purpose. Bring people who disagree with each other.'}),
    (4000, 100, {'id': 'catacombs', 'n': 'catacombs', 'ic': '⚰️', 'party': 4,
                 'line': 'It goes down a long way. You will not see all of it in one night.'}),
    (None, None, {'id': 'lair', 'n': "dragon's lair", 'ic': '\U0001F409', 'party': 4,
                  'line': 'Nobody reviews one of these properly. Asking them to split it is also a victory.'}),
]


def place(rooms):
    """The PR's real size, without lockfiles and generated code, as somewhere to go."""
    real = [r for r in rooms if not NOISE.search(r['f'])]
    lines = sum(r['adds'] + r['dels'] for r in real)
    for most_lines, most_files, p in PLACES:
        if most_lines is None or (lines <= most_lines and len(real) <= most_files):
            return dict(p, lines=lines, files=len(real))


# ---------------------------------------------------------------- who suits it
TEST = re.compile(r'(^|/)(tests?|specs?|__tests__)(/|\.)|[._-](test|spec)s?\.|Tests?\.\w+$|(^|/)test_|(^|/)Test\.', re.I)
UI = re.compile(r'\.(razor|cshtml|xaml|tsx|jsx|vue|svelte|html|css|scss|less|md|mdx|resx)$', re.I)
WARD = re.compile(r'auth|token|secret|passw|permission|\brole|jwt|oauth|cors|csrf|encrypt|sanitiz|tenant|'
                  r'payment|stripe|redirect|claims?\b', re.I)
DATA = re.compile(r'migration|schema|\.sql\b|entity|entities|repositor|cache|queue|transaction|\block\b|'
                  r'concurren|retry|worker|upsert|dbcontext|mongo|redis', re.I)


def suggest(rooms, files, hist):
    """Who would find this ground familiar, best first, each with a reason."""
    real = [r for r in rooms if not NOISE.search(r['f'])] or rooms
    size = sum(r['adds'] + r['dels'] for r in real) or 1
    tests = [r for r in real if TEST.search(r['f'])]
    code = [r for r in real if r not in tests and not UI.search(r['f'])]
    ui = [r for r in real if UI.search(r['f'])]

    def touches(rx):
        """Files whose path or changed lines match, tests aside."""
        return [r for r in real if r not in tests and (rx.search(r['f']) or any(
            L['t'] in ('add', 'del') and rx.search(L['c']) for L in files[r['f']]['lines']))]

    share = lambda rs: sum(r['adds'] + r['dels'] for r in rs) / size
    many = lambda k, one: '%d %s%s' % (k, one, '' if k == 1 else 's')
    ward, data = touches(WARD), touches(DATA)
    scars = sum(len(h.get('fixes', [])) for h in hist.values())
    folders = len({r['f'].rsplit('/', 1)[0] for r in real})
    dels = sum(r['dels'] for r in real)
    biggest = max(code, key=lambda r: r['adds'] + r['dels'], default=None)
    n = len([r for r in real if r not in tests]) or 1

    # a real share of the files is a strong sign; one stray match is not
    fit = lambda rs: min(1, 0.35 + 0.9 * len(rs) / n) if rs else 0
    tested = ((0.75, 'The code changed and no tests did.') if code and not tests else
              (min(0.7, 0.35 + share(tests) / 2),
               '%s changed. Somebody should ask what they miss.' % many(len(tests), 'test file')))
    score = {
        'warden': (fit(ward), '%s here to do with identity, access or money.' % many(len(ward), 'file')),
        'alchemist': (0.9 * fit(data), '%s here to do with stored data, caching or timing.' % many(len(data), 'file')),
        'oracle': (min(0.75, scars / (2.5 * len(real))),
                   'These files have needed fixing before, more than once.' if scars > 1 else ''),
        'ranger': (min(0.8, folders / 12 + dels / size / 2),
                   'It spreads over %s and removes %s.' % (many(folders, 'folder'), many(dels, 'line'))),
        'bard': (share(ui), '%s here that people see or read.' % many(len(ui), 'file')),
        'trickster': tested if code or tests else (0, ''),
        'delver': (0.25 + 0.5 * share(code) if biggest else 0.1,
                   'The most code moved in %s.' % biggest['short'] if biggest else ''),
    }
    order = sorted(score, key=lambda k: -score[k][0])
    dull = 'Not much here for them, but they would come if you asked.'
    return [{'id': k, 'why': score[k][1] if score[k][0] > 0 and score[k][1] else dull} for k in order]
