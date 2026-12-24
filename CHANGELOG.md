# Changelog

All notable changes to **SnarkGirl** are documented here. 💅

The format is loosely based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

> Versions prior to `1.15.1` were shipped untagged; their history below is
> reconstructed from git commits, so dates are accurate but per-patch detail is summarized.

## [1.32.2] - 2026-12-24

### Removed

- **Campaigns in The Delve no longer end with a finale.** A review of the whole stack
  had no PR to belong to. The campaign is over after the last PR. From the second one
  on, the party also looks at how a PR fits with the ones below it, and what it finds
  goes in that PR's own review. Finales you already played are still there.

## [1.32.1] - 2026-12-24

### Changed

- **Auto plays until every monster is slain, banished or fled.** SnarkGirl used to stop
  when the rest was cornered, and leave the last few for you. Now she makes the call.
  What is right but small is confirmed and left unticked in Finish, so you still see it.
- **Finish opens ticked the way SnarkGirl would do it.** Change whatever you like. This
  replaces the "Tick it her way" button.

## [1.32.0] - 2026-12-23

### Added

- **Monsters fight back in The Delve.** A major or critical one, or any that a teammate
  disputes, is played by an agent of its own that argues why the code is fine. It is
  not told who found it, and it may give up. It runs on the same account as the
  teammate who found it.

### Changed

- **Damage is how good the argument was**, on both sides, from 0 to 3. It used to
  depend on severity. Nothing that points nowhere can score more than 1. Damage still
  decides nothing about what is true.
- Your 2 cents can cost you 1 HP when the answer is good. Never more, and never your
  last one.

## [1.31.0] - 2026-12-23

### Changed

- **No more picking a fight in The Delve.** Engage, press, ask for help and flee are
  gone. On any monster, you can now **add your 2 cents** (1 AP, no HP, and your turn
  goes on), **test it**, **look it up**, or banish it. SnarkGirl answers what you say,
  for it or against it, on cornered ones too.
- On Auto, SnarkGirl can banish anything that is not worth your time. She has to say
  why, and what she banished is marked.

### Added

- **SnarkGirl marks what she would keep.** Finish shows "Definitely keep" or "Leave it
  out" next to a finding when she is sure, and why. Nothing is ticked for you, unless
  you press "Tick it her way".
- **📖 Look it up.** SnarkGirl finds the official docs for the version the repo uses
  and puts the page and the sentence on the card, and in the review. Teammates can
  ask for it too, and are told that what they remember is not a source.

## [1.30.3] - 2026-12-23

### Changed

- **The Delve lets you banish anything, for free.** The button is on every monster
  still standing, cornered ones included, not only on the one you are fighting.
  A test still open on it is dropped. On Auto, SnarkGirl can only banish what she
  is fighting, until the last stand.
- **The Delve happens as it happens.** Each teammate's report goes on the board when
  they are back, not when the slowest one is. `crew.py` returns after the first
  report, and `--next` waits for the next.
- **Moves made together land one after another**, a second or more apart and up to a
  minute in all, instead of all within a second.
- **A burst of news makes one sound, not one each.** Fights no longer pull you to
  another file, a page that has fallen behind sums up what it missed, and Banter
  stays where it is while you are scrolled up reading.

## [1.30.2] - 2026-12-23

### Fixed

- **The Delve sticks with your own SnarkGirl.** It keeps trying the chat she is in,
  and a stand-in no longer comes back by herself while that chat can be reached.
  Once the real one makes a move or takes over, stand-ins are off until you click.
- The board knows which chat she is in as soon as a delve is started or resumed.

## [1.30.1] - 2026-12-23

### Fixed

- **The Delve wakes the SnarkGirl you were playing with.** "Bring her back" always
  started a new session that knew nothing of your conversation. Now the board
  prompts the chat she is in, by itself when something is waiting, or with **Wake her
  up**. This needs a copilot-agent-bridge that can prompt a chat.
- Everywhere else, the board says which window to type in. A stand-in is a separate
  button, and says what she cannot do.

## [1.30.0] - 2026-12-23

### Added

- **Going back to a PR in The Delve.** Delve it again after the author pushed, and it
  picks up from your last review. Before, it refused, or kept reviewing old code.
  - Everything you asked for comes back to be checked, even what is marked resolved.
  - Lines that are new since last time are marked, and the party starts there. It
    compares the PR's own diff, so a rebase does not confuse it.
  - What was cleared stays cleared unless its code changed.
  - The review is a follow-up: what is fixed, what still applies, and what is new.
  - `delve.py check` shows which finished PRs have moved, and what was resolved.
- **Catching another reviewer's false positive pays like finding a bug in The Delve.**
  It earns 20 EXP and a bigger item, also when the comment was taken for real first.
- **The review tells the author which earlier comments do not hold up**, with what
  rules them out, so nobody fixes what is not broken. You can untick each one.

