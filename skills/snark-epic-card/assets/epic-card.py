#!/usr/bin/env python
"""Epic infographic generator.

Usage: python epic-card.py <epic-number> [--repo owner/name] [--out-dir DIR] [--aspect 1.78]

Read-only: talks to GitHub through `gh api graphql` only.
"""
import argparse
import datetime as dt
import html
import json
import math
import os
import pathlib
import re
import subprocess
import sys

GQL_HEADER = "GraphQL-Features: sub_issues,issue_dependencies"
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
PROJECT_NAME = "Team Planning"


class GqlError(Exception):
	pass


def gql(query, **variables):
	body = json.dumps({"query": query, "variables": variables})
	p = subprocess.run(
		["gh", "api", "graphql", "-H", GQL_HEADER, "--input", "-"],
		input=body, capture_output=True, text=True, encoding="utf-8",
	)
	try:
		data = json.loads(p.stdout) if p.stdout.strip() else {}
	except json.JSONDecodeError:
		data = {}
	if p.returncode != 0 or data.get("errors") or "data" not in data:
		raise GqlError(json.dumps(data.get("errors")) if data.get("errors") else (p.stderr or p.stdout))
	return data["data"]


# ---------------------------------------------------------------- queries

PR_FIELDS = """
fragment P on PullRequest {
  number title state isDraft merged mergedAt createdAt url baseRefName headRefName body
  reviewDecision
  repository { nameWithOwner }
  labels(first: 50) { nodes { name } }
  latestReviews(first: 20) { nodes { author { login } state submittedAt } }
  firstReview: reviews(first: 1) { nodes { submittedAt } }
}
"""

BLOCKED_FIELDS = "blockedBy(first: 50) { pageInfo { hasNextPage endCursor } nodes { number state repository { nameWithOwner } } }"


def issue_fragment(with_blocked):
	return PR_FIELDS + """
fragment F on Issue {
  id number title state stateReason url body createdAt closedAt
  repository { nameWithOwner }
  issueType { name }
  assignees(first: 50) { nodes { login name avatarUrl(size: 64) } }
  subIssuesSummary { total completed percentCompleted }
  linkedBranches(first: 50) { nodes { ref { name } } }
  %s
  projectItems(first: 50) { nodes { project { title } fieldValueByName(name: "Status") { ... on ProjectV2ItemFieldSingleSelectValue { name } } } }
  closedByPullRequestsReferences(first: 50, includeClosedPrs: true) { pageInfo { hasNextPage endCursor } nodes { ...P } }
}
""" % (BLOCKED_FIELDS if with_blocked else "")


class Fetcher:
	def __init__(self, repo):
		self.owner, self.name = repo.split("/")
		self.repo = repo
		self.with_blocked = True

	def _q(self, body, **v):
		try:
			return gql(issue_fragment(self.with_blocked) + body, **v)
		except GqlError as e:
			if self.with_blocked and "blockedBy" in str(e):
				print("blockedBy unavailable, falling back to body parsing", file=sys.stderr)
				self.with_blocked = False
				return gql(issue_fragment(False) + body, **v)
			raise

	def root(self, number):
		d = self._q("query($o: String!, $n: String!, $num: Int!) { repository(owner: $o, name: $n) { issue(number: $num) { ...F } } }",
			o=self.owner, n=self.name, num=number)
		issue = d["repository"]["issue"]
		if not issue:
			sys.exit(f"Issue #{number} not found in {self.repo}")
		return self._finish(issue)

	def children(self, node_id):
		out, after = [], None
		while True:
			d = self._q("""query($id: ID!, $after: String) { node(id: $id) { ... on Issue {
				subIssues(first: 100, after: $after) { pageInfo { hasNextPage endCursor } nodes { ...F } } } } }""",
				id=node_id, after=after)
			conn = d["node"]["subIssues"]
			out += [self._finish(n) for n in conn["nodes"]]
			if not conn["pageInfo"]["hasNextPage"]:
				return out
			after = conn["pageInfo"]["endCursor"]

	def _more(self, node_id, conn, selection, after):
		nodes = []
		while after:
			d = gql(PR_FIELDS + """query($id: ID!, $after: String) { node(id: $id) { ... on Issue {
				c: %s(first: 100, after: $after%s) { pageInfo { hasNextPage endCursor } nodes { %s } } } } }"""
				% (conn, ", includeClosedPrs: true" if conn == "closedByPullRequestsReferences" else "", selection),
				id=node_id, after=after)
			c = d["node"]["c"]
			nodes += c["nodes"]
			after = c["pageInfo"]["endCursor"] if c["pageInfo"]["hasNextPage"] else None
		return nodes

	def _finish(self, i):
		if self.with_blocked and "blockedBy" in i:
			b = i["blockedBy"]
			nodes = b["nodes"]
			if b["pageInfo"]["hasNextPage"]:
				nodes += self._more(i["id"], "blockedBy", "number state repository { nameWithOwner }", b["pageInfo"]["endCursor"])
			i["blockers"] = [{"key": f'{n["repository"]["nameWithOwner"]}#{n["number"]}', "number": n["number"], "open": n["state"] == "OPEN"} for n in nodes]
		else:
			i["blockers"] = None
		c = i["closedByPullRequestsReferences"]
		prs = c["nodes"]
		if c["pageInfo"]["hasNextPage"]:
			prs += self._more(i["id"], "closedByPullRequestsReferences", "...P", c["pageInfo"]["endCursor"])
		i["prs"] = {p["number"]: p for p in prs}
		i["key"] = f'{i["repository"]["nameWithOwner"]}#{i["number"]}'
		i["children"] = []
		return i

	def tree(self, number):
		root = self.root(number)
		stack = [root]
		while stack:
			node = stack.pop()
			if node["subIssuesSummary"]["total"] > 0:
				node["children"] = self.children(node["id"])
				stack += node["children"]
		return root

	def issue_states(self, refs):
		"""refs: list of (repo, number) -> {key: open?}"""
		out = {}
		refs = list(dict.fromkeys(refs))
		for start in range(0, len(refs), 50):
			chunk = refs[start:start + 50]
			parts = []
			for k, (repo, n) in enumerate(chunk):
				o, nm = repo.split("/")
				parts.append(f'i{k}: repository(owner: "{o}", name: "{nm}") {{ issueOrPullRequest(number: {n}) {{ ... on Issue {{ state }} ... on PullRequest {{ state }} }} }}')
			d = gql("query { " + "\n".join(parts) + " }")
			for k, (repo, n) in enumerate(chunk):
				node = (d.get(f"i{k}") or {}).get("issueOrPullRequest") or {}
				out[f"{repo}#{n}"] = node.get("state") == "OPEN"
		return out

	def default_branch(self):
		d = gql("query($o: String!, $n: String!) { repository(owner: $o, name: $n) { defaultBranchRef { name } } }", o=self.owner, n=self.name)
		return (d["repository"]["defaultBranchRef"] or {}).get("name")

	def branch_names(self):
		out, after = [], None
		while True:
			d = gql("""query($o: String!, $n: String!, $after: String) { repository(owner: $o, name: $n) {
				refs(refPrefix: "refs/heads/", first: 100, after: $after) { pageInfo { hasNextPage endCursor } nodes { name } } } }""",
				o=self.owner, n=self.name, after=after)
			c = d["repository"]["refs"]
			out += [n["name"] for n in c["nodes"]]
			if not c["pageInfo"]["hasNextPage"]:
				return out
			after = c["pageInfo"]["endCursor"]

	def open_prs(self):
		out, after = [], None
		while True:
			d = gql(PR_FIELDS + """query($o: String!, $n: String!, $after: String) { repository(owner: $o, name: $n) {
				pullRequests(states: OPEN, first: 100, after: $after) { pageInfo { hasNextPage endCursor } nodes { ...P } } } }""",
				o=self.owner, n=self.name, after=after)
			c = d["repository"]["pullRequests"]
			out += c["nodes"]
			if not c["pageInfo"]["hasNextPage"]:
				return out
			after = c["pageInfo"]["endCursor"]

	def search_merged(self, issues):
		"""Merged PRs whose body mentions each issue number. Returns {issue key: [pr, ...]}"""
		results = {i["key"]: [] for i in issues}
		pending = [(i["key"], f'repo:{i["repository"]["nameWithOwner"]} is:pr is:merged {i["number"]} in:body', None) for i in issues]
		while pending:
			batch, pending = pending[:10], pending[10:]
			parts = []
			for k, (_, q, after) in enumerate(batch):
				a = f', after: {json.dumps(after)}' if after else ""
				parts.append(f's{k}: search(type: ISSUE, first: 100, query: {json.dumps(q)}{a}) {{ pageInfo {{ hasNextPage endCursor }} nodes {{ ... on PullRequest {{ ...P }} }} }}')
			d = gql(PR_FIELDS + "query { " + "\n".join(parts) + " }")
			for k, (key, q, _) in enumerate(batch):
				s = d[f"s{k}"]
				results[key] += [n for n in s["nodes"] if n]
				if s["pageInfo"]["hasNextPage"]:
					pending.append((key, q, s["pageInfo"]["endCursor"]))
		return results


# ---------------------------------------------------------------- model

CLOSE_RE = r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b\s*:?\s*(?:{prefix})(\d+)\b"
BLOCKED_RE = re.compile(r"^\W*blocked\s+by\s*:?(.*)$", re.I | re.M)


def closes(pr, issue):
	repo = issue["repository"]["nameWithOwner"]
	same = pr["repository"]["nameWithOwner"] == repo
	alts = [re.escape(f"https://github.com/{repo}/issues/"), re.escape(f"{repo}#")]
	if same:
		alts.append("#")
	rx = re.compile(CLOSE_RE.format(prefix="|".join(alts)), re.I)
	return any(int(m.group(1)) == issue["number"] for m in rx.finditer(pr.get("body") or ""))


def walk(node):
	yield node
	for c in node["children"]:
		yield from walk(c)


def is_epic(i):
	return ((i.get("issueType") or {}).get("name") or "").lower() == "epic"


def is_leaf(i):
	return not i["children"] and i["subIssuesSummary"]["total"] == 0 and not is_epic(i)


def project_status(i):
	items = [n for n in i["projectItems"]["nodes"] if n.get("project")]
	pick = next((n for n in items if n["project"]["title"] == PROJECT_NAME), items[0] if items else None)
	return ((pick or {}).get("fieldValueByName") or {}).get("name")


def has_label(pr, text):
	return any(text.lower() in l["name"].lower() for l in pr["labels"]["nodes"])


