# The Delve — assets

```
delve.py        sessions: new, list, resume, finish, remove, stop
board.py        the rules: AP, turns, engage, rulings, damage, flee, slay
cave.py         builds a starting board from mechanical facts only
party.py        the seven classes, who suits a PR, and how big a place it is
visits.py       going back to a PR after new commits: what was asked, what changed
chests.py       old review comments: fetched as chests, resolved on the player's click
campaign.py     a stack of PRs: the order, and what one chapter hands to the next
heroes.py       EXP and levels, worked out from finished boards
table.py        one server for every delve; its docstring lists the endpoints
dm.py           SnarkGirl's moves, through the same rules
crew.py         sends teammates out with a fixed read-only pass
jobs.py         tests, teammates and a called-back SnarkGirl, run so no terminal owns them
lab.py          a throwaway copy to test in, and what this machine can test with
keeper.py       wakes SnarkGirl in her own window, or calls a stand-in
plain.py        keeps characters and game words out of the posted review
ending.py       the board as a markdown file, and as a GitHub review
lobby.html      every delve, open or remove
board.html/js   one delve. renders; owns nothing but the sound toggle
tavern.js/css   the opening: notice, level, party
test_delve.py   python -m unittest test_delve
```

Nothing is copied per session. Each delve is a folder in `~/.snarkgirl/delves`:

```
<owner>-<repo>-<pr>/board.json     the ONE source of truth
<owner>-<repo>-<pr>/terrain.txt    the briefing the DM started from
<owner>-<repo>-<pr>/.wake-cursor   the last action SnarkGirl has seen
<owner>-<repo>-<pr>/.window.json   which chat she is in, so the board can wake her there
<owner>-<repo>-<pr>/visits/<n>/    earlier visits to the same PR, put away whole
<owner>-<repo>-<pr>/jobs/          one record and one output file per job
<owner>-<repo>-<pr>/shots/         screenshots from tests
setup/<owner>-<repo>.json          what a repo needs to run; never secrets
campaigns/<id>.json                a stack, and what each finished chapter left behind
heroes.json                        EXP per class and delve; outlives the delve
reviews/<delve>-<sha>.md           saved reviews; these outlive the delve
```

plus a detached worktree at `<clone>-delve-<pr>` and `refs/snarkdelve/pr<pr>`.
`DELVE_CLI` (claude or copilot) and `DELVE_CLI_MODEL` (Copilot only) choose who is
called back. `DELVE_HOME` moves the folder and `DELVE_PORT` moves the table off 8744.

A refusal is an answer, not an error: the server replies `200` with a sentence
the player can read, and the board unchanged. Requests from any other origin get
`403`. Every write goes through `board.transaction()`, which holds an OS file
lock, because the server and `dm.py` are separate processes.

## SnarkGirl's commands

```bash
python dm.py wake                                   # block until the Hand acts
python dm.py show                                   # the board, as text
python dm.py add-monster monsters.json              # one object or a list
python dm.py read delver Foo.cs Bar.cs              # the files they opened, for coverage
python dm.py hit 4 1 --by hand --defence "..."      # the monster answers the Hand
python dm.py hit 4 2 --by delver --say "..."        # a teammate lands evidence
python dm.py flee 4 --by delver --why "..."         # proven not an issue
python dm.py sign 4 --by sg                         # go on record
python dm.py slay 4 --by delver --loot loot.json    # refused until finder, Hand and sg signed
python dm.py say delver "..." --one "..." --ap 2    # a party turn
python dm.py progress "reading the worktree" --who delver
python dm.py quest quest.json                       # the notice, and the models on offer
python dm.py who                                    # the party, as launch notes
python dm.py cast oracle=<model>                    # recast someone
python dm.py huddle                                 # scatter over, they hear each other
python dm.py take 4 ranger refute "..."             # back | refute | build
python dm.py hand-back                              # refused while a finding is unanswered
```

`slay` going through the same rules is the point: SnarkGirl cannot kill a
monster the Hand has not signed for, any more than the browser can.