### Fixed

- **Starting a delve works again.** In 1.29.0 `delve.py new` crashed every time.
- **Whether an old review comment was ever right is checked properly in The Delve.**
  The second teammate used to be told the first one's answer. Now they check blind,
  and a chest opens only if both reach the same answer and point at the code.
- A comment that was fought as a mimic and turned out wrong is now called a false
  positive. It used to say only that it was not a problem any more.
- The board shows how often each reviewer was right and wrong.

## [1.29.0] - 2026-12-23

### Added

- **Old review comments are chests in The Delve.** Every unresolved comment on the
  PR, from Copilot, Claude or a person, starts sealed. A teammate checks it against
  the code: already fixed is treasure, never true is a spectre, a matter of taste is
  a scroll for you, and one that still applies is a mimic that bites.
  - Treasure and spectres need a second teammate to agree.
  - You can resolve settled comments on GitHub from the board. Only your click does
    that, and not if somebody has replied since.
  - The review points at a comment that still applies instead of repeating it.
- **SnarkGirl takes a look of her own in The Delve**, every round, after the party
  reports: only at files a teammate read and found nothing in.
- **Attacks of opportunity.** What she finds there attacks the teammate who missed
  it, and puts them in a fight they have to settle. It never takes their last HP.
- **Spectres.** If it was never a real bug, the wounds fade, and that teammate gets
  an item and EXP. A teammate's own finding that flees still gives nothing.
- SnarkGirl's findings need a teammate who checked them, and she cannot prove
  them herself.

- **Everyone on one page.** A button under the portraits shows all seven regulars
  with their level, EXP, HP, AP and stats, in the party or not.
- **Call somebody in halfway**, for 2 AP, from that page. If the table is full they
  take somebody's place, and their wounds.
- **Small parties earn more EXP:** half as much again with one teammate, a quarter
  with two, a tenth with three.
- **Teammates can ask for items in your pack.** You say yes or no; on Auto,
  SnarkGirl does. AP items can go to a teammate now too.

### Changed

- The tavern no longer asks for a model level. Everyone starts on the best models on
  offer, and you can change each teammate's on the party page.
- Everyone is fully healed between the chapters of a campaign. It used to be half.

## [1.28.1] - 2026-12-22

### Changed

- **Nothing about the game is posted to GitHub any more.** Reviews from The Delve
  no longer say which character said what, and names and game words are taken out
  of the text, including on boards already under way. The board and your saved
  markdown file keep the characters.
- Takes, arguments, defences and test notes are written for the PR author, and
  the board refuses names and game words in them. Real uses, like the Oracle
  driver or a UI card, are left alone.
- Finish shows you any place that might still sound like the game.
- Posted reviews end with "AI-assisted review at `<sha>`", and list files as
  reviewed or not reviewed.
- The top bar is shorter. Whether the table is live, and which commit you are
  on, is now a dot at the bottom right: hover for details. It speaks up by itself
  only when SnarkGirl is away or the server is down.
- Signatures in the saved file no longer say "(on auto)". Finish still shows it.

## [1.28.0] - 2026-12-22

### Added

- **Campaigns: The Delve plays a whole stack of PRs as one adventure.** Each PR
  is a chapter with its own review, and the finale looks at the whole stack at
  once. The party, their HP and models, and the pack carry over.
  - It finds the stack from any PR in it, and asks when the stack splits.
    Delves you already finished count.
  - What earlier chapters reported is not reported again.
  - A bug that a later PR already fixes is marked that way in the review.
- **EXP in The Delve, kept between delves.** You and each class level up,
  whichever model is playing them. It pays for being right: confirmed kills,
  refutations that hold, tests that settle something, and clearing your own
  finding. Finding something pays nothing by itself, and neither does Auto.
- Levels bring small perks: a little more HP, one more AP, and a flask for you. Finished delves you still have count already.
- The lobby, the tavern and the character sheets show everyone's level, and
  `delve.py heroes` prints them.

### Removed

- **No more dice for teammates.** A bad roll made a good model read worse on
  purpose. Briefs now say what a teammate is best at, and nothing about what they
  are not. `dm.py read` records the files they opened, in place of `roll`.

## [1.27.0] - 2026-12-22

### Added

- **Hit points in The Delve, so a delve ends.** Monsters hit back at whoever
  fights them, harder when they are more severe. Damage stays when a monster
  flees, and only a kill drops something: healing, AP or armor.
- Monsters nobody deals with for two rounds attack whoever found them.
- A teammate at 0 HP goes back to the tavern. When you are at 0, or alone, it is
  the last stand: settle what is left, then finish. Healing turns it around.
- Delves already under way carry on without HP.

### Changed

- **Auto stays on until you turn it off, or the delve is over.** SnarkGirl used to
  switch it off when she felt done, and after six rounds.

### Fixed

