"""The Delve — going back to a PR that was delved before.

The author pushed, so `delve.py new` starts a second visit in place of the
finished one. What was asked for last time comes back as chests, whether or not
the author marked it resolved: that is a claim, not a fix. What was cleared
stays cleared unless its code changed, and the party starts with what did.

What changed is worked out from the PR's own diff then and now, line by line.
Commits would not do: a rebase rewrites them all, and merging the base branch
brings in changes that are not the author's.

The first visit is kept in <delve>/visits/<n>/, and its review stays saved.
"""
import difflib, json, os, shutil

import board as B
import chests
import delve

LAST = 'Your last review'


# ---------------------------------------------------------------- then and now
def edits(F):
    return [(L['t'], L['c']) for L in F['lines'] if L['t'] in ('add', 'del')]


def changed(before, now):
    """Marks every line of the PR that is new since last time. Returns (files that differ, files no longer in the PR)."""
    out = []
    for f, F in now.items():
        then, here = edits(before[f]) if f in before else [], [L for L in F['lines'] if L['t'] in ('add', 'del')]
        same = set()
        for a in difflib.SequenceMatcher(None, then, edits(F), autojunk=False).get_matching_blocks():
            same.update(range(a.b, a.b + a.size))
        for i, L in enumerate(here):
            if i not in same and any(ch.isalnum() for ch in L['c']):       # a lone brace says nothing
                L['since'] = 1
        if f not in before or then != edits(F):
            out.append(f)
    return out, [f for f in before if f not in now]


def told(old):
    """The findings its review asked the author to deal with."""
    import ending
    end = old['ending'] or {}
    if not end.get('url'):
        return []
    picks = end['told'] if end.get('told') is not None else ending.default_picks(old)
    return [m for m in old['monsters'] if m['id'] in picks and m['st'] != 'fled' and not B.banished(old, m)]


def asked(old):
    """...as chests. One that repeated somebody's comment comes back with that comment."""
    import ending
    out = []
    for m in told(old):
        if m.get('chest') is not None:
            continue
        line = m.get('line')
        src = old['files'].get(m['file'], {}).get('lines', [])
        anchor = src[line]['c'].strip() if line is not None and line < len(src) else ''
        ttl = ending.outside(old, m['ttl'], m)
        out.append({'tid': None, 'ours': True, 'ask': ttl, 'who': LAST, 'url': old['ending']['url'], 'file': m['file'], 'no': None,
                    'anchor': anchor if len(anchor) > 12 else None, 'when': '', 'commit': old['pr']['head'], 'outdated': False, 'n': 0, 'state': 'sealed',
                    'said': [{'who': LAST, 'text': '%s\n\n%s' % (ttl, ending.outside(old, m['why'], m))}]})
    return out


def known(old, files):
    """Everything else that was on the board. `again`: its code has changed, so last time's answer may not hold."""
    posted = {m['id'] for m in told(old)}
    out = []
    for m in old['monsters']:
        if m['id'] in posted or m.get('chest') is not None:
            continue
        kind = 'dropped' if B.banished(old, m) else 'cleared' if m['st'] == 'fled' else 'open'
        why = (old['verdicts'].get(str(m['id'])) or {}).get('note') if kind == 'dropped' else m.get('cleared') if kind == 'cleared' else m['why']
        out.append(dict({k: m.get(k) for k in ('name', 'ttl', 'file', 'no', 'sev')}, kind=kind, why=why or '', again=m['file'] in files))
    return out


# ---------------------------------------------------------------- has anything happened
def look(old):
    """GitHub's side: did the PR move, and what became of what was asked. None when it cannot be read."""
    import cave
    pr = old['pr']
    try:
        now = json.loads(delve.run('gh', 'pr', 'view', str(pr['number']), '--repo', pr['repo'], '--json', 'headRefOid,state'))
    except (B.Refused, ValueError):
        return None
    out = {'moved': now['headRefOid'] != pr['head'], 'head': now['headRefOid'], 'state': now['state'], 'threads': chests.fetch(cave.sh, pr['repo'], pr['number'])}
    mine = asked(old)
    chests.adopt(mine, out['threads'] or [])
    out['asked'] = {'all': len(mine), 'resolved': sum(bool(c.get('said_fixed')) for c in mine),
                    'answered': sum(not c.get('said_fixed') and len(c['said']) > 1 for c in mine)}
    return out


