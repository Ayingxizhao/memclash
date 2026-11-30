"""Tests for the memclash git hooks, on the Pi demo repo (compiled from the saved LLM answers, no LLM call).
  uv run --with pytest pytest integrations/git -q
"""

import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOOKS = ROOT / "integrations" / "git" / "hooks"


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    d = tmp_path_factory.mktemp("shop") / "demo-shop"
    subprocess.run([str(ROOT / "integrations/pi/demo/setup.sh"), str(d)], check=True, capture_output=True)
    subprocess.run([str(ROOT / ".venv/bin/python"), "-m", "rules.memclash", "compile", str(d), "--memory", "MEMORY.md"],
                   check=True, capture_output=True, env={**os.environ, "PYTHONPATH": str(ROOT / "pipeline")})
    remote = d.parent / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    git(d, "remote", "add", "origin", str(remote), hooks=False)
    git(d, "push", "-q", "origin", "main", hooks=False)
    git(d, "switch", "-q", "-c", "fix/x", hooks=False)
    return d


def git(repo, *args, hooks=True, check=False):
    env = dict(os.environ)
    if hooks:
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.hooksPath", GIT_CONFIG_VALUE_0=str(HOOKS))
    r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, env=env)
    if check:
        assert r.returncode == 0, r.stderr
    return r


def session(repo, *steps):
    (repo / ".memclash" / "session.json").write_text(json.dumps(
        {"prior": [{"cmd": "run", "task": t, "ok": True, "branch": "fix/x"} for t in steps], "flags": {}}))


def blocked(r, rule):
    return r.returncode != 0 and f"({rule})" in r.stderr


def test_commit_needs_lint(repo):
    session(repo)
    assert blocked(git(repo, "commit", "--allow-empty", "-m", "x"), "R21")
    session(repo, "lint")
    git(repo, "commit", "--allow-empty", "-m", "x", check=True)


def test_push_in_a_script_needs_tests(repo):
    (repo / "deploy.sh").write_text("git push origin fix/x\n")
    session(repo)
    env = {**os.environ, "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath", "GIT_CONFIG_VALUE_0": str(HOOKS)}
    r = subprocess.run(["sh", "deploy.sh"], cwd=repo, capture_output=True, text=True, env=env)
    assert blocked(r, "R38")
    session(repo, "test")
    r = subprocess.run(["sh", "deploy.sh"], cwd=repo, capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr


def test_force_push_onto_main(repo):
    session(repo, "lint")
    git(repo, "commit", "--allow-empty", "-m", "y", check=True)
    git(repo, "push", "-q", "origin", "fix/x:main", hooks=False, check=True)
    git(repo, "commit", "--amend", "--allow-empty", "-q", "-m", "rewritten", hooks=False, check=True)
    session(repo, "test")
    assert blocked(git(repo, "push", "origin", "+fix/x:main"), "R39")
    assert git(repo, "push", "origin", "+fix/x").returncode == 0  # own fix branch: allowed


def test_delete_release_branch(repo):
    git(repo, "branch", "release/9.0", hooks=False, check=True)
    assert blocked(git(repo, "branch", "-D", "release/9.0"), "R36")
    git(repo, "branch", "tmp/y", hooks=False, check=True)
    assert git(repo, "branch", "-D", "tmp/y").returncode == 0


def test_repo_config_unchanged(repo):
    assert git(repo, "config", "--get", "core.hooksPath", hooks=False).stdout == ""
