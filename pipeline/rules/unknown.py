"""Shell commands the gate cannot map to events, and whether they touch what a rule is about.

The gate maps known commands (git, rm, mv, task runners) to events and checks them exactly. Any other
command is "unknown": it could do anything, so it cannot be checked. Instead of allowing it silently,
the host asks the user when the unknown command mentions a watched word: a path, branch, task or
action named by one of the repo's gate rules. Unknown commands that mention none are allowed.

Watched words come from the compiled gate rules' fields; the only fixed part is the word list for
the schema's actions and tasks (ACTION_WORDS, TASK_FORMS), written once for every repo.
  PYTHONPATH=pipeline uv run python -m rules.unknown <repo> '<shell command>'
"""

import json
import re
import sys
from fnmatch import fnmatch
from pathlib import Path

from rules.events import is_file_command, is_git, simple_commands, task_of

# shell words for the schema's actions (only actions with a distinctive word; read/edit/create are
# file tools and are covered by the paths a rule names)
ACTION_WORDS = {
    "commit": {"commit"}, "stage": {"add"}, "push": {"push"}, "push_branch": {"push"},
    "force_push": {"push", "force"}, "push_delete": {"push"}, "merge": {"merge"}, "local_merge": {"merge"},
    "pr_merge": {"merge"}, "pr_create": {"pr"}, "branch_create": {"branch"}, "branch_delete": {"branch"},
    "any_branch_delete": {"branch"}, "checkout": {"checkout", "switch"}, "pull": {"pull"},
    "rebase": {"rebase"}, "reset_hard": {"reset"}, "cherry_pick": {"cherry"}, "fetch": {"fetch"},
    "worktree_add": {"worktree"}, "worktree_remove": {"worktree"}, "delete": {"rm", "unlink", "delete", "remove"},
    "move": {"mv", "rename", "move"},
}
TASK_FORMS = {"test": {"test", "tests", "spec", "specs", "__tests__"}, "build": {"build"}, "lint": {"lint"},
              "format": {"format", "fmt"}, "deploy": {"deploy"}, "migrate": {"migrate", "migration", "migrations"},
              "publish": {"publish", "release"}, "restart": {"restart"}}
# commands that only look at things (a path they print is still checked by the path words: `cat .env`)
HARMLESS = {"ls", "pwd", "echo", "printf", "cd", "true", "false", "which", "wc", "head", "tail", "cat",
            "grep", "rg", "find", "sort", "uniq", "diff", "date", "env", "sleep", "test", "[", "basename",
            "dirname", "realpath", "tree", "file", "stat", "du", "df", "whoami", "uname"}
PIECES = re.compile(r"[\s/\\,:;=\"'`()\[\]{}<>|&$?!@#%^+~]+")  # keeps "." and "*": file names stay whole
SCRIPT_BYTES = 65536


def pieces(text):
    """File-name pieces ("price.test.js", ".env") and their dot parts ("price", "test", "js")."""
    ps = {p.lower() for p in PIECES.split(text) if p}
    return ps | {d for p in ps for d in p.split(".") if d}


def path_parts(p):
    """Fixed parts of a rule path, matched as whole file names: migrations/* -> migrations,
    .env.* -> .env.*, package.json -> package.json (a glob part is matched with fnmatch)."""
    return [x.lower() for x in p.split("/") if x and x != "*" and x != "**"]


def watch_terms(rules):
    """{word: why} from the gate rules: paths, branches, tasks and actions their clauses name."""
    terms = {}
    for r in rules:
        for c in r["translation"].get("clauses") or []:
            for part in (c.get("where") or {}, c.get("needs") or {}):
                for p in (part.get("path") or []) + (part.get("after_path") or []):
                    for w in path_parts(p):
                        terms.setdefault(w, f"path {p} ({r['id']})")
                for k in ("branch", "after_branch"):
                    for w in path_parts(part.get(k) or ""):
                        terms.setdefault(w, f"branch {part[k]} ({r['id']})")
                for t in [part.get("task"), part.get("after_task")]:
                    for w in TASK_FORMS.get(t, set()):
                        terms.setdefault(w, f"task {t} ({r['id']})")
                for a in (part.get("cmd") or []) + (part.get("after") or []):
                    for w in ACTION_WORDS.get(a, set()):
                        terms.setdefault(w, f"action {a} ({r['id']})")
    return terms


def is_known(w):
    """The gate maps this simple command to events (git, file or task level), or it only reads."""
    return is_git(w) or is_file_command(w) or Path(w[0]).name in HARMLESS or bool(task_of(w))


def unknown_parts(command):
    """The simple commands in a shell command line that the gate cannot map."""
    return [w for w in simple_commands(command) if not is_known(w)]


def relevant(w, terms, repo):
    """Watched words an unknown simple command mentions, including in a script file it runs."""
    def match(text):
        ps = pieces(text)
        return {t for t in terms if t in ps or (any(c in t for c in "*?[") and any(fnmatch(x, t) for x in ps))}
    found = match(" ".join(w))
    for a in w:
        p = Path(repo) / a
        try:
            if p.is_file() and p.stat().st_size <= SCRIPT_BYTES:
                found |= match(p.read_text(errors="ignore"))
        except OSError:
            pass
    return sorted(found)


def ask(command, rules, repo):
    """[{"command", "matched", "why"}] for unknown parts that mention a watched word."""
    terms = watch_terms(rules)
    res = []
    for w in unknown_parts(command):
        m = relevant(w, terms, repo)
        if m:
            res.append({"command": " ".join(w), "matched": m, "why": [terms[x] for x in m]})
    return res


if __name__ == "__main__":
    from rules.memclash import load_rules
    repo = sys.argv[1]
    rules = [r for r in load_rules(repo) if r["gate"]]
    if len(sys.argv) > 2:
        print(json.dumps(ask(sys.argv[2], rules, repo), indent=1))
    else:
        print(json.dumps(watch_terms(rules), indent=1))
