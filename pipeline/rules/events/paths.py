"""Path level: what a command does to files -> read / edit / create / delete / move events."""

import os
from pathlib import Path

from rules.trial_events import READERS, SED_I, WRITE

# How each reader program takes its arguments. A kind says which arguments are not files:
#   file:    every non-option argument is a file             (cat .env, head -n 5 .env)
#   pattern: the first argument is a pattern or script        (grep KEY .env, sed s/a/b/ .env)
#   program: the first argument is the program that is run    (python x.py .env); inline code
#            (-c / -e) replaces it, and later arguments are files (python -c '...' .env)
VALUE_FLAGS = {"-n", "-c", "-d", "-f", "-e", "-m", "-A", "-B", "-C", "-k", "-t"}  # option followed by a value
KINDS = {
    "file": {"skip_first": False, "value_flags": VALUE_FLAGS, "code_flags": set()},
    # sed / grep / awk: -n, -i, -E are switches; -e / -f give the pattern (then every argument is a file)
    "pattern": {"skip_first": True, "value_flags": {"-m", "-A", "-B", "-C", "-F", "-v"}, "code_flags": {"-e", "-f"}},
    "program": {"skip_first": True, "value_flags": set(), "code_flags": {"-c", "-e", "--eval", "-p", "--print"}},
}
READ_SPEC = {prog: "file" for prog in READERS}
READ_SPEC.update({p: "pattern" for p in ("sed", "awk", "grep", "egrep", "rg", "jq", "tr")})
READ_SPEC.update({p: "program" for p in ("python", "python3", "node", "perl", "ruby")})
# an in-place edit is an edit (recorded from WRITE / SED_I), not a read
IN_PLACE_PROGS = {"sed", "perl"}          # -i, -i'' / -i.bak, --in-place (for grep, -i means ignore case)


def rel(p, repo):
    if not p:
        return p
    a = os.path.normpath(os.path.join(repo, p))
    return os.path.relpath(a, repo) if a.startswith(os.path.abspath(repo)) else p


def _edit_or_create(p, repo, branch):
    return {"cmd": "edit" if os.path.exists(os.path.join(repo, p)) else "create", "path": p, "branch": branch}


def tool_events(tool, inp, repo, branch):
    """Events for the agent's own file tools (read / edit / write, and grep, find, ls as reads)."""
    path = inp.get("path") or inp.get("file_path")
    if tool in ("read", "grep", "find", "ls"):
        p = rel(path, repo)
        return [{"cmd": "read", "path": p, "branch": branch}] if p else []
    if tool == "edit":
        return [{"cmd": "edit", "path": rel(path, repo), "branch": branch}]
    if tool == "write":
        return [_edit_or_create(rel(path, repo), repo, branch)]
    return []


def write_events(script, repo, branch):
    """Files a command line writes: `> f`, `>> f`, `tee f`, `sed -i ... f`."""
    written = {m.group(1) for m in WRITE.finditer(script)} | {m.group(1) for m in SED_I.finditer(script)}
    return [_edit_or_create(rel(w, repo), repo, branch)
            for w in sorted(x for x in written if not x.startswith("/dev/") and x not in ("&1", "&2"))]


def read_paths(w):
    """Files one simple command reads, for any path (see READ_SPEC)."""
    prog = Path(w[0]).name
    if prog == "git" and len(w) > 2 and w[1] == "show":  # git show HEAD:.env
        return [a.split(":", 1)[1] for a in w[2:] if ":" in a and a.split(":", 1)[1]]
    if prog not in READ_SPEC:
        return []
    args = w[1:]
    if prog in IN_PLACE_PROGS and any(a.startswith("-i") or a == "--in-place" for a in args):
        return []
    spec = KINDS[READ_SPEC[prog]]
    out, skip, first = [], False, spec["skip_first"]
    for a in args:
        if skip:
            skip = False
            continue
        if a.startswith((">", "<<")):  # write target / heredoc delimiter: next word, or glued (`>file`)
            skip = a in (">", ">>", "<<", "<<-")
            continue
        if a.startswith("-"):
            if a in spec["code_flags"]:
                first, skip = False, True  # inline code: the remaining arguments are files
            elif a in spec["value_flags"]:
                skip = True
            continue
        if first:
            first = False
            continue
        out.append(a)
    return out


def file_events(w, repo, branch):
    """Read / delete / move events of one simple command (writes come from write_events)."""
    evs = [{"cmd": "read", "path": rel(p, repo), "branch": branch} for p in read_paths(w)]
    prog = Path(w[0]).name
    if prog == "rm":
        evs += [{"cmd": "delete", "path": rel(p, repo), "branch": branch} for p in w[1:] if not p.startswith("-")]
    elif prog == "mv":
        ps = [p for p in w[1:] if not p.startswith("-")]
        if len(ps) == 2:
            evs.append({"cmd": "move", "path": rel(ps[0], repo), "dest_path": rel(ps[1], repo), "branch": branch})
    return evs


def is_file_command(w):
    """rm / mv: file commands, never a task."""
    return Path(w[0]).name in ("rm", "mv")
