# The Delve — assets

| file | what it is |
|---|---|
| `cave.py` | Builds the cave from **mechanical facts only** — diff as rooms, pre-PR history, CI, threads, commit sequence. Never reads the code for defects. Emits `data.js`. |
| `table.py` | The table server. Serves the board on `127.0.0.1:8744`, accepts `POST /act` into `inbox.jsonl`, exposes `GET /state.json`. Monotonic action ids, `no-store` on everything. |
| `board.html` | The board: portrait rail → code viewport → quest log → dialogue drawer. |
| `board.js` | Board logic — AP, monsters, combat-as-argument, rulings, chat with `@mentions` and `#file:line`, sound, combat beats. |

## Running it

```bash
git -C <repo> fetch origin pull/<N>/head:refs/snarkdelve/pr<N>
git -C <repo> worktree add --detach <repo>-pr<N> refs/snarkdelve/pr<N>

python cave.py <N> --repo owner/name --worktree <repo>-pr<N> --out <session-dir>
cp board.html board.js table.py <session-dir>/
cd <session-dir> && python table.py
```

Then arm a Monitor on `inbox.jsonl` **by byte offset** so the user's actions wake
SnarkGirl. Monsters are written to `monsters.json` as play proceeds; party turns
and rulings are appended to `outbox.jsonl`, progress to `progress.jsonl`.

## Known gap

State lives in three places — `data.js`, browser `localStorage`, and the ledger.
It should live in one: the server. See the "Hard-won implementation rules" section
of `../SKILL.md`.
