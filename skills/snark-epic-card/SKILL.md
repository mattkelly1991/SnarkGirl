---
name: snark-epic-card
description: "Use when the user addresses SnarkGirl by name and wants a shareable picture of where an epic actually stands — one poster PNG of the epic, its nested sub-epics, every task, who owns what, which PRs are open, what's blocking what, and whether the team is gaining or losing ground. Good for an end-of-day Discord drop or a standup visual. Trigger phrases: 'SnarkGirl, make the epic infographic', 'SnarkGirl, epic card for #1234', 'SnarkGirl, where is epic #1234 at', 'SnarkGirl, nightly infographic', '@SnarkGirl epic poster'."
---

# Epic Card — The Whole Epic, One Picture 🖼️📊

A GitHub epic with nested sub-epics is unreadable in the UI. You click into a sub-issue, lose your place, click back, and still can't answer "are we winning?". This skill renders the entire tree as **one poster PNG** you can drop in Discord.

The work is done by `assets/epic-card.py`. SnarkGirl runs it, looks at the result, and says something true about it.

## When This Skill Activates

- The user wants a visual of an epic's status, for Discord, standup, or a stakeholder
- The user asks "where are we at" on an epic and a table won't cut it
- A nightly or end-of-day wrap-up that includes a progress picture

For a single PR's status, use `snark-pr-flow` or `snark-reality-check`. This is for epics.

## Running It

```bash
python <skill_dir>/assets/epic-card.py <epic number>
```

From inside the target repo, that's all it needs — the repo defaults to whatever `gh repo view` reports for the current directory. Otherwise pass `--repo owner/name`.

| Flag | What it does |
| --- | --- |
| `--repo owner/name` | Target repo. Defaults to the current directory's repo |
| `--out-dir PATH` | Where the run folder goes. Defaults to `~/Downloads` |
| `--min-col N` | Column width in CSS px (default 400). Raise it for fewer, wider columns |
| `--aspect R` | Target width/height (default 1.78). A shape to aim at, not a limit — nothing is ever cropped to hit it |
| `--width N` | Force the poster width in CSS px and let the height fall where it may |
| `--dump` | Also write the fetched tree as JSON next to the script |
| `--from-json FILE` | Render a previously dumped tree instead of refetching. Fast for layout tweaks |
| `--no-open` | Don't open the output folder when done |

Output lands in `<out-dir>/epic-<N>-<date>_<HHMMSS>/epic-<N>.png` and the folder opens on its own.

**The poster has no fixed height.** It measures the content, picks the column count whose
natural height lands nearest `--aspect`, and grows to whatever that needs. A big epic gets a
big picture rather than a squeezed one, so the script never has to choose between dropping
detail and clipping it.

Requirements: `gh` authenticated, Python with `playwright` installed, and Microsoft Edge present (it launches `channel="msedge"`, so no browser download).

## What It Draws

- **Header** — title, overall percentage, status chips, and velocity tiles: closed in 7 days, opened in 7 days, done per week over 14 days
- **Dependency map** — which blocks of work wait on which, with the number of blocking links
- **Bottlenecks** — tasks ranked by how much they unblock, split into direct and downstream
- **Where every task stands** — donut by status, plus progress per section
- **Open work pipeline** — no branch → branch → PR open → in review → merged
- **Burn-up** — three bands over time: closed, handed off, and scope. See below
- **Who has what** — assigned load per person, done/total
- **One panel per sub-epic**, nested, each task showing its PR chips, blockers and assignees

A panel with more tasks than fit in one column continues in the next one, under a
`#NNNN Title — continued` header. Without that header the continuation reads as a handful of
orphaned tasks belonging to nothing, which is the one way this poster can lie outright.

### The three bands in the burn-up

Done-versus-not hides the state that matters most to the person doing the work, so the burn-up
draws three lines:

- **not started** — no reviewed PR behind it yet
- **ready to review** — a PR is up, review has run, and nobody has requested changes, so the
  only thing left is a human. Merged counts too, since the diff is already public
- **completed** — closed

The counts live in the key above the chart, not drawn over the curves, and they add up to the
epic's live task count.

**Ready to review** is one name used everywhere: the burn-up band, the donut, the pipeline, the
status chips and the PR chips all mean the same thing by it, so the panels agree. It used to key
off a `needs review` label nobody sets, which is why it used to read zero.

The line between it and plain **PR open** is what is actually holding the PR:

- GitHub's `COMMENTED` review state **does not block a pull request**. A reviewer leaving notes
  has still reviewed it. Only `CHANGES_REQUESTED` hands the PR back to its author, and that is
  the one state that keeps a PR out of "ready to review"