def sentence(old, got):
    if not got:
        return 'could not reach GitHub.'
    a = got['asked']
    out = 'new commits since you reviewed %s.' % old['pr']['sha'] if got['moved'] else 'nothing pushed since you reviewed %s.' % old['pr']['sha']
    if got['state'] != 'OPEN':
        out = 'it is %s now. ' % got['state'].lower() + out
    if a['all']:
        out += ' Of the %d you asked for: %d marked resolved, %d answered, %d untouched.' % (
            a['all'], a['resolved'], a['answered'], a['all'] - a['resolved'] - a['answered'])
    return out


# ---------------------------------------------------------------- going back
def history(old, new_head):
    """([commit lines], was it rewritten)."""
    clone, then = old['pr']['clone'], old['pr']['head']
    try:
        delve.run('git', 'merge-base', '--is-ancestor', then, new_head, cwd=clone)
    except B.Refused:
        return [], True
    return delve.run('git', 'log', '--no-merges', '--first-parent', '--format=%h %s', '-30', '%s..%s' % (then, new_head), cwd=clone).split('\n'), False


def fill(st, old, threads):
    """Turn a freshly built board into a return visit."""
    import campaign
    n = (old.get('visit') or {}).get('n', 1) + 1
    files, dropped = changed(old['files'], st['files'])
    log, rewritten = history(old, st['pr']['head'])
    left = campaign.left_behind(old)
    st['visit'] = {
        'n': n, 'before': {'sha': old['pr']['sha'], 'head': old['pr']['head'], 'url': (old['ending'] or {}).get('url'), 'md': (old['ending'] or {}).get('md'),
                           'at': (old['ending'] or {}).get('at')},
        'commits': [c for c in log if c], 'rewritten': rewritten, 'changed': files, 'dropped': dropped,
        'known': known(old, set(files) | set(dropped)), 'carry': {'party': left['party'], 'items': left['items']}}
    st['campaign'] = dict(old['campaign'], carry=None) if old.get('campaign') else None
    # read last time and the same now: that still counts
    seen = set(old['visited']) | {m['file'] for m in old['monsters']}
    st['visited'] = [r['f'] for r in st['rooms'] if r['f'] in seen and r['f'] not in files]

    st['chests'] = []
    mine = asked(old)
    still = {t['id']: t for t in threads or [] if not t['isResolved']}
    # opened last time and nothing about it is different: no need to open it again
    for c in old['chests']:
        t = still.get(c.get('tid'))
        if c['state'] == 'open' and c['is'] != 'mimic' and t and t['comments']['totalCount'] == c['n'] and c['file'] not in files and c['file'] not in dropped:
            mine.append(dict(c, carried=True))
    for i, c in enumerate(mine, 1):
        c['id'] = i
        st['chests'].append(c)
    chests.sync(st, threads or [])
    for c in st['chests']:
        B.pin(st, c)
    st['tavern']['threads'] = sum(c['state'] == 'sealed' for c in st['chests'])
    return st


def briefing(st):
    v, ours = st['visit'], [c for c in st['chests'] if c.get('ours')]
    L = ['', '=== VISIT %d. LAST TIME: %s ===' % (v['n'], v['before']['sha'])]
    L.append('The history was rewritten, so there is no list of new commits. The changed lines are still right.' if v['rewritten'] else
             'NEW COMMITS:\n' + '\n'.join('  ' + c for c in v['commits']) if v['commits'] else 'No new commits of their own, only merges.')
    L.append('THE PR CHANGED IN: ' + (', '.join(v['changed']) or 'nothing. Only the branch under it moved.'))
    if v['dropped']:
        L.append('NO LONGER IN THE PR: ' + ', '.join(v['dropped']))
    if ours:
        L.append('ASKED FOR LAST TIME. All of these are chests: somebody has to see for themselves.')
        L += ['  [chest %s] %s: %s' % (c['id'], 'marked resolved' if c.get('said_fixed') else 'answered' if len(c['said']) > 1 else 'no word', c['ask']) for c in ours]
    return '\n'.join(L + [known_lines(v)])


