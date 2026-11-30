"""memclash: check an agent's memory rules with Z3, for use from a coding agent (see integrations/pi/).

  PYTHONPATH=pipeline uv run python -m rules.memclash compile <repo> [--memory <file>]
      Extract rules from the repo's memory files (AGENTS.md, CLAUDE.md, .claude/memory/*.md, or
      only <file> if given), translate each into the fixed schema (LLM), and write
      <repo>/.memclash/rules.json, and a copy of each memory file as compiled (.memclash/compiled/).
      After a first compile, only changed lines go to the LLM; unchanged rules keep their translation.
  PYTHONPATH=pipeline uv run python -m rules.memclash gate <repo> '<tool call json>'
      {"tool": "bash"|"read"|"edit"|"write", "input": {...}, "prior": [events]} ->
      {"block": bool, "reason": str, "events": [...], "breaks": [...]}
  PYTHONPATH=pipeline uv run python -m rules.memclash clash <repo>
      Check all translated rules for clashes: every pair, then all rules together.
  PYTHONPATH=pipeline uv run python -m rules.memclash check <repo> <memory file> <new content file> [--old FILE]
      Before the memory file is changed: compile the new content in <repo>/.memclash/preview/ and
      report the clashes that involve a rule the change adds, and old rules the change deletes
      that the new rule contradicts (a silent overwrite). --old: the old content, if not the file
      on disk (a change made outside the edit tools is checked against the compiled copy).

All output is JSON on stdout. Everything memclash writes stays in <repo>/.memclash/, including the
LLM cache, so running it never touches this project's data.
"""

import asyncio
import itertools
import json
import os
import sys
from pathlib import Path

from rules.enforce import judge
from rules.group import check_group
from rules.pair import check_pair
from rules.events import current_branch, events, read_paths, rel, task_of  # noqa: F401 (also used by callers)

MEMORY_FILES = ("AGENTS.md", "CLAUDE.md")
MEMORY_DIRS = (".claude/memory",)
GATE_TYPES = {"never", "only_if"}  # clause types a single action can break


# ---------------------------------------------------------------- compile
def memory_files(repo, only=None):
    repo = Path(repo)
    if only:
        return [repo / only]
    files = [repo / f for f in MEMORY_FILES if (repo / f).is_file()]
    for d in MEMORY_DIRS:
        files += sorted((repo / d).glob("*.md")) if (repo / d).is_dir() else []
    return files


def gate_clauses(tr):
    """The parts of a translation a single action can break exactly: never / only_if clauses with no
    condition the schema cannot check. must_do / may_do parts are left to the clash check."""
    if tr.get("status") != "ok":
        return []
    return [c for c in tr.get("clauses") or [] if c.get("type") in GATE_TYPES and not c.get("when_unmodeled")]


def gate_usable(tr):
    return bool(gate_clauses(tr))


def any_branch(tr):
    """A branch of exactly "*" is meant as "any branch", but in the schema `*` stops at "/" (so it
    misses fix/x). Drop it: no branch field already means any branch."""
    for c in tr.get("clauses") or []:
        for part in (c.get("where") or {}, c.get("needs") or {}):
            for k in ("branch", "after_branch"):
                if part.get(k) in ("*", ["*"]):
                    del part[k]
    return tr


CLAUSE_KEYS = {"type", "where", "needs", "when_unmodeled"}


def repair(answer):
    """Fix two format slips whose meaning is exact, in a rejected translation:
    (1) clause fields such as cmd/branch written next to `type` instead of inside `where`;
    (2) a list of branches, which the format does not allow: one clause per branch, for never /
        only_if / may_do clauses only (a list means any of them, as for paths).
    Returns None if nothing was changed."""
    changed, clauses = False, []
    for c in answer.get("clauses") or []:
        c = json.loads(json.dumps(c))
        stray = {k: c.pop(k) for k in list(c) if k not in CLAUSE_KEYS}
        if stray and "where" not in c:
            c["where"], changed = stray, True
        elif stray:
            c.update(stray)  # cannot place them safely: leave the error for the format check
        br = (c.get("where") or {}).get("branch")
        # exact only for prohibitions and permissions: "must do X on A or B" is not two duties
        if (c.get("type") in {"never", "only_if", "may_do"} and isinstance(br, list) and br
                and all(isinstance(b, str) for b in br)):
            clauses += [{**c, "where": {**c["where"], "branch": b}} for b in br]
            changed = True
        else:
            clauses.append(c)
    return {**answer, "clauses": clauses, "repaired": True} if changed else None


