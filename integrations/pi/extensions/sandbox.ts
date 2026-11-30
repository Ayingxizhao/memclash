/**
 * Wiring for the memclash file sandbox (integrations/sandbox) in a Pi session. Used by memclash.ts.
 *
 * - wrapBash: before a bash call runs, builds the sandbox profile from the rules and the session
 *   history (integrations/sandbox/profile.py) and rewrites the command to run inside it, so macOS
 *   refuses blocked file actions for every program the command starts (cat, python, node, cp, ...).
 * - explainDenied: the sandbox only says "Operation not permitted"; this adds the rules behind it.
 * macOS only (sandbox-exec). MEMCLASH_SANDBOX=0 turns it off.
 */
import { existsSync } from "node:fs";
import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

type Deny = { pattern: string; action: string; rules: string[]; match: string };

export function sandboxEnabled() {
  return process.platform === "darwin" && process.env.MEMCLASH_SANDBOX !== "0" && existsSync("/usr/bin/sandbox-exec");
}

const quote = (s: string) => `'${s.replace(/'/g, `'\\''`)}'`;

/** Rewrites input.command in place; returns the file actions the profile denies (null if none). */
export async function wrapBash(pi: ExtensionAPI, root: string, py: string, cwd: string, input: any): Promise<Deny[] | null> {
  if (!existsSync(join(cwd, ".memclash", "rules.json"))) return null;
  const out = join(cwd, ".memclash", "sandbox.sb");
  const r = await pi.exec(py, [join(root, "integrations/sandbox/profile.py"), cwd, "--out", out], { cwd: root, timeout: 60_000 });
  if (r.code !== 0) throw new Error(`memclash sandbox profile failed: ${r.stderr.slice(-400)}`);
  const { denies } = JSON.parse(r.stdout.trim().split("\n").pop() ?? "{}");
  if (!denies?.length) return null;
  input.command = `/usr/bin/sandbox-exec -f ${quote(out)} /bin/bash -c ${quote(String(input.command ?? ""))}`;
  return denies;
}

const DENIED = /Operation not permitted|EPERM|PermissionError/;

/** Extra text for a sandboxed call whose output shows a refused file action. */
export function explainDenied(denies: Deny[], content: any[]): string | null {
  const text = content.map((c) => (c?.type === "text" ? c.text : "")).join("\n");
  if (!DENIED.test(text)) return null;
  // the paths named on the refused lines, matched against each denied pattern
  const words = text.split("\n").filter((l) => DENIED.test(l)).flatMap((l) => l.split(/[\s'"`:,()]+/)).filter(Boolean);
  const hit = denies.filter((d) => words.some((w) => new RegExp(d.match).test(w)));
  const rules = [...new Set((hit.length ? hit : denies).flatMap((d) => d.rules))];
  return "memclash sandbox: a file action was refused because it breaks a rule in the project memory:\n" +
    rules.map((r) => `  - ${r}`).join("\n");
}