- Long file paths and links in The Delve's Banter tab wrap instead of making the
  whole chat scroll sideways. The white square between the scrollbars is gone too.

## [1.26.0] - 2026-12-22

### Added

- **The Delve can use your own Claude Code login.** With Claude Code installed,
  the tavern offers it at every level, next to the Copilot models. Teammates
  playing on it are read-only, like everyone else.
- `crew.py --models` lists the models that can be launched from this machine, so
  the tavern can offer Copilot's models when SnarkGirl is running in Claude.

## [1.25.4] - 2026-12-22

### Fixed

- **Cleared findings in The Delve can be corrected or left out of the review.**
  The reason a finding was cleared is posted to the PR, but `dm.py amend` refused
  to change it and Finish had no way to untick it. Use `amend --cleared`, or the
  new checkboxes.
- That reason is now checked for monster names, teammates and game words, like
  the rest of the review.
- A banished finding that had also fled is no longer posted.

## [1.25.3] - 2026-12-22

### Fixed

- The Delve no longer blocks plugin updates on Windows. Its table server ran
  inside the plugin's folder, so updating failed with "Access is denied" for as
  long as a board was open.

## [1.25.2] - 2026-12-22

### Fixed

- **The Delve posts what the party concluded, not what somebody first thought.**
  Reviews were written from each finding's original text, even after a teammate
  or a test had disproved part of it. `dm.py amend` now corrects the card, the
  review uses the corrected text, and the first version stays in your own file.
- Finish ticks only findings everyone signed. Cornered ones are yours to add.
- Finish warns about findings that were argued against and never corrected, and
  posting from chat refuses them.
- Monster names no longer leak into the review.
- A test result that arrives after its request was closed can still be recorded,
  so it reaches the review.
- SnarkGirl calls monsters by name. She used to say "#1", which nobody else could see.

## [1.25.1] - 2026-12-22

### Fixed

- **The Delve no longer loses work when a terminal closes.** Tests and
  teammates' turns now run on their own, and `dm.py show` lists anything that
  finished without reaching the board. Before, a finished test and two finished
  reports could be thrown away and done again.
- A SnarkGirl called back from the board posts those results instead of sending
  everyone out again, and parks a test she cannot run instead of dropping it. She
  also says hello first, instead of reading in silence for minutes.
- Only one SnarkGirl can play at a time. The one in the terminal is told who has
  the table, and can take it back.
- Lab git commands no longer break in clones with `submodule.recurse=true`.

### Added

- `dm.py retract` withdraws evidence that did not hold up and gives the HP back.
- `lab.py open --at <commit>` tests the code as it was at another commit.

## [1.25.0] - 2026-12-22

A PR review you play. Built and tested by reviewing real PRs with it, the last of which
ended in a posted review.

### Added

- **The Delve** (`snark-delve`): a co-op RPG PR review on a live local board.
  SnarkGirl is the DM, the user plays a character alongside AI teammates,
  findings are monsters whose HP is evidence still needed, and combat is an
  argument the code gets to answer. A kill needs the finder, the user and
  SnarkGirl on record, and the board enforces it.
  - The party explores all at once, then huddles to back, refute or build on
    each other's findings. The turn cannot come back until they have.
  - It opens in a tavern. SnarkGirl explains what the PR is for, then the player
    picks a model level and one to four teammates from seven classes, or lets
    her pick. Where the host has several vendors, each teammate gets a
    different one.
  - The PR's real size decides the place, from a cellar to a dragon's lair.
  - If the SnarkGirl in the terminal goes away, the player can bring her back
    from the board, and the table calls her by itself after that.
  - Her questions are buttons on the board, and anything waiting on her shows
    what she is doing and for how long.
  - Any finding can be tested for real, in a throwaway copy of the PR: a script,
    a test, or the running app in a browser, with the screenshots on the board.
  - Auto lets SnarkGirl play the player's turns while they watch. She cannot
    finish, post or file, and what she signs is marked as signed on auto.
  - A lobby lists every delve. Start, resume, finish and remove them by asking
    SnarkGirl, or open and remove them in the browser.
  - Finishing previews the review, then saves it as markdown or posts it to the
    PR with inline comments.

## [1.24.1] - 2026-12-15

### Fixed

- **Epic Card was missing from the plugin description.** Every other skill was
  advertised in the marketplace listing; the one that renders a whole epic as a
  shareable poster was not, so nobody shopping for it could find it. Added to
  all five plugin manifests, plus the Codex `shortDescription` and
  `longDescription`.

## [1.24.0] - 2026-12-15

Epic Card, rebuilt against a live 94-task epic. Every item below came from
rendering a real board and reading the result rather than trusting it.

### Added

- **The poster has no fixed height** — it was locked to 16:9, so its shape was
  chosen before anything had been measured. It now measures the content, picks
  the column count whose natural height lands nearest `--aspect` (new, default
  `1.78`), and grows to whatever that needs. `--width` forces the width instead.
  Nothing is ever cropped to hit a shape.
