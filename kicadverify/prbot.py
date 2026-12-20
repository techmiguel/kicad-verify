"""The PR bot: on a pull request that touches a .kicad_pcb, verify the changed boards and post
the findings as one PR comment that updates itself on every new push instead of piling up
comments. Runs inside GitHub Actions with the default GITHUB_TOKEN (pull-requests: write); it
never blocks the merge unless --fail-on-blocked is passed."""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__, config

MARKER = "<!-- kicad-verify:pr-comment"
MAX_COMMENT = 60000  # GitHub rejects comments over 65536 characters
ICON = {"FAILED": "\u274c", "NOT_VERIFIABLE": "\u2754", "VERIFIED": "\u2705", "NOT_RUN": "\u23f8\ufe0f"}
ROWS = 15  # table rows before "and N more"
REASONS = 120


class GitHub:
    """The GitHub REST calls the bot needs, on urllib so the package keeps no new dependency."""

    def __init__(self, token, repo, base="https://api.github.com"):
        self.token, self.repo, self.base = token, repo, base.rstrip("/")

    def call(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Accept": "application/vnd.github+json",
                                              "X-GitHub-Api-Version": "2022-11-28",
                                              "Authorization": f"Bearer {self.token}",
                                              "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        return None if method == "HEAD" or not data else json.loads(data)

    def files(self, pr, per_page=100):
        out, page = [], 1
        while True:
            got = self.call("GET", f"/repos/{self.repo}/pulls/{pr}/files?per_page={per_page}&page={page}") or []
            out += got
            if len(got) < per_page:
                return out
            page += 1

    def comments(self, pr, per_page=100):
        out, page = [], 1
        while True:
            got = self.call("GET", f"/repos/{self.repo}/issues/{pr}/comments?per_page={per_page}&page={page}") or []
            out += got
            if len(got) < per_page:
                return out
            page += 1

    def create_comment(self, pr, body):
        return self.call("POST", f"/repos/{self.repo}/issues/{pr}/comments", {"body": body})

    def update_comment(self, comment_id, body):
        return self.call("PATCH", f"/repos/{self.repo}/issues/comments/{comment_id}", {"body": body})


def changed_boards(files):
    """The .kicad_pcb files the PR actually changes; a deleted board has nothing to verify."""
    out, seen = [], set()
    for f in files or []:
        name = f.get("filename", "")
        if name.lower().endswith(".kicad_pcb") and f.get("status") != "removed" and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
    return sorted(out, key=str.lower)


def _row(r):
    icon = ICON.get(r["status"], r["status"])
    reason = (r.get("reason") or r.get("action") or "").split(" [", 1)[0]
    return f"| {icon} | {r['id']} | {_cut(reason, REASONS)} |"


def _cut(text, n):
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[:n - 3] + "..."


def render(reps, gate, run_url=None, extra=()):
    """One comment for every board changed by the PR: gate verdict, blockers, what stays unchecked."""
    L = [MARKER + " -->", ""]
    if extra:
        L += list(extra) + [""]
    for rep in reps:
        ver = rep.get("verification") or {}
        g = (ver.get("gates") or {}).get(gate) or {}
        s = (ver.get("summary") or {}).get("by_status") or {}
        verdict = "PASS" if g.get("pass") else "BLOCKED"
        L.append(f"## kicad-verify · {rep['project']} · `{gate}` gate: {verdict}")
        counts = "  ·  ".join(f"{k} {s.get(k, 0)}" for k in ("VERIFIED", "FAILED", "NOT_VERIFIABLE")
                              if s.get(k))
        if counts:
            L.append(counts)
        blockers = [b for b in (g.get("blockers") or []) if b.get("status") != "NOT_VERIFIABLE"]
        unsure = [b for b in (g.get("blockers") or []) if b.get("status") == "NOT_VERIFIABLE"]
        if blockers:
            L += ["", "| Status | Requirement | Finding |", "|---|---|---|"]
            L += [_row(b) for b in blockers[:ROWS]]
            if len(blockers) > ROWS:
                L.append(f"| … | … | and {len(blockers) - ROWS} more |")
        if unsure:
            L += ["", f"Could not decide ({len(unsure)}) - a missing input, not a defect:",
                  *(f"- {b['id']}: {_cut(b.get('action') or b.get('reason') or '', REASONS)}"
                    for b in unsure[:ROWS])]
            if len(unsure) > ROWS:
                L.append(f"- … and {len(unsure) - ROWS} more")
        if g.get("pass") and not unsure:
            L += ["", "Nothing failed and nothing is missing its evidence."]
    L += ["", "---",
          "Waivers are respected: a waived requirement passes with its reason on record. Full report"
          + (f" in the [workflow run]({run_url})" if run_url else "") + ". "
          f"kicad-verify {__version__} \u00b7 `kicadverify pr-comment`"]
    body = "\n".join(L)
    tail = "\n\n… report truncated; see the workflow run for the full text."
    if len(body) > MAX_COMMENT:
        body = body[:max(0, MAX_COMMENT - len(tail))] + tail
    return body


def _analyse(root, fast):
    from . import cli
    rep, _ = cli.analyse(root, "fast" if fast else "full")
    return rep


def verify_changed(boards, fast=False, analyse=None):
    """(rep, ...) per changed board; (board, message) when a board could not be verified."""
    analyse = analyse or _analyse
    reps, failed = [], []
    for name in boards:
        root = config.find_root(Path(name).parent)[0]
        if root is None:
            failed.append((name, "no KiCad project found for this board"))
            continue
        try:
            reps.append(analyse(root, fast))
        except Exception as e:  # noqa: BLE001 one broken board must not kill the others
            failed.append((name, f"verification failed: {e}"))
    return reps, failed


def run(gate="dev", fail_on_blocked=False, fast=False, gh=None, event=None, analyse=None):
    """CLI entry: read the Actions event, verify the changed boards, upsert the PR comment."""
    event_name = os.environ.get("GITHUB_EVENT_NAME") or ("pull_request" if event else None)
    if gh is None:
        token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
        base = os.environ.get("GITHUB_API_URL") or "https://api.github.com"
        gh = GitHub(token, repo, base) if token and repo else None
    if not event_name or not gh or event_name not in ("pull_request", "pull_request_target"):
        print("kicad-verify pr-comment: not a pull_request run (or no token/repo); nothing to do.")
        return 0
    payload = event or json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    pr = payload.get("number")
    if not pr or payload.get("pull_request", {}).get("state") == "closed":
        print("no open pull request in this event; nothing to do.")
        return 0
    boards = changed_boards(gh.files(pr))
    if not boards:
        print("no .kicad_pcb changed in this pull request; nothing to do.")
        return 0
    reps, failed = verify_changed(boards, fast, analyse)
    if failed:
        print("could not verify: " + "; ".join(f"{b}: {m}" for b, m in failed), file=sys.stderr)
    if not reps and failed:
        return 2  # every changed board failed to even load: a config problem, say so loudly
    run_url = None
    if os.environ.get("GITHUB_RUN_ID"):
        run_url = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{gh.repo}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    extra = ["> Could not verify: " + "; ".join(f"**{b}**: {m}" for b, m in failed)] if failed else []
    body = render(reps, gate, run_url, extra)
    blocked = any(not ((r.get("verification") or {}).get("gates", {}).get(gate) or {}).get("pass", True)
                  for r in reps)
    try:
        mine = next((c for c in gh.comments(pr) if MARKER in (c.get("body") or "")), None)
        if mine:
            gh.update_comment(mine["id"], body)
            print(f"updated the kicad-verify comment on PR #{pr}.")
        else:
            gh.create_comment(pr, body)
            print(f"commented the kicad-verify findings on PR #{pr}.")
    except urllib.error.HTTPError as e:
        print(f"GitHub refused the comment ({e.code}): on a fork PR the default token cannot write "
              "comments. Nothing failed; run the bot from the base repository's workflow.", file=sys.stderr)
        return 0
    return 1 if fail_on_blocked and blocked else 0
