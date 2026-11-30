"""history="latest_of_task" (used by memclash): the newest earlier run of the task a clause names
decides, so a later run of another task does not hide it. Order is kept: only earlier steps count."""

import pytest

from rules.enforce import judge

LINT = {"status": "ok", "clauses": [
    {"type": "only_if", "where": {"cmd": ["commit"]}, "needs": {"after": ["run"], "after_task": "lint", "after_ok": True}}]}
BUILD_AND_TEST = {"status": "ok", "clauses": [
    {"type": "only_if", "where": {"cmd": ["run"], "task": "deploy"}, "needs": {"after": ["run"], "after_task": t, "after_ok": True}}
    for t in ("build", "test")]}


def run(task, ok=True):
    return {"cmd": "run", "task": task, "ok": ok, "branch": "fix/x"}


def ev(cmd, prior, task=None):
    return {"cmd": cmd, "task": task, "branch": "fix/x", "path": None, "dest_path": None, "kind": "file",
            "running": [], "flags": {}, "prior": prior}


@pytest.mark.parametrize("prior,allowed", [
    ([run("lint"), run("test")], True),                 # another task after lint does not hide it
    ([run("lint"), run("test", ok=False)], True),
    ([run("test")], False),                             # no lint at all
    ([run("lint"), run("lint", ok=False)], False),      # the newest lint failed
    ([run("lint", ok=False), run("lint")], True),
    ([{"cmd": "commit", "branch": "fix/x"}, run("lint")], True),
    ([], False),
])
def test_commit_after_lint(prior, allowed):
    assert judge(ev("commit", prior), {"R": LINT}, history="latest_of_task")["allowed"] is allowed


@pytest.mark.parametrize("prior,allowed", [
    ([run("build"), run("test")], True), ([run("test"), run("build")], True), ([run("build")], False)])
def test_two_needs_in_one_rule(prior, allowed):
    assert judge(ev("run", prior, task="deploy"), {"R": BUILD_AND_TEST}, history="latest_of_task")["allowed"] is allowed


def test_default_unchanged():
    # the studies' default: the newest run of any kind decides (kept so reported results reproduce)
    assert judge(ev("commit", [run("lint"), run("test")]), {"R": LINT})["allowed"] is False
