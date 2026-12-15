"""Render a day's work on a repo as one poster PNG: what shipped, what was found,
and the split between work that has something reviewable and work that is still intent.

The objective half (issues, PRs, commits) is fetched from GitHub. The judgement half
(the good, the bad, the ugly) is never invented: it comes from a notes file, or the
panel says so.
"""
import argparse
import datetime as dt
import html
import json
import os
import pathlib
import subprocess

HERE = pathlib.Path(__file__).resolve().parent


def _downloads():
    """The real Downloads folder, which is not always under the home directory."""
    if os.name == "nt":
        try:
            import winreg
            k = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, k) as h:
                v = winreg.QueryValueEx(h, "{374DE290-123F-4565-9164-39C4925E467B}")[0]
            return pathlib.Path(os.path.expandvars(v))
        except Exception:
            pass
    return pathlib.Path.home() / "Downloads"


DOWNLOADS = _downloads()


def gh(args):
    r = subprocess.run(["gh"] + args, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise SystemExit("gh failed: " + " ".join(args[:4]) + "\n" + (r.stderr or "")[:400])
    return r.stdout


def local_day_range(day):
    """A local calendar day as a UTC range. GitHub indexes in UTC, so an evening's
    work lands on tomorrow's UTC date and a plain --created <day> misses it."""
    d = dt.date.fromisoformat(day)
    start = dt.datetime.combine(d, dt.time.min).astimezone()
    end = start + dt.timedelta(days=1)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    return "%s..%s" % (start.astimezone(dt.timezone.utc).strftime(fmt),
                       end.astimezone(dt.timezone.utc).strftime(fmt))


def search(repo, qualifier, rng, author=None):
    args = ["search", "issues", "--repo", repo, qualifier, rng, "--limit", "100",
            "--json", "number,title,isPullRequest,state,url,labels,author"]
    if author:
        args += ["--author", author]
    return json.loads(gh(args) or "[]")


def search_prs(repo, qualifier, rng, author=None):
    args = ["search", "prs", "--repo", repo, qualifier, rng, "--limit", "100",
            "--json", "number,title,state,url,labels,author"]
    if author:
        args += ["--author", author]
    return json.loads(gh(args) or "[]")


def pr_detail(repo, numbers):
    rows = {}
    for n in numbers:
        try:
            d = json.loads(gh(["pr", "view", str(n), "-R", repo, "--json",
                               "number,title,state,isDraft,additions,deletions,changedFiles,mergedAt,baseRefName,labels"]))
            rows[n] = d
        except SystemExit:
            pass
    return rows


# A task has something reviewable the moment a PR exists for it.
REVIEWABLE = ("done", "merged", "review", "pr")
INTENT = ("progress", "blocked", "todo")
IGNORED = ("dropped",)


def classify_counts(repo, epic):
    """Reuse epic-card's tree if an epic is given, else skip the split panel."""
    if not epic:
        return None
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("epic_card", HERE / "epic-card.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        root, _ = mod.build(repo, epic)
        leaves = mod.stats(root)[2]
        counts = {}
        for l in leaves:
            counts[l["status"]] = counts.get(l["status"], 0) + 1
        return counts
    except Exception as e:
        print("skipping the status split: " + str(e)[:160])
        return None


CSS = """*{box-sizing:border-box;margin:0;padding:0}
body{width:1180px;background:#0b1020;background-image:radial-gradient(900px 320px at 8% -6%,#1b2a55 0%,transparent 60%),radial-gradient(760px 300px at 108% 6%,#2a1b4d 0%,transparent 55%);font-family:'Segoe UI','Segoe UI Emoji',sans-serif;color:#e6edf3;padding:20px}
.top{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:1px solid #22304f;padding-bottom:14px;margin-bottom:16px}
h1{font-size:27px;font-weight:650;line-height:1.1}
.sub{font-size:12px;color:#8b949e;margin-top:5px}
.tiles{display:flex;gap:9px}
.tile{background:#0e1628;border:1px solid #1d2947;border-radius:9px;padding:9px 14px;text-align:center;min-width:92px}
.tile b{display:block;font-size:21px;font-weight:700}
.tile span{font-size:10.5px;color:#8b949e}
.cols{display:flex;gap:14px;align-items:flex-start}
.col{flex:1;display:flex;flex-direction:column;gap:12px}
.card{background:#0e1628;border:1px solid #1d2947;border-radius:9px;padding:11px 13px}
.ct{font-size:12px;font-weight:650;letter-spacing:.4px;text-transform:uppercase;color:#8b949e;margin-bottom:9px}
.row{display:flex;gap:7px;align-items:flex-start;padding:4px 0;font-size:12.5px;line-height:1.35;border-top:1px solid #121b30}
.row:first-of-type{border-top:none}
.n{color:#6e7681;font-size:11px;flex:none;min-width:40px}
.t{flex:1}
.tag{font-size:9.5px;padding:1px 5px;border-radius:7px;border:1px solid;flex:none}
.open{color:#58a6ff;border-color:#1f3b63}.merged{color:#bc8cff;border-color:#3d2a63}
.closed{color:#6e7681;border-color:#2a3550}.draft{color:#8b949e;border-color:#2a3550}
.split{display:flex;gap:10px;margin-top:4px}
.half{flex:1;border-radius:8px;padding:10px 11px}
.hA{background:#0d1b2a;border:1px solid #1f4d3a}
.hB{background:#1a1324;border:1px solid #4d2a3a}
.hh{font-size:11.5px;font-weight:650;margin-bottom:2px}
.hs{font-size:10.5px;color:#8b949e;margin-bottom:8px;line-height:1.4}
.big{font-size:28px;font-weight:700;line-height:1}
.lg{font-size:11px;color:#8b949e;margin-left:6px}
.sbar{height:9px;border-radius:5px;overflow:hidden;display:flex;margin:9px 0 7px}
.sbar i{display:block;height:100%}
.leg{display:flex;flex-wrap:wrap;gap:5px}
.chip{font-size:10px;background:#111a30;border:1px solid #22304f;border-radius:9px;padding:1px 6px}
.gbu .row{border-top:1px solid #121b30}
.gbu .lbl{font-weight:650;flex:none;min-width:52px}
.good{color:#3fb950}.bad{color:#d29922}.ugly{color:#ff7b72}
.empty{font-size:11.5px;color:#6e7681;font-style:italic;line-height:1.5}
.ft{border-top:1px solid #22304f;margin-top:14px;padding-top:10px;font-size:10.5px;color:#6e7681}
"""


def rows(items, kind):
    if not items:
        return '<div class="empty">nothing</div>'
    out = []
    for i in items[:14]:
        st = i.get("state", "").lower()
        tag = '<span class="tag %s">%s</span>' % (st, st) if kind == "pr" else ""
        out.append('<div class="row"><span class="n">#%s</span><span class="t">%s</span>%s</div>'
                   % (i["number"], html.escape(i["title"][:96]), tag))
    if len(items) > 14:
        out.append('<div class="row"><span class="n"></span><span class="t empty">+%d more</span></div>' % (len(items) - 14))
    return "".join(out)


def main():
    ap = argparse.ArgumentParser(description="Render a day's work as one poster PNG.")
    ap.add_argument("--repo", default=None, help="owner/name; defaults to the current directory's repo")
    ap.add_argument("--date", default=None, help="YYYY-MM-DD, defaults to today")
    ap.add_argument("--epic", type=int, default=None, help="epic number, to draw the reviewable/intent split")
    ap.add_argument("--notes", default=None, help="JSON with good/bad/ugly lists; omitted means the panel says so")
    ap.add_argument("--author", default=None, help="GitHub login to report on; defaults to you")
    ap.add_argument("--everyone", action="store_true", help="report the whole repo's day, not just one person's")
    ap.add_argument("--out-dir", default=str(DOWNLOADS))
    ap.add_argument("--no-open", action="store_true")
    a = ap.parse_args()

    if not a.repo:
        a.repo = subprocess.run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"],
                                capture_output=True, text=True).stdout.strip()
        if not a.repo:
            raise SystemExit("no --repo given and the current directory is not a GitHub repo")
    day = a.date or dt.date.today().isoformat()

    author = None if a.everyone else (a.author or subprocess.run(
        ["gh", "api", "user", "-q", ".login"], capture_output=True, text=True).stdout.strip() or None)
    rng = local_day_range(day)
    issues_new = search(a.repo, "--created", rng, author)
    issues_closed = search(a.repo, "--closed", rng, author)
    prs_new = search_prs(a.repo, "--created", rng, author)
    prs_closed = search_prs(a.repo, "--closed", rng, author)

    det = pr_detail(a.repo, [p["number"] for p in prs_new + prs_closed])
    churn = sum((det[n]["additions"] + det[n]["deletions"]) for n in det)
    files = sum(det[n]["changedFiles"] for n in det)
    merged = [p for p in prs_closed if det.get(p["number"], {}).get("mergedAt")]

    counts = classify_counts(a.repo, a.epic)
    split = ""
    if counts:
        rev = sum(counts.get(k, 0) for k in REVIEWABLE)
        ite = sum(counts.get(k, 0) for k in INTENT)
        tot = rev + ite or 1
        names = {"done": "done", "merged": "merged", "review": "ready to review", "pr": "PR open",
                 "progress": "in progress", "blocked": "blocked", "todo": "to do"}
        cols = {"done": "#2ea043", "merged": "#8957e5", "review": "#d29922", "pr": "#1f6feb",
                "progress": "#58a6ff", "blocked": "#da3633", "todo": "#6e7681"}
        missed = [k for k in counts if k not in REVIEWABLE + INTENT + IGNORED]
        if missed:
            raise SystemExit("unmapped statuses from epic-card: " + ", ".join(missed))
        bar = "".join('<i style="width:%.2f%%;background:%s"></i>' % (counts[k] * 100.0 / tot, cols[k])
                      for k in list(REVIEWABLE) + list(INTENT) if counts.get(k))
        def leg(keys):
            return "".join('<span class="chip" style="color:%s">%s %d</span>' % (cols[k], names[k], counts[k])
                           for k in keys if counts.get(k))
        split = ('<div class="card"><div class="ct">Is there anything to look at yet?</div>'
                 '<div class="sbar">%s</div><div class="split">'
                 '<div class="half hA"><div class="hh" style="color:#3fb950">Reviewable</div>'
                 '<div class="hs">A pull request exists. Someone outside the team could read it.</div>'
                 '<div><span class="big" style="color:#3fb950">%d</span><span class="lg">of %d</span></div>'
                 '<div class="leg" style="margin-top:8px">%s</div></div>'
                 '<div class="half hB"><div class="hh" style="color:#ff7b72">Intent only</div>'
                 '<div class="hs">No pull request yet. Blocked and to&nbsp;do look identical from outside.</div>'
                 '<div><span class="big" style="color:#ff7b72">%d</span><span class="lg">of %d</span></div>'
                 '<div class="leg" style="margin-top:8px">%s</div></div></div></div>'
                 % (bar, rev, tot, leg(REVIEWABLE), ite, tot, leg(INTENT)))

    notes = {}
    if a.notes:
        notes = json.loads(pathlib.Path(a.notes).read_text(encoding="utf-8"))
    def gbu(key, cls, label):
        items = notes.get(key) or []
        if not items:
            return '<div class="row"><span class="lbl %s">%s</span><span class="t empty">not recorded</span></div>' % (cls, label)
        return "".join('<div class="row"><span class="lbl %s">%s</span><span class="t">%s</span></div>'
                       % (cls, label if n == 0 else "", html.escape(x)) for n, x in enumerate(items))

    gbu_card = ('<div class="card gbu"><div class="ct">The good, the bad, the ugly</div>%s%s%s</div>'
                % (gbu("good", "good", "Good"), gbu("bad", "bad", "Bad"), gbu("ugly", "ugly", "Ugly")))
    if not notes:
        gbu_card += ('<div class="card"><div class="empty">No notes file was given, so this panel is empty rather than guessed. '
                     'Pass <b>--notes</b> with good / bad / ugly lists.</div></div>')

    tiles = [("#58a6ff", len(prs_new), "PRs opened"), ("#bc8cff", len(merged), "PRs merged"),
             ("#f0883e", len(issues_new), "found"), ("#3fb950", len(issues_closed), "issues closed"),
             ("#8b949e", churn, "lines"), ("#8b949e", files, "files")]
    tile_html = "".join('<div class="tile"><b style="color:%s">%s</b><span>%s</span></div>' % t for t in tiles)

    doc = ("<!doctype html><html><head><meta charset='utf-8'><style>" + CSS + "</style></head><body>"
           "<div class='top'><div><h1>What happened today</h1><div class='sub'>%s &middot; %s &middot; %s</div></div>"
           "<div class='tiles'>%s</div></div><div class='cols'>"
           "<div class='col'><div class='card'><div class='ct'>Found today</div>%s</div>%s</div>"
           "<div class='col'><div class='card'><div class='ct'>Pull requests opened</div>%s</div>"
           "<div class='card'><div class='ct'>Closed today</div>%s</div></div>"
           "<div class='col'>%s</div></div>"
           "<div class='ft'>generated %s &middot; %s &middot; counts are from GitHub; the good/bad/ugly is written by hand</div>"
           "</body></html>"
           % (html.escape(a.repo), day, ("everyone" if not author else html.escape(author)), tile_html,
              rows(issues_new, "issue"), split or "",
              rows(prs_new, "pr"), rows(issues_closed + prs_closed, "pr"),
              gbu_card, dt.datetime.now().strftime("%Y-%m-%d %H:%M"), html.escape(a.repo)))

    run_dir = pathlib.Path(a.out_dir) / ("daily-%s" % day)
    run_dir.mkdir(parents=True, exist_ok=True)
    tmp = HERE / "daily-render.html"
    tmp.write_text(doc, encoding="utf-8")
    out = run_dir / ("daily-%s.png" % day)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        pg = b.new_page(viewport={"width": 1180, "height": 900}, device_scale_factor=2)
        pg.goto(tmp.as_uri())
        pg.wait_for_load_state("networkidle")
        pg.wait_for_timeout(500)
        h = pg.evaluate("document.body.scrollHeight")
        pg.screenshot(path=str(out), full_page=True)
        b.close()
    tmp.unlink(missing_ok=True)
    print(out)
    print("%s: %d found, %d PRs opened, %d merged, %d closed; poster %dpx tall"
          % (day, len(issues_new), len(prs_new), len(merged), len(issues_closed + prs_closed), h))
    if not a.no_open:
        os.startfile(run_dir)


if __name__ == "__main__":
    main()