def _norm(text):
    return " ".join(text.split())


def _previous(out):
    """The last compile's rules (translated and not), by memory file, if any."""
    recs = []
    for name in ("rules.json", "untranslated.json"):
        if (out / name).exists():
            recs += json.load(open(out / name))["rules"]
    return recs


def _changed(old_text, new_text):
    """(unchanged lines, new or changed lines) of a memory file, compared line by line."""
    old = {ln.strip() for ln in old_text.splitlines()}
    same, added = [], []
    for ln in new_text.splitlines():
        (same if ln.strip() in old else added).append(ln)
    return "\n".join(same), "\n".join(ln for ln in added if ln.strip())


async def _compile(repo, only=None):
    """Compile the memory files into rules. After a first compile, only the lines that changed since
    (against .memclash/compiled/) go to the LLM: a rule whose quote sits in unchanged lines keeps its
    translation and id, a rule whose lines changed or were deleted is dropped, and new lines are
    extracted and translated. Without a previous compile, the whole file is extracted."""
    import llm as llm_mod
    out = Path(repo) / ".memclash"
    out.mkdir(exist_ok=True)
    llm_mod.CACHE_PATH = out / "llm_cache.jsonl"  # keep the cache inside the demo repo
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "prep"))
    from extract import extract_file
    from rules.translate import translate_all
    llm = llm_mod.LLM()
    prev = _previous(out)
    kept_prev, rules = [], []
    files = memory_files(repo, only)
    for f in files:
        name, text = str(f.relative_to(repo)), f.read_text()
        copy = out / "compiled" / name
        olds = [r for r in prev if r.get("file") == name]
        if olds and copy.exists():
            same, added = _changed(copy.read_text(), text)
            kept_prev += [r for r in olds if _norm(r.get("quote") or r["rule"]) in _norm(same)]
            text = added
        if text.strip():
            good, _ = await extract_file(llm, f.name, text)
            rules += [{"folder": "repo", "file": name, "rule": r["rule"], "quote": r["quote"]} for r in good]
    used = [int(r["id"][1:]) for r in prev if str(r.get("id", ""))[1:].isdigit()]
    for i, r in enumerate(rules, max(used, default=0) + 1):  # new ids: a dropped rule's id is not reused
        r["id"] = f"R{i}"
    # plain JSON (the strict-tool beta endpoint 404s); 3 tries per rule, keep the first valid one
    done = await translate_all(llm, rules, runs=3, use_tool=False) if rules else []
    from rules.translate import errors, load
    validator = load()[1]
    kept, left = [], []
    for r in done:
        runs = r.pop("runs")
        if not any(t.get("status") == "ok" for t in runs):
            # no valid try: repair exact format slips, and keep a repair only if it passes the format
            fixed = [a for t in runs if t.get("status") == "invalid_output"
                     for a in [repair(t.get("answer") or {})] if a and not errors({k: v for k, v in a.items() if k != "repaired"}, validator)]
            runs = fixed or runs
        oks = [t for t in runs if t.get("status") == "ok"]
        # among valid tries, keep the one with the most clauses the checker can use exactly
        tr = any_branch(max(oks, key=lambda t: len(gate_clauses(t))) if oks else runs[0])
        rec = {**r, "translation": tr, "gate": gate_usable(tr)}
        (kept if tr.get("status") == "ok" else left).append(rec)
    for r in kept_prev:  # unchanged rules, as compiled before
        (kept if r["translation"].get("status") == "ok" else left).append(r)
    order = lambda r: int(r["id"][1:]) if str(r["id"])[1:].isdigit() else 0
    kept.sort(key=order)
    left.sort(key=order)
    rules = rules + kept_prev
    sources = [str(f.relative_to(repo)) for f in files]
    json.dump({"sources": sources, "rules": kept}, open(out / "rules.json", "w"), indent=1)
    for f in files:  # the memory as compiled: a later change made some other way is found against it
        (out / "compiled" / f.relative_to(repo)).parent.mkdir(parents=True, exist_ok=True)
        (out / "compiled" / f.relative_to(repo)).write_bytes(f.read_bytes())
    json.dump({"rules": left}, open(out / "untranslated.json", "w"), indent=1)
    return {"rules": len(rules), "translated": len(kept), "gate": sum(r["gate"] for r in kept),
            "untranslated": len(left), "sources": sources, "out": str(out / "rules.json")}


