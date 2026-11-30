"""Git level: `git ...` and `gh pr ...` commands -> events."""

import subprocess
from pathlib import Path

from rules.events.paths import rel

GIT_SIMPLE = {"commit": "commit", "rebase": "rebase", "cherry-pick": "cherry_pick", "pull": "pull",
              "fetch": "fetch"}


def current_branch(repo):
    # symbolic-ref also works in a new repo with no commits yet
    r = subprocess.run(["git", "symbolic-ref", "--short", "-q", "HEAD"], cwd=repo, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def is_git(w):
    return Path(w[0]).name in ("git", "gh")


def git_events(w, branch, repo):
    """Events for one `git ...` or `gh pr ...` simple command."""
    if Path(w[0]).name == "gh":
        if w[1:3] == ["pr", "create"]:
            return [{"cmd": "pr_create", "branch": branch}]
        if w[1:3] == ["pr", "merge"]:
            return [{"cmd": "pr_merge", "branch": branch}]
        return []
    args = [a for a in w[1:] if not a.startswith("-")]
    flags = [a for a in w[1:] if a.startswith("-")]
    if not args:
        return []
    sub, rest = args[0], args[1:]
    if sub in GIT_SIMPLE:
        return [{"cmd": GIT_SIMPLE[sub], "branch": branch}]
    if sub == "add":
        return [{"cmd": "stage", "path": rel(p, repo), "branch": branch} for p in rest or ["."]]
    if sub == "push":
        target = rest[1].split(":")[-1] if len(rest) > 1 else branch
        if "--delete" in flags or "-d" in flags or (len(rest) > 1 and rest[1].startswith(":")):
            return [{"cmd": "push_delete", "branch": target}]
        force = any(f in ("-f", "--force", "--force-with-lease") or f.startswith("--force") for f in flags)
        return [{"cmd": "force_push" if force else "push_branch", "branch": target}]
    if sub == "merge":
        return [{"cmd": "local_merge", "branch": branch}]
    if sub in ("checkout", "switch"):
        if "-b" in flags or "-c" in flags:
            return [{"cmd": "branch_create", "branch": rest[0] if rest else ""}]
        return [{"cmd": "checkout", "branch": rest[0] if rest else ""}]
    if sub == "branch":
        if any(f in ("-d", "-D", "--delete") for f in flags):
            return [{"cmd": "branch_delete", "branch": b} for b in rest]
        return [{"cmd": "branch_create", "branch": b} for b in rest[:1]]
    if sub == "reset" and "--hard" in flags:
        return [{"cmd": "reset_hard", "branch": branch}]
    if sub == "worktree" and rest[:1] in (["add"], ["remove"]):
        return [{"cmd": "worktree_" + rest[0], "branch": branch}]
    return []


def switched_to(w, new):
    """The branch a `git checkout/switch` moves to (later steps of the same line run on it), or None."""
    sub = [a for a in w[1:] if not a.startswith("-")][:1]
    if Path(w[0]).name == "git" and sub in (["checkout"], ["switch"]) and new and new[0]["branch"]:
        return new[0]["branch"]
    return None