- **Continuation headers on split panels** — a panel taller than one column
  carried on in the next with no header, so whole columns of tasks read as
  orphans belonging to nothing. Continuations are now labelled
  `#NNNN Title — continued`.
- **A three-state burn-up** — *not started*, *ready to review*, *completed*,
  with the counts in the key above the chart instead of painted over the curves
  they describe. Done-versus-not hid the state the author cares about most.
- **A `ready to review` tile** in the banner.

### Changed

- **`In review` is now `Ready to review`**, and means the same thing everywhere:
  burn-up band, donut, pipeline, status chips, PR chips and `daily-card.py`.
- **`Progress by section` says what its bars measure.** Every section is drawn
  against one shared scale, so bar length is section size, not progress — a
  small section used to read as a stalled one.

### Fixed

- **A commented PR is a reviewed PR.** "Ready to review" demanded an approval,
  so every open PR without one sat in `PR open` even though nothing was holding
  it. GitHub's `COMMENTED` review state does not block a pull request — only
  `CHANGES_REQUESTED` does — so a bot leaving notes was read as a bot holding
  the work. On a repo where the bot comments on everything, that parks finished
  PRs in the wrong column indefinitely. The test epic went from 17 ready / 17
  `PR open` to 34 / 0.
- **Handoff timestamps were dated to the wrong review.** `latestReviews` holds
  one review per reviewer, so its earliest entry is the most recent round of
  review, not the first, which drew the whole burn-up band as a cliff in the
  last few days. `reviews(first: 1)` is chronological and gives the real figure.
- **Panel continuations could not be detected.** Chromium reports a fragmented
  multi-column layout as fitting perfectly, so the old `scrollWidth` check never
  saw it. Layout is now measured per column and settled to a fixed point.
- **`Progress by section` drew a status its key omitted** — dropped tasks
  appeared in the bars with nothing on the poster explaining them.
- **The completion ring sat next to a total it disagreed with**, reading
  `20/92` beside a count of `94`. It now reads `20/92 live`, with the dropped
  tasks called out in the structure line.
- **The dependency map routed arrows across unrelated blocks of work.**

### Note

The burn-up's top band is named *not started* for the common case, but it also
holds in-progress, blocked, and PRs that review has not cleared.

## [1.23.0] - 2026-12-14

### Added

- **Snark Mode survives compaction** — SnarkGirl used to quietly drift back to a
  default assistant voice during long sessions. The cause was context compaction:
  the persona instructions live in context, compaction summarizes them away, and
  nothing notices because the thing that would have noticed is what got evicted.
  The plugin now ships hooks (`hooks/hooks.json`) that re-seed the persona at the
  moments it can go missing.
- **`snark_mode` setting** — persistent Snark Mode is now stored in
  `~/.snarkgirl/settings.json` (`off` by default) instead of living only in the
  conversation. `snark-mode` writes it; the hooks read it. Toggling it on once
  means new sessions start in character with no re-activation.

### How it works

`SessionStart`, `PreCompact`, and `PostCompact` drop a marker file and emit
nothing. The next `UserPromptSubmit` sees the marker, injects the reminder once,
and clears it. Ordinary turns cost zero tokens, because before compaction the
full context is resent anyway and the persona is already there.

The split exists because `UserPromptSubmit` is the only injection point available
in both supported hosts: Copilot CLI has no `PostCompact` event, and its
`SessionStart` cannot add context. Copilot CLI also does not read
`~/.claude/settings.json`, so shipping the hooks inside the plugin is the only
delivery route that reaches both. Each event registers a bash and a PowerShell
command, so Windows works with or without Git Bash; both firing is harmless,
since marking is idempotent and injection clears the marker before emitting.
Every failure path exits silently — a hook must never break a session.

### Fixed

- **Version metadata was out of sync across the five manifest files.** `1.22.0`
  was applied only to `.claude-plugin/plugin.json` and never tagged, leaving
  `package.json`, `.claude-plugin/marketplace.json`, `.codex-plugin/plugin.json`,
  and `.cursor-plugin/plugin.json` on `1.21.0`. Installs resolving through a
  marketplace entry therefore still saw `1.21.0`. All five now read `1.23.0`.

> **Note:** `1.22.0` was never tagged or released, so this release also delivers
> the Epic Card and Daily Card work listed under `1.22.0` below.

## [1.22.0] - 2026-12-02

### Added

- **Epic Card** (`snark-epic-card`) — renders a GitHub epic and its nested
  sub-epics as one poster PNG: dependency map, bottleneck ranking, burn-up with the
  scope line, velocity tiles, contributor load, and a panel per sub-epic with PR chips
  and blockers. Repo defaults to the current directory; output goes to Downloads.
