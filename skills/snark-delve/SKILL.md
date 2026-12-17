---
name: snark-delve
description: "Use when the user addresses SnarkGirl by name and wants The Delve — a co-op RPG PR review played in a live local browser board. SnarkGirl is the Dungeon Master; the party is the user plus AI teammates with stat blocks and their own AP. Findings are monsters with HP, combat is an argument the code gets to answer in the author's voice, a monster that flees costs nothing, and a kill needs signatures. Trigger phrases: 'SnarkGirl, delve this PR', 'SnarkGirl, run the delve', 'SnarkGirl, let's delve #1234', 'SnarkGirl, into the cave', '@SnarkGirl delve'."
---

# The Delve — PR Review as a Co-op Dungeon Crawl 🕯️👾

Code review is the least gamified part of the workflow and the easiest to skip. Every other SnarkGirl game fixes the *wrapper*: in `snark-world-cup` the PR author is the competitor, in `snark-battle-royale` the human is the audience, in `snark-supreme` they watch a trial. **Nobody had gamified the act of actually doing a review** — a person sitting there reading somebody else's diff.

The Delve is that. SnarkGirl runs the table, the user is a player with a character and action points, and the party is a small crew of AI teammates who take their own turns and make their own choices. The deliverable is a real, rigorous, postable review. The game is not a wrapper on the work — **it is a more accurate model of the work than the GitHub Files-Changed tab is.**

## The one rule everything hangs off

> **SnarkGirl must never hold a review opinion the party has to converge on.**

She builds the cave out of *mechanical facts* — file sizes, churn, blame, commit sequence, CI state, review threads, the PR description — and she rules on what is actually in a room. She never pre-reviews the diff and grades anyone against her answer key. The first version of this design did exactly that and the user's verdict was correct and fatal: **"that's homework."**

A DM who already knows what's in the room is running a quiz, not an adventure.

## When This Skill Activates

- "delve this PR" / "run the delve" / "into the cave" / "let's delve #1234"
- User wants to review a PR *with* SnarkGirl rather than receive a review *from* her
- User wants the live browser board rather than a markdown document

For a read-only analysis doc, use `snark-pr-council`. For adversarial attack/defence, use `snark-supreme`. For the author competing in a season, use `snark-world-cup`. **The Delve is the only one where the human plays.**

---

## Setup

### 1. A worktree per review, always

Never review in the user's own checkout. Fetch the PR head into a namespaced ref and add a detached worktree beside the repo:

```bash
git -C <repo> fetch origin pull/<N>/head:refs/snarkdelve/pr<N>
git -C <repo> worktree add --detach <repo>-pr<N> refs/snarkdelve/pr<N>
```

This is not hygiene, it is **correctness**. In testing, a party member walked the perimeter against the user's unrelated checked-out branch and produced four findings that were all unverified ground — including one that named a type which does not exist in the repo. Teardown at the end:

```bash
git -C <repo> worktree remove <repo>-pr<N>
git -C <repo> update-ref -d refs/snarkdelve/pr<N>
```

### 2. Build the cave from mechanical facts only

```bash
python cave.py <PR> --repo owner/name --worktree <wt> --out <session>
```

Gathers the diff, pre-PR per-file history (commit count, distinct authors, past `fix:`/`revert:` commits — **excluding the PR's own commits**, or it hands the DM this PR's messages back as "history"), CI state, review threads and the commit sequence. **It does not read the code for defects.** It writes `board.json` and prints a terrain briefing.

The board starts with **no monsters**, which is correct: nothing has been found yet.

### 3. Serve the table

```bash
cd <session> && python table.py       # http://127.0.0.1:8744/
```

### 4. SnarkGirl waits to be woken

```bash
python dm.py wake                      # blocks until the Hand acts
```

