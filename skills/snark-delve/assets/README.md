# The Delve — assets

```
board.json      the ONE source of truth
     |
 board.py       the rules: AP, turns, engage, rulings, damage, flee, slay
    /    \
table.py  dm.py       the server and SnarkGirl, going through the same rules
    |
board.js        renders. owns nothing but sound + drawer height.
board.html      the shell
cave.py         builds board.json from mechanical facts only
```

## Endpoints

| | |
|---|---|
| `GET /` | the board |
| `GET /state` | the whole board |
| `GET /events?since=N` | **long poll** — blocks until `version > N` |
| `POST /act` | one Hand action, through `board.py`'s rules. Returns `{ok, board}` or `{refused, board}` |
| `GET /inbox?since=N` | **long poll for SnarkGirl** — blocks until the Hand acts |

A refusal is an answer, not an error: the server replies `200` with a sentence
the player can read, and the board unchanged.

## Running a delve

```bash
git -C <repo> fetch origin pull/<N>/head:refs/snarkdelve/pr<N>
git -C <repo> worktree add --detach <repo>-pr<N> refs/snarkdelve/pr<N>

mkdir <session>
cp board.py table.py dm.py board.html board.js <session>/
python cave.py <N> --repo owner/name --worktree <repo>-pr<N> --out <session>
cd <session> && python table.py
```

Then SnarkGirl blocks on `python dm.py wake` and plays each turn as it arrives.
No watcher, no file tailing, no polling loop.

## SnarkGirl's commands

```bash
python dm.py wake                                   # block until the Hand acts
python dm.py show                                   # the board, as text
python dm.py add-monster monsters.json              # one object or a list
python dm.py hit 4 2 --by delver --defence "..."    # the monster answers
python dm.py flee 4 --by delver --why "..."         # proven not an issue
python dm.py sign 4 --by sg                         # go on record
python dm.py slay 4 --by delver --loot loot.json    # refused without the Hand's signature
python dm.py say delver "..." --one "..."           # a party turn
python dm.py progress "reading the worktree" --who delver
python dm.py hand-back                              # give the turn back
```

`slay` going through the same rules is the point: SnarkGirl cannot kill a
monster the Hand has not signed for, any more than the browser can.

## Teardown

```bash
git -C <repo> worktree remove <repo>-pr<N>
git -C <repo> update-ref -d refs/snarkdelve/pr<N>
```
