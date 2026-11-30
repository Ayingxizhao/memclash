"""Which memory rules Z3 checks: a readable summary of a compiled repo (.memclash/).

Groups: rules the gate checks before every action; rules translated but used only to find clashes
(permissions, duties, conditions the schema cannot see); rules Z3 cannot check, by reason.
Reads files only (no LLM call).
  PYTHONPATH=pipeline uv run python -m rules.rules_view <repo>          (text)
  PYTHONPATH=pipeline uv run python -m rules.rules_view <repo> --json   (one JSON line, for the Pi extension)
"""

import json
import sys
from pathlib import Path

REASONS = {"not_in_scope": "outside what Z3 can model", "invalid_output": "translation rejected (bad format)",
           "unclear": "unclear wording"}
EXAMPLES = 2


def summarize(repo):
    d = Path(repo) / ".memclash"
    if not (d / "rules.json").exists():
        return {"text": "memclash: no compiled rules (run /memclash compile)", "total": 0}
    kept = json.load(open(d / "rules.json"))["rules"]
    left = json.load(open(d / "untranslated.json"))["rules"] if (d / "untranslated.json").exists() else []
    gate = [r for r in kept if r.get("gate")]
    clash = [r for r in kept if not r.get("gate")]
    by_reason = {}
    for r in left:
        by_reason.setdefault(r["translation"].get("status", "other"), []).append(r)
    files = sorted({r["file"] for r in kept + left})

    def line(r):
        return f"  - {r['rule']}" + (" (repaired)" if r["translation"].get("repaired") else "")

    out = [f"memclash: {len(kept) + len(left)} rules in {', '.join(files)}", "",
           f"Z3 checks before every action ({len(gate)}):", *map(line, gate), "",
           f"Used only to find clashes ({len(clash)}):", *map(line, clash), "",
           f"Z3 cannot check ({len(left)}):"]
    for s, rs in sorted(by_reason.items(), key=lambda x: -len(x[1])):
        out.append(f"  {REASONS.get(s, s)}: {len(rs)}")
        out += [f"      e.g. {r['rule']}" for r in rs[:EXAMPLES]]
    return {"text": "\n".join(out), "total": len(kept) + len(left), "gate": len(gate),
            "clash_only": len(clash), "cannot_check": {s: len(rs) for s, rs in by_reason.items()}}


if __name__ == "__main__":
    s = summarize(sys.argv[1])
    print(json.dumps(s) if "--json" in sys.argv else s["text"])