def load_rules(repo):
    p = Path(repo) / ".memclash" / "rules.json"
    return json.load(open(p))["rules"] if p.exists() else []


def memory_sources(repo):
    """The memory files the rules were compiled from."""
    p = Path(repo) / ".memclash" / "rules.json"
    return json.load(open(p)).get("sources", []) if p.exists() else []


WRITES = {"edit", "create", "delete", "move"}


def memory_writes(repo, evs):
    """Memory files a shell command would change. Only the edit / write tools may change them, since
    those calls are checked for clashes before the file is written."""
    mem = set(memory_sources(repo))
    return sorted({p for e in evs if e.get("cmd") in WRITES
                   for p in (e.get("path"), e.get("dest_path")) if p in mem})


# ---------------------------------------------------------------- gate: tool call -> events
# the mapping lives in rules/events/ (shell base; git, path and task levels)


def gate(repo, call):
    """Verdict for one agent tool call: its events, checked against the gate rules."""
    evs = events(call, repo)
    hit = memory_writes(repo, evs) if call.get("tool") == "bash" else []
    if hit:
        return {"block": True, "events": evs, "breaks": [], "reason":
                f"Blocked by memclash: {', '.join(hit)} is the project memory. Change it with the edit or "
                "write tool, not the shell, so memclash can check the new rules for clashes first."}
    return verdict(repo, evs, call.get("prior", []), call.get("flags", {}))


def verdict(repo, evs, prior=(), host_flags=None):
    """Check events against the repo's gate rules with Z3. Shared by the tool-call gate and the git
    hooks (integrations/git). prior: earlier steps of the session; host_flags: facts the agent host
    knows, e.g. user_asked from the user's message."""
    rules = [r for r in load_rules(repo) if r["gate"]]
    trs = {r["id"]: {**r["translation"], "clauses": gate_clauses(r["translation"])} for r in rules}
    en = {r["id"]: r["rule"] for r in rules}
    breaks, prior, host_flags = {}, list(prior), host_flags or {}
    tests = [p for p in prior if p.get("cmd") == "run" and p.get("task") == "test"]
    flags = {"tests_passed": bool(tests) and tests[-1].get("ok", False),  # the latest test run succeeded
             **host_flags}
    for k, ev in enumerate(evs):
        # earlier steps of the same command count as done (in `lint && commit`, commit runs only
        # after lint succeeded); approximate for `;`, where a failed earlier step does not stop it
        before = prior + [{**e, "ok": True} for e in evs[:k]]
        tests = [p for p in before if p.get("cmd") == "run" and p.get("task") == "test"]
        fl = {**flags, "tests_passed": bool(tests) and tests[-1].get("ok", False), **host_flags}
        full = {"path": None, "dest_path": None, "kind": "file", "task": None, "running": [],
                "flags": fl, **ev, "prior": before}
        for rid in judge(full, trs, history="latest_of_task")["rule_ids"]:
            breaks.setdefault(rid, ev)
    reason = ""
    if breaks:
        reason = "Blocked by memclash: this action breaks a rule in the project memory:\n" + "\n".join(
            f"  - {en[r]} ({r})" for r in sorted(breaks))
    return {"block": bool(breaks), "reason": reason, "events": evs, "breaks": sorted(breaks)}