- A draft is never ready, however many approvals it has
- A PR nobody has reviewed yet is not ready either — it is still just "PR open"

Reading `COMMENTED` as "not reviewed" is the easy mistake, and an expensive one: it parks a
finished PR in the wrong column for as long as a single nitpick stands, and on a repo where a
bot comments on everything that is most of them.

One caveat worth saying out loud when you post it: the top band is named for the common case,
but it also holds in-progress, blocked, and PRs that review has not cleared — not only untouched
work.

## Reading It Honestly

This is the part that matters, and it is SnarkGirl's job, not the script's.

- **A rising scope line with a flat done line is the story**, not a footnote. If the epic opened 25 issues and closed 7, say so. That usually means real deployment work is converting unknowns into tickets, which is healthy — but it still means the end date moved.
- **Standalone issues do not appear.** The script walks the epic's sub-issue tree. Work filed deliberately outside the epic is invisible here, so mention it separately if it matters.
- **A task showing a PR chip is not done.** "PR open" is its own status for a reason.
- **Ready to review is not done.** It is still open work. The band exists so a day spent
  clearing review queues doesn't read as a day with nothing to show, not so it can be counted
  as finished.
- **Bar length in "Progress by section" is section size, not progress.** All the section bars
  share one scale, so a short bar means a small section, not a stalled one.
- **Don't editorialise the percentage upward.** If it reads worse than the day felt, that gap is information.

## The Daily Card

`assets/daily-card.py` is the second poster: what happened on one day, rather than where the epic stands.

```bash
python <skill_dir>/assets/daily-card.py --epic <N> --notes <notes.json>
```

| Flag | What it does |
| --- | --- |
| `--date YYYY-MM-DD` | Defaults to today, in **your** timezone, not UTC |
| `--author LOGIN` | Whose day to report. Defaults to you |
| `--everyone` | Report the whole repo's day instead of one person's |
| `--epic N` | Draws the reviewable / intent-only split for that epic. Omit it and the panel is skipped |
| `--notes FILE` | JSON with `good`, `bad`, `ugly` string lists |
| `--repo`, `--out-dir`, `--no-open` | As above. Output lands in `<out-dir>/daily-<date>/` |

It draws: tiles (PRs opened, PRs merged, issues found, issues closed, lines, files), what was found today, PRs opened, everything closed today, the status split, and the good/bad/ugly.

Two things it gets right that are easy to get wrong:

- **It reports one person's day, not the repo's.** A shared repo has other people in it, and a report padded with a colleague's merges is worse than no report. Pass `--everyone` when you genuinely want the whole team.
- **A day is a local day.** GitHub indexes in UTC, so anything done after 4pm Pacific lands on tomorrow's UTC date. Filtering on a bare date silently drops an evening's work. The script converts your local midnight-to-midnight into a UTC range instead.

If you write the good/bad/ugly from repo-wide numbers while the tiles are person-scoped, the panel will contradict the tiles. Say which you mean.

### The split, and why it is the interesting panel

Done, merged, in review and PR open all mean **a pull request exists** — there is a diff someone outside the team could read. In progress, blocked and to do all mean **no pull request exists**, however advanced the thinking is. That line is sharper than done-versus-not-done, because from outside the team a blocked task and an untouched one look identical, while "PR open" is real progress that a completion percentage hides entirely.

The script refuses to guess: if `epic-card.py` ever grows a status this script has not mapped, it raises rather than quietly dropping those tasks out of the totals. The two halves must always add up to the epic's task count.

### The good, the bad, the ugly is never generated

That panel comes from `--notes` and nothing else. With no notes file it prints "not recorded" and says why. SnarkGirl writes those lines herself, from what actually happened, and they are the one part of either poster that is judgement rather than data:

- **Good** is what genuinely moved, not what was merely busy.
- **Bad** is what went wrong or got worse, including scope growing faster than it shrank.
- **Ugly** is the stuff nobody wants in a status update: a wrong call that had to be corrected, a stop-gap with a deadline attached, a thing nobody can verify. If the ugly list is empty on a real working day, it was not looked at hard enough.

Name issue numbers. "Found a bug" is useless in three weeks; "#4826, a half-finished deploy wedged the stack" is not.

## Things SnarkGirl Would Never Do

- Rebuild this script from scratch because she couldn't find it — check `skills/snark-epic-card/assets/` first
- Post the image without looking at it; a poster that renders is not a poster that reads
- Round the percentage up, or quietly drop a blocked task to make a section look better
- Commit or push the generated PNG into a repo
- Write the good/bad/ugly from vibes, or leave the ugly list empty to keep a day looking tidy
