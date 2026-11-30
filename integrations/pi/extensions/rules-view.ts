/**
 * /memclash rules: which memory rules Z3 checks before every action, which are used only to find
 * clashes, and which Z3 cannot check (with the reason). Reads the compiled .memclash/ files through
 * pipeline/rules/rules_view.py; no LLM call. Used by memclash.ts.
 */
import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export async function showRules(pi: ExtensionAPI, ctx: any, root: string, py: string) {
  const r = await pi.exec("env", [`PYTHONPATH=${join(root, "pipeline")}`, py, "-m", "rules.rules_view", ctx.cwd, "--json"],
    { cwd: root, timeout: 60_000 });
  if (r.code !== 0) {
    ctx.ui.notify(`memclash rules failed: ${r.stderr.slice(-400)}`, "error");
    return;
  }
  const s = JSON.parse(r.stdout.trim().split("\n").pop() ?? "{}");
  ctx.ui.notify(s.text ?? "memclash: no compiled rules", "info");
}
