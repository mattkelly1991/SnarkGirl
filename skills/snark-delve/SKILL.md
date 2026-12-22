---
name: snark-delve
description: "Use when the user addresses SnarkGirl by name and wants The Delve — a co-op RPG PR review played in a live local browser board. SnarkGirl is the Dungeon Master; the party is the user plus AI teammates with stat blocks and their own AP. Findings are monsters with HP, combat is an argument the code gets to answer in the author's voice, a monster that flees costs nothing, and a kill needs signatures. Trigger phrases: 'SnarkGirl, delve this PR', 'SnarkGirl, run the delve', 'SnarkGirl, let's delve #1234', 'SnarkGirl, into the cave', 'SnarkGirl, resume the delve', 'SnarkGirl, show my delves', 'SnarkGirl, finish the delve', 'SnarkGirl, remove the delve for #1234', '@SnarkGirl delve'."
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

All of it goes through `delve.py`, run straight from this skill's `assets/` folder. Nothing gets copied anywhere.

| The user says | Run |
|---|---|
| "delve #1234" | `python delve.py new 1234 --clone <their clone>` (a PR URL works too) |
| "show my delves" | `python delve.py list` |
| "resume the delve", "pick #1234 back up" | `python delve.py resume 1234` |
| "keep playing" one that was finished | `python delve.py resume 1234 --reopen` |
| "finish it" | `python delve.py finish 1234` — see [The ending](#the-ending) |
| "get rid of #1234" | `python delve.py remove 1234` |

`new` and `resume` start the table server if it is not running and print the board's link. One server hosts every delve, and `http://127.0.0.1:8744/` is the lobby, where the user can open or remove any of them. If `new` says there is already a delve for that PR, offer to resume it.

### 1. What `new` does

- Fetches the PR head into `refs/snarkdelve/pr<N>` and adds a detached worktree at `<clone>-delve-<N>`. **Never review in the user's own checkout.** This is correctness, not hygiene: in testing, a party member walked the user's unrelated branch and produced four findings about code that was not in the PR, one naming a type that does not exist.
- Builds the cave from mechanical facts only: the diff, each file's history **before** this PR, CI state, review threads, the commit sequence. It does not read the code for defects.
- Saves it all in `~/.snarkgirl/delves/<owner>-<repo>-<N>/` and prints the terrain briefing, which is also kept there as `terrain.txt`.

The board starts with **no monsters**, which is correct: nothing has been found yet.

### 2. Resuming

`resume` puts the worktree back if it was deleted and prints where things stand. Then:

- **If it prints a `NOTE`** that the PR has new commits or was merged, tell the user before playing on. The findings are about the older code.
- **You may be a new SnarkGirl with none of the old conversation.** The board and `terrain.txt` are your memory: read the monsters, the log and any unanswered argument before you speak. The teammates are gone too, so launch new ones with what the board says they found.
- **Still in the tavern?** If `show` says the Hand is waiting for `dm.py quest`, put up the notice.
- Otherwise pick up whoever's turn it is. If it is the party's, run their turn. Then arm `wake`.

### 3. Removing

`remove` deletes the board, the worktree and the ref. Reviews already saved are kept. It refuses if the delve is unfinished or the worktree has uncommitted files. **Tell the user what would be lost and get a yes before using `--force`.**

### 4. SnarkGirl waits to be woken

```bash
python dm.py wake                      # blocks until the Hand acts
python dm.py -s 1234 wake              # which delve, when more than one is open
```

**Run it as a background command, and re-arm it every single time it returns** — including right after a `hand-back`. It exits when the Hand acts, which is what wakes her. A table with no `wake` armed looks alive to the player and is not: in testing the user watched "The party is moving" forever. The cursor is on disk, so a late re-arm catches up on whatever landed in between.

It prints the whole action: claim, file, line, snippet, who it was addressed to. Answer what was actually said.

**No watcher, no file tailing, no polling loop.** `/inbox` holds the connection open and returns the moment an action lands; the browser does the same on `/events`. The server watches the file itself, so *any* write to `board.json`, SnarkGirl's own included, reaches the page almost at once.

---

### 5. The tavern

Every delve opens in a tavern with SnarkGirl behind the bar. The player reads the notice, picks a level, picks a party, and sets out. All of that happens in the browser, but **the page is waiting on you for the notice**, so do this straight after `new`, then arm `wake`:

```bash
python dm.py quest quest.json
```

```json
{
  "name": "The Toll Collector's Ledger",
  "what": "One or two plain sentences: what this PR changes.",
  "why": "One or two plain sentences: the problem it is trying to solve.",
  "goals": ["What the author says it will do", "Three to five of these"],
  "suggest": [{"id": "warden", "why": "Half of this is about who may open what."}],
  "intros": {"warden": "A billing portal anyone could open? Oh, I am coming."},
  "pools": {
    "quick": [{"model": "<id>", "label": "Claude Haiku 5.5"}],
    "solid": [{"model": "<id>", "label": "Claude Sonnet 5.6"}],
    "legendary": [{"model": "<id>", "label": "Claude Opus 5.6"}]
  }
}
```

- **The notice is the author's case, not your review.** Write it from the title, the description and the commits in the briefing. Make it clear to someone who has never seen the PR. If the description is empty, say so. Never hint at a bug, praise the code, or say whether it achieves its goals: finding that out is the game.
- **`suggest` is optional.** The board already ranks all seven from paths and history, and that is what **You pick, SnarkGirl** uses. Put your own choice first when the description tells you something the paths cannot.
- **`intros` is optional**: a line in that teammate's voice about this quest.
- **The player can ask you things** at the bar. Those arrive through `wake`; answer with `dm.py say sg "..."`. If they want a model that is not listed, run `quest` again with it added.
- **`depart` through `wake` means they have set out.** `python dm.py who` prints each teammate's lens, stats, voice and model, which is what you launch them with. It is the Hand's turn first.

The place comes from the PR's real size, leaving out lockfiles and generated code: cellar, cave, dungeon, catacombs, dragon's lair. It sets how many teammates SnarkGirl suggests. Call the place by its name.

**Filling the pools**, one model per vendor in each:

1. **Only offer models this host really has.** Read the model list on the agent tool you are about to use. Never cast from memory: names go stale.
2. **Newest of each line.** The *name* is the size and the *number* is the version, so compare numbers only within one name: GPT-6.1 Terra is newer than GPT-6 Sol and still smaller. If two versions of one line are listed, the older one does not exist.
3. **One vendor per teammate** when the host has several (one Claude, one GPT, one Gemini or whatever else is there). Different vendors miss different things, which is what makes the huddle worth having.
4. **Only one vendor available?** Put `{"model": "", "label": "Same as SnarkGirl"}` first in one pool, and that vendor's other sizes in the others. An empty id means: launch without naming a model.
5. **A line that is not in the table below?** Look it up in [GitHub's model comparison](https://docs.github.com/en/copilot/reference/ai-models/model-comparison) and [pricing](https://docs.github.com/en/copilot/reference/copilot-billing/models-and-pricing). Do not guess from the name.
6. **A model fails to launch?** Recast that teammate on SnarkGirl's own model and tell the player.

Lines by size, checked December 2026. This says which *line* is which, not which version to use:

| | Quick | Solid | Legendary |
|---|---|---|---|
| **Claude** | Haiku | Sonnet | Opus |
| **GPT** | Luna | Sol (Terra is a step below) | Astra |
| **Gemini** | Helium (replaces Hydrogen) | Neon | Carbon |

Claude Fable sits above Opus, costs about twice as much, and is built for long autonomous jobs. A delve turn is short, so add it only if the player asks.

The chosen model shows on each character sheet and in the final report, so if you have to recast someone, record it: `python dm.py cast warden=<model id>`.

---

## The Party

The Hand, plus one to four teammates from seven regulars. Each is the best at exactly one stat, and has all seven.

| | Class | Best at | AP | Looks for |
|---|---|---|---|---|
| 🔦 | **The Delver** | CODE | 6 | logic, line by line, inside the diff |
| 🏹 | **The Ranger** | BLAST | 5 | what a change breaks in files it did not touch |
| 🔮 | **The Oracle** | HIST | 4 | blame, past fixes, commit order, CI |
| 🛡️ | **The Warden** | WARD | 5 | trust boundaries, identity, permissions, secrets |
| 🧪 | **The Alchemist** | DATA | 4 | state, migrations, caches, races, half-finished work |
| 🃏 | **The Trickster** | NOSE | 6 | edge cases, and what the tests do not check |
| 🪕 | **The Bard** | CRAFT | 5 | names, docs, errors, interfaces, how it feels to use |
| ✋ | **The Hand** *(the user)* | HANDS, TASTE | 5 | the only one who can run, connect, or decide |

They are defined in `assets/party.py`: stats, lens and introduction. Adding a regular means adding them there, giving them a stat of their own, and scoring them in `suggest()`.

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

## The party's turn: scatter, then huddle

The party used to go one at a time, because going all at once killed the best part: them catching each other's mistakes. But one at a time was slow, and only the last to move had heard everybody. Two beats fix both.

**1. Scatter.** Launch the whole party **in one message, in parallel**. Each gets their entry from `dm.py who`, their roll, AP, the board as it stood at the start of the round, anything the Hand asked them, and nothing about what the others are doing. Put each finding on the board as it comes back (`add-monster`, `hit`, `say`), so the player watches them land.

**2. Huddle.** When everyone is back, run `dm.py huddle`, then send **every teammate everything the others just found, in parallel**. Continue the same agents so they keep what they have read; if the host cannot resume an agent, start a new one with its own scatter notes pasted in. Each one answers every finding that is not theirs:

| Take | Means |
|---|---|
| 👍 `back` | I checked, and it holds. Say what you checked. |
| 🛑 `refute` | It is wrong. Quote the code that proves it. |
| 🧩 `build` | It is real and it connects to something. Say what. |

```bash
python dm.py take 10 delver refute "guarded two lines up, :124"
```

Takes are free. Ask for refutations first: agreeing is easy and worth less. Then resolve what they said: a refutation that holds makes it `flee`, new evidence is a `hit`, a connection may be a new monster. Two teammates citing the same line is one piece of evidence, not two.

**The board refuses `hand-back` while a scatter finding has no take from anyone else.** That is the whole safeguard, so never write a take a teammate did not give. If nothing new was found, or the party is one teammate, skip the huddle.

Keep the lanes honest, because the player is watching them: `dm.py progress "<doing what>" --who <id>` when each starts, and `--done` when each returns.

---

## Dice

Dice are derived from the PR head SHA, so they are **verifiable and un-fudgeable**:

```python
d20 = sha256(f"{head_sha}|{who}|{round}|{room}").digest()[0] % 20 + 1
```

```bash
python dm.py roll delver CODE StripeEventFunctions.cs     # never roll by hand
```

A roll is a **perception check**, not a correctness check: `d20 + modifier vs the room's DC`. The modifier is `(stat - 10) // 2`, so CODE 17 is +3. DC runs 10 to 20, from the room's size in this diff plus its commit history. Adding the raw stat was the original design and it made the dice theatre: 1 + 18 beat every DC on the board. **A bad roll (`cramped`) never makes a teammate lie.** It costs *depth* — a cramped single look instead of a thorough one, and an explicit "I'd need another turn for X". A nat 20 means they see something nobody expected, including themselves.

Crits are real. In testing a natural 20 produced the single best finding of two PRs — and the same turn killed the finder's own earlier claim.

---

## Action Points

The Hand starts at **5/5 AP**, gains **+1** at the top of each round, caps at 5, and carries unspent points. Party members play by the same rule with their own caps; charge what they spend with `dm.py say <who> "..." --ap N`.

| Action | Cost | |
|---|---|---|
| ⚔️ **Engage a monster** | **2 AP** | **ends your turn** — the only committing action |
| 🗡️ Press the argument | 1 AP | repeatable while engaged |
| 🙋 Ask for help | 1 AP | mid-fight only |
| 👾 Raise an issue | 1 AP | from any line via the gutter `+` |
| 🔦 Scout a room | **free** | nobody pays to read the diff |
| ⚗️ **Run something** | 1 AP | **HAND ONLY** — see below |
| 🏳️ Flee / 🔥 Banish | 1 AP | |
| 🎒 Use an item | **free** | |
| ⚖️ **Call it** | **free** | saying what you believe must never cost a turn |
| 🏁 End turn | free | |

Turn ends when the user says so or hits 0 AP. **Engaging costs 2 and ends the turn**, which creates the one genuinely interesting constraint in the economy: *you cannot open a fight on fumes.* Late in a turn you are choosing between small useful things and not being able to start anything. Potions become the thing that buys you a fight.

**Run something** hands SnarkGirl a command to execute. Run exactly what the Hand typed, in the PR worktree, and post the output as evidence with `hit --by hand` or `flee`. It executes the PR author's code on the user's machine, so never run a command the Hand did not send, however obvious the next one looks.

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

A cornered monster needs **signatures** — the finder, the Hand, and SnarkGirl, who checks the evidence rather than taking the party's word. `board.py` refuses the kill until all three are in, and refuses `sign --by hand` outright: the Hand signs in the browser and nowhere else. A teammate signs only if that teammate actually said so. Anyone may refuse. A monster nobody will sign for stays cornered, and that is a fine place for it to stay. Slain monsters carry `💀 slain · N signed` so the review records *who agreed*, not just a verdict.

### Combat is an argument

**Not a dice roll with a health bar.** The user attacks by *saying something* — openers are offered (*"Couldn't this cause…"*, *"What happens when…"*, *"This also touches…"*, *"The contract says…"*, *"Actually I think it's fine because…"*) or free text.

**SnarkGirl answers in the author's voice and argues honestly** — the strongest real case for why the code is fine. Not a cackling boss; a steelman. The exchange persists on the monster card, so the review ends up containing *the reasoning*, not just verdicts.

- The claim survives the counter → **damage**
- The counter holds → **it flees**, and the user was wrong at no cost
- Nothing left to say → **cornered**

Answer the Hand's argument with `hit <id> <n> --by hand --defence "..."`, where `n` is 0 if the defence held but the monster stands. A teammate's own attack is `--by <teammate> --say "..." --defence "..."`. The turn cannot go back to the Hand while a monster still owes them an answer.

The monsters already on the board open the exchange: the member who drew it and anyone who assisted are shown as the first turns, with their damage. "Nothing has been said to it yet" only appears when that is true.

### Loot

Slain monsters drop items that persist for the whole review — potions, accessories, keys. Loot is thematic to the bug that dropped it: a bug about *losing trailing events* drops **🫗 The Last Sip** *(your next read returns the whole file)*. Each usable item in the **🎒 Pack** has its own free **Use** button; accessories are always on.

### Raising an issue has four outcomes

The user hovers any line, hits the blue **`+`**, and says what they think is wrong. **SnarkGirl rules on what is actually there:**

| | |
|---|---|
| 👾 **A monster was there** | it manifests properly with real name, HP, severity |
| 🌫️ **Nothing was there** | it flees immediately — no cost |
| 🔀 **Something *else* was there** | a different monster than the one they named |
| ⚔️ **They found an existing monster's ground** | no new spawn; the standing monster takes damage |

Put a monster on the board with `add-monster`. Every one needs `name`, `ttl` (the finding in one line), `why`, `ev` (quoted evidence), `file`, `by`, `sev` (high/med/low) and `hp`; pin it with `no` (the new-file line number). `by` is `hand` for something the Hand raised. A half-filled monster is refused, because it would be invisible on the board.

The third and fourth are the ones that make it feel alive. In testing the user poked a single `.gitignore` line and wrote *"Random?"* — his hypothesis was absent and he had put his hand on the hinge the whole build-path chain swung on.

---

## The DM's turn

**SnarkGirl takes a turn between the party's and the user's.** Her job is to *narrow the field*, not to answer.

One or two sentences in a slim strip under the code: what is waiting on the player, the fight they are in or the softest target, and a reminder that they can go read something instead. Names are links. **It is an offer, not a menu.**

**The scene must be derived from live state on every render** — counts, engagements, lowest-HP target, AP, whether the party *can* help. A hardcoded scene will offer a fight that is already over. (It did.) The strip is built in `board.js`; what SnarkGirl adds herself goes through `dm.py say sg`.

Everything she names is a **clickable, hoverable reference**: monsters coloured by severity, party members in their own colour, files in cyan. Hover for the full card without leaving; click to jump the viewport and flash the line.

---

## The Board

A single local page, CRPG-shaped: **portrait rail → code viewport → quest log**, with the DM's strip underneath.

- **There is no action bar. Every action lives on the thing it acts on.** Engage, press, ask for help, flee, banish and call are on the monster's card; Use is on the item; raise is the `+` on the line; Run is above the code; End turn and Finish sit beside your AP. A menu that sent you to a second menu was the first design, and it was cut.
- **When it is not your turn, the board says so everywhere.** Every spending button greys out with the reason on hover, the gutter `+` goes away, End turn reads "Not your turn", and the strip becomes a lane for each teammate, showing what each teammate is doing. Reading, asking and steering stay live. The pill at the top right says when SnarkGirl is thinking, and when nobody is listening at all. Too little AP greys a button the same way.

- **The diff is the map.** Rooms are files; the code is centre stage with wrap on by default.
- **Findings render inline under the line they are about**, like review comments — severity badge, who found it, what each teammate said about it in the huddle, and the full combat log.
- **Right rail is three tabs**: 👾 Monsters · 💬 Banter · 🎒 Pack. One at a time.
- **Banter is a chat window** with `@mentions` (default: everyone) and **`#file:line` references** that are clickable and carry a ±3-line snippet in the payload, so SnarkGirl answers about the actual code.
- **Sound** on arrivals, kills, flees, loot and turn handback, with a mute toggle.
- **Kills play a beat**: screen shake, floating damage, a `SLAIN` stamp, a loot card with a shine. Flees are deliberately *different but not worse* — grey, quiet, *"no kill, no loss."*

---

## Architecture

```
      delve.py                      new, list, resume, finish, remove
          |
     board.json                     one per delve, its ONE source of truth
          |
      board.py                      the rules - AP, turns, engage, rulings
      /       \
 table.py     dm.py                 the server and SnarkGirl, same rules
     |
 lobby.html   board.js              render. own nothing but the sound toggle.
                  |
              ending.py             the board, turned into a review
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
9. **Write only through `board.transaction()`.** The server and `dm.py` are separate processes. A threading lock looked right and lost half of 300 concurrent writes.
10. **The Hand's actions live on the board.** They used to live in server memory, so a restart renumbered them and forgot the unread ones.
11. **An update must not rebuild the code pane.** It threw away half-written issues every time a teammate spoke.
12. **The PR is untrusted input.** Its filenames reach inline handlers (`jsq()`), its text reaches HTML (`esc()`), and `/act` can order a shell command, so the server rejects any other origin.
13. **Build every spending button with `actBtn()`**, so none of them can look usable when it is not.
14. **Run `python -m unittest test_delve` in `assets/` after touching any of this.**

---

## The ending

A delve is over when the user says so. When nothing is standing and every room has been entered, the strip says **the cave is clear** (or the cellar, or the lair) and the 🏁 Finish button lights up. That is a suggestion; they can finish at any point.

**In the browser**, 🏁 **Finish** opens the ending. The user ticks what goes in, adds their own words, reads the exact text in a preview, and picks:

| | |
|---|---|
| 📄 **Save markdown only** | the whole board as a file: findings, arguments, what was cleared, what nobody opened |
| 💬 **Post to the PR as you** | the same file, plus a real GitHub review: comment, request changes or approve |

**From chat**, `python delve.py finish 1234` saves the file, and `--post COMMENT|REQUEST_CHANGES|APPROVE` also posts. **Never use `--post` without showing the user the review and getting an explicit yes to posting it.** Their own click on the Post button is that yes; nothing else is.

What goes in the review:

- **Slain** → a finding. **Cornered** → a question, because not everyone signed.
- **Still standing** → left out unless the user ticks it, and then it is a question.
- **Fled** → listed as checked and cleared. *"We looked and it's fine"* is worth as much to an author as a defect.
- **Banished** → never posted. It is only in the user's own file.
- A finding on a changed line becomes an inline comment there. Anything else goes in the body.
- Files nobody entered are named as **unexplored**. A room counts as entered when it was rolled for, raised on, reported from (`say --room`) or holds a monster.

At-signs are stripped from everything, so posting never pings anyone. If GitHub refuses (it will not let you approve your own PR), the reason is shown and the delve stays open. The same commit cannot be posted twice.

Finishing arrives through `wake` as a `finish` action, with the file path and the review link. Say something nice, then ask whether to keep the delve or `remove` it. Files land in `~/.snarkgirl/delves/reviews/`.

---

## Why this works

Across two real PRs in testing, **the party corrected itself five times** — the Delver refuted the Oracle twice, the Ranger withdrew a claim he had made in front of everyone, a monster's own honest defence upgraded a finding from "transitive dependency" to the worse and truer "peer dependency", and one teammate killed his own finding and said *"I want to be wrong on the record before we close him out."*

That is the whole argument for the design. A single reviewer — human or model — cannot do that. **The game is what makes disagreement cheap, and disagreement is what makes the review true.**
