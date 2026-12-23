"""The Delve — keeping the game out of what gets posted.

A review goes on somebody's PR under the player's own name, so it names no
characters and has no game words in it. That is not a find-and-replace: a card
can be a UI card, and Oracle is a database. So there are three answers here:

  clean()  rewrites what can only be the game
  hit()    the first such thing, so the board can refuse it before it is saved
  doubts() what might be the game and might not. Finish shows these to the player

A word the PR itself uses gets the benefit of the doubt: then only phrasing that
makes no sense outside the game counts. Code spans and URLs are never touched.
"""
import re

import party

ME = 'this review'
CODE = re.compile(r'(`+[^`]*`+|https?://\S+)')
PRODUCTS = ('Oracle', 'Ranger', 'Warden', 'Bard')           # also the names of real software
CAST = [c['n'].split()[-1] for c in party.CLASSES]
NAME = r'(?:Snark ?Girl|%s)' % '|'.join(CAST)
WHO = re.compile(r'(?<![\w./\\:@$-])(?:(?P<the>[Tt]he) )?(?P<n>%s)(?![\w/\\]|[.:-]\w)|(?<![\w./\\-])(?P<hand>[Tt]he Hand)(?![\w/\\]|[.:-]\w)' % NAME)

# what only a person does, and what a person does but a database might too
HUMAN = (r'argue[sd]?|refute[sd]?|noticed|spotted|(?:dis)?agree[sd]?|thinks?|suggest(?:s|ed)|insist(?:s|ed)|alleged?|points? out|pointed out|'
         r'verified|double-checked|withdrew|(?:was|is|were|are) (?:right|wrong)|proposed|objected|conceded')
DID = HUMAN + (r'|found|finds|check(?:s|ed)|confirm(?:s|ed)|sa(?:id|ys|w)|noted|raised|back(?:s|ed)|caught|show(?:s|ed)|proved|tested|traced|'
               r'asked|asks|read|looked|wrote|counted|missed|derived|landed|called|claim(?:s|ed)|added|adds|cleared|signed|took|made')
# after "the Oracle", these mean somebody: the database would need a noun there
THEN = (r'\s*(?:$|[.,;:!?)])| (?:ran|got|gave|hit|reported|reached|is|was|has|had|did|can|could|would|might|will|while|and|or|in|on|at|about|'
        r'that|when|because|before|after|who|to|for|from|too|again)\b')
HOW = r'(?:(?:also|both|all|already|then|has|have|had|just|never|once|\w+ly) )*'
THING = r'(?:(?:huddle|scatter|own|first|second|last) )*(?:take|finding|point|argument|claim|note|refutation|objection|test|card|check|monster|question|answer|read(?:ing)?)s?\b'
NOUN = re.compile(r' (?:\d|v\d|[a-z]*(?:base|driver|client|server|provider|connection|schema|dialect|syntax|query|queries|sql|sequence|package|image|container|'
                  r'instance|cloud|polic(?:y|ies)|plugin|gem|model|api|sdk|docs?|version|config\w*|tables?|types?|integration)\b)', re.I)

# (pattern, what it becomes, the word a PR might really be using; None when it can only be the game)
TALK = [
    (r"\b(?:the|this|that) (?:card|monster|finding) (?:is|was|stays|remains) (?:now )?cornered\b", 'there is no defence left', None),
    (r"\b(it|this|that) (is|was) (?:now )?cornered\b", r'\1 \2 out of defences', None),
    (r"\b(the|this|that) (?:card|monster)'s (?=(?:claim|ask|evidence|wording|severity|argument)\b)", r'\1 ', None),
    (r"\b(?:the|our|this|last) huddle\b(?! (?:take|finding|note))", 'the second look', 'huddle'),
    (r"\b(?:the|our|this|last) scatter\b(?! (?:plot|chart|graph|take|finding|note))", 'the first look', 'scatter'),
    (r"\b(?:huddle|scatter) (take|finding|note)", r'\1', None),
    (r"\b(the|this|that|it) (?:card |monster |finding )?(?:is|was) slain\b", r'\1 is confirmed', None),
    (r"\b(?:in|from|with) The Delve\b", 'in ' + ME, None),
    (r"\b(two|three|four) of us\b", r'\1 separate checks', None),
    (r"\b(the|this|that|these|those|both|each|every|which|what the) monster(s?)\b", r'\1 finding\2', 'monster'),
    (r"\b(the|this|that|a) (?:mimic|spectre)\b", r'\1 finding', 'mimic'),
    (r"\b(the|this|that) (?:sealed |old )?chest\b", r'\1 earlier comment', 'chest'),
    (r"\b(clos(?:es?|ing)|see(?:ing)?|saw|read(?:ing)?|amend(?:s|ed|ing)?) (the|this|that|both|these) card(s?)\b(?! \w*(?:number|component|holder|layout|view|list))",
     r'\1 \2 finding\3', 'card'),
    (r"\b(the|this|that) card(?= (?:asked|asks|claims?|claimed|stands|is (?:right|wrong|proven|evidenced))\b)", r'\1 finding', 'card'),
    (r"\boff (?:the|this) board\b", 'out of ' + ME, 'board'),
    (r"\bon (?:the|this) board\b", 'in ' + ME, 'board'),
    (r"(?<![\w-])(?:the|our) party (?=%s(?:%s)\b)" % (HOW, DID), ME + ' ', 'party'),
    (r"\b(?:a|the|my|another|one) teammates?(?='s\b| %s(?:%s)\b)" % (HOW, DID), ME, 'teammate'),
]
TALK = [(re.compile(p, re.I), new, word) for p, new, word in TALK]
MAYBE = [(re.compile(p), word) for p, word in (
    (r'\b[Cc]ards?\b', 'card'), (r'\b[Cc]ornered\b', 'corner'), (r'\b[Hh]uddles?\b', 'huddle'), (r'\b[Mm]onsters?\b', 'monster'),
    (r'\b[Ss]lain\b', 'slain'), (r'\b[Mm]imics?\b', 'mimic'), (r'\b[Ss]pectres?\b', 'spectre'), (r'\b[Cc]hests?\b', 'chest'), (r'\b(?:[Ii]t|finding|claim|card) (?:has )?fled\b', 'fled'), (r'\b[Bb]anished\b', 'banish'), (r'\b\d+ (?:HP|AP)\b', None),
    (r'\b[Tt]avern\b', 'tavern'), (r'\b[Dd]elv(?:e|es|ed|ing)\b', 'delve'), (r'\b[Tt]eammates?\b', 'teammate'), (r'(?<![\w-])[Tt]he board\b', 'board'),
    (r'(?<![\w-])(?:the|our) party\b', 'party'), (r'\b(?:in|last|this|since) round(?: \d+)?\b', 'round'), (r'\b[Ll]ast stand\b', None))]


