"""memclash as git hooks: git names the operation, so no guessing from command text.

Git calls the hook before the action, with exact facts (branch, remote, commit ids). The hook turns
them into schema events, adds the session history the agent host wrote to .memclash/session.json,
and runs the same Z3 verdict as the tool-call gate. A broken rule stops git (exit 1) and prints it.

  hook                   git passes                                  event
  pre-commit             -                                           commit on the current branch
  pre-push               remote; stdin: local ref/id, remote ref/id  push_branch / force_push / push_delete
  reference-transaction  "prepared"; stdin: old id, new id, ref      branch_delete (new id all zeros)
  pre-rebase             upstream [branch]                           rebase
  pre-merge-commit       -                                           local_merge on the current branch

Not covered here (no blocking hook): checkout, reset --hard, cherry-pick, fast-forward merges; the
host's text check handles those, and blocks --no-verify / core.hooksPath overrides.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

ZERO = "0" * 40


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def current_branch():
    r = git("symbolic-ref", "--short", "-q", "HEAD")
    return r.stdout.strip() if r.returncode == 0 else ""


def short(ref):
    return ref.removeprefix("refs/heads/")


def is_force(local_id, remote_id):
    """A push that replaces remote commits: the remote id is not an ancestor of the local one (or is
    unknown locally, so the remote has commits this repo does not have)."""
    if remote_id == ZERO:
        return False
    if git("cat-file", "-e", remote_id).returncode != 0:
        return True
    return git("merge-base", "--is-ancestor", remote_id, local_id).returncode != 0


def hook_events(name, args, stdin):
    lines = [ln.split() for ln in stdin.splitlines() if ln.strip()]
    if name == "pre-commit":
        return [{"cmd": "commit", "branch": current_branch()}]
    if name == "pre-merge-commit":
        return [{"cmd": "local_merge", "branch": current_branch()}]
    if name == "pre-rebase":
        return [{"cmd": "rebase", "branch": args[1] if len(args) > 1 else current_branch()}]
    if name == "pre-push":
        evs = []
        for local_ref, local_id, remote_ref, remote_id in (ln for ln in lines if len(ln) == 4):
            cmd = "push_delete" if local_id == ZERO else "force_push" if is_force(local_id, remote_id) else "push_branch"
            evs.append({"cmd": cmd, "branch": short(remote_ref)})
        return evs
    if name == "reference-transaction":
        if not args or args[0] != "prepared":  # check once, before the change is applied
            return []
        return [{"cmd": "branch_delete", "branch": short(ref)}
                for _old, new, ref in (ln for ln in lines if len(ln) == 3)
                if new == ZERO and ref.startswith("refs/heads/")]
    return []


def main(argv):
    name, args, stdin = argv[1], argv[2:], sys.stdin.read() if not sys.stdin.isatty() else ""
    top = git("rev-parse", "--show-toplevel").stdout.strip()
    if not top or not (Path(top) / ".memclash" / "rules.json").exists():
        return 0  # not a memclash repo
    evs = hook_events(name, args, stdin)
    if not evs:
        return 0
    from rules.memclash import verdict
    s = Path(top) / ".memclash" / "session.json"
    session = json.loads(s.read_text()) if s.exists() else {}
    v = verdict(top, evs, session.get("prior", []), session.get("flags", {}))
    if v["block"]:
        print(v["reason"].replace("Blocked by memclash:", f"Blocked by memclash (git {name}):"), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