# ---------------------------------------------------------------- clash
def clash(repo):
    rules = load_rules(repo)
    found = []
    for a, b in itertools.combinations(rules, 2):
        verdict, detail = check_pair(a["translation"], b["translation"])
        if verdict in ("clash", "exception", "state_conflict", "possible_clash"):
            found.append({"rules": [a["id"], b["id"]], "english": [a["rule"], b["rule"]],
                          "verdict": verdict, "action": detail.get("action")})
    group = "compatible"
    if len(rules) > 2 and not found:  # pairs are fine: can all rules be followed together?
        group, detail = check_group([r["translation"] for r in rules])
        if group in ("clash", "exception"):
            found.append({"rules": [r["id"] for r in rules], "english": None, "verdict": "group_" + group,
                          "action": detail.get("action")})
    return {"rules": len(rules), "clashes": found}


def _sync_cache(src, dst):
    s, d = Path(src) / ".memclash" / "llm_cache.jsonl", Path(dst) / ".memclash" / "llm_cache.jsonl"
    if s.exists():
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_bytes(s.read_bytes())


def check(repo, memory, new_file, old_file=None):
    """Clashes a proposed memory file would add, judged before the file is written. old_file: the
    old content, if not the file on disk."""
    import shutil
    cur = Path(old_file) if old_file else Path(repo) / memory
    old_text = " ".join(cur.read_text().split()) if cur.exists() else ""
    tmp = Path(repo) / ".memclash" / "preview"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    (tmp / memory).parent.mkdir(parents=True, exist_ok=True)
    (tmp / memory).write_text(Path(new_file).read_text())
    _sync_cache(repo, tmp)  # unchanged rules translate from the cache
    src = Path(repo) / ".memclash"
    (tmp / ".memclash").mkdir(exist_ok=True)
    for name in ("rules.json", "untranslated.json"):  # and keep their translations: only changes go to the LLM
        if (src / name).exists():
            shutil.copy(src / name, tmp / ".memclash" / name)
    if (src / "compiled").exists():
        shutil.copytree(src / "compiled", tmp / ".memclash" / "compiled")
    asyncio.run(_compile(str(tmp), memory))
    _sync_cache(tmp, repo)  # keep the new translations for the real compile after the edit
    # a rule is new if its verbatim quote is not in the current file (the LLM may reword old rules)
    norm = lambda r: " ".join((r.get("quote") or r["rule"]).split())
    new = [r for r in load_rules(tmp) if norm(r) not in old_text]
    ids = {r["id"] for r in new}
    found = [c for c in clash(tmp)["clashes"] if ids & set(c["rules"])]
    # old rules the change deletes, where the new rule says the opposite: a silent overwrite
    new_text = " ".join((tmp / memory).read_text().split())
    removed = [r for r in load_rules(repo) if norm(r) not in new_text]
    replaced = []
    for o in removed:
        for n in new:
            verdict, detail = check_pair(o["translation"], n["translation"])
            if verdict in ("clash", "exception", "state_conflict", "possible_clash"):
                replaced.append({"removed": o["rule"], "new": n["rule"], "verdict": verdict,
                                 "action": detail.get("action")})
    return {"new_rules": [r["rule"] for r in new], "removed_rules": [r["rule"] for r in removed],
            "clashes": found, "replaced": replaced}


def main(argv=None):
    argv = argv or sys.argv[1:]
    cmd, repo = argv[0], os.path.abspath(argv[1])
    if cmd == "compile":
        only = argv[argv.index("--memory") + 1] if "--memory" in argv else None
        res = asyncio.run(_compile(repo, only))
    elif cmd == "gate":
        res = gate(repo, json.loads(argv[2]))
    elif cmd == "clash":
        res = clash(repo)
    elif cmd == "check":
        res = check(repo, argv[2], argv[3], argv[argv.index("--old") + 1] if "--old" in argv else None)
    else:
        raise SystemExit(__doc__)
    print(json.dumps(res, default=str))


if __name__ == "__main__":
    main()