def parse_ts(s):
	return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def reviews_of(pr):
	return [r for r in ((pr.get("latestReviews") or {}).get("nodes") or []) if r.get("submittedAt")]


def approved_at(pr):
	"""When this PR was signed off, or None. latestReviews holds one review per
	reviewer, so this is the earliest reviewer still standing behind an approval."""
	times = sorted(parse_ts(r["submittedAt"]) for r in reviews_of(pr) if r["state"] == "APPROVED")
	return times[0] if times else None


def reviewed_at(pr):
	"""When review first happened on this PR, or None if nobody has looked yet."""
	first = ((pr.get("firstReview") or {}).get("nodes") or [None])[0]
	return parse_ts(first["submittedAt"]) if first else None


def cleared_review(pr):
	"""Somebody has reviewed this PR and nobody is holding it, so the only thing
	left is a human saying yes.

	GitHub's COMMENTED review state does NOT block a pull request — a reviewer
	leaving notes has still reviewed it. Only CHANGES_REQUESTED holds a PR, and
	that is what the author has to answer. Treating COMMENTED as "not reviewed"
	parks a finished PR in the wrong column for as long as a nitpick stands.
	"""
	if pr["isDraft"] or pr["reviewDecision"] == "CHANGES_REQUESTED":
		return False
	return (pr["reviewDecision"] == "APPROVED" or reviewed_at(pr) is not None
		or has_label(pr, "needs review"))


def handoff_at(i):
	"""When this task left its author's hands: the earliest moment a pull request
	for it cleared review or was merged. None if that has not happened yet.
	Merged counts because the diff is already public."""
	times = []
	for p in i["prs"].values():
		if not (p["merged"] or p["state"] == "OPEN"):
			continue
		if p["merged"]:
			times.append(parse_ts(p["mergedAt"]))
		if cleared_review(p):
			times.append(reviewed_at(p) or approved_at(p) or parse_ts(p["createdAt"]))
	times = [t for t in times if t]
	return min(times) if times else None


def classify(i):
	ps = (i["projStatus"] or "").lower()
	reason = i["stateReason"]
	if i["state"] == "CLOSED" and reason in ("NOT_PLANNED", "DUPLICATE"):
		return "dropped"
	if (i["state"] == "CLOSED") or ps == "done":
		return "done"
	prs = list(i["prs"].values())
	if any(p["merged"] for p in prs):
		return "merged"
	open_prs = [p for p in prs if p["state"] == "OPEN"]
	if open_prs:
		return "review" if any(cleared_review(p) for p in open_prs) else "pr"
	if any(b["open"] for b in i["blockers"] or []):
		return "blocked"
	if ps == "in progress":
		return "progress"
	return "todo"


STATUS = {
	# key: (icon, label, color, bucket, fine order)
	"merged": ("🟣", "Merged, awaiting close", "#b083f0", 0, 0),
	"review": ("👀", "Ready to review", "#f2b84b", 0, 1),
	"pr": ("🔀", "PR open", "#3fb950", 0, 2),
	"progress": ("🔨", "In progress", "#4ea1ff", 0, 3),
	"blocked": ("⛔", "Blocked", "#ff6b6b", 1, 4),
	"todo": ("⚪", "To do", "#8b95b0", 2, 5),
	"done": ("✅", "Done", "#3fb950", 3, 6),
	"dropped": ("🚫", "Dropped", "#5d6680", 4, 7),
}
ACCENTS = ["#7c5cff", "#22c3ee", "#f472b6", "#f59e0b", "#34d399", "#60a5fa", "#fb7185", "#a3e635", "#c084fc", "#2dd4bf"]
CHART_COLORS = {"done": "#3fb950", "merged": "#b083f0", "review": "#f2b84b", "pr": "#2dd4bf", "progress": "#4ea1ff",
	"blocked": "#ff6b6b", "todo": "#5d6a8f", "dropped": "#39415c"}

SHORTEN = [
	("Azure Government", "Gov"), ("Government", "Gov"), ("Azure Kubernetes Service", "AKS"),
	("Kubernetes", "K8s"), ("Infrastructure", "Infra"), ("infrastructure", "infra"),
	("Organization", "Org"), ("organization", "org"), ("Configuration", "Config"), ("configuration", "config"),
	("Authentication", "Auth"), ("authentication", "auth"), ("Authorization", "AuthZ"), ("authorization", "authZ"),
	("Environment", "Env"), ("environment", "env"), ("Application", "App"), ("application", "app"),
	("Repository", "Repo"), ("repository", "repo"), ("Documentation", "Docs"), ("documentation", "docs"),
	(" and ", " & "),
]


def short(title):
	for a, b in SHORTEN:
		title = title.replace(a, b)
	return re.sub(r"\s+", " ", title).strip()


TRUNKS = re.compile(r"^(main|master|dev|develop|development|trunk|release[/-].*)$", re.I)


def compute_stacks(open_prs, default_branch=None):
	"""PR number -> (stack root number, position y from bottom, stack size z) for stacks of 2+."""
	by_head = {p["headRefName"]: p for p in open_prs
		if not TRUNKS.match(p["headRefName"]) and p["headRefName"] != default_branch}
	parent = {}
	for p in open_prs:
		base = by_head.get(p["baseRefName"])
		if base and base["number"] != p["number"]:
			parent[p["number"]] = base["number"]
	info, comp = {}, {}
	for p in open_prs:
		n, depth, seen = p["number"], 0, set()
		while n in parent and n not in seen:
			seen.add(n)
			n = parent[n]
			depth += 1
		info[p["number"]] = (n, depth + 1)
		comp.setdefault(n, []).append(p["number"])
	return {num: (root, y, len(comp[root])) for num, (root, y) in info.items() if len(comp[root]) > 1}


def build(repo, number):
	f = Fetcher(repo)
	print(f"Fetching sub-issue tree for #{number}...", file=sys.stderr)
	root = f.tree(number)
	all_nodes = list(walk(root))
	leaves = [n for n in all_nodes if n is not root and is_leaf(n)]

	if not f.with_blocked:
		refs = {}
		for n in all_nodes:
			found = []
			for m in BLOCKED_RE.finditer(n.get("body") or ""):
				for r in re.finditer(r"(?:([\w.-]+/[\w.-]+))?#(\d+)", m.group(1)):
					found.append((r.group(1) or n["repository"]["nameWithOwner"], int(r.group(2))))
			refs[n["key"]] = found
		states = f.issue_states([r for v in refs.values() for r in v])
		for n in all_nodes:
			n["blockers"] = [{"key": f"{r}#{x}", "number": x, "open": states.get(f"{r}#{x}", False)} for r, x in refs[n["key"]]]

	print(f"{len(all_nodes)} issues, {len(leaves)} tasks. Fetching PRs...", file=sys.stderr)
	open_prs = f.open_prs()
	merged = f.search_merged(leaves)
	for i in leaves:
		for p in open_prs:
			if p["number"] not in i["prs"] and closes(p, i):
				i["prs"][p["number"]] = p
		for p in merged[i["key"]]:
			if p["number"] not in i["prs"] and closes(p, i):
				i["prs"][p["number"]] = p
	for n in all_nodes:
		n["projStatus"] = project_status(n)
		n["status"] = classify(n)

	print("Fetching branches...", file=sys.stderr)
	branches = f.branch_names()
	by_key = {n["key"]: n for n in all_nodes}
	for n in all_nodes:
		linked = [b["ref"]["name"] for b in n["linkedBranches"]["nodes"] if b.get("ref")]
		named = [b for b in branches if b == str(n["number"]) or b.startswith(f'{n["number"]}-')] if n["repository"]["nameWithOwner"] == repo else []
		n["branches"] = list(dict.fromkeys(linked + named))
		n.setdefault("blocks", [])
	for n in all_nodes:
		for b in n["blockers"] or []:
			if b["key"] in by_key and n["status"] not in ("done", "dropped"):
				by_key[b["key"]]["blocks"].append(n["number"])
	return root, compute_stacks(open_prs, f.default_branch())


# ---------------------------------------------------------------- render

def esc(s):
	return html.escape(str(s), quote=True)


def initials(a):
	src = (a.get("name") or a["login"]).replace("-", " ").replace("_", " ").split()
	return (src[0][0] + (src[1][0] if len(src) > 1 else src[0][1:2])).upper() if src else "?"


def avatar_color(login):
	return ACCENTS[sum(map(ord, login)) % len(ACCENTS)]


def avatar(a, size=16):
	return (f'<span class="av" style="width:{size}px;height:{size}px;background:{avatar_color(a["login"])};font-size:{max(7, size // 2 - 1)}px" title="{esc(a["login"])}">'
		f'{esc(initials(a))}<img src="{esc(a["avatarUrl"])}" onerror="this.remove()"></span>')


def avatars(lst, size=16, limit=3):
	shown = "".join(avatar(a, size) for a in lst[:limit])
	more = f'<span class="av more" style="width:{size}px;height:{size}px">+{len(lst) - limit}</span>' if len(lst) > limit else ""
	return f'<span class="avs">{shown}{more}</span>' if lst else ""


def pr_chip(p, stacks):
	if p["merged"]:
		cls = "merged"
	elif p["state"] == "CLOSED":
		cls = "closed"
	elif p["isDraft"]:
		cls = "draft"
	elif cleared_review(p):
		cls = "review"
	else:
		cls = "open"
	wip = '<span class="e">🛠️</span>' if p["state"] == "OPEN" and has_label(p, "wip") else ""
	st = stacks.get(p["number"])
	pos = f'<span class="pos">{st[1]}/{st[2]}</span>' if st and p["state"] == "OPEN" else ""
	return f'<span class="chip {cls}">#{p["number"]}{pos}{wip}</span>'


def visible_prs(i):
	prs = sorted(i["prs"].values(), key=lambda p: (p["state"] != "OPEN", not p["merged"], -p["number"]))
	live = [p for p in prs if p["state"] == "OPEN" or p["merged"]]
	return live or prs[:1]


def sub_tasks(i):
	return [c for c in i["children"] if not is_epic(c)]


def sub_epics(i):
	return [c for c in i["children"] if is_epic(c)]


def leaves_under(node):
	return [n for n in walk(node) if n is not node and is_leaf(n)]


def stats(node):
	ls = leaves_under(node)
	done = sum(n["status"] == "done" for n in ls)
	dropped = sum(n["status"] == "dropped" for n in ls)
	return done, len(ls) - dropped, ls


def sort_key(i, stacks):
	_, _, _, bucket, fine = STATUS[i["status"]]
	stack = min((stacks[p["number"]] for p in i["prs"].values() if p["state"] == "OPEN" and p["number"] in stacks), default=None, key=lambda s: s[1])
	return (bucket, 0 if stack else 1, stack[0] if stack else 0, stack[1] if stack else 0, fine, -len(i.get("blocks", [])), i["number"])