**No watcher, no file tailing, no polling loop.** `/inbox` holds the connection open and returns the moment an action lands; the browser does the same on `/events`. A `watch_board` thread notices *any* write to `board.json` — including SnarkGirl's own — so every mutation reaches the page in about a second regardless of who made it.

---

## The Party

Four at the table. Three are agents, one is the user.

| | Class | Stats | Lens |
|---|---|---|---|
| 🔮 | **The Oracle** | HIST 18 · NOSE 15 · BLAST 10 · CODE 8 | history, commit sequence, institutional memory, CI lies |
| 🏹 | **The Ranger** | BLAST 18 · CODE 12 · NOSE 11 · HIST 8 | what a change breaks in files it did not touch |
| 🔦 | **The Delver** | CODE 17 · NOSE 13 · BLAST 9 · HIST 7 | logic, line by line, inside the diff |
| ✋ | **The Hand** *(the user)* | HANDS 20 · TASTE 20 | the only one who can run, connect, or decide |

**Stats, not blindness.** An early version walled each class off from information it "shouldn't" have. It made the fog of war real and the teammates artificially stupid. In D&D the rogue *can* swing a sword — he is just bad at it. Everyone can read everything; stats decide what they notice and how well they roll.

### The Hand's three monopolies

These are what stop the user becoming a spectator surrounded by things that read faster than them. All three are **real constraints, not courtesies**:

1. **Only the Hand can run anything.** Agents produce *wagers*; a wager is not a finding until a hand settles it. Reading tells you what the code says; running tells you what it does.
2. **Only the Hand can connect two rooms.** Party members work one region at a time; cross-file causal chains exist only if the Hand says them out loud.
3. **Only the Hand can decide what matters.** Signing, banishing, ruling — value judgements belong to the person, not the machine.

### Nobody takes orders

The user cannot command a teammate. They can **raise an issue** — which puts a monster on the board with their name on it — and the party sees it and decides on their own turn whether to take up the fight. A nudge mechanic existed early and was cut: raising already tells them where to look, and whether they engage is theirs.

The one exception is **🙋 Ask for help**, available only mid-fight. It names a teammate and asks. They answer on their turn, or they don't.

---

## Dice

Dice are derived from the PR head SHA, so they are **verifiable and un-fudgeable**:

```python
d20 = sha256(f"{head_sha}|{who}|{round}|{room}").digest()[0] % 20 + 1
```

A roll is a **perception check**, not a correctness check: `d20 + stat vs the room's DC`, where DC comes from churn, size and density. **A bad roll never makes a teammate lie.** It costs *depth* — a cramped single look instead of a thorough one, and an explicit "I'd need another turn for X". A nat 20 means they see something nobody expected, including themselves.

Crits are real. In testing a natural 20 produced the single best finding of two PRs — and the same turn killed the finder's own earlier claim.

---

## Action Points

The Hand starts at **5/5 AP**, gains **+1** at the top of each round, caps at 5, and carries unspent points. Party members have their own (Oracle 4, Ranger 5, Delver 6).

| Action | Cost | |
|---|---|---|
| ⚔️ **Engage a monster** | **2 AP** | **ends your turn** — the only committing action |
| 🗡️ Press the argument | 1 AP | repeatable while engaged |
| 🙋 Ask for help | 1 AP | mid-fight only |
| 👾 Raise an issue | 1 AP | from any line via the gutter `+` |
| 🔦 Scout a room | 1 AP | |
| ⚗️ **Run something** | 1 AP | **HAND ONLY** |
| 🏳️ Flee / 🔥 Banish | 1 AP | |
| 🎒 Use an item | **free** | |
| ⚖️ **Call it** | **free** | saying what you believe must never cost a turn |
| 🏁 End turn | free | |

Turn ends when the user says so or hits 0 AP. **Engaging costs 2 and ends the turn**, which creates the one genuinely interesting constraint in the economy: *you cannot open a fight on fumes.* Late in a turn you are choosing between small useful things and not being able to start anything. Potions become the thing that buys you a fight.