- **Daily Card** (same skill, `assets/daily-card.py`) — one day's work as a poster:
  what was found, PRs opened, everything closed, and a split between work that has a
  pull request someone could read and work that is still only intent. The good, the
  bad and the ugly come from a notes file and are never generated.

## [1.21.0] - 2026-11-24

### Added
- **Receipts** skill (`snark-receipts`) — hands-on live reproduction of bugs, OAuth/OIDC
  protocol misconfigurations, cross-tenant authorization issues, and concurrency bugs.
  Extracts factual ticket specs cleanly, grounds in checked-out repo configs (catching
  shared `client_id` blast-radius regressions across sibling apps), auto-boots `localhost`
  when needed, drives Playwright browser flows with screenshots and non-destructive HTTP
  differential checks, outputs a reusable 1-command `repro` script + `RECEIPTS-*.md`
  bundle in `{TEMP}/snark-girl-reviews/`, and shuts down every server/browser it started.

### Changed
- Skill routing (`using-snark-girl`, `CLAUDE.md`, `snark-ticket`, `snark-trust-issues`)
  routes single-ticket/flow live reproduction requests to `snark-receipts` at priority 6
  (ahead of broad `snark-trust-issues` scans and static `snark-ticket` triage).
- Synchronized plugin descriptions, keywords, and version (`1.21.0`) across all manifests
  and `README.md`.

## [1.20.0] - 2026-11-24

### Added
- **Trust Issues** skill (`snark-trust-issues`) — zero-trust AppSec and trust-boundary QA
  with receipts. Maps routes, middleware, tenant boundaries, state transitions, and sinks,
  deploys an isolated specialist squad in parallel (`VelvetRope`, `TenantTea`, `SinkSnob`,
  `StateSkeptic`, `SupplySideEye`), proves what holds vs what folds via repo test assertions,
  benign loopback `localhost` checks, or unbroken source-to-sink call chains, separates
  confirmed issues from defense-in-depth hardening notes, documents coverage and blind spots,
  and offers a root-cause fix + re-verify loop. Built with defensive QA invariant framing so
  Claude and GPT sub-agents run cleanly without triggering content filters.
- **`trust_issues` setting** in `snark-settings` (`quick` / `standard` (default) / `deep`) —
  persists your preferred Trust Issues scan depth across sessions and repos in
  `~/.snarkgirl/settings.json`.

### Changed
- Skill routing (`using-snark-girl`, `CLAUDE.md`) adds `snark-trust-issues` at priority 6.
- Synchronized plugin descriptions, keywords, and version (`1.20.0`) across all manifests and
  `README.md`.

## [1.19.4] - 2026-11-05

### Fixed
- "The Tea" review headings now use 🍵 instead of ☕, because coffee isn't tea
  (PR Review, Branch Review, and the GitHub Action prompt).

## [1.19.3] - 2026-10-27

### Fixed
- Stack Sync couldn't sync a stack while a release PR (`dev` → `main`) was open: stack
  discovery climbed past `dev` into the release PR, made `main` the root, then refused to
  touch `dev`. `sync-pr-stack.ps1` now treats protected branches (`dev`, `main`, `master`)
  as the stack's root base, never a member, and passing a protected-head PR as `-Pr` fails
  with a clear message instead of a fork error. Stack Flow inherits the fix.
- PR Flow no longer says to reply "fixed" before resolving a valid finding; fixed threads
  are resolved silently, and only invalid or skipped findings get a rebuttal.

## [1.19.2] - 2026-10-01

### Added
- `snark-stack-flow/assets/pr-feedback-snapshot.ps1` — paginated GraphQL snapshot of all
  PR feedback from every author (Copilot, any other bot or app, and humans): unresolved
  threads, review bodies, conversation comments, checks, pending reviewers, and open
  code-scanning alerts. `-Since` limits reviews/comments to new activity; `-Head` exits `6`
  if the head moved. No `jq`; parses with `ConvertFrom-Json`.

### Fixed
- Stack Flow missed feedback from Claude, code-quality, and other bots or humans posted
  between Copilot rounds. Every iteration now starts from a fresh snapshot of everything
  from every author, taken after the latest Copilot review, and done requires it to be clean.
- PR Flow's gather step now explicitly covers every author instead of a fixed reviewer list.

## [1.19.1] - 2026-09-29

### Added
- `snark-stack-flow/assets/wait-copilot-review.ps1` — tested poller that waits for a
  Copilot review on a given head (`-Pr N -Head <sha> -TimeoutMin 20`). Queries GraphQL
  with `-f`/`-F` variables and parses with `ConvertFrom-Json` (no `jq` inside PowerShell).
  Counts only reviews submitted after the latest Copilot request. Exit `0` review on head,
  `3` timeout, `4` Copilot errored, `5` not requested, `6` head moved. `-CheckRequest`
  confirms a request through GraphQL `reviewRequests`.

