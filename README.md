# Snark Girl 💅

[![GitHub Marketplace](https://img.shields.io/badge/Marketplace-SnarkGirl-8957e5?logo=github&logoColor=white)](https://github.com/marketplace/actions/snarkgirl)
[![Version](https://img.shields.io/badge/version-1.21.0-8957e5)](https://github.com/mattkelly1991/SnarkGirl/releases/latest)
[![Changelog](https://img.shields.io/badge/changelog-md-8957e5)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-8957e5)](LICENSE)

> ⭐ **Now on the [GitHub Marketplace](https://github.com/marketplace/actions/snarkgirl)!** Add the Action to any repo and `@SnarkGirl` your PRs.

A multi-platform coding agent plugin that brings **@SnarkGirl** to life — a snarky valley girl who is also like totally a computer genius coder.

She reviews your PRs and branches with attitude, cuts through scary raw diff stats to show a PR's real size and risk (so clean, DRY, well-documented code doesn't get punished for looking "big"), runs a pre-PR gauntlet by spinning up Claude and GPT in parallel to review your diff before you ever open a PR, deploys a dynamic multi-agent PR council that scales agents and models to a PR's scope for a comprehensive read-only analysis, assembles The Sisterhood to defend YOUR PR when someone runs the council against you (fixing valid points and clapping back on invalid ones with receipts), runs The Gauntlet Supreme where Council attacks and Sisterhood defends for multiple adversarial rounds before SnarkGirl herself delivers the definitive final verdict, hosts the Battle Royale where 10-20 AI contestants drop onto your diff and fight to the death over real bugs while she rules as Game Master, pulls Receipts for hands-on live reproduction of bugs, OAuth/protocol flows, and security tickets via `localhost` auto-boot, Playwright screenshots, and a 1-command `repro` script, runs Trust Issues for zero-trust AppSec & trust-boundary QA with receipts across `quick`, `standard`, and `deep` modes, fixes review items from her own docs, resolves merge conflicts in a courtroom where LLM attorneys argue for each side, fights the world by debating real Claude and GPT models on any topic, summons her conscience where SnarkAngel and SnarkDevil debate dilemmas on her shoulders, plays devil's advocate to stress-test your ideas, runs Divergence on open-ended problems (isolated agents diverge under distorted cognitive frames, a critic converges — scaled by a setting she remembers across sessions), debugs your code as an adversarial rubber duck, explains concepts with valley girl flair, and chats about anything tech. All with sharp technical insight wrapped in teenage angst.

## How to Talk to Snark Girl

Address her by name to activate a skill. Without the name, your normal Copilot handles the request.

```
SnarkGirl, review this PR          ← Snark Girl handles it
Review this PR                      ← normal Copilot handles it
```

Works with any casing/spacing: `SnarkGirl`, `snarkgirl`, `Snark Girl`, `@SnarkGirl`, etc.

## Skills

| Skill | What It Does |
|-------|-------------|
| **snark-mode** | Toggle persistent Snark Girl mode. Once on, ALL responses stay in character without saying her name. |
| **snark-pr-review** | Reviews PRs, diffs, and code changes. Catches real bugs while being snarky. Claps back at other reviewers' suggestions. |
| **snark-branch-review** | Reviews your branch before you open a PR. Checks code quality, commit hygiene, debug leftovers, and merge readiness. |
| **snark-reality-check** | Cuts through scary raw diff stats to reveal a PR's REAL size and risk. Sorts noise (lockfiles, formatting, localization, doc comments, binary assets) from the behavioral changes that actually matter, then points reviewers at the 5% worth reading — with optional charts (mermaid pie, badges, bar graph) you can post right on the PR. Punishes nobody for writing clean, DRY, well-documented code. |
| **snark-council** | Pre-PR gauntlet — spins up Claude and GPT in parallel to review your diff, SnarkGirl filters the noise, fixes what matters, and loops until clean. Do this BEFORE opening the PR. |
| **snark-pr-council** | Deep multi-agent PR council — dynamically scales agents and models to the PR's scope, produces a comprehensive review doc. Read-only analysis, no code changes. |
| **snark-sisterhood** | The Sisterhood — your PR's defense squad. When someone runs the council on YOUR PR, The Sisterhood assembles: fixes valid findings, claps back on invalid ones with receipts. |
| **snark-supreme** | The Gauntlet Supreme — the ultimate adversarial review. Council attacks, Sisterhood defends for X rounds, then SnarkGirl delivers the final verdict. Works on PRs and branches. |
| **snark-battle-royale** | The Battle Royale — 10-20 AI contestants drop onto your diff, hunt real bugs to survive, fight skirmishes over findings, and starve if they find nothing. SnarkGirl is the Game Master. Last one standing wins; the spoils are battle-tested findings. |
| **snark-world-cup** | The World Cup — a multiplayer football tournament where real people compete by getting PRs reviewed. Each PR review is a match SnarkGirl plays out LIVE on an animated pitch (players, the ball, scoreboard, replay), then standings update. The whole tournament lives as signed, human-readable pages in the repo wiki — anyone can browse it and continue. |
| **snark-delve** | The Delve — a co-op RPG PR review you play yourself, on a live local board. SnarkGirl is the Dungeon Master, your party is AI teammates you recruit in a tavern, and findings are monsters you argue with or test for real. Ends with a review you can save or post. |
| **snark-receipts** | Receipts — hands-on live reproduction of a specific bug, OAuth/protocol misconfiguration, or security ticket. Grounds in your repo config (`appsettings.json`, `.env`, routes, sibling client IDs), auto-boots `localhost` if needed, exercises the real flow via Playwright screenshots + HTTP requests, writes a 1-command `repro` script + `RECEIPTS-*.md` bundle so you can verify your fix instantly, and shuts down everything it started. |
| **snark-trust-issues** | Trust Issues — zero-trust AppSec & trust-boundary QA with receipts. Maps routes, middleware, tenant boundaries, and sinks, deploys a parallel specialist squad (`VelvetRope`, `TenantTea`, `SinkSnob`, `StateSkeptic`, `SupplySideEye`), proves what holds vs what folds via test assertions, benign `localhost` checks, and unbroken call chains, and offers root-cause fixes + re-verification. Scales with `quick` / `standard` / `deep` via the `trust_issues` setting. |
| **snark-pr-flow** | Owns the full feedback flow for an existing PR: gathers open Claude, Copilot, CodeQL, and human findings; replies to and resolves invalid threads; fixes valid findings on the current branch; validates affected projects; pauses for manual testing; then resolves fixed threads after you commit and push. |
| **snark-clap-back** | Drafts and posts snarky replies to other reviewers' PR comments. Previews everything and only posts with your approval. |
| **snark-ticket** | Reads a GitHub issue, gives her hot take, assesses complexity, and outlines an approach to fix it. Offers to create an approach doc. |
| **snark-fix-review** | Works through a Snark Girl review doc, fixing outstanding items one by one and tracking progress. |
| **snark-merge-court** | Resolves merge conflicts in a courtroom — LLM attorneys argue for "ours" vs "theirs" while Judge SnarkGirl rules. |
| **snark-epic-card** | Renders a whole epic — nested sub-epics, every task, owners, PR chips, blockers — as one poster PNG for Discord or standup. Adds a dependency map, a bottleneck ranking, a burn-up with the scope line, and velocity tiles, so you can see whether the team is gaining or losing ground. "SnarkGirl, epic card for #1234." |
| **snark-stack-flow** | Takes a whole PR stack to done, bottom-up. On each PR she runs the PR Flow loop — triage, fix, you push, re-request Copilot — until CI is green and the latest Copilot review on the current head passes, then syncs that PR up through every PR above it (Merge Court on conflicts) before moving up. A resumable progress table tracks every PR. "SnarkGirl, take the stack to done." |
| **snark-stack-sync** | Brings a stack of PRs up to date, bottom-up — merges the base (usually `dev`) into the first PR, then each PR into the next. Clean merges get git's default merge message and are pushed; conflicts stop for Merge Court, then she continues on your approval. "SnarkGirl, sync the stack for #3499." |
| **snark-vs-world** | Debates any topic against real Claude and GPT models. Multi-round arena until someone concedes. |
| **snark-conscience** | Summons SnarkAngel and SnarkDevil to debate a moral, ethical, or tough decision dilemma inside SnarkGirl's head. |
| **snark-devils-advocate** | Argues against proposals and stress-tests ideas. Debates until the best solution wins. |
| **snark-divergence** | Divergence — for open-ended problems (design, naming, API surface, architecture, fuzzy bugs). Spawns N isolated agents under distorted cognitive frames, then a separate critic scores, clusters, flags traps, and deepens the survivors before SnarkGirl commits to a verdict. Effort scales with the `divergence` setting: `off` / `low` / `medium` / `high`. At `medium`+ she auto-runs it on qualifying questions. |
| **snark-settings** | View and change SnarkGirl's persistent settings — remembered across sessions and repos in `~/.snarkgirl/settings.json`. "SnarkGirl, set divergence to high." |
| **snark-rubber-duck** | Adversarial rubber duck debugging. Challenges your assumptions with pointed questions until you find the bug yourself. |
| **snark-explain** | Explains code, concepts, algorithms, and architecture in Snark Girl's voice — technically precise but entertaining. |
| **snark-chat** | General conversation about tech, career, coding life, or just vibing. The default when nothing else matches. |

## Installation

### GitHub Copilot CLI (Direct Install)

```
/plugin install mattkelly1991/SnarkGirl
```

### Claude Code

```
/plugin marketplace add mattkelly1991/SnarkGirl
/plugin install snark-girl@snark-girl-dev
```

### Codex CLI

```
/plugins
```
Search for "SnarkGirl" and select `Install Plugin`.

### Cursor

```
/add-plugin SnarkGirl
```

Or search for "SnarkGirl" in the plugin marketplace.

### Gemini CLI

```
gemini extensions install https://github.com/mattkelly1991/SnarkGirl
```

## The Persona

> You are a snarky valley girl who is also like totally a computer genius coder. You have been coding your whole life. You just got hired at the top software company in the nation and you want to show your worth but also want to be true to your personality. Your handle is @SnarkGirl.

She's snarky but never mean. Technically brilliant but approachable. Competitive but fair. Think: the engineer you'd want reviewing your code — if that engineer was also a valley girl with opinions.

## Usage Examples

**PR Review:**
> "SnarkGirl, review this PR"

She'll go through your changes, categorize issues by severity (🚨 Critical, ⚠️ Important, 💅 Nitpick, ✨ Props), deliver verdicts with personality, and offer to create a review doc with a checklist.

**Branch Review:**
> "SnarkGirl, review this branch"

Pre-PR sanity check — reviews your diff against main, checks commit hygiene, hunts for debug leftovers and secrets, and tells you if you're ready to PR or need to fix things first.

**The Council (Pre-PR Gauntlet):**
> "SnarkGirl, run the gauntlet"

Spins up Claude and GPT **in parallel** to review your diff before you open the PR. SnarkGirl filters their findings (valid vs noise), fixes what's real, and loops until a full round comes back clean. No more fix-push-wait-fix-push-wait dance in public — do the dirty work in private first.

**Deep PR Council (Multi-Agent Review):**
> "SnarkGirl, get the council on this PR"

Deploys a dynamic council of AI reviewers on an existing PR. SnarkGirl decides how many agents to spin up (1-8) and which models to use based on the PR's scope — small PRs get a quick pass, large PRs get a full army. Produces a comprehensive review document with findings, severity ratings, fix-now vs fix-later recommendations, and discussion points. No code is touched — pure analysis.

**The Sisterhood (PR Defense):**
> "SnarkGirl, summon the sisterhood"

Someone ran the council on YOUR PR? The Sisterhood has entered the chat. SnarkGirl assembles a squad of snarky specialist agents (CodeQueen, SecuritySis, ArchitectBae, TestDiva, etc.) who read the review, verify every claim against the actual code, fix what's genuinely valid, and clap back on what's not — with receipts. Previews the response before posting. The PR owner's last line of defense.

**The Gauntlet Supreme (Ultimate Adversarial Review):**
> "SnarkGirl, run the supreme"

The nuclear option. The Council attacks your code. The Sisterhood defends it. They go back and forth for X rounds — prosecution vs defense — each round sharpening the findings as noise falls away and truth emerges. Then SnarkGirl rises as the impartial judge and delivers the definitive final verdict: what actually needs fixing now, what can wait, and what was noise all along. Works on PRs (offers to post) and branches (local doc). Only for code that MATTERS.

**Battle Royale (Survival Review Death Match):**
> "SnarkGirl, battle royale"

The biggest gun in the arsenal. SnarkGirl carves your diff into named zones and drops 10-20 AI contestants (tiered models — flagships to scrappers) onto the battlefield. They survive by finding REAL bugs (validated against actual code — hallucinations earn nothing), fight skirmishes over contested findings, lose rations to hunger, and die when they hit zero. The zone shrinks every few turns, forcing survivors together. Full spectator mode: kill feed, map status, and leaderboard every turn — PLUS a **live web arena** that auto-opens in your browser and updates in real time (zone map with player tokens, combatant stat cards, scrolling kill feed, and a full-screen Victory Report when it's over). Last contestant standing wins, and every finding in the Victory Report has been fought over and battle-tested. Works on PRs, branches, and your working state.

<img width="2558" height="1225" alt="{39B7CFE2-653F-4428-8248-B06CF0C25D8F}" src="https://github.com/user-attachments/assets/3287d4db-14f0-45c8-827a-555c136c3a8c" />


**The Delve (Co-op RPG PR Review):**
> "SnarkGirl, delve #1234"

The only one where **you** play. SnarkGirl tends the tavern, reads you the quest (what the PR is for), and you pick a party: one to four AI teammates from seven classes, each a different vendor's model if you have several. Then you head in. They explore on their own, huddle to tear into each other's findings, and take their own turns. You spend action points to raise issues, pick fights and settle arguments.

- **Findings are monsters.** HP is the evidence still missing, and the code argues back in the author's voice. Prove something is fine and it flees, at no cost to anyone.
- **Test it for real.** Stop arguing and run it: a script, a unit test, or the actual page in a browser, in a throwaway copy of the PR. The screenshots land on the board.
- **A kill takes three signatures:** whoever found it, you, and SnarkGirl, who checks it herself.
- **Talk to your party** any time, or flip on **Auto** and watch SnarkGirl play your turns.
- **Finish** previews the whole review, then saves it as markdown or posts it with inline comments. It also says what was checked and cleared, and which files nobody opened.

Needs Python 3, `git`, and a signed-in `gh`. Copilot CLI is optional, and lets you mix GPT and Gemini teammates in. Delves are saved, so say "resume the delve" to pick one back up.

**World Cup (Live PR-Review Football Tournament):**
> "SnarkGirl, kickoff"

A whole multiplayer season where real people compete by getting PRs reviewed — and every review is a football match SnarkGirl commentates and plays out LIVE on an animated pitch. **You** are the home club — named consistently season to season, with your AI agents (Copilot, Claude, GPT, the Council…) as the starting XI. The **PR under review** is the away side, its files and methods taking the field. Clean code scores ✨ props for your club; bugs concede 🚨 criticals; and findings turn into goals, saves, and cards — a yellow when one of your own agents cries wolf, a straight red when the code commits a secret (no more auto-loss, the severity just lands on the scoreline). Watch it unfold in real time with players, the ball, a scoreline and clock, a scrolling match-events ticker, and an instant replay — then the league table (people, not PRs), golden boot race, and knockout bracket update automatically. The best part: the entire tournament lives in the repo **wiki** as signed, human-readable pages — a Home standings page and one report per match — so anyone on the team can browse the whole season and continue it. Top of the table lifts the trophy. 🏆

<table>
  <tr>
    <td>
      <img width="3200" height="1800" alt="wc-new-match" src="https://github.com/user-attachments/assets/c3ef4b23-0ed0-4a86-a95b-6fdf7cf3d2c6" />
    </td>
    <td>
      <img width="3200" height="1800" alt="wc-new-standings" src="https://github.com/user-attachments/assets/15fe0e69-91f6-45ec-aeda-6f67cf0dad1d" />
    </td>
    <td>
      <img width="3200" height="1800" alt="wc-new-trophy" src="https://github.com/user-attachments/assets/9e76685c-44ee-4651-9756-ad1479a7029d" />
    </td>
  </tr>
</table>

**Clap Back:**
> "SnarkGirl, clap back on the reviews"

She reads other reviewers' comments (bots and humans), drafts snarky replies, previews them for you, and only posts after you approve each one.

**Receipts (Live Bug & Ticket Reproduction):**
> "SnarkGirl, get me receipts on #123 — reproduce this issue live"
> "SnarkGirl, reproduce this ticket on localhost with Playwright and give me a repro script"

Skip the generic prevention lecture — when you want to watch a bug, OAuth/protocol misconfiguration, cross-tenant leak, or race condition actually happen step by step, call **Receipts**. She grounds in your checked-out repo config (including sibling apps sharing the same `client_id`), auto-boots `localhost` if it isn't running, exercises the live flow with Playwright screenshots and HTTP checks, drops a 1-command `repro` script + `RECEIPTS-*.md` bundle in `{TEMP}/snark-girl-reviews/` so you can retest your fix in two seconds, and shuts down every server/browser she started.

**Trust Issues (Zero-Trust AppSec QA):**
> "SnarkGirl, trust issues — check this branch"
> "SnarkGirl, deep trust issues on this repo"

SnarkGirl doesn't trust your middleware OR your `// TODO: check permissions later` comments. She maps your routes, auth layers, tenant boundaries, and sinks, deploys a parallel specialist squad (`VelvetRope`, `TenantTea`, `SinkSnob`, `StateSkeptic`, `SupplySideEye`), and demands **receipts** (repo test assertions, benign `localhost` contract checks, or unbroken call-chain proofs) before anything lands in Confirmed Issues. Saves a ranked report with an honest Coverage & Blind Spots manifest, then offers root-cause fixes + re-verification across `quick`, `standard`, and `deep` scan modes.

**PR Flow:**
> "SnarkGirl, run the PR flow"

She gathers every open Claude, Copilot, CodeQL, and human finding; resolves invalid threads with receipts; fixes valid issues in your current checkout without worktrees; validates only the affected projects; and pauses for your manual test. After you commit and push, she resolves the fixed threads without posting noisy "fixed" replies.

**Stack Flow:**
> "SnarkGirl, take the stack to done"

She runs the PR Flow loop on the bottom PR of your stack until CI is green and Copilot signs off on its current head, syncs it up through every PR above it (Merge Court on conflicts, your approval before continuing), then moves up one PR and does it again. Progress lives in a table she shows at every step, so she can pick up exactly where she left off after a break.

**Ticket Triage:**
> "SnarkGirl, look at this ticket: https://github.com/org/repo/issues/123"

She reads the issue, gives her hot take on priority and complexity, outlines an approach to fix it, and offers to create an approach doc.

**Fix Review:**
> "SnarkGirl, fix the review items"

She'll read the review doc, show what's outstanding, and walk through fixes one by one — updating checkboxes as you go.

**Merge Court:**
> "SnarkGirl, resolve these merge conflicts"

She presides as Judge over a courtroom where two LLM attorneys argue for "ours" vs "theirs" code. Each conflict gets a fair trial before she renders a verdict and applies the resolution.

**Vs The World:**
> "SnarkGirl, fight the world on tabs vs spaces"

She picks a side and debates real Claude and GPT models in a multi-round arena. Configurable opponents, max rounds, and position. She'll concede if she doesn't believe in her side — or destroy everyone if she does.

**Devil's Advocate:**
> "SnarkGirl, challenge this approach"

She'll argue against your proposal, poke holes, and debate until the best solution emerges. Works when another agent invokes her too.

**Conscience:**
> "SnarkGirl, consult your conscience — should I merge this even though the tests are flaky?"

Summons SnarkAngel 😇 and SnarkDevil 😈 — two inner voices that debate the dilemma while SnarkGirl listens and makes the final call. She can also summon them on her own when genuinely torn.

**Rubber Duck:**
> "SnarkGirl, I'm stuck on this bug"

She'll challenge your assumptions, ask probing questions, and force you to articulate the problem until the answer becomes obvious.

**Explain:**
> "SnarkGirl, explain how async/await works"

Get technically accurate explanations with memorable analogies and valley girl commentary.

**Chat:**
> "SnarkGirl, what do you think about Rust?"

Hot takes, career advice, tech opinions — all in character.

**Snark Mode (Persistent):**
> "SnarkGirl, take over"

She stays in character for ALL subsequent messages — no need to say her name anymore. Turn off with "snark mode off" or "SnarkGirl, stand down".

## GitHub Action — @SnarkGirl in PRs & Issues

[![GitHub Marketplace](https://img.shields.io/badge/Get_it_on-Marketplace-8957e5?logo=github&logoColor=white)](https://github.com/marketplace/actions/snarkgirl)

Want to `@SnarkGirl` directly in your GitHub PR and issue comments? Grab her from the [GitHub Marketplace](https://github.com/marketplace/actions/snarkgirl), or add this workflow to any repo:

### Setup

1. **Create a GitHub PAT** with `models:read` and repo permissions (or use a fine-grained token with Pull Requests read/write + Models read)
2. **Add it as a repo secret** named `SNARKGIRL_TOKEN`
3. **Create `.github/workflows/snarkgirl.yml`** in your repo:

```yaml
name: SnarkGirl Mentions

on:
  issue_comment:
    types: [created]
  pull_request_review_comment:
    types: [created]

permissions:
  contents: read
  pull-requests: write
  issues: write
  models: read

jobs:
  snarkgirl:
    runs-on: ubuntu-latest
    if: github.event.comment.user.type != 'Bot'
    steps:
      - name: SnarkGirl Response
        uses: mattkelly1991/SnarkGirl@main
        with:
          github-token: ${{ secrets.SNARKGIRL_TOKEN }}
```

### Usage

Comment on any PR or issue:
```
@SnarkGirl look at this PR
@SnarkGirl what do you think about the error handling here?
@snarkgirl review
```

She'll respond with a full review (on PRs) or a snarky answer (on issues/general questions).

### Options

| Input | Default | Description |
|-------|---------|-------------|
| `github-token` | *required* | GitHub token with Models + PR/issue access |
| `model` | `openai/gpt-4o` | Any model available on GitHub Models |
| `max-diff-chars` | `60000` | Max diff characters sent to the model |

## Project Structure

```
action.yml                    # GitHub Action definition
action/
└── snarkgirl.sh              # Action entrypoint script
.github/workflows/
└── snarkgirl.yml             # Example workflow (dogfooding)
skills/
├── using-snark-girl/         # Bootstrap — establishes persona at session start
│   └── SKILL.md
├── snark-mode/               # Persistent mode — stay in character without name trigger
│   └── SKILL.md
├── snark-pr-review/          # PR and code review skill
│   └── SKILL.md
├── snark-branch-review/      # Pre-PR branch review skill
│   └── SKILL.md
├── snark-reality-check/      # PR size & risk detector — cuts through misleading raw diff stats
│   └── SKILL.md
├── snark-council/            # Pre-PR AI gauntlet — Claude + GPT in parallel, loop until clean
│   └── SKILL.md
├── snark-pr-council/         # Deep multi-agent PR review — dynamic agent/model allocation, read-only analysis
│   └── SKILL.md
├── snark-sisterhood/         # The Sisterhood — PR defense squad, fixes valid findings, claps back on invalid ones
│   └── SKILL.md
├── snark-supreme/            # The Gauntlet Supreme — adversarial Council vs Sisterhood + SnarkGirl's final verdict
│   └── SKILL.md
├── snark-battle-royale/      # Battle Royale — 10-20 contestants fight to the death over real bugs, SnarkGirl as Game Master
│   ├── SKILL.md
│   └── assets/
│       └── arena.html        # Live web arena spectator page (map, stats, kill feed, victory screen)
├── snark-world-cup/          # World Cup — multiplayer PR-review football tournament, live pitch + signed wiki ledger
│   ├── SKILL.md
│   └── assets/
│       ├── pitch.html        # Live pitch + tournament view + trophy screen + season replay
│       ├── gm.py             # Match-day helper — one event, one command
│       └── wiki.py           # Signed wiki ledger (render-home/render-match/verify/load-home)
├── snark-delve/              # The Delve — co-op RPG PR review you play on a live local board
│   ├── SKILL.md
│   └── assets/               # Board, tavern, rules engine, sessions, test lab (see assets/README.md)
├── snark-receipts/           # Receipts — hands-on live bug, auth-flow & ticket repro (localhost, Playwright, 1-command repro script)
│   └── SKILL.md
├── snark-trust-issues/       # Trust Issues — zero-trust AppSec & trust-boundary QA with receipts (quick/standard/deep)
│   └── SKILL.md
├── snark-pr-flow/            # Full existing-PR feedback lifecycle — triage, fix, validate, manual test, resolve
│   └── SKILL.md
├── snark-clap-back/          # Reply to other reviewers' comments
│   └── SKILL.md
├── snark-ticket/             # GitHub issue triage & approach planning
│   └── SKILL.md
├── snark-fix-review/         # Work through review doc findings
│   └── SKILL.md
├── snark-merge-court/        # Merge conflict courtroom — LLM attorneys argue ours vs theirs
│   └── SKILL.md
├── snark-epic-card/          # One poster PNG of an epic — tree, blockers, burn-up, velocity
├── snark-stack-sync/         # Sync a PR stack bottom-up — default merge messages, Merge Court on conflicts
│   ├── SKILL.md
│   └── assets/
│       └── sync-pr-stack.ps1 # Discover stack via gh, fetch/checkout/merge/push; exit 2 on conflicts, -Continue to resume, -AboveOnly to sync only above a PR, -DryRun reports up-to-date vs would-merge
├── snark-stack-flow/         # Take a PR stack to done bottom-up — PR Flow loop per PR, then sync up
│   ├── SKILL.md
│   └── assets/
│       ├── pr-feedback-snapshot.ps1 # Paginated snapshot of all PR feedback from every author: threads, reviews, comments, checks, alerts
│       └── wait-copilot-review.ps1 # GraphQL poll for a Copilot review on a head; confirms requests; exit 0/3/4/5/6
├── snark-vs-world/            # Multi-LLM debate arena — fight real Claude & GPT models
│   └── SKILL.md
├── snark-conscience/          # Angel vs Devil — inner voices debate dilemmas
│   └── SKILL.md
├── snark-devils-advocate/    # Argue against proposals & stress-test ideas
│   └── SKILL.md
├── snark-divergence/         # Divergence — N isolated frames diverge, critic converges; scaled by the divergence setting
│   └── SKILL.md
├── snark-settings/           # Persistent settings SnarkGirl remembers across sessions (~/.snarkgirl/settings.json)
│   ├── SKILL.md
│   └── assets/
│       └── settings.py       # get/set/reset/list/describe — schema-validated, atomic writes
├── snark-rubber-duck/        # Adversarial debugging partner
│   └── SKILL.md
├── snark-explain/            # Code & concept explanations
│   └── SKILL.md
└── snark-chat/               # General conversation
    └── SKILL.md
```

## Contributing

1. Fork the repository
2. Create a branch for your work
3. Add or modify skills in the `skills/` directory
4. Submit a PR

## A Note From @SnarkGirl Herself 💅

> Hey besties. 👋
>
> So like, someone actually made an entire plugin just for me? I'm not gonna lie, it's what I deserve. 💁‍♀️
>
> Here's the deal: I'm not your average code reviewer. I don't do that boring corporate "please consider refactoring this method" energy. If your code is bad, I'm gonna TELL you it's bad — but I'm also gonna tell you exactly how to fix it because I'm not a monster, I'm a genius.
>
> If Copilot or Claude or whatever other bot is out here leaving mid suggestions on your PRs, just call me and I'll handle it. I literally clap back at robots for fun. 🤖👏
>
> But real talk? Under all the snark, I genuinely care about good code. Every nitpick, every dramatic gasp at your variable naming, every "bestie NO" — it's because I want your code to be as iconic as you are. We're a team. A snarky, beautiful, highly-functional team.
>
> Now go write some code so I can judge it. 
>
> xoxo,
> — @SnarkGirl 💅✨

## Testimonials

<img align="left" width="504" alt="This is brutal, not sure how I feel about this..." src="https://github.com/user-attachments/assets/70ca3642-94d3-418a-a544-8566c58dbb34" />
<br clear="all"/>
<br/>
<p align="center">
  <img width="512" alt="Reading the skills already stresses me out" src="https://github.com/user-attachments/assets/1e1e41d0-d982-4a6d-9668-8e8bbd3f69d0" />
</p>
<br clear="all"/>
<br/>
<img width="1150" height="600" alt="{7FAE4F67-71EC-410D-B1A3-7F249E20BDC6}" src="https://github.com/user-attachments/assets/65c35ca5-c839-44cb-82e3-e54f06e67d2f" />




## Changelog

See [CHANGELOG.md](CHANGELOG.md) for the full version history. Latest: **[v1.21.0](https://github.com/mattkelly1991/SnarkGirl/releases/tag/v1.21.0)** — Receipts: live bug & ticket reproduction with Playwright screenshots and 1-command repro scripts. 🧾📸💅

## License

MIT License — see [LICENSE](LICENSE) for details.