def _uses(st):
    """Does the PR itself use this word? Its title, its paths and the lines of its diff."""
    text = '\n'.join([str(st['pr'].get('title'))] + list(st['files']) + [L['c'] for f in st['files'].values() for L in f['lines']])
    low = text.lower()
    return lambda word: bool(word) and (word in text if word[:1].isupper() else word in low)


def _start(t, i):
    """Is this the first word of a sentence?"""
    before = t[:i].rstrip()
    return not before or before[-1] in '.!?'


def _put(t, i, new):
    return new[:1].upper() + new[1:] if _start(t, i) else new


def _is_person(x, t, uses):
    """True, False, or None when it could be either."""
    if x.group('hand'):
        name, product, the = 'the Hand', False, True
    else:
        name, the = x.group('n'), bool(x.group('the'))
        product = name in PRODUCTS
    before, after = t[:x.start()], t[x.end():]
    doubt = uses('Hand' if name == 'the Hand' else name)
    if x.group('the') == 'The' and not _start(t, x.start()) and not NOUN.match(after):
        return True                        # "as The Oracle put it": only a name keeps its capital there
    did = re.match(r"(?:, \w+ly,)? %s(?:%s)\b" % (HOW, HUMAN if product and doubt and not the else DID), after)
    theirs = re.match(r"['’]s %s" % THING, after)
    by = re.search(r"\b(?:%s) by $" % DID, before)
    among = re.match(r"(?:,|,? and|,? or) (?:[Tt]he )?%s\b" % NAME, after) or re.search(r"%s(?:,|,? and|,? or) $" % NAME, before)
    if did or theirs or by or among:
        return True
    if NOUN.match(after):
        return False
    if doubt:
        return None
    return True if not product or (the and re.match(THEN, after)) else None


def _names(t, uses, found, unsure):
    out, last = [], 0
    for x in WHO.finditer(t):
        person = _is_person(x, t, uses)
        if person:
            found.append(x.group(0))
            out += [t[last:x.start()], _put(t, x.start(), ME)]
            last = x.end()
        elif person is None:
            unsure.append((x.start(), x.group(0)))
    t = ''.join(out) + t[last:]
    # "the Warden and the Ranger agree" is one review saying so
    return re.sub(r'\b([Tt]his review)(?:(?:,|,? and|,? or) this review)+', r'\1', t)


def _pass(t, uses, found, unsure):
    t = _names(t, uses, found, unsure)
    for rx, new, word in TALK:
        if uses(word):
            continue

        def sub(x):
            found.append(x.group(0))
            return _put(t, x.start(), x.expand(new))
        t = rx.sub(sub, t)
    return t


def _prose(st, t, found, unsure):
    uses = _uses(st)
    return ''.join(s if i % 2 else _pass(s, uses, found, unsure) for i, s in enumerate(CODE.split(str(t or ''))))


def clean(st, t):
    return _prose(st, t, [], [])


def hit(st, t):
    found = []
    _prose(st, t, found, [])
    return found[0] if found else None


def doubts(st, t):
    """Short quotes, for the player to judge."""
    uses, out = _uses(st), []
    here = {p['n'].split()[-1] for p in st['party']} | {'Hand', 'SnarkGirl'}
    single = [m['name'] for m in st['monsters'] if ' ' not in m['name'] and not uses(m['name'])]
    for s in (line for part in CODE.split(str(t or ''))[::2] for line in part.split('\n')):
        unsure = []
        _names(s, uses, [], unsure)
        at = [(i, len(w)) for i, w in unsure if w.split()[-1] in here]
        at += [(x.start(), len(x.group(0))) for rx, word in MAYBE if not uses(word) for x in rx.finditer(s)]
        at += [(x.start(), len(n)) for n in single for x in re.finditer(r'\b%s\b' % re.escape(n), s)]
        for i, n in sorted(set(at)):
            a, b = max(0, i - 40), i + n + 40
            out.append(('…' if a else '') + ' '.join(s[a:b].split()) + ('…' if b < len(s) else ''))
    return out
