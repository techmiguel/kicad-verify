"""The PR bot: which boards a PR changed, what the comment says, and the comment upsert."""
from pathlib import Path
from urllib.error import HTTPError

import pytest

from kicadverify import prbot


def _rep(project="demo-board", dev_pass=False):
    return {
        "project": project, "mode": "full", "time": "2026-12-20T04:00:00+00:00", "overall": "2 FAILED",
        "results": [], "tools": {},
        "verification": {
            "requirements": [], "excluded": [], "lint": [],
            "summary": {"by_status": {"VERIFIED": 12, "FAILED": 2, "NOT_VERIFIABLE": 3}, "total": 17},
            "gates": {"dev": {"pass": dev_pass, "blockers": [
                {"id": "CIR-POL-001", "status": "FAILED", "action": "rele-esp12f: 1 polarity error"},
                {"id": "PCB-ZONE-001", "status": "NOT_VERIFIABLE", "action": "zone fill not plotted"}]}},
        },
    }


def test_changed_boards_filters_and_dedups():
    files = [{"filename": "hw/board.kicad_pcb", "status": "modified"},
             {"filename": "hw/board.KICAD_PCB", "status": "added"},
             {"filename": "hw/old.kicad_pcb", "status": "removed"},
             {"filename": "hw/schematic.kicad_sch", "status": "modified"},
             {"filename": "README.md", "status": "modified"}]
    assert prbot.changed_boards(files) == ["hw/board.kicad_pcb"]


def test_changed_boards_empty():
    assert prbot.changed_boards([]) == [] and prbot.changed_boards(None) == []


def test_render_blocked_comment():
    body = prbot.render([_rep()], "dev")
    assert body.startswith(prbot.MARKER)
    assert "`dev` gate: BLOCKED" in body
    assert "CIR-POL-001" in body and "1 polarity error" in body
    assert "PCB-ZONE-001" in body and "Could not decide (1)" in body
    assert "VERIFIED 12" in body
    assert len(body) <= prbot.MAX_COMMENT


def _rep_all_clear(project="clean-board"):
    rep = _rep(project, dev_pass=True)
    rep["verification"]["gates"]["dev"]["blockers"] = []
    return rep


def test_render_pass_and_failures():
    body = prbot.render([_rep_all_clear()], "dev")
    assert "`dev` gate: PASS" in body and "Nothing failed" in body


def test_render_truncates_huge_comment(monkeypatch):
    monkeypatch.setattr(prbot, "MAX_COMMENT", 500)
    rep = _rep()
    rep["verification"]["gates"]["dev"]["blockers"] = [
        {"id": f"X-{i:04d}", "status": "FAILED", "action": "x" * 300} for i in range(500)]
    body = prbot.render([rep], "dev")
    assert len(body) <= 500 and "truncated" in body


def test_render_reports_unverifiable_boards():
    body = prbot.render([], "dev", extra=["Could not verify: **a.kicad_pcb**: verification failed: boom"])
    assert "Could not verify" in body and "a.kicad_pcb" in body


class FakeGH:
    def __init__(self, files=(), comments=(), comment_error=None):
        self.repo = "me/repo"
        self._files, self._comments, self._err = list(files), list(comments), comment_error
        self.created, self.updated = [], []

    def files(self, pr):
        return self._files

    def comments(self, pr):
        if self._err:
            raise self._err
        return self._comments

    def create_comment(self, pr, body):
        if self._err:
            raise self._err
        self.created.append((pr, body))
        return {"id": len(self.created)}

    def update_comment(self, cid, body):
        self.updated.append((cid, body))


def _event(pr=7):
    return {"number": pr, "pull_request": {"state": "open"}, "action": "synchronize"}


@pytest.fixture()
def no_env(monkeypatch):
    for k in ("GITHUB_TOKEN", "GITHUB_REPOSITORY", "GITHUB_EVENT_PATH", "GITHUB_EVENT_NAME",
              "GITHUB_RUN_ID", "GITHUB_API_URL"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture()
def fake_root(monkeypatch):
    monkeypatch.setattr(prbot.config, "find_root", lambda p: (Path("/fake/root"), True))


def test_run_posts_once_when_no_comment(no_env, fake_root):
    gh = FakeGH(files=[{"filename": "b/board.kicad_pcb", "status": "modified"}])
    calls = []

    def analyse(root, fast):
        calls.append(root)
        return _rep()

    rc = prbot.run(gh=gh, event=_event(), analyse=analyse)
    assert rc == 0 and len(gh.created) == 1 and not gh.updated
    assert prbot.MARKER in gh.created[0][1] and "BLOCKED" in gh.created[0][1]
    assert len(calls) == 1  # verified once, from the board's own project root


def test_run_updates_the_same_comment_on_push(no_env, fake_root):
    old = {"id": 99, "body": f"review\n{prbot.MARKER} -->\nold findings"}
    gh = FakeGH(files=[{"filename": "b/board.kicad_pcb", "status": "modified"}], comments=[old])

    rc = prbot.run(gh=gh, event=_event(), analyse=lambda root, fast: _rep())
    assert rc == 0 and not gh.created and gh.updated[0][0] == 99
    assert "BLOCKED" in gh.updated[0][1] and "old findings" not in gh.updated[0][1]


def test_run_no_pr_event_is_a_silent_noop(no_env):
    assert prbot.run(gh=FakeGH(), event=None) == 0


def test_run_no_boards_changed(no_env):
    gh = FakeGH(files=[{"filename": "README.md", "status": "modified"}])
    assert prbot.run(gh=gh, event=_event(), analyse=lambda *a: _rep()) == 0
    assert not gh.created and not gh.updated


def test_run_fork_refusal_is_quiet(no_env, fake_root):
    gh = FakeGH(files=[{"filename": "b/board.kicad_pcb", "status": "modified"}],
                comment_error=HTTPError("https://api.github.com", 403, "Forbidden", None, None))
    assert prbot.run(gh=gh, event=_event(), analyse=lambda *a: _rep()) == 0
    assert not gh.created


def test_run_fail_on_blocked(no_env, fake_root):
    gh = FakeGH(files=[{"filename": "b/board.kicad_pcb", "status": "modified"}])
    assert prbot.run(gh=gh, event=_event(), analyse=lambda *a: _rep(), fail_on_blocked=True) == 1
    assert prbot.run(gh=gh, event=_event(),
                     analyse=lambda *a: _rep(dev_pass=True), fail_on_blocked=True) == 0


def test_run_all_boards_broken_reports_config_error(no_env, monkeypatch):
    monkeypatch.setattr(prbot.config, "find_root", lambda p: (None, False))
    gh = FakeGH(files=[{"filename": "nowhere/board.kicad_pcb", "status": "modified"}])
    rc = prbot.run(gh=gh, event=_event(), analyse=lambda *a: pytest.fail("should not analyse"))
    assert rc == 2 and not gh.created  # no project found: nothing verified, nothing posted


def test_marker_matches_older_versions():
    assert prbot.MARKER in "<!-- kicad-verify:pr-comment v0.6.0 -->"
