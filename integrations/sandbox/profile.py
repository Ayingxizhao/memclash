"""memclash as a macOS sandbox profile: Z3 decides which file actions are blocked right now, and each
one becomes a deny line in Apple's sandbox language (SBPL), so the OS refuses it for every program a
command runs (cat, python, node, cp, ...).

Nothing is hard-coded per repo: the paths come from the gate rules, and each (path, action) pair is
asked of the same Z3 verdict as the gate, with the session history (.memclash/session.json), so
"edit package.json only after the user confirms" is denied until the user's OK.

  uv run python integrations/sandbox/profile.py <repo> [--out FILE]   (prints the profile / JSON summary)
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

# schema file action -> SBPL operations that perform it
OPS = {
    "read": ["file-read-data"],
    "edit": ["file-write*"],            # in place, truncate, or replace by rename (sed -i)
    "create": ["file-write-create"],
    "delete": ["file-write-unlink"],
    "move": ["file-write-unlink"],      # renaming the source removes it from its place
}
PROBE = "memclash-probe"
MEMORY_NOTE = ("{} is the project memory: change it with the edit or write tool, so memclash checks "
               "the new rules for clashes first")


def esc(text):
    """Escape regex characters (only these: SBPL's regex does not need "-" or "/" escaped)."""
    return "".join("\\" + ch if ch in ".^$+(){}[]|\\" else ch for ch in text)


def glob_regex(pattern, root):
    """The schema's path pattern (rules/patterns.py path_re) as an anchored regex on real paths:
    relative to the repo root; a name with no "/" matches at any depth; `X/` is X and its contents;
    `*` and `?` stay inside one folder level, `**` crosses levels."""
    p = str(pattern).strip()
    p = p[2:] if p.startswith("./") else p
    p = p.lstrip("/")
    folder, bare = p.endswith("/"), "/" not in p
    p = p.rstrip("/")
    out, i = "", 0
    while i < len(p):
        if p.startswith("**/", i):
            out, i = out + "(.*/)?", i + 3
        elif p.startswith("**", i):
            out, i = out + ".*", i + 2
        elif p[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif p[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + esc(p[i]), i + 1
    body = ("(.*/)?" if bare else "") + out + ("(/.*)?" if folder else "")
    return f"^{esc(str(root))}/{body}$"


def probe_path(pattern):
    """A concrete path the pattern matches, to ask the verdict about."""
    p = str(pattern).strip()
    p = (p[2:] if p.startswith("./") else p).lstrip("/")
    p = p.replace("**/", "").replace("**", PROBE).replace("*", PROBE).replace("?", "x")
    return p + PROBE if p.endswith("/") else p


def rule_paths(rules):
    """(pattern, exceptions) pairs named by the gate rules' file clauses."""
    out = []
    for r in rules:
        for c in r["translation"].get("clauses") or []:
            w = c.get("where") or {}
            for p in w.get("path") or []:
                out.append((p, tuple(w.get("path_except") or ())))
    return list(dict.fromkeys(out))


def profile(repo, prior=(), flags=None):
    """(SBPL text, [{pattern, action, ops, rules}]) for the next command."""
    from rules.events import current_branch
    from rules.memclash import load_rules, memory_sources, verdict
    root = Path(repo).resolve()  # real path: the sandbox sees /private/tmp, not /tmp
    rules = [r for r in load_rules(repo) if r["gate"]]
    branch = current_branch(repo)
    denies, allows = [], []
    for pattern, exceptions in rule_paths(rules):
        for action, ops in OPS.items():
            ev = {"cmd": action, "path": probe_path(pattern), "branch": branch}
            if action == "move":
                ev["dest_path"] = PROBE + "-dest"
            v = verdict(repo, [ev], prior, flags or {})
            if not v["block"]:
                continue
            denies.append({"pattern": pattern, "action": action, "ops": ops, "rules": v["breaks"]})
            for x in exceptions:  # an exception the rule names and the verdict allows
                ex = {**ev, "path": probe_path(x)}
                a = {"pattern": x, "action": action, "ops": ops}
                if a not in allows and not verdict(repo, [ex], prior, flags or {})["block"]:
                    allows.append(a)
    # the memory files: no program may change them; only the agent's checked edit tools (outside the sandbox)
    for m in memory_sources(repo):
        denies.append({"pattern": m, "action": "edit", "ops": OPS["edit"], "rules": [], "memory": True,
                       "regex": f"^{esc(str(root))}/{esc(m)}$"})  # this one file, not the name at any depth
    lines = ["(version 1)", "(allow default)"]
    for d in denies:
        lines.append(f'(deny {" ".join(d["ops"])} (regex #"{d.get("regex") or glob_regex(d["pattern"], root)}"))'
                     f'  ; {d["action"]} {d["pattern"]} ({", ".join(d["rules"]) or "memory file"})')
    for a in allows:  # later lines win in SBPL
        lines.append(f'(allow {" ".join(a["ops"])} (regex #"{glob_regex(a["pattern"], root)}"))'
                     f'  ; exception {a["pattern"]}')
    return "\n".join(lines) + "\n", denies


def session(repo):
    s = Path(repo) / ".memclash" / "session.json"
    d = json.loads(s.read_text()) if s.exists() else {}
    return d.get("prior", []), d.get("flags", {})


def main(argv):
    """profile.py <repo> [--out FILE]: print the profile, or write it to FILE and print a JSON
    summary {"profile": FILE, "denies": [{pattern, action, rules: [rule text]}]} for the host."""
    from rules.memclash import load_rules
    repo = argv[1]
    text, denies = profile(repo, *session(repo))
    if "--out" not in argv:
        print(text, end="")
        return
    out = Path(argv[argv.index("--out") + 1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    en = {r["id"]: r["rule"] for r in load_rules(repo)}
    root = Path(repo).resolve()
    print(json.dumps({"profile": str(out), "denies": [
        {"pattern": d["pattern"], "action": d["action"],
         "rules": [MEMORY_NOTE.format(d["pattern"])] if d.get("memory") else [f"{en.get(i, i)} ({i})" for i in d["rules"]],
         "match": (d.get("regex") or glob_regex(d["pattern"], root)).replace(f"^{esc(str(root))}/", "(^|/)")}
        for d in denies]}))


if __name__ == "__main__":
    main(sys.argv)