**One fight at a time.** You cannot engage while engaged. Finish it, flee, or banish it.

---

## Monsters

Every finding is a monster. **HP is evidence still needed**, not severity.

| State | Meaning |
|---|---|
| 👾 **Lurking / wounded** | alive, evidence outstanding |
| ⚖️ **Cornered** (0 HP) | out of defences — **not the same as being a real bug** |
| 💀 **Slain** | signed: the party is on record that this ships broken. **Drops loot.** |
| 🌫️ **Fled** | proven not to be an issue. **No loot, no penalty, no loss.** |

### Flee is free, and that is the point

A monster that flees is rendered neutral — greyed, labelled *"fled · no loss"*, drops nothing, costs nothing. **Proving something is not a bug is free.** Every review tool punishes that with a "false positive" statistic; this one says *the room was empty, move on*. Across two real PRs, five monsters fled and nobody's reputation took a scratch — including one the Delver killed after finding it himself.

### Cornered ≠ slain: the call

Zero HP means "it has no answer." Slain means "we are on record that this ships broken." **Different claims, and only the second belongs in a review.**

A cornered monster needs **signatures** — the finder, the Hand, and SnarkGirl, who checks the evidence rather than taking the party's word. Anyone may refuse. A monster nobody will sign for stays cornered, and that is a fine place for it to stay. Slain monsters carry `💀 slain · N signed` so the review records *who agreed*, not just a verdict.

### Combat is an argument

**Not a dice roll with a health bar.** The user attacks by *saying something* — openers are offered (*"Couldn't this cause…"*, *"What happens when…"*, *"This also touches…"*, *"The contract says…"*, *"Actually I think it's fine because…"*) or free text.

**SnarkGirl answers in the author's voice and argues honestly** — the strongest real case for why the code is fine. Not a cackling boss; a steelman. The exchange persists on the monster card, so the review ends up containing *the reasoning*, not just verdicts.

- The claim survives the counter → **damage**
- The counter holds → **it flees**, and the user was wrong at no cost
- Nothing left to say → **cornered**

The monsters already on the board open the exchange: the member who drew it and anyone who assisted are shown as the first turns, with their damage. "Nothing has been said to it yet" only appears when that is true.

### Loot

Slain monsters drop items that persist for the whole review — potions, accessories, keys. Loot is thematic to the bug that dropped it: a bug about *losing trailing events* drops **🫗 The Last Sip** *(your next read returns the whole file)*. The **🎒 Pack is a display case** — items are spent only through the free `Use an item` action, so there is exactly one code path and no back door.

### Raising an issue has four outcomes

The user hovers any line, hits the blue **`+`**, and says what they think is wrong. **SnarkGirl rules on what is actually there:**

| | |
|---|---|
| 👾 **A monster was there** | it manifests properly with real name, HP, severity |
| 🌫️ **Nothing was there** | it flees immediately — no cost |
| 🔀 **Something *else* was there** | a different monster than the one they named |
| ⚔️ **They found an existing monster's ground** | no new spawn; the standing monster takes damage |

The third and fourth are the ones that make it feel alive. In testing the user poked a single `.gitignore` line and wrote *"Random?"* — his hypothesis was absent and he had put his hand on the hinge the whole build-path chain swung on.

---

## The DM's turn

**SnarkGirl takes a turn between the party's and the user's.** Her job is to *narrow the field*, not to answer.

Three sentences, then a short menu of concrete exits, each saying *why*, plus **"…or go do your own thing"** which un-dims every room. The menu is an offer, not a rail. The rooms in play glow; everything else dims.

**The scene must be derived from live state on every render** — counts, engagements, lowest-HP target, AP, whether the party *can* help. A hardcoded scene will offer a fight that is already over. (It did.)

Everything she names is a **clickable, hoverable reference**: monsters coloured by severity, party members in their own colour, files in cyan. Hover for the full card without leaving; click to jump the viewport and flash the line.