def known_lines(v):
    says = {'cleared': 'cleared: %s', 'dropped': 'the player did not think it was worth fixing. %s', 'open': 'found, and never posted: %s'}
    L = ['KNOWN FROM LAST TIME. Leave these alone, unless it says the code has changed, or it was never posted and you see it is still there:'] if v['known'] else []
    return '\n'.join(L + ['- %s:%s %s (%s)%s' % (k['file'], k.get('no') or '?', k['ttl'], says[k['kind']] % ' '.join(k['why'].split())[:200],
                                                 ' THE CODE HAS CHANGED SINCE, so look again.' if k['again'] else '') for k in v['known'][-40:]])


def again(sid, old):
    """Start the next visit, in place. Nothing is touched until the new board is ready."""
    import cave, jobs
    pr, path = old['pr'], delve.board_path(sid)
    got = look(old)
    if not got:
        raise B.Refused('There is a delve for #%s already, and GitHub could not be asked whether the PR has moved.' % pr['number'])
    if got['state'] != 'OPEN':
        raise B.Refused('#%s is %s now. There is nothing left to review.' % (pr['number'], got['state'].lower()))
    if not got['moved']:
        raise B.Refused('You already delved #%s at this commit: %s `resume %s --reopen` goes on with that one.' % (pr['number'], sentence(old, got), pr['number']))
    going = [r for r in jobs.every(sid) if r['state'] == 'running']
    if going:
        raise B.Refused('Something from last time is still running: %s.' % '; '.join(r['kind'] for r in going))
    clone, tree, label = pr['clone'], pr['worktree'], pr.get('ref', pr['number'])
    delve.drop_lab(clone, tree + '-lab')
    delve.restore_tree(old)
    if delve.run('git', 'status', '--porcelain', '--untracked-files=no', cwd=tree):
        raise B.Refused('There are changes in %s. Save or discard them first.' % tree)
    delve.run('git', 'fetch', 'origin', '+pull/%s/head:%s' % (pr['number'], delve.ref_name(label)), cwd=clone)
    try:
        delve.run('git', 'checkout', '--detach', delve.ref_name(label), cwd=tree)
        st, brief = cave.build(pr['number'], pr['repo'], tree)
        st['pr'].update(clone=clone, worktree=tree, ref=label, finale=False)
        fill(st, old, got['threads'])
        chests.bring_commits(st)
    except BaseException:
        delve.run('git', 'update-ref', delve.ref_name(label), pr['head'], cwd=clone)
        delve.run('git', 'checkout', '--detach', pr['head'], cwd=tree)
        raise
    brief += '\n' + briefing(st)
    put_away(sid, st['visit']['n'] - 1)
    with open(os.path.join(delve.folder(sid), 'terrain.txt'), 'w', encoding='utf-8') as fh:
        fh.write(brief)
    with B.transaction(path) as cur:
        version = cur['version']           # a page that is still open has to notice
        cur.clear()
        cur.update(st, version=version)
    return sid, brief


def put_away(sid, n):
    """The last visit's board, sessions, jobs and pictures. The sessions especially: they remember the old code."""
    home = delve.folder(sid)
    to = os.path.join(home, 'visits', str(n))
    os.makedirs(to, exist_ok=True)
    shutil.copyfile(delve.board_path(sid), os.path.join(to, 'board.json'))
    for name in os.listdir(home):
        if name != 'visits' and not name.startswith('board.json'):
            B._retry(lambda: shutil.move(os.path.join(home, name), os.path.join(to, name)))