### Fixed
- `sync-pr-stack.ps1 -DryRun` now fetches remote refs and reports "up to date" when a
  branch already contains its base, instead of always printing "would merge".

### Changed
- Stack Flow: confirm Copilot requests via GraphQL (the REST response never lists the
  bot) and re-request once if missing; use the wait script instead of hand-rolled polls.
- Stack Flow: CI waivers are matched only against completed runs using `--log-failed`;
  a run is waived only when every failing job matches a waiver exactly.
- Stack Flow: new `copilot unavailable` / `skipped (copilot unavailable)` states — retry
  once on a Copilot error review, then ask the user to wait or skip. Never counted as done.
- Stack Flow: new "When Done Goes Stale" rules — any move of a done PR's head (its own
  commits, a sync or base merge, rebase, force push) reopens it; checked at every transition.
- Stack Flow: ledgers now live in `~/.copilot/snark-girl/stacks/` instead of the temp
  directory, so they survive restarts and cleanup.

## [1.19.0] - 2026-09-29

### Added
- **Stack Flow** skill (`snark-stack-flow`) — takes a whole PR stack to done, bottom-up,
  as a nested loop. The inner loop runs the `snark-pr-flow` cycle on one PR at a time:
  gather open Copilot (including "Previously missed"), Claude, CodeQL, and human findings
  plus CI; fix valid ones; rebut and resolve invalid ones; the user commits and pushes;
  verify the push, silently resolve fixed threads, hide the superseded Copilot summary,
  and re-request Copilot on the new head. A PR is done only when CI is green (or every
  failure matches a user-waived signature), no threads are open, and the latest Copilot
  review *on the current head* has zero findings, only invalid findings with a
  non-"Changes recommended" verdict, or is looping on the same rebutted finding more than
  twice (in which case it is hidden and a looping note is posted). The outer loop then
  syncs that PR up through every PR above it (Merge Court on conflicts, user approval
  before continuing) and moves up one PR. Progress lives in a resumable per-stack ledger
  outside the repo, shown at every transition; re-invoking resumes at the first
  unfinished step and reopens any done PR whose head moved.