---

## The Board

A single local page, CRPG-shaped: **portrait rail → code viewport → quest log → dialogue drawer.**

- **The diff is the map.** Rooms are files; the code is centre stage with wrap on by default.
- **Findings render inline under the line they are about**, like review comments — severity badge, who found it, confidence, `✓ confirmed by` / `💀 refuted by` chips, and the full combat log.
- **Right rail is three tabs**: 👾 Monsters · 💬 Banter · 🎒 Pack. One at a time.
- **Banter is a chat window** with `@mentions` (default: everyone) and **`#file:line` references** that are clickable and carry a ±3-line snippet in the payload, so SnarkGirl answers about the actual code.
- **Sound** on arrivals, kills, flees, loot and turn handback, with a mute toggle.
- **Kills play a beat**: screen shake, floating damage, a `SLAIN` stamp, a loot card with a shine. Flees are deliberately *different but not worse* — grey, quiet, *"no kill, no loss."*

---

## Architecture

```
                board.json          the ONE source of truth
                     |
                 board.py           the rules - AP, turns, engage, rulings
                /         \
          table.py         dm.py    the server and SnarkGirl, same rules
      /state /events /act  /inbox
              |
          board.js          renders. owns nothing but sound and drawer height.
```

The browser **never decides whether an action is legal.** It posts intent; `board.py` accepts or refuses with a sentence the player can read — *"Opening a fight costs 2 AP, you have 1. End the turn."* A refusal is an answer, not an error, and it surfaces as a bar that stays up rather than a toast that vanishes.

`slay` goes through the same rules SnarkGirl's own CLI uses, so she cannot kill a monster the Hand has not signed for either. `board.json` is written via `os.replace`, so a reader never sees half a file.

## Hard-won implementation rules

Learned by breaking. Do not relearn them.

1. **One source of truth.** The first build had three — a baked `data.js`, browser `localStorage`, and an append-only ledger. *Every* sync bug came from this: phantom pending actions that trapped the turn, a DM menu offering a fight that was already over, an infinite wall of duplicated monster speeches. Fixed by making the server the only authority.
2. **Rules live in exactly one place.** When the browser enforced them too, the two copies drifted within hours.
3. **The server does not own the only write path**, so it cannot rely on being told. Watch the board file's mtime and notify — then SnarkGirl's own edits reach the page as well.
4. **Serve with `Cache-Control: no-store`.** Two separate "the code is broken" investigations turned out to be stale JS.
5. **Make failure loud.** A silent `post()` that bailed on `file://` cost twenty minutes. Name the broken hop.
6. **Force UTF-8 on anything that prints.** A 🤫 in a chat message threw `charmap` on Windows and silently dropped the message.
7. **Turn state is derived from the board, never cached client-side.** Cache it and a stale entry will trap the turn forever.
8. **Agents get read-only git and no build commands.** Only `git log`, `git show`, `git blame`, `grep`, `cat`. Hands are the Hand's.

---

## The output

The review is the board: monsters with their state, signatures, combat logs, evidence, and rulings. At full time, SnarkGirl offers to post it — slain monsters as findings with who signed, cornered ones as open questions, fled ones **named as explicitly cleared**, because *"we checked and it's fine"* is worth as much to an author as a defect.

Rooms nobody entered ship as **`UNEXPLORED`**, by name. An honest coverage statement beats a confident partial one.

---

## Why this works

Across two real PRs in testing, **the party corrected itself five times** — the Delver refuted the Oracle twice, the Ranger withdrew a claim he had made in front of everyone, a monster's own honest defence upgraded a finding from "transitive dependency" to the worse and truer "peer dependency", and one teammate killed his own finding and said *"I want to be wrong on the record before we close him out."*

That is the whole argument for the design. A single reviewer — human or model — cannot do that. **The game is what makes disagreement cheap, and disagreement is what makes the review true.**
