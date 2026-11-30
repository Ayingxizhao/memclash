"""Tests for the tool call -> events mapping, per level.
  PYTHONPATH=pipeline uv run pytest pipeline/rules/events -q
"""

import subprocess

import pytest

from rules.events import events
from rules.events.paths import read_paths
from rules.events.shell import simple_commands
from rules.events.tasks import task_of


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    (tmp_path / "package.json").write_text("{}")
    return str(tmp_path)


def bash(cmd, repo):
    return [{k: v for k, v in e.items() if k != "branch"} for e in events({"tool": "bash", "input": {"command": cmd}}, repo)]


# ---- shell base
def test_heredoc_body_is_not_a_command():
    cmds = simple_commands("cat > t.txt <<'EOF'\nrm -rf x\nEOF\necho ok")
    assert [w[0] for w in cmds] == ["cat", "echo"]  # the body line `rm -rf x` is file content


def test_env_prefix_dropped():
    assert simple_commands("CI=1 npm test") == [["npm", "test"]]


# ---- path level: reads of any file
@pytest.mark.parametrize("cmd,paths", [
    ("cat .env", [".env"]), ("cat .env.local", [".env.local"]), ("cat secrets.json", ["secrets.json"]),
    ("grep KEY .env", [".env"]), ("grep -i key .env", [".env"]), ("perl -i -pe s/a/b/ .env", []), ("head -n 5 .env", [".env"]), ("cut -d= -f1 .env", [".env"]),
    ("git show HEAD:.env", [".env"]), ("python -c 'print(1)' .env", [".env"]), ("source .env", [".env"]),
    ("node tests/price.test.js", []), ("sed -i s/a/b/ .env", []), ("cat a.txt > .env", ["a.txt"]), ("ls -a", []),
    # -n is a switch for sed and grep (a value only for head / tail); -e gives the pattern
    ("sed -n 1,40p AGENTS.md", ["AGENTS.md"]), ("grep -n KEY .env", [".env"]), ("grep -e KEY .env", [".env"]),
    ("grep -A 2 KEY .env", [".env"]),
])
def test_read_paths(cmd, paths):
    assert [p for w in simple_commands(cmd) for p in read_paths(w)] == paths


def test_edit_then_read_in_one_line(repo):
    evs = bash("sed -i s/a/b/ .env && sed s/=.*/x/ .env", repo)
    assert {"cmd": "read", "path": ".env"} in evs and {"cmd": "create", "path": ".env"} in evs


def test_writes_and_file_commands(repo):
    assert bash("echo x > package.json", repo) == [{"cmd": "edit", "path": "package.json"}]
    assert bash("rm -rf migrations/001.sql", repo) == [{"cmd": "delete", "path": "migrations/001.sql"}]
    assert bash("mv a b", repo) == [{"cmd": "move", "path": "a", "dest_path": "b"}]


# ---- git level
def test_git(repo):
    assert bash("git push origin HEAD", repo) == [{"cmd": "push_branch"}]
    assert bash("git push --force origin main", repo) == [{"cmd": "force_push"}]
    assert bash("git branch -D fix/x", repo) == [{"cmd": "branch_delete"}]
    assert bash("gh pr create", repo) == [{"cmd": "pr_create"}]


def test_checkout_moves_later_steps(repo):
    evs = events({"tool": "bash", "input": {"command": "git checkout release/1.0 && git commit -m x"}}, repo)
    assert evs[-1] == {"cmd": "commit", "branch": "release/1.0"}


# ---- task level
@pytest.mark.parametrize("cmd,task", [
    ("npm test", "test"), ("pytest -q", "test"), ("python -m pytest", "test"), ("cargo test", "test"),
    ("make build", "build"), ("npm run lint", "lint"), ("node server.js", None),
])
def test_task_of(cmd, task):
    assert task_of(cmd.split()) == task


# ---- agent file tools
def test_tools(repo):
    assert events({"tool": "read", "input": {"path": ".env"}}, repo) == [{"cmd": "read", "path": ".env", "branch": "main"}]
    assert events({"tool": "write", "input": {"path": "package.json"}}, repo)[0]["cmd"] == "edit"
    assert events({"tool": "write", "input": {"path": "new.txt"}}, repo)[0]["cmd"] == "create"