- `sync-pr-stack.ps1 -AboveOnly` — syncs only the PRs stacked above `-Pr`, leaving `-Pr`
  and everything below it (including the root's base) untouched, so PRs already taken to
  done keep the head commit they were approved on.

### Fixed
- `sync-pr-stack.ps1 -Continue` refused to finish a merge whose conflicts had been
  resolved but not staged, because unmerged index entries were counted as conflicts
  before `git add` ran. A conflicted file now counts as resolved once it has no conflict
  markers left, so Merge Court's edits can be continued directly, as documented.

### Changed
- Skill routing (`using-snark-girl`, `CLAUDE.md`) gained `snark-stack-flow` right before
  `snark-pr-flow`.
- Plugin descriptions, keywords, and README mention Stack Flow.

## [1.18.1] - 2026-09-18

### Fixed
- `sync-pr-stack.ps1` — single-line git output (`branch --show-current`, `rev-parse --git-dir`,
  `log --format=%s`) was being unrolled by PowerShell on `return`, so `[0]` read the first
  *character* instead of the first line. The merge subject printed as `M` and, worse,
  `-Continue` saw the current branch as `3` and would have refused a legitimate resume.
  All three reads are now wrapped in `@()`.

## [1.18.0] - 2026-09-18

### Added
- **Stack Sync** skill (`snark-stack-sync`) — brings a stack of PRs up to date with its
  base, bottom-up: merge `dev` into the first PR, then each PR into the next.
  `assets/sync-pr-stack.ps1` discovers the chain from open PRs via `gh pr list` (any PR
  in the stack works as the entry point), refuses forks/cycles/dirty trees/unpushed local
  commits/protected branches, fetches and checks out each head, merges its base with
  `git merge --no-edit`, and pushes clean merges immediately. Merge messages are git's
  default `Merge branch 'dev' into <branch>` — identical to GitHub's "Update branch" —
  with no custom text or attribution. On conflicts the script exits `2` with the merge
  in progress; SnarkGirl runs Merge Court, the user approves the resolution, and
  `-Continue` commits (`--no-edit`), pushes, and finishes the stack. Stateless: position
  is re-derived from git every run, so re-running is always safe. `-DryRun` previews.

### Changed
- Skill routing (`using-snark-girl`, `CLAUDE.md`) gained `snark-stack-sync` right after
  `snark-merge-court`.
- Plugin descriptions and keywords across all manifests mention Stack Sync.

## [1.17.0] - 2026-09-17

### Added
- **Settings** skill (`snark-settings`) — SnarkGirl now has a persistent memory for
  preferences. Settings live in `~/.snarkgirl/settings.json` (override the directory
  with `SNARKGIRL_HOME`) and are managed only through `assets/settings.py`
  (`get` / `set` / `reset` / `list` / `describe` / `path`). Every setting is declared
  in a schema registry with its allowed values and default, so unknown keys and
  out-of-range values are rejected; writes are atomic. Any skill with a tunable reads
  its value fresh via `get` each time it runs.
- **Divergence** skill (`snark-divergence`) — SnarkGirl's own take on parallel divergent
  ideation. For
  open-ended problems (design, naming, API surface, architecture, fuzzy bugs) she spawns
  N isolated agents under distorted cognitive frames with zero shared context, then a
  separate critic pass scores (novelty / viability / fit), clusters by angle, flags
  traps with reasons, deepens the survivors, and commits to a verdict.
- **`divergence` setting** — `off` (default) / `low` / `medium` / `high`. Controls the
  frames × ideas shape and whether Divergence auto-runs on qualifying questions
  (`medium`: open-ended + high-stakes + open phrasing; `high`: only the phrasing check).
  `off` never auto-runs but still honors explicit "diverge on this" requests.

### Changed
- Skill routing (`using-snark-girl`, `CLAUDE.md`) gained `snark-settings` (priority 2,
  right after `snark-mode`) and `snark-divergence`, plus a Persistent Settings section
  describing how skills read settings.
- Plugin descriptions and keywords across all manifests mention Divergence and settings.

## [1.16.1] - 2026-07-29

### Added
- **Handled review-summary minimization** to the PR Flow skill. SnarkGirl now tracks
  top-level Claude, bot, and human summary comments and minimizes them only after every
  represented finding is fully handled.
- Classifier-aware cleanup using `RESOLVED`, `OUTDATED`, `DUPLICATE`, or `OFF_TOPIC`
  according to the comment's actual final state, with GraphQL result verification.

### Changed
- Inline review comments continue to use normal thread resolution; minimization is
  reserved for standalone PR comments and aggregate review summaries.

## [1.16.0] - 2026-07-29

### Added
- **PR Flow** skill — an end-to-end workflow for existing pull requests that gathers
  unresolved Claude, Copilot, CodeQL, and human findings; triages them against current
  code; replies to and resolves invalid threads; and fixes valid findings in the current
  checkout without creating worktrees.
- A two-stage resolution gate for valid feedback: SnarkGirl validates the affected
  projects and hands off a focused manual test list, then waits for the user to commit and
  push before verifying the PR head and resolving the fixed threads without noisy replies.
- A temporary per-PR flow ledger so review-thread IDs, verdicts, fixes, validation, and
  post-push resolution state survive the manual-testing pause without polluting the repo.

### Changed
- Skill routing and documentation now distinguish the action-oriented `snark-pr-flow`
  lifecycle from review-only, clap-back, and review-document workflows.

## [1.15.3] - 2026-07-01

### Changed
- **World Cup now stores the tournament in the repo Wiki** instead of a portable token.
  The Wiki (its own git repo) holds a signed, human-readable page hierarchy —
  **World Cup → Season → Match**: a `Home` index of seasons, a `Season-{slug}` standings
  page each, and one `Season-{slug}-Match-{N}` report per PR. The user names the season
  (and its duration) at kickoff.
- Each wiki page carries a keyed **HMAC signature footer** covering the whole page, so a
  hand-edit in the GitHub wiki editor (e.g. changing a win from 3 to 4) is flagged
  **INVALID** by `wiki.py verify`. Export a private `SGWC_SECRET` for a real barrier.
- Resuming a season is now just "clone the wiki" — no HEAD memory or token paste needed.
- **The live pitch actually plays now.** Players roam their formation and pass the ball,
  holding their shape at each kickoff until someone takes it. A goal is scripted end-to-end:
  the ball is worked to the scorer (matched by name or id), who drives at the net and buries
  it. A red card sets up a **penalty kick** — a code red is converted, an agent red is saved
  by the keeper. Sent-off players walk to a **bench** at the edge (home top-left, away
  top-right). Card badges show only on booked players still on the pitch (a red badge is
  dropped once the player is benched). Runs on `requestAnimationFrame`, independent of the
  ~2s polls.
- **The trophy moved to the wiki.** Champion and awards present on the wiki season page; the
  live arena ends on the standings view (the trophy screen is now replay-only).

### Added
- `skills/snark-world-cup/assets/wiki.py` — renders/signs the Home index, season, and match
  pages; `verify`/`verify-all` for tamper checks; and `load-season` to resume standings.

### Removed
- `skills/snark-world-cup/assets/token.py` — the portable token chain, replaced by the
  wiki ledger.

## [1.15.2] - 2026-06-30

### Changed
- **World Cup** model redesign: a **team is now the person** (a persistent club, named
  consistently per handle), the **PR is the one-off opponent** (ranked off the table via
  `--away-ephemeral`), the home XI is named after the **agents** and the away XI after the
  **code units** (files / methods / assemblies).
- **Red cards no longer auto-lose.** A *code* red (committed secret / security hole) sends
  off the unit and adds a Critical to the scoreline; an *agent* red (a hallucinated or
  false-positive finding) benches the bot with no goal against the author. Results are now
  purely score-driven.
- Carding cuts both ways — SnarkGirl can book her own agents for bogus findings (and asks
  the user when she's unsure).

### Fixed
- Corrected inverted `SIDE_NAMES` in `gm.py` (home is the club, away is the PR) and removed
  the obsolete `--red-loser` auto-loss flag.

## [1.15.1] - 2026-06-30 — *First official release* 🎉

### Changed
- Rebranded the GitHub Action: renamed from `SnarkGirl Mentions` to `SnarkGirl`,
  refreshed the Marketplace description, and switched the branding icon to a purple star ⭐.
- Scoped goal-celebration CSS in the World Cup arena to avoid style bleed.

### Notes
- First tagged release and first published release notes. 21 skills across
  Claude, Codex, Cursor, and Gemini, plus the GitHub Action.

## [1.15.0] - 2026-06-30

### Added
- **World Cup** skill — a multiplayer PR-review football tournament played out live
  on an animated pitch, with standings and a tamper-evident token chained across
  ticket/PR comments so the season can travel.

## [1.14.2] - 2026-06-19

### Added
- `gm.py` Game Master helper for Battle Royale.

### Changed
- Seed contestant counts per-zone and clamp the roster to 10–16.

## [1.14.1] - 2026-06-17

### Changed
- Updated SKILL docs and metadata.

## [1.14.0] - 2026-06-17

### Added
- **Reality Check** skill — surfaces the real size and risk of a PR by cutting
  through misleading raw diff stats (read-only analysis).

## [1.13.1] - 2026-06-16

### Changed
- Expanded live-arena behavior in the Battle Royale SKILL docs.

## [1.13.0] - 2026-06-12

### Changed
- Battle Royale arena fixes and gameplay polish: tighter hunger rules and UI cleanup.

## [1.12.0] - 2026-06-11

### Added
- Battle Royale replays, animations, sound, and an improved arena UI.

## [1.11.1] - 2026-06-11

### Changed
- Improved arena template setup.

## [1.11.0] - 2026-06-11

### Added
- Live web arena spectator view for Battle Royale.

## [1.10.0] - 2026-06-11

### Added
- **Battle Royale** skill — 10–16 AI contestants drop onto your code, hunt real
  bugs to survive, fight each other, and starve if they find nothing. Last one standing wins.

## [1.9.1] - 2026-05-28

### Changed
- Clarified SKILL rules.

## [1.9.0] - 2026-05-25

### Added
- **The Gauntlet Supreme** skill — Council attacks, Sisterhood defends, repeat,
  then SnarkGirl delivers a final verdict.

## [1.8.1] - 2026-05-22

### Added
- PR comment posting support.

## [1.8.0] - 2026-05-21

### Added
- **The Sisterhood** skill — a squad that defends your PR against council reviews
  and heavy critique.

## [1.7.0] - 2026-05-21

### Added
- **PR Council** skill — deep multi-agent review of an existing PR.

## [1.6.0] - 2026-05-18

### Added
- **Council** skill — pre-PR AI gauntlet that scales agents to scope and loops until clean.

## [1.5.0] - 2026-05-08

### Added
- **Conscience** skill — SnarkAngel vs SnarkDevil debate a dilemma.

## [1.4.0] - 2026-05-07

### Added
- **Merge Court** skill — LLM attorneys argue *ours* vs *theirs* while SnarkGirl judges.

### Changed
- Removed `@` mentions from generated comments to avoid triggering notifications/bots.
- Clarified reply formatting.

## [1.3.0] - 2026-05-06

### Added
- **Snark Mode** skill — toggle persistent SnarkGirl so you don't have to say her name.

## [1.2.0] - 2026-05-06

### Added
- **vs The World** skill — SnarkGirl debates other real LLMs until someone concedes.

### Changed
- Quoting rules, staleness checks, and demo/example polish.

## [1.1.0] - 2026-05-04

### Added
- **Branch Review**, **Fix Review**, **Devil's Advocate**, **Clap Back**, and
  **Ticket** skills.
- GitHub Action for `@SnarkGirl` mentions in PRs and issues.

### Changed
- Renamed package to SnarkGirl, prefixed all skills with `snark-`, added the
  contributing guide and keyword/metadata sync.

## [1.0.0] - 2026-05-04 — *Initial commit*

### Added
- Initial Snark Girl plugin, core skills, and docs:
  **PR Review**, **Explain**, **Rubber Duck**, and **Chat**.

[1.15.1]: https://github.com/mattkelly1991/SnarkGirl/releases/tag/v1.15.1