def refs(nums):
	return " ".join(f"<b>#{n}</b>" for n in nums)


def work_chips(i, stacks):
	prs = visible_prs(i) if i["prs"] else []
	if prs:
		chips = "".join(pr_chip(p, stacks) for p in prs[:2])
		return chips + (f'<span class="chip draft">+{len(prs) - 2}</span>' if len(prs) > 2 else "")
	if i["status"] in ("done", "dropped"):
		return ""
	if i.get("branches"):
		return '<span class="chip branch"><span class="e">🌿</span>branch</span>'
	return '<span class="chip none">∅</span>'


def tree(items, cls=""):
	return f'<div class="tree {cls}">{"".join(items)}</div>' if items else ""


class Renderer:
	def __init__(self, root, stacks, repo):
		self.root, self.stacks, self.repo = root, stacks, repo
		self.set_level(0)
		self.breaks = {}
		self.rn = root["number"]
		self.sec_of = {}
		self.sections = {}  # id -> {"node", "label", "depth", "path", "parent"}
		self.order = []
		self.accent_of = {}
		if sub_tasks(root):
			self._register(self.rn, None, "Core", 0, [self.rn], None)
		self._assign(root, self.rn, [self.rn], 0)
		now = dt.datetime.now().astimezone()
		off = now.strftime("%z")
		self.now = now
		self.stamp = f"{now:%Y-%m-%d %H:%M} UTC{off[:3]}:{off[3:]}"

	def _register(self, sid, node, label, depth, path, parent):
		self.sections[sid] = {"node": node, "label": label, "depth": depth, "path": path, "parent": parent}
		self.order.append(sid)
		self.accent_of[sid] = ACCENTS[(len(self.order) - 1) % len(ACCENTS)]

	def _assign(self, node, sec, path, depth):
		for c in node["children"]:
			if is_epic(c):
				self.sec_of[c["number"]] = c["number"]
				self._register(c["number"], c, f'#{c["number"]} {short(c["title"])}', depth, path, sec)
				self._assign(c, c["number"], path + [c["number"]], depth + 1)
			else:
				self.sec_of[c["number"]] = sec
				self._assign(c, sec, path, depth)

	def set_breaks(self, breaks):
		"""{section id: {child index that should start a fresh column}}. Index 0 moves
		the whole section instead, so a header never sits alone at a column's foot."""
		self.breaks = {k: set(v) for k, v in (breaks or {}).items()}

	def cont_mark(self, sid, ix):
		s = self.sections[sid]
		label = "Core tasks" if s["node"] is None else f'#{s["node"]["number"]} {esc(short(s["node"]["title"]))}'
		return (f'<div class="node n-part contmark" data-mark="{ix}"><div class="row cont"><div class="mid">'
			f'<div class="title">{label} <i>continued</i></div></div></div></div>')

	def set_level(self, level):
		self.level = level
		self.done_cap = [8, 4, 2, 0, 0, 0][level]
		self.compact = level >= 4
		self.lines = 2 if level < 5 else 1

	# ---------------------------------------------------------- pieces

	def sec_name(self, s):
		return "Core" if s == self.rn else f"#{s}"

	def ref(self, n, here):
		s = self.sec_of.get(n)
		if s is None:
			return f'<b>#{n}</b><i class="where">outside</i>'
		acc = self.accent_of.get(s, "#a78bfa")
		if n == s:
			return f'<b style="color:{acc}"><span class="e">🗂️</span>#{n}</b>'
		if s == here:
			return f"<b>#{n}</b>"
		return f'<b style="color:{acc}">#{n}</b><i class="where" style="color:{acc}">in {self.sec_name(s)}</i>'

	def meta(self, i, here, parent_num=None, child_nums=()):
		_, label, color, *_ = STATUS[i["status"]]
		parts = []
		if i["status"] in ("merged", "review", "progress"):
			parts.append(f'<span class="tag" style="color:{color};border-color:{color}66">{esc(label)}</span>')
		active = i["status"] not in ("done", "dropped")
		waiting = [b["number"] for b in i["blockers"] or [] if b["open"] and b["number"] != parent_num]
		if waiting and active:
			parts.append(f'<span class="dep by"><span class="e">⛔</span>waiting on {" ".join(self.ref(n, here) for n in waiting)}</span>')
		blocks = [n for n in sorted(set(i.get("blocks", []))) if n not in child_nums]
		if blocks and active:
			parts.append(f'<span class="dep blocks"><span class="e">⛓️</span>blocks {" ".join(self.ref(n, here) for n in blocks)}</span>')
		if sub_tasks(i) and not is_epic(i):
			done, total, _ = stats(i)
			parts.append(f'<span class="dep sub"><span class="e">📋</span>{done}/{total} sub-tasks</span>')
		return f'<div class="meta">{"".join(parts)}</div>' if parts else ""

	def row(self, i, here, parent_num=None, child_nums=(), has_kids=False):
		icon, label, *_ = STATUS[i["status"]]
		chips = work_chips(i, self.stacks)
		people = avatars(i["assignees"]["nodes"])
		right = f'<div class="right"><div class="chips">{chips}</div>{people}</div>' if chips or people else ""
		return (f'<div class="row st-{i["status"]}{" hk" if has_kids else ""}"><span class="ico" title="{esc(label)}">{icon}</span>'
			f'<div class="mid"><div class="title" style="-webkit-line-clamp:{self.lines}"><span class="num">#{i["number"]}</span> {esc(short(i["title"]))}</div>'
			f'{self.meta(i, here, parent_num, child_nums)}</div>{right}</div>')

	def forest(self, tasks):
		by = {t["number"]: t for t in tasks}
		live = lambda t: t["status"] not in ("done", "dropped")
		cands = {t["number"]: [by[b["number"]] for b in t["blockers"] or []
			if b["open"] and b["number"] in by and b["number"] != t["number"] and live(by[b["number"]])]
			for t in tasks if live(t)}
		memo = {}

		def depth(t, seen):
			if t["number"] in memo:
				return memo[t["number"]]
			if t["number"] in seen:
				return 0
			d = 1 + max((depth(c, seen | {t["number"]}) for c in cands.get(t["number"], [])), default=-1)
			memo[t["number"]] = d
			return d

		parent = {n: max(cs, key=lambda c: (depth(c, frozenset()), -c["number"]))["number"] for n, cs in cands.items() if cs}
		for n in list(parent):
			seen, p = {n}, parent.get(n)
			while p is not None:
				if p in seen:
					parent.pop(n, None)
					break
				seen.add(p)
				p = parent.get(p)
		kids = {}
		for c, p in parent.items():
			kids.setdefault(p, []).append(by[c])
		return [t for t in tasks if t["number"] not in parent], kids, parent

	def node(self, t, here, kind, kids, parent, path, depth):
		mine = sorted(kids.get(t["number"], []), key=lambda c: sort_key(c, self.stacks))
		inner = []
		if sub_tasks(t):
			inner += self.items(sub_tasks(t), here, "sub", path, depth)
		inner += [f'<div class="node n-part n-sec">{self.epic(e, path + [t["number"]], depth + 1)}</div>' for e in sub_epics(t)]
		inner += [self.node(c, here, "dep", kids, parent, path, depth) for c in mine]
		row = self.row(t, here, parent.get(t["number"]), {c["number"] for c in mine}, bool(inner))
		return f'<div class="node n-{kind}">{row}{tree(inner)}</div>'

	def items(self, tasks, here, kind, path, depth):
		roots, kids, parent = self.forest(tasks)
		roots = sorted(roots, key=lambda t: sort_key(t, self.stacks))
		done = [t for t in roots if t["status"] == "done"]
		dropped = [t for t in roots if t["status"] == "dropped"]
		out = [self.node(t, here, kind, kids, parent, path, depth) for t in roots if t["status"] not in ("done", "dropped")]
		if len(done) > self.done_cap:
			people = list({a["login"]: a for t in done for a in t["assignees"]["nodes"]}.values())
			out.append(f'<div class="node n-{kind}"><div class="row collapsed"><span class="ico">✅</span><div class="mid"><div class="title">{len(done)} more done</div></div>'
				f'<div class="right">{avatars(people, 16, 5)}</div></div></div>')
		else:
			out += [self.node(t, here, kind, kids, parent, path, depth) for t in done]
		if dropped and self.level >= 2:
			out.append(f'<div class="node n-{kind}"><div class="row collapsed st-dropped"><span class="ico">🚫</span><div class="mid"><div class="title">{len(dropped)} dropped</div></div></div></div>')
		else:
			out += [self.node(t, here, kind, kids, parent, path, depth) for t in dropped]
		return out

	def sec_head(self, sid, compact_card=False):
		s = self.sections[sid]
		node = s["node"]
		if node is None:
			tasks = sub_tasks(self.root)
			ls = [l for t in tasks for l in ([t] if is_leaf(t) else leaves_under(t))]
			done = sum(l["status"] == "done" for l in ls)
			total = sum(l["status"] != "dropped" for l in ls)
		else:
			done, total, ls = stats(node)
		pct = round(100 * done / total) if total else 0
		if node is None:
			kind, title, lvl = "TASKS", "Core", ""
			deps = ""
		else:
			kind = '<span class="e">🗂️</span>SUB-EPIC'
			closed = ' <span class="e">✅</span>' if node["status"] == "done" else (' <span class="e">🚫</span>' if node["status"] == "dropped" else "")
			title = f'<span class="num">#{node["number"]}</span> {esc(short(node["title"]))}{closed}'
			lvl = f'<span class="lvl">L{s["depth"] + 2}</span>'
			deps = self.meta(dict(node, children=[]), sid)
		crumb = " › ".join(f"#{p}" for p in s["path"])
		head = (f'<div class="sk"><span class="kind">{kind}</span>{lvl}<span class="crumb">in {crumb}</span><span class="cnt">{done}/{total} done</span></div>'
			f'<div class="st">{title}</div>{deps}<div class="bar"><i style="width:{pct}%"></i></div>')
		if compact_card:
			counts = {}
			for l in ls:
				counts[l["status"]] = counts.get(l["status"], 0) + 1
			mini = "".join(f'<span class="mc"><span class="e">{STATUS[k][0]}</span>{counts[k]}</span>' for k in STATUS if counts.get(k))
			people = list({a["login"]: a for l in ls for a in l["assignees"]["nodes"]}.values())
			head += f'<div class="minirow"><div class="mcs">{mini}</div>{avatars(people, 16, 6)}</div>'
		return head

	def section(self, sid):
		s = self.sections[sid]
		node = s["node"]
		if node is None:
			items = self.items(sub_tasks(self.root), sid, "part", s["path"], 0)
		else:
			items = self.items(sub_tasks(node), sid, "part", s["path"] + [sid], s["depth"])
			items += [f'<div class="node n-part n-sec">{self.section(e["number"])}</div>' for e in sub_epics(node)]
		if not items:
			items = ['<div class="node n-part"><div class="row empty"><span class="ico">🗂️</span><div class="mid"><div class="title">No tasks yet</div></div></div></div>']
		marks = self.breaks.get(sid, set())
		out = []
		for k, i in enumerate(items):
			if k and k in marks:
				out.append(self.cont_mark(sid, k))
			out.append(i.replace('<div class="node ', f'<div data-ix="{k}" class="node ', 1))
		items = out
		cls = f'sec d{min(s["depth"], 3)}' + (" nextcol" if 0 in marks else "")
		return f'<section class="{cls}" data-sid="{sid}" style="--ac:{self.accent_of[sid]}">{self.sec_head(sid)}{tree(items)}</section>'

	def epic(self, node, path, depth):
		return self.section(node["number"])

	def top_units(self):
		units = [self.rn] if self.rn in self.sections else []
		return units + [c["number"] for c in sub_epics(self.root)]

	# ---------------------------------------------------------- dependency map

	def edges(self):
		e = {}
		for n in walk(self.root):
			if n is self.root or n["status"] in ("done", "dropped"):
				continue
			dst = self.sec_of.get(n["number"])
			for b in n["blockers"] or []:
				if not b["open"]:
					continue
				src = self.sec_of.get(b["number"], "ext")
				if src != dst:
					e[(src, dst)] = e.get((src, dst), 0) + 1
		return e

	def dep_map(self, width):
		e = self.edges()
		if not e:
			return ""
		ids = list(self.order) + (["ext"] if any(s == "ext" for s, _ in e) else [])
		layer = {i: 0 for i in ids}
		for _ in range(len(ids)):
			for (s, d) in e:
				if layer[d] <= layer[s]:
					layer[d] = layer[s] + 1
		top = max(layer.values())
		if top >= len(ids):
			layer = {i: 0 for i in ids}
		# Boxes with no arrows at all go below every box that has one, so an arrow is
		# never drawn across a block of work it has nothing to do with.
		linked = {i for pair in e for i in pair}
		chunk = lambda lst: [lst[k:k + 3] for k in range(0, len(lst), 3)]
		rows = []
		for lv in range(max(layer.values()) + 1):
			rows += chunk([i for i in ids if layer[i] == lv and i in linked])
		rows += chunk([i for i in ids if i not in linked])
		bh, gap, hgap = 38, 34, 8
		pos = {}
		for r, ids_r in enumerate(rows):
			w = (width - hgap * (len(ids_r) - 1)) / len(ids_r)
			for k, i in enumerate(ids_r):
				pos[i] = (k * (w + hgap), r * (bh + gap), w)
		height = len(rows) * (bh + gap) - gap
		outs, ins = {}, {}
		for (s, d) in e:
			outs.setdefault(s, []).append(d)
			ins.setdefault(d, []).append(s)
		svg = []
		for (s, d), cnt in sorted(e.items(), key=lambda kv: pos[kv[0][0]][0]):
			sx0, sy, sw = pos[s]
			dx0, dy, dw = pos[d]
			if dy <= sy:
				continue
			so = sorted(outs[s], key=lambda x: pos[x][0])
			di = sorted(ins[d], key=lambda x: pos[x][0])
			x1 = sx0 + sw * (so.index(d) + 1) / (len(so) + 1)
			x2 = dx0 + dw * (di.index(s) + 1) / (len(di) + 1)
			y1, y2 = sy + bh, dy - 1
			col = self.accent_of.get(s, "#8b95b0")
			mid = (y1 + y2) / 2
			svg.append(f'<path d="M{x1:.1f},{y1} C{x1:.1f},{mid:.1f} {x2:.1f},{mid:.1f} {x2:.1f},{y2 - 6}" fill="none" stroke="{col}" stroke-width="2" stroke-opacity=".85"/>'
				f'<polygon points="{x2 - 4.5:.1f},{y2 - 7} {x2 + 4.5:.1f},{y2 - 7} {x2:.1f},{y2}" fill="{col}"/>'
				f'<circle cx="{(x1 + x2) / 2:.1f}" cy="{mid:.1f}" r="8.5" fill="#0d1430" stroke="{col}" stroke-width="1.5"/>'
				f'<text x="{(x1 + x2) / 2:.1f}" y="{mid + 3.6:.1f}" text-anchor="middle" class="ml" fill="{col}">{cnt}</text>')
		boxes = []
		for i in ids:
			x, y, w = pos[i]
			if i == "ext":
				label, acc = "Outside this epic", "#8b95b0"
			else:
				s = self.sections[i]
				acc = self.accent_of[i]
				label = "<b>Core</b> tasks" if s["node"] is None else f'<b>#{i}</b> {esc(short(s["node"]["title"]))}'
			boxes.append(f'<div class="mnode" style="left:{x:.1f}px;top:{y}px;width:{w:.1f}px;height:{bh}px;--ac:{acc}"><span>{label}</span></div>')
		return (f'<div class="card"><div class="fh">🗺️ How the pieces depend on each other</div>'
			f'<div class="map" style="height:{height}px"><svg width="{width}" height="{height}">{"".join(svg)}</svg>{"".join(boxes)}</div>'
			f'<div class="maphint">An arrow means work in the lower box waits on the upper box. The number is how many blocking links.</div></div>')

	# ---------------------------------------------------------- pages

	def header(self, full, page=None):
		root = self.root
		done, total, leaves = stats(root)
		pct = done / total if total else 0
		etype = (root.get("issueType") or {}).get("name") or "Issue"
		pg = f' · <b>{page[0]}/{page[1]}</b>' if page else ""
		if not full:
			return (f'<header class="slim"><div class="kicker"><span class="pill">{esc(etype.upper())}</span> #{root["number"]} · {self.now:%b %d, %Y}{pg}</div>'
				f'<div class="h2">{esc(short(root["title"]))}<span class="pct">{done}/{total} · {round(pct * 100)}%</span></div>'
				f'<div class="bar big"><i style="width:{pct * 100:.0f}%"></i></div></header>')
		counts = {}
		for l in leaves:
			counts[l["status"]] = counts.get(l["status"], 0) + 1
		chips = "".join(f'<span class="sc" style="--c:{STATUS[k][2]}"><span class="e">{STATUS[k][0]}</span>{counts[k]} {esc(STATUS[k][1].split(",")[0])}</span>'
			for k in STATUS if counts.get(k))
		nodes = [n for n in walk(root) if n is not root]
		n_epics = sum(is_epic(n) for n in nodes)
		n_subtasks = sum(1 for n in nodes for _ in sub_tasks(n) if not is_epic(n))
		n_tasks = sum(not is_epic(n) for n in nodes) - n_subtasks
		open_leaves = [l for l in leaves if l["status"] not in ("done", "dropped")]
		has_pr = lambda l: any(p["state"] == "OPEN" or p["merged"] for p in l["prs"].values())
		with_pr = sum(has_pr(l) for l in open_leaves)
		branch_only = sum(bool(l["branches"]) and not has_pr(l) for l in open_leaves)
		waiting = sum(any(b["open"] for b in l["blockers"] or []) for l in open_leaves)
		# The ring counts live work only, so say so rather than printing two totals.
		n_dropped = counts.get("dropped", 0)
		structure = f'<b>{n_epics}</b> sub-epics · <b>{n_tasks}</b> tasks' + (f' · <b>{n_subtasks}</b> sub-tasks' if n_subtasks else "")
		structure += f' · <b>{n_dropped}</b> dropped, not counted below' if n_dropped else ""
		work = (f'<span class="chip open">🔀 {with_pr} with PR</span><span class="chip branch"><span class="e">🌿</span>{branch_only} branch only</span>'
			f'<span class="chip none">∅ {len(open_leaves) - with_pr - branch_only} no branch</span><span class="chip blocked">⛔ {waiting} waiting</span>')
		r, circ = 30, 2 * 3.14159265 * 30
		ring = (f'<svg width="76" height="76" viewBox="0 0 76 76"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
			f'<stop offset="0" stop-color="#3fb950"/><stop offset="1" stop-color="#22c3ee"/></linearGradient></defs>'
			f'<circle cx="38" cy="38" r="{r}" fill="none" stroke="#ffffff14" stroke-width="8"/>'
			f'<circle cx="38" cy="38" r="{r}" fill="none" stroke="url(#g)" stroke-width="8" stroke-linecap="round" '
			f'stroke-dasharray="{circ * pct:.1f} {circ:.1f}" transform="rotate(-90 38 38)"/>'
			f'<text x="38" y="37" text-anchor="middle" class="rp">{round(pct * 100)}%</text>'
			f'<text x="38" y="51" text-anchor="middle" class="rs">{done}/{total}{" live" if n_dropped else ""}</text></svg>')
		return (f'<header><div class="kicker"><span class="pill">{esc(etype.upper())}</span> #{root["number"]} · {self.now:%b %d, %Y}{pg}</div>'
			f'<div class="hrow"><h1>{esc(short(root["title"]))}</h1>{ring}</div><div class="structure">{structure}</div>'
			f'<div class="chipsrow">{chips}</div><div class="chipsrow work">{work}</div></header>')

	def lines_legend(self):
		return ('<span class="lg"><span class="ll part"></span>part of the epic / task above</span>'
			'<span class="lg"><span class="ll dep"></span>waits on the task above</span>'
			'<span class="lg"><span class="ll sub"></span>sub-task</span>')

	def doc(self, body):
		return (f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head>'
			f'<body class="{"compact" if self.compact else ""}"><main>{body}</main></body></html>')

	def contributors(self):
		_, _, leaves = stats(self.root)
		people = {}
		for l in leaves:
			for a in l["assignees"]["nodes"]:
				e = people.setdefault(a["login"], {"a": a, "t": 0, "d": 0})
				e["t"] += 1
				e["d"] += l["status"] == "done"
		out = "".join(f'<div class="person">{avatar(e["a"], 18)}<span class="login">{esc(e["a"]["login"])}</span><span class="pc">{e["d"]}/{e["t"]}</span></div>'
			for e in sorted(people.values(), key=lambda e: (-e["d"], -e["t"], e["a"]["login"].lower())))
		unassigned = sum(not l["assignees"]["nodes"] for l in leaves)
		if unassigned:
			out += f'<div class="person"><span class="av more" style="width:18px;height:18px">?</span><span class="login">unassigned</span><span class="pc">{unassigned}</span></div>'
		return out

	def legend_body(self):
		status_lg = "".join(f'<span class="lg"><span class="e">{v[0]}</span>{esc(v[1])}</span>' for v in STATUS.values())
		work_lg = "".join(f'<span class="chip {c}">{t}</span>' for c, t in [("open", "PR open"), ("review", "ready to review"), ("draft", "draft"), ("merged", "merged"), ("closed", "closed")])
		work_lg += ('<span class="chip branch"><span class="e">🌿</span>branch, no PR</span><span class="lg"><span class="chip none">∅</span>no branch yet</span>'
			'<span class="lg"><span class="e">🛠️</span>WIP</span><span class="lg muted">(y/z) = PR y of a z-PR stack</span>')
		dep_lg = ('<span class="dep by"><span class="e">⛔</span>waiting on <b>#N</b></span><span class="lg muted">blocker drawn elsewhere</span>'
			'<span class="dep blocks"><span class="e">⛓️</span>blocks <b>#N</b></span><span class="lg muted">finish this to unblock #N</span>')
		structure_lg = ('<span class="lg"><span class="kind mini"><span class="e">🗂️</span>SUB-EPIC</span><span class="lvl">L2</span>epic inside an epic (L3 = deeper)</span>'
			'<span class="lg"><span class="kind mini">TASKS</span>directly under the epic</span>' + self.lines_legend())
		return (f'<div class="card"><div class="fh">🔑 How to read this</div>'
			f'<div class="fh">Structure</div><div class="legend">{structure_lg}</div><div class="fh">Dependencies</div><div class="legend deps">{dep_lg}</div>'
			f'<div class="fh">Status</div><div class="legend">{status_lg}</div><div class="fh">Work</div><div class="legend prl">{work_lg}</div></div>')

	def poster(self, w, h, cols, col_w):
		"""One page: a banner on top, then everything else flowing through columns.
		The caller measures `h` from the content rather than imposing an aspect ratio."""
		inner = int(col_w - 22)
		parts = self.chart_parts(inner)
		flow = [self.dep_map(inner), parts.get("donut"), parts.get("pipeline"), parts.get("burnup"),
			parts.get("bottlenecks"), parts.get("sections"), parts.get("people")]
		flow += [self.section(sid) for sid in self.top_units()]
		flow.append(self.legend_body())
		banner = (f'<div class="banner">{self.header(True)}<div class="card bp"><div class="fh">👥 Contributors · done/assigned</div>'
			f'<div class="people">{self.contributors()}</div>{parts["tiles"]}<div class="gen">generated {self.stamp} · {esc(self.repo)} · live from GitHub</div></div></div>')
		body = f'{banner}<div class="flow" style="column-count:{cols}">{"".join(filter(None, flow))}</div>'
		return (f'<!doctype html><html class="poster" style="--W:{w}px;--H:{h}px"><head><meta charset="utf-8"><style>{CSS}</style></head>'
			f'<body class="{"compact" if self.compact else ""}"><main>{body}</main></body></html>')

	def chart_parts(self, bw=554):
		done, total, leaves = stats(self.root)
		live = [l for l in leaves if l["status"] != "dropped"]
		order = ["done", "merged", "review", "pr", "progress", "blocked", "todo", "dropped"]
		cc = dict(CHART_COLORS)

		def counts_of(ls):
			c = {}
			for l in ls:
				c[l["status"]] = c.get(l["status"], 0) + 1
			return c

		def seg_bar(c, scale):
			segs = "".join(f'<i style="width:{100 * c[k] / scale:.2f}%;background:{cc[k]}"></i>' for k in order if c.get(k))
			return f'<div class="sbar">{segs}</div>'

		def card(title, body, hint=""):
			h = f'<div class="hint">{hint}</div>' if hint else ""
			return f'<div class="card"><div class="fh">{title}</div>{h}{body}</div>'

		parts = {}
		now = dt.datetime.now(dt.timezone.utc)
		ts = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None
		created = sorted(ts(l.get("createdAt")) for l in live if l.get("createdAt"))
		closed = sorted(ts(l.get("closedAt")) or now for l in live if l["status"] == "done")
		# Handed off: a PR exists and review has cleared it, so it is out of the author's
		# hands. Anything done was handed off at or before it closed, which keeps this
		# curve above the done curve at every point.
		handed = []
		for l in live:
			t = handoff_at(l)
			if l["status"] == "done":
				c = ts(l.get("closedAt")) or now
				t = min(t, c) if t else c
			if t:
				handed.append(t)
		handed.sort()
		week = now - dt.timedelta(days=7)
		pace = sum(t >= now - dt.timedelta(days=14) for t in closed) / 2
		tiles = [(f"{round(100 * done / total) if total else 0}%", f"{done}/{total} done", "#3fb950"),
			(f"{sum(l['status'] == 'review' for l in live)}", "ready to review", "#f2b84b"),
			(f"+{sum(t >= week for t in closed)}", "closed in 7 days", "#22c3ee"),
			(f"+{sum(t >= week for t in created)}", "new in 7 days", "#a78bfa"),
			(f"{pace:g}/wk", "done, last 14 days", "#2dd4bf")]
		parts["tiles"] = (f'<div class="tiles" style="grid-template-columns:repeat({len(tiles)},1fr)">'
			+ "".join(f'<div class="tile" style="--c:{c}"><b>{v}</b><span>{esc(t)}</span></div>' for v, t, c in tiles) + "</div>")

		# Burn-up: scope (tasks created) vs done over time.
		if created:
			W, H, L, R, T, B = bw, 196, 26, 8, 8, 20
			t0, t1 = min(created), now
			if (t1 - t0).total_seconds() < 86400:
				t0 = t1 - dt.timedelta(days=1)
			step = 5 if len(live) <= 30 else 10
			ymax = max(step, -(-len(live) // step) * step)
			x = lambda t: L + (t - t0).total_seconds() / (t1 - t0).total_seconds() * (W - L - R)
			y = lambda c: T + (1 - c / ymax) * (H - T - B)

			def path(times):
				d = f"M{x(t0):.1f},{y(0):.1f}"
				for k, t in enumerate(times, start=1):
					d += f" H{x(t):.1f} V{y(k):.1f}"
				return d + f" H{x(t1):.1f}"

			ticks = [0, ymax // 2, ymax] if ymax % 2 == 0 else [0, ymax]
			grid = "".join(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#ffffff12"/>'
				f'<text x="{L - 5}" y="{y(v) + 3:.1f}" text-anchor="end" class="ax">{v}</text>' for v in ticks)
			mid = t0 + (t1 - t0) / 2
			xl = (f'<text x="{L}" y="{H - 5}" class="ax">{t0:%b %d}</text><text x="{x(mid):.1f}" y="{H - 5}" text-anchor="middle" class="ax">{mid:%b %d}</text>'
				f'<text x="{W - R}" y="{H - 5}" text-anchor="end" class="ax">today</text>')
			nd, nh, nt = len(closed), len(handed), len(live)
			AMBER = "#f2b84b"

			svg = (f'<svg width="{W}" height="{H}"><defs>'
				f'<linearGradient id="dg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3fb950" stop-opacity=".5"/><stop offset="1" stop-color="#3fb950" stop-opacity=".05"/></linearGradient>'
				f'<linearGradient id="hg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{AMBER}" stop-opacity=".38"/><stop offset="1" stop-color="{AMBER}" stop-opacity=".04"/></linearGradient>'
				f'</defs>{grid}'
				f'<path d="{path(handed)} V{y(0):.1f} Z" fill="url(#hg)"/>'
				f'<path d="{path(closed)} V{y(0):.1f} Z" fill="url(#dg)"/>'
				f'<path d="{path(created)}" fill="none" stroke="#a78bfa" stroke-width="2" stroke-dasharray="5 3"/>'
				f'<path d="{path(handed)}" fill="none" stroke="{AMBER}" stroke-width="2"/>'
				f'<path d="{path(closed)}" fill="none" stroke="#3fb950" stroke-width="2.2"/>'
				f'{xl}</svg>')
			key = ('<div class="ckey">'
				f'<span><i class="ln" style="--c:#a78bfa;border-top-style:dashed"></i><b>{nt - nh}</b> not started</span>'
				f'<span><i class="ln" style="--c:{AMBER}"></i><b>{nh - nd}</b> ready to review</span>'
				f'<span><i class="ln" style="--c:#3fb950"></i><b>{nd}</b> completed</span></div>')
			parts["burnup"] = card("📈 Burn-up", key + svg,
				"Ready to review means a PR is up, review has run and nobody asked for changes — it needs a human.")

		# Status donut.
		c = counts_of(leaves)
		r, sw = 44, 16
		circ = 2 * 3.14159265 * r
		off, segs = 0.0, []
		n = len(leaves) or 1
		for k in order:
			if not c.get(k):
				continue
			ln = circ * c[k] / n
			segs.append(f'<circle cx="60" cy="60" r="{r}" fill="none" stroke="{cc[k]}" stroke-width="{sw}" '
				f'stroke-dasharray="{max(ln - 1.5, .5):.2f} {circ:.2f}" stroke-dashoffset="{-off:.2f}" transform="rotate(-90 60 60)"/>')
			off += ln
		donut = (f'<svg width="120" height="120"><circle cx="60" cy="60" r="{r}" fill="none" stroke="#ffffff0d" stroke-width="{sw}"/>{"".join(segs)}'
			f'<text x="60" y="60" text-anchor="middle" class="dn">{len(leaves)}</text><text x="60" y="74" text-anchor="middle" class="ax">tasks</text></svg>')
		rows = "".join(f'<div class="dl"><i style="background:{cc[k]}"></i><span class="e">{STATUS[k][0]}</span><span class="dlt">{esc(STATUS[k][1].split(",")[0])}</span>'
			f'<b>{c[k]}</b><span class="muted">{round(100 * c[k] / n)}%</span></div>' for k in order if c.get(k))
		parts["donut"] = card("🍩 Where every task stands", f'<div class="donut">{donut}<div class="dls">{rows}</div></div>')

		# Section and contributor breakdowns.
		def brow(label, ls, scale, stacked=False):
			cs = counts_of(ls)
			tot = sum(v for k, v in cs.items() if k != "dropped")
			d = cs.get("done", 0)
			if stacked:
				return f'<div class="brow2"><div class="brh">{label}<span class="bc">{d}/{tot}</span></div>{seg_bar(cs, scale)}</div>'
			return f'<div class="brow">{label}{seg_bar(cs, scale)}<span class="bc">{d}/{tot}</span></div>'

		per_sec = {sid: [l for l in leaves if self.sec_of.get(l["number"]) == sid] for sid in self.order}
		scale = max([len(v) for v in per_sec.values()] + [1])
		srows = []
		for sid in self.order:
			s = self.sections[sid]
			name = "Core" if s["node"] is None else f'<b>#{sid}</b> {esc(short(s["node"]["title"]))}'
			pad = f'padding-left:{10 * s["depth"]}px' if s["depth"] else ""
			srows.append(brow(f'<span class="bl wide" style="--ac:{self.accent_of[sid]};{pad}"><i></i><span>{name}</span></span>', per_sec[sid], scale, True))
		# Only key the statuses this epic actually has, and key every one it draws:
		# dropped tasks are in the bars, so leaving them out left an unexplained segment.
		present = {l["status"] for l in leaves}
		skey = '<div class="ckey">' + "".join(f'<span><i class="sw" style="background:{cc[k]}"></i>{esc(STATUS[k][1].split(",")[0])}</span>'
			for k in order if k in present) + "</div>"
		parts["sections"] = card("🧩 Progress by section", skey + "".join(srows),
			"Bar length is the section's size, not its progress. The count is done/total.")

		people = {}
		for l in leaves:
			for a in l["assignees"]["nodes"] or [None]:
				key = a["login"] if a else ""
				people.setdefault(key, {"a": a, "ls": []})["ls"].append(l)
		scale = max([len(e["ls"]) for e in people.values()] + [1])
		prow = []
		for key, e in sorted(people.items(), key=lambda kv: (kv[0] == "", -len(kv[1]["ls"]), kv[0].lower())):
			who = (f'{avatar(e["a"], 16)}<span>{esc(key)}</span>' if e["a"]
				else '<span class="av more" style="width:16px;height:16px">?</span><span>unassigned</span>')
			prow.append(brow(f'<span class="bl wide who">{who}</span>', e["ls"], scale, True))
		parts["people"] = card("🧑‍💻 Who has what", "".join(prow), "Bar length is tasks assigned. The count is done/total.")

		# Work pipeline for open tasks.
		open_ls = [l for l in leaves if l["status"] not in ("done", "dropped")]
		stage = {"none": 0, "branch": 0, "pr": 0, "review": 0, "merged": 0}
		for l in open_ls:
			if l["status"] in ("merged", "review", "pr"):
				stage[l["status"]] += 1
			elif any(p["state"] == "OPEN" for p in l["prs"].values()):
				stage["pr"] += 1
			else:
				stage["branch" if l.get("branches") else "none"] += 1
		cols_meta = [("none", "∅", "No branch", "#6f7aa0"), ("branch", "🌿", "Branch", "#2dd4bf"), ("pr", "🔀", "PR open", cc["pr"]),
			("review", "👀", "Ready to review", cc["review"]), ("merged", "🟣", "Merged", cc["merged"])]
		top = max(list(stage.values()) + [1])
		cols = "".join(f'<div class="col" style="--c:{col}"><b>{stage[k]}</b><i style="height:{max(3, 70 * stage[k] / top):.0f}px"></i>'
			f'<span><span class="e">{ic}</span>{lab}</span></div>' for k, ic, lab, col in cols_meta)
		parts["pipeline"] = card("🚚 Open work pipeline", f'<div class="cols">{cols}</div>', f"{len(open_ls)} open tasks, untouched → almost done.")

		# Bottlenecks: what unblocks the most work, counting chains.
		nodes = {n["number"]: n for n in walk(self.root) if n is not self.root}

		def reach(num, seen):
			for m in nodes.get(num, {}).get("blocks", []):
				if m not in seen:
					seen.add(m)
					reach(m, seen)
			return seen

		ranks = []
		for num, nd in nodes.items():
			if nd["status"] in ("done", "dropped") or not nd.get("blocks"):
				continue
			allb = reach(num, set()) - {num}
			ranks.append((len(allb), len(set(nd["blocks"])), num))
		ranks.sort(key=lambda t: (-t[0], -t[1], t[2]))
		if ranks:
			top = ranks[0][0]
			brows = []
			for allc, direct, num in ranks[:8]:
				nd = nodes[num]
				acc = self.accent_of.get(self.sec_of.get(num), "#8b95b0")
				tag = '<span class="e">🗂️</span>' if is_epic(nd) else f'<span class="e">{STATUS[nd["status"]][0]}</span>'
				brows.append(f'<div class="bn"><div class="bnt">{tag}<b style="color:{acc}">#{num}</b> {esc(short(nd["title"]))}</div>'
					f'<div class="bnr"><div class="sbar"><i style="width:{100 * direct / top:.1f}%;background:#f59e0b"></i>'
					f'<i style="width:{100 * (allc - direct) / top:.1f}%;background:#f59e0b66"></i></div>'
					f'<span class="bc">{allc}</span></div></div>')
			bkey = ('<div class="ckey"><span><i class="sw" style="background:#f59e0b"></i>waiting on it directly</span>'
				'<span><i class="sw" style="background:#f59e0b66"></i>waiting further down the chain</span></div>')
			parts["bottlenecks"] = card("🚧 Biggest bottlenecks", bkey + "".join(brows), "Finishing these unblocks the most tasks.")
		return parts


CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: 600px; background: #0a1024; }
body { --ey: 12px; font-family: 'Segoe UI', 'Segoe UI Emoji', sans-serif; color: #dfe6ff; font-size: 12.5px; line-height: 1.32; }
body.compact { --ey: 10px; }
main { min-height: 100vh; padding: 10px 12px; background:
  radial-gradient(420px 260px at 100% 0%, #6d4aff33, transparent 70%),
  radial-gradient(380px 300px at 0% 18%, #12b5d826, transparent 70%),
  radial-gradient(420px 380px at 100% 100%, #f472b61a, transparent 70%),
  linear-gradient(180deg, #0d1530, #0a1024 40%, #0b1129); }
.e { font-family: 'Segoe UI Emoji', sans-serif; font-style: normal; }
b { font-weight: 700; }
header { padding: 12px 12px 10px; border-radius: 14px; background: linear-gradient(135deg, #1a2350ee, #121a3bee); border: 1px solid #ffffff14; box-shadow: 0 8px 24px #0006; margin-bottom: 10px; }
header.slim { padding: 9px 12px 9px; margin-bottom: 4px; }
.kicker { font-size: 11px; color: #9aa6cf; letter-spacing: .3px; }
.kicker b { color: #fff; }
.pill { display: inline-block; font-size: 9.5px; font-weight: 700; letter-spacing: 1px; padding: 1px 6px; border-radius: 6px; background: linear-gradient(90deg, #7c5cff, #22c3ee); color: #fff; margin-right: 4px; }
.hrow { display: flex; align-items: center; gap: 8px; margin-top: 4px; }
h1 { flex: 1; font-size: 21px; line-height: 1.18; font-weight: 700; color: #fff; overflow-wrap: anywhere; }
.h2 { display: flex; align-items: baseline; gap: 8px; font-size: 16px; font-weight: 700; color: #fff; margin-top: 3px; }
.h2 .pct { margin-left: auto; font-size: 11.5px; color: #56d364; white-space: nowrap; }
.bar.big { --ac: #3fb950; height: 6px; margin: 6px 0 0; }
.rp { fill: #fff; font: 700 17px 'Segoe UI'; }
.rs { fill: #9aa6cf; font: 600 10px 'Segoe UI'; }
.structure { font-size: 11.5px; color: #aeb8dc; margin-top: 2px; }
.structure b { color: #fff; }
.chipsrow { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 7px; }
.chipsrow.work { margin-top: 5px; }
.sc { display: inline-flex; align-items: center; gap: 3px; font-size: 11px; padding: 2px 7px 2px 5px; border-radius: 999px; background: color-mix(in srgb, var(--c) 16%, transparent); border: 1px solid color-mix(in srgb, var(--c) 45%, transparent); color: #eef2ff; white-space: nowrap; }
.sc .e { font-size: 10px; }
.card { margin-top: 10px; padding: 9px 10px 10px; border-radius: 12px; background: #0f1632cc; border: 1px solid #ffffff12; }
.hint, .maphint { font-size: 10.5px; color: #7d88ad; margin: -2px 0 4px; }
.maphint { margin: 8px 0 0; }
.map { position: relative; margin-top: 6px; }
.map svg { position: absolute; inset: 0; overflow: visible; z-index: 1; }
.ml { font: 700 10px 'Segoe UI'; }
.mnode { position: absolute; display: flex; align-items: center; padding: 3px 7px; border-radius: 9px; border: 1.5px solid var(--ac); background: color-mix(in srgb, var(--ac) 20%, #10172f); font-size: 10.5px; line-height: 1.22; color: #e6ebff; }
.mnode span { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
.mnode b { color: var(--ac); }
.sec { margin-top: 8px; padding: 7px 8px 6px; border-radius: 12px; background: linear-gradient(180deg, color-mix(in srgb, var(--ac) 12%, #121a36), #10172f); border: 1px solid color-mix(in srgb, var(--ac) 30%, transparent); border-left: 3px solid var(--ac); }
.sec .sec, .sum { margin-top: 7px; padding: 6px 6px 5px; border-radius: 10px; }
.sk { display: flex; align-items: center; gap: 5px; }
.kind { display: inline-flex; align-items: center; gap: 3px; font-size: 9px; font-weight: 800; letter-spacing: 1px; padding: 1px 6px; border-radius: 5px; color: #0a1024; background: var(--ac, #7c5cff); }
.kind .e { font-size: 9px; }
.kind.mini { --ac: #7c5cff; }
.lvl { font-size: 9px; font-weight: 800; padding: 0 4px; border-radius: 4px; border: 1px solid var(--ac, #7c5cff); color: var(--ac, #a78bfa); }
.legend .lvl { --ac: #a78bfa; }
.crumb { flex: 1; font-size: 10px; color: #8f9bc7; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cnt { font-weight: 700; font-size: 11px; color: var(--ac); white-space: nowrap; }
.st { font-weight: 700; font-size: 13.5px; color: #fff; overflow-wrap: anywhere; margin-top: 3px; }
.d1 .st, .d2 .st, .d3 .st, .sum .st { font-size: 12.5px; }
.st .num { color: var(--ac); }
.bar { height: 5px; border-radius: 3px; background: #ffffff12; margin: 5px 0 3px; overflow: hidden; }
.bar i { display: block; height: 100%; border-radius: 3px; background: linear-gradient(90deg, var(--ac), color-mix(in srgb, var(--ac) 50%, #fff)); }
.minirow { display: flex; align-items: center; gap: 6px; margin-top: 3px; }
.mcs { flex: 1; display: flex; flex-wrap: wrap; gap: 3px 8px; }
.mc { display: inline-flex; align-items: center; gap: 2px; font-size: 11px; font-weight: 700; color: #c2cae6; }
.mc .e { font-size: 10px; }

/* tree connectors */
.tree { position: relative; }
.node { position: relative; padding-left: 13px; --ln: #7d88ad88; }
.node::before { content: ''; position: absolute; left: 3px; top: 0; bottom: 0; border-left: 1.5px solid var(--ln); }
.node:last-child::before { bottom: auto; height: calc(var(--ey) + 1px); }
.node::after { content: ''; position: absolute; left: 3px; top: var(--ey); width: 9px; border-top: 1.5px solid var(--ln); }
.n-part { --ln: color-mix(in srgb, var(--ac) 80%, transparent); }
.n-sub { --ln: color-mix(in srgb, var(--ac) 80%, transparent); }
.n-sub::before { border-left-style: dashed; }
.n-sub::after { border-top-style: dashed; }
.n-dep { --ln: #f59e0b; }
.n-dep::after { width: 6px; }
.n-dep > .row::before { content: ''; position: absolute; left: -5px; top: calc(var(--ey) - 4px); border-left: 6px solid #f59e0b; border-top: 4.5px solid transparent; border-bottom: 4.5px solid transparent; }
.n-sec::after { top: 22px; }
.n-sec:last-child::before { height: 23px; }
.tree.top > .n-sec { --ln: #6f7bc0aa; }
.tree.top > .n-sec::after { top: 24px; }
.tree.top > .n-sec:last-child::before { height: 25px; }
.node > .tree { margin-left: 8px; }
.row.hk::after { content: ''; position: absolute; left: 10.5px; top: calc(var(--ey) + 8px); bottom: 0; border-left: 1.5px solid #7d88ad66; }

.row { position: relative; display: flex; align-items: flex-start; gap: 6px; padding: 4px 4px 4px 3px; border-radius: 7px; min-height: 24px; }
.node + .node > .row { border-top: 1px solid #ffffff0b; }
.ico { width: 16px; height: 16px; line-height: 16px; flex: none; text-align: center; font-family: 'Segoe UI Emoji'; font-size: 12px; }
.mid { flex: 1; min-width: 0; }
.title { display: -webkit-box; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; font-size: 12.5px; color: #e6ebff; }
.num { color: #8f9bc7; font-weight: 600; font-variant-numeric: tabular-nums; }
.meta { display: flex; flex-wrap: wrap; gap: 3px; margin-top: 2px; }
.tag { display: inline-block; font-size: 9.5px; font-weight: 600; padding: 0 5px; border-radius: 5px; border: 1px solid; text-transform: uppercase; letter-spacing: .4px; }
.dep { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 3px; font-size: 10.5px; padding: 0 5px; border-radius: 5px; }
.dep .e { font-size: 9px; }
.dep .where { font-size: 9px; font-style: normal; opacity: .85; margin-left: -1px; }
.dep.by { background: #ff6b6b1f; color: #ff9b95; border: 1px solid #ff6b6b55; }
.dep.blocks { background: #f59e0b1a; color: #fbbf5a; border: 1px solid #f59e0b55; }
.dep.sub { background: #60a5fa1a; color: #93c5fd; border: 1px solid #60a5fa55; }
.right { flex: none; display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 3px; max-width: 124px; }
.chips { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 3px; }
.chip { display: inline-flex; align-items: center; gap: 3px; font-size: 10.5px; font-weight: 700; padding: 1px 5px; border-radius: 6px; white-space: nowrap; font-variant-numeric: tabular-nums; }
.chip .pos { font-weight: 600; opacity: .8; font-size: 9.5px; }
.chip .pos::before { content: '('; } .chip .pos::after { content: ')'; }
.chip .e { font-size: 9px; }
.chip.open { background: #23863633; color: #56d364; border: 1px solid #2ea04366; }
.chip.review { background: #d2992233; color: #f2c14e; border: 1px solid #d2992277; }
.chip.draft { background: #6e768133; color: #a8b1c2; border: 1px solid #6e768166; }
.chip.merged { background: #8957e533; color: #c4a5ff; border: 1px solid #8957e577; }
.chip.closed { background: #da363333; color: #ff8b85; border: 1px solid #da363366; }
.chip.blocked { background: #ff6b6b22; color: #ff8b85; border: 1px solid #ff6b6b66; }
.chip.branch { background: #2dd4bf1f; color: #5eead4; border: 1px solid #2dd4bf66; }
.chip.none { background: transparent; color: #6f7aa0; border: 1px dashed #6f7aa088; font-weight: 600; }
.avs { display: inline-flex; }
.av { position: relative; display: inline-flex; align-items: center; justify-content: center; border-radius: 50%; color: #fff; font-weight: 700; overflow: hidden; box-shadow: 0 0 0 1.5px #0d1430; flex: none; }
.avs .av + .av { margin-left: -4px; }
.av img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.av.more { background: #2a3358; color: #b7c0e0; font-size: 8px; }
.st-done .title { color: #aab4d4; }
.st-dropped { opacity: .5; }
.st-dropped .title { text-decoration: line-through; }
.collapsed .title { color: #9fe6b0; font-weight: 600; }
.collapsed.st-dropped .title { color: #8b95b0; text-decoration: none; }
.empty .title { color: #7d88ad; font-style: italic; }
footer { margin-top: 10px; padding: 10px 12px; border-radius: 12px; background: #0f1632cc; border: 1px solid #ffffff12; }
footer.mini { padding: 7px 10px; }
footer.mini .legend { margin-bottom: 5px; }
.fh { font-size: 10px; font-weight: 700; letter-spacing: 1.2px; text-transform: uppercase; color: #8f9bc7; margin: 2px 0 4px; }
.fh .muted { letter-spacing: .3px; text-transform: none; font-weight: 600; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 10px; font-size: 11px; color: #c2cae6; margin-bottom: 8px; align-items: center; }
.prl { gap: 4px 5px; }
.deps { display: grid; grid-template-columns: auto 1fr; gap: 4px 6px; }
.deps .dep { justify-self: start; }
.lg { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }
.lg .e { font-size: 10px; }
.ll { position: relative; display: inline-block; width: 13px; height: 9px; margin: -4px 1px 0 2px; border-left: 1.5px solid; border-bottom: 1.5px solid; }
.ll.part { border-color: #a78bfa; }
.ll.sub { border-color: #a78bfa; border-style: dashed; }
.ll.dep { border-color: #f59e0b; margin-right: 9px; }
.ll.dep::after { content: ''; position: absolute; right: -6px; bottom: -5px; border-left: 6px solid #f59e0b; border-top: 4.5px solid transparent; border-bottom: 4.5px solid transparent; }
.muted { color: #7d88ad; }
.people { display: flex; flex-wrap: wrap; gap: 5px 6px; margin-bottom: 8px; }
.person { display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px 2px 2px; border-radius: 999px; background: #ffffff0d; border: 1px solid #ffffff12; font-size: 11.5px; }
.person .pc { color: #56d364; font-weight: 700; font-variant-numeric: tabular-nums; }
.gen { font-size: 10px; color: #6f7aa0; text-align: center; border-top: 1px solid #ffffff10; padding-top: 6px; }
.compact .row { padding: 2px 3px 2px 3px; min-height: 20px; gap: 5px; }
.compact .meta { margin-top: 1px; }
.compact .sec { margin-top: 6px; padding: 5px 6px 4px; }
.compact .bar { margin: 4px 0 2px; }

/* charts page */
.tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 5px; }
.tile { padding: 7px 4px 6px; border-radius: 10px; text-align: center; background: color-mix(in srgb, var(--c) 13%, #10172f); border: 1px solid color-mix(in srgb, var(--c) 40%, transparent); }
.tile b { display: block; font-size: 17px; color: var(--c); line-height: 1.1; }
.tile span { display: block; font-size: 9.5px; color: #aeb8dc; margin-top: 2px; line-height: 1.15; }
.ax { fill: #7d88ad; font: 600 9.5px 'Segoe UI'; }
.gapl { fill: #ff9b95; font-weight: 700; }
.dn { fill: #fff; font: 700 22px 'Segoe UI'; }
.ckey { display: flex; flex-wrap: wrap; gap: 2px 9px; font-size: 10px; color: #aeb8dc; margin: 0 0 6px; }
.ckey > span { display: inline-flex; align-items: center; gap: 4px; }
.ckey b { color: #e6ebff; font-size: 11px; }
.ln { display: inline-block; width: 14px; border-top: 2px solid var(--c); }
.sw { display: inline-block; width: 9px; height: 9px; border-radius: 2px; }
.donut { display: flex; align-items: center; gap: 10px; }
.dls { flex: 1; display: grid; gap: 3px; }
.dl { display: grid; grid-template-columns: 9px 14px 1fr auto 30px; align-items: center; gap: 4px; font-size: 11.5px; }
.dl > i { width: 9px; height: 9px; border-radius: 2px; }
.dl .e { font-size: 10px; }
.dl b { text-align: right; color: #fff; }
.dl .muted { text-align: right; font-size: 10.5px; }
.sbar { flex: 1; display: flex; height: 10px; border-radius: 5px; background: #ffffff0d; overflow: hidden; }
.sbar i { display: block; height: 100%; box-shadow: inset -1px 0 #0a1024; }
.brow { display: flex; align-items: center; gap: 6px; margin-top: 5px; }
.bl { width: 128px; flex: none; display: flex; align-items: center; gap: 5px; font-size: 11px; min-width: 0; }
.bl > i { width: 8px; height: 8px; border-radius: 50%; background: var(--ac); flex: none; }
.bl > span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.bl b { color: var(--ac); }
.bc { width: 34px; flex: none; text-align: right; font-size: 11px; font-weight: 700; color: #dfe6ff; font-variant-numeric: tabular-nums; }
.cols { display: flex; align-items: flex-end; gap: 8px; height: 130px; padding-top: 4px; }
.col { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; height: 100%; }
.col b { font-size: 13px; color: var(--c); margin-bottom: 2px; }
.col > i { width: 100%; border-radius: 6px 6px 2px 2px; background: linear-gradient(180deg, var(--c), color-mix(in srgb, var(--c) 35%, transparent)); }
.col > span { font-size: 10px; color: #aeb8dc; margin-top: 4px; white-space: nowrap; }
.col .e { font-size: 9px; margin-right: 2px; }
.bn { margin-top: 6px; }
.bnt { font-size: 11.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: #e6ebff; }
.bnt .e { font-size: 10px; margin-right: 3px; }
.bnr { display: flex; align-items: center; gap: 6px; margin-top: 2px; }
.brow2 { margin-top: 7px; }
.brh { display: flex; align-items: center; gap: 6px; margin-bottom: 3px; }
.bl.wide { flex: 1; width: auto; }
.mini .gen:first-child { border-top: 0; padding-top: 0; }

/* 16:9 poster */
html.poster, html.poster body { width: var(--W); height: var(--H); }
.contmark { break-after: avoid; }
.contmark .row { border: 0; padding: 2px 0 5px; opacity: .75; }
.contmark .title { font-size: 11px; letter-spacing: .4px; text-transform: uppercase; color: var(--ac); font-weight: 700; }
.contmark .title i { font-style: normal; color: #8b95b0; font-weight: 600; }
.sec.nextcol { break-before: column; }
.poster main { height: 100vh; min-height: 0; display: flex; flex-direction: column; padding: 16px 18px 14px; background:
  radial-gradient(900px 500px at 100% 0%, #6d4aff2e, transparent 70%),
  radial-gradient(800px 600px at 0% 30%, #12b5d822, transparent 70%),
  radial-gradient(900px 700px at 100% 100%, #f472b618, transparent 70%),
  linear-gradient(180deg, #0d1530, #0a1024 40%, #0b1129); }
.banner { flex: none; display: flex; gap: 14px; align-items: stretch; margin-bottom: 12px; }
.banner header { flex: 1.2; margin: 0; }
.banner header h1 { font-size: 26px; }
.banner .bp { flex: 1; margin: 0; display: flex; flex-direction: column; }
.banner .bp .people { flex: 1; align-content: flex-start; margin-bottom: 6px; }
.banner .bp .tiles { margin-bottom: 8px; }
.poster .cols { height: 108px; }
.flow { flex: 1; min-height: 0; column-gap: 14px; column-fill: auto; }
.flow > * { margin: 0 0 10px; }
.flow > .card, .flow > .tiles { break-inside: avoid; }
.flow > .tiles { margin-bottom: 10px; }
.flow .sec { box-decoration-break: clone; -webkit-box-decoration-break: clone; }
.flow .row, .flow .sk, .flow .st, .flow .bar, .flow .meta { break-inside: avoid; }
.flow .sk { break-after: avoid; }
.bn { display: grid; grid-template-columns: 1fr 140px; gap: 8px; align-items: center; margin-top: 6px; }
.bnr { margin-top: 0; }
"""


# ---------------------------------------------------------------- main

FRAGMENT_JS = """() => {
  const out = {};
  document.querySelectorAll('section.sec[data-sid]').forEach(s => {
    const head = s.querySelector(':scope > .sk');
    const tree = s.querySelector(':scope > .tree');
    if (!head || !tree) return;
    const home = Math.round(head.getBoundingClientRect().left);
    const lead = new Map();                        // column -> its first child
    [...tree.children].forEach(k => {
      const left = Math.round(k.getBoundingClientRect().left);
      if (!lead.has(left)) lead.set(left, k);
    });
    const add = [], placed = [];
    lead.forEach((k, left) => {
      if (left === home) return;                   // the column holding the header
      if (k.dataset.mark !== undefined) placed.push(+k.dataset.mark);
      else if (k.dataset.ix !== undefined) add.push(+k.dataset.ix);
    });
    const drop = [...tree.querySelectorAll(':scope > .contmark')]
      .map(m => +m.dataset.mark).filter(m => !placed.includes(m));
    if (add.length || drop.length) out[s.dataset.sid] = {add: add, drop: drop};
  });
  return out;
}"""

FITS_JS = """() => {
  const f = document.querySelector('.flow'), m = document.querySelector('main');
  return f.scrollWidth <= f.clientWidth + 1 && m.scrollHeight <= m.clientHeight + 1
      && document.documentElement.scrollWidth <= innerWidth + 1;
}"""

PROBE_H = 40000


def screenshot(root, stacks, repo, out_png, min_col=400, gap=14, pad=36, aspect=16 / 9, width=None):
	from playwright.sync_api import sync_playwright
	r = Renderer(root, stacks, repo)
	with sync_playwright() as pw:
		browser = pw.chromium.launch(channel="msedge")
		page = browser.new_page(viewport={"width": 1600, "height": 900}, device_scale_factor=2)
		html_path = HERE / "epic-render.html"

		def render(cols, h, breaks=None):
			w = width or round(pad + cols * min_col + gap * (cols - 1))
			col_w = (w - pad - gap * (cols - 1)) / cols
			r.set_breaks(breaks)
			doc = r.poster(w, h, cols, col_w)
			page.set_viewport_size({"width": w, "height": min(h, PROBE_H)})
			html_path.write_text(doc, encoding="utf-8")
			page.goto(html_path.as_uri(), wait_until="networkidle")
			page.wait_for_function("() => Array.from(document.images).every(i => i.complete)", timeout=15000)
			return w, doc

		def fit_height(cols, breaks=None, start=None):
			"""Shortest poster that holds everything at this column count. There is no
			fixed aspect ratio any more, so height is whatever the content asks for."""
			if start is None:
				# Given far more height than it needs, the flow stacks everything into one
				# column, so the last child's foot measures the content at this column
				# width. scrollHeight cannot: the box is taller than its contents.
				render(cols, PROBE_H, breaks)
				stack, chrome = page.evaluate("""() => {
					const f = document.querySelector('.flow'), top = f.getBoundingClientRect().top;
					const feet = [...f.children].map(k => k.getBoundingClientRect().bottom);
					return [Math.max(...feet) - top, innerHeight - f.clientHeight];
				}""")
				start = math.ceil(stack / cols) + chrome
			h = max(360, start)
			for _ in range(24):
				render(cols, h, breaks)
				if page.evaluate(FITS_JS):
					return h
				h = math.ceil(h * 1.05) + 8
			return h

		if width:
			cols = max(1, int((width - pad + gap) // (min_col + gap)))
			h = fit_height(cols)
		else:
			best = None
			for n in range(2, 9):
				hn = fit_height(n)
				wn = round(pad + n * min_col + gap * (n - 1))
				score = abs(math.log((wn / hn) / aspect))
				if best is None or score < best[0]:
					best = (score, n, hn)
			_, cols, h = best

		# A panel taller than one column continues in the next one. Without a header on
		# the continuation it reads as a handful of orphaned tasks, so measure where the
		# splits land, label them, and settle the layout again.
		breaks = {}
		for _ in range(6):
			w, doc = render(cols, h, breaks)
			if not page.evaluate(FITS_JS):
				h = fit_height(cols, breaks, start=h)
				w, doc = render(cols, h, breaks)
			moved = False
			for sid, v in page.evaluate(FRAGMENT_JS).items():
				sid = int(sid)
				was = breaks.get(sid, set())
				# A marker that no longer heads a column is stale: the row it labelled
				# shifted back, so drop it and take wherever the split landed instead.
				now = (was - set(v["drop"])) | set(v["add"])
				if now != was:
					breaks[sid], moved = now, True
			if not moved:
				break
		else:
			print("warning: panel continuations did not settle; some may be unlabelled", file=sys.stderr)

		page.set_viewport_size({"width": w, "height": h})
		page.screenshot(path=str(out_png), clip={"x": 0, "y": 0, "width": w, "height": h})
		(HERE / f"{out_png.stem}.html").write_text(doc, encoding="utf-8")
		marked = sum(len(v) for v in breaks.values())
		print(f"poster: {w}x{h} css px ({w * 2}x{h * 2} real), {cols} columns, "
			f"aspect {w / h:.2f}, {marked} panel continuation(s) labelled", file=sys.stderr)
		html_path.unlink(missing_ok=True)
		browser.close()
	return [(out_png, w, h, "poster")]


def main():
	ap = argparse.ArgumentParser(description="Render an epic infographic as one or more PNGs.")
	ap.add_argument("epic", type=int)
	ap.add_argument("--repo", default=None, help="owner/name; defaults to the repo in the current directory")
	ap.add_argument("--out-dir", default=str(DOWNLOADS))
	ap.add_argument("--min-col", type=int, default=400, help="column width in CSS px")
	ap.add_argument("--aspect", type=float, default=16 / 9, help="target width/height; the poster grows to fit either way")
	ap.add_argument("--width", type=int, default=None, help="force the poster width in CSS px instead of matching --aspect")
	ap.add_argument("--dump", action="store_true", help="also write the fetched tree as JSON")
	ap.add_argument("--from-json", help="render a tree saved by --dump instead of fetching")
	ap.add_argument("--no-open", action="store_true", help="don't open the output folder when done")
	a = ap.parse_args()
	if not a.repo:
		a.repo = subprocess.run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"],
			capture_output=True, text=True).stdout.strip()
		if not a.repo:
			raise SystemExit("no --repo given and the current directory is not a GitHub repo")

	if a.from_json:
		saved = json.loads(pathlib.Path(a.from_json).read_text(encoding="utf-8"))
		root, stacks = saved["root"], {int(k): tuple(v) for k, v in saved["stacks"].items()}
	else:
		root, stacks = build(a.repo, a.epic)
	if a.dump:
		(HERE / f"epic-{a.epic}.json").write_text(json.dumps({"root": root, "stacks": stacks}, indent=1, default=str), encoding="utf-8")

	base = f"epic-{a.epic}"
	run_dir = pathlib.Path(a.out_dir) / f"{base}-{dt.datetime.now():%Y-%m-%d_%H%M%S}"
	run_dir.mkdir(parents=True)
	for old in HERE.glob(f"{base}-*.html"):
		old.unlink()
	outs = screenshot(root, stacks, a.repo, run_dir / f"{base}.png", a.min_col, aspect=a.aspect, width=a.width)

	done, total, leaves = stats(root)
	counts = {}
	for l in leaves:
		counts[l["status"]] = counts.get(l["status"], 0) + 1
	summary = ", ".join(f"{counts[k]} {STATUS[k][1].lower()}" for k in STATUS if counts.get(k))
	for png, *_ in outs:
		print(png)
	print(f"#{a.epic}: {done}/{total} done ({summary}); {sum(1 for n in walk(root) if n is not root and is_epic(n))} sub-epics; {len(outs)} images")
	if not a.no_open:
		os.startfile(run_dir)


if __name__ == "__main__":
	main()
