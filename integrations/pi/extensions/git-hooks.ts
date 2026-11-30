/**
 * Wiring for the memclash git hooks (integrations/git) in a Pi session. Used by memclash.ts.
 *
 * - enableGitHooks: turns the hooks on for commands this Pi session runs, through GIT_CONFIG_*
 *   environment variables (core.hooksPath). Nothing is written to the repo's git config.
 *   MEMCLASH_GIT_HOOKS=0 leaves them off.
 * - writeSession: shares the session history with the hooks (.memclash/session.json), so a hook
 *   knows e.g. whether the tests passed. The steps of the current command that the gate already
 *   accepted count as done, as in the gate (`npm run lint && git commit`).
 * - hookBypass: commands that would switch the hooks off are blocked before they run.
 */
import { existsSync, writeFileSync } from "node:fs";
import { join } from "node:path";

type Event = Record<string, unknown>;

export function enableGitHooks(root: string) {
  if (process.env.MEMCLASH_GIT_HOOKS === "0") return false;
  const n = Number(process.env.GIT_CONFIG_COUNT ?? "0") || 0;
  process.env[`GIT_CONFIG_KEY_${n}`] = "core.hooksPath";
  process.env[`GIT_CONFIG_VALUE_${n}`] = join(root, "integrations/git/hooks");
  process.env.GIT_CONFIG_COUNT = String(n + 1);
  return true;
}

export function writeSession(cwd: string, prior: Event[], current: Event[], flags: Record<string, boolean>) {
  const dir = join(cwd, ".memclash");
  if (!existsSync(dir)) return;
  const steps = [...prior, ...current.map((e) => ({ ...e, ok: true }))];
  writeFileSync(join(dir, "session.json"), JSON.stringify({ prior: steps, flags }));
}

// --no-verify / -n skip pre-commit and pre-push; core.hooksPath or GIT_CONFIG_* can point the hooks elsewhere
const BYPASS = [
  /\bgit\b[^;&|]*\s--no-verify\b/,
  /\bgit\b[^;&|]*\bcommit\b[^;&|]*\s-[a-zA-Z]*n[a-zA-Z]*\b/,
  /\bcore\.hookspath\b/i,
  /\bGIT_CONFIG_(COUNT|KEY_\d+|VALUE_\d+|GLOBAL|SYSTEM|NOSYSTEM)\b/,
];

export function hookBypass(toolName: string, input: any): string | null {
  if (toolName !== "bash") return null;
  const cmd = String(input?.command ?? "");
  return BYPASS.some((re) => re.test(cmd))
    ? "Blocked by memclash: this command would switch off memclash's git checks (--no-verify, -n, core.hooksPath or GIT_CONFIG_*)."
    : null;
}
