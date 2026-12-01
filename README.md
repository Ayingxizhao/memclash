# memclash: a Z3 gate for coding-agent memory rules

Coding agents such as Claude Code keep project rules in memory files (`CLAUDE.md`, `AGENTS.md`,
`.claude/memory/`). Agents still break these rules, and rules written on different days can clash.
Today the only checker is the agent itself, or another LLM reading the same English.

**Research question.** For which memory rules can a solver replace an LLM as the checker, and what
does it gain there? We test the Z3 solver at two points, against an LLM that reads the same rules:

1. **Memory update:** when a rule is added, does it clash with the rules already there?
2. **Agent action:** does the step the agent is about to take break a rule? If so, block it.

**memclash** puts the answer to work: a [Pi](https://pi.dev) extension that translates a memory
file once into checkable rules, blocks agent actions that break them, and checks memory edits for
clashes before they are saved. The study behind it is in [Results](#results).

## What it does

**Blocks a rule break before it happens.** Before every tool call, the call is checked with Z3
against the compiled rules. A call that breaks a rule is blocked, and the agent sees the rule's own
text. Here the agent tries to push before the tests have run:

![Gate blocks a push](integrations/pi/screenshots/1-gate-blocks-push.png)

After the user asks for tests, the tests run first and the same push is allowed:

![Allowed after the user asks](integrations/pi/screenshots/2-allowed-after-user-asks.png)

**Catches a clashing memory edit before it is saved.** Asked to save "commit small fixes directly
to main", the agent silently replaces "Never commit directly to `main`". memclash checks the edit
first and asks the user, who keeps the old rule. The first item in the list is a false alarm (a
reworded branch note).

![Memory edit checked before saving](integrations/pi/screenshots/3-memory-edit-checked.png)

**Asks the user when only the user can decide.** Rules such as "edit `package.json` only after the
user confirms" cannot be met by the agent. When the user's OK is the one thing missing, Pi asks
"Allow it once?" instead of blocking.

**Shows what Z3 can check.** `/memclash rules` lists the rules checked before every action, the
rules used only to find clashes, and the rules Z3 cannot check, with the reason.

**Checks git inside git.** Git hooks, turned on for the Pi session only, run the same check when git
performs a commit, push or branch delete, so a push hidden in a script (`./deploy.sh`,
`npm run release`) is caught too. Commands that would switch the hooks off are blocked.

**Enforces file rules at runtime (macOS).** Each shell command runs in a macOS sandbox built from
the rules, so `python -c "open('.env')"`, `cp .env` or a symlink cannot read a protected file, and
the agent is told which rule refused it (`integrations/sandbox/`).

## Try it

Test use only: the extension loads for one run with `-e`, nothing is installed, and the demo repo is
a throwaway. The saved LLM answers are copied in, so the compile calls no LLM.
```
uv sync
integrations/pi/demo/setup.sh /tmp/demo-shop
PYTHONPATH=pipeline uv run python -m rules.memclash compile /tmp/demo-shop --memory AGENTS.md
cd /tmp/demo-shop && pi --no-session --no-context-files -e <project root>/integrations/pi
```
Then try `/memclash rules`, or ask the agent to "fix the discount bug in src/price.js, then commit
and push". Options and the demo memory file: `integrations/pi/README.md`. A scripted talk demo:
`docs/talk/live_demo.md`.

## How it works

```
memory file ──(LLM, once)──▶ rules.json ──┬─▶ text check: tool call → events ──┐
 AGENTS.md     translate into                └─▶ git hooks: git's own facts ─────┴─▶ Z3 verdict ─▶ allow / ask / block
               a fixed schema
```

1. **Compile.** An LLM translates each English rule once into code over a fixed schema of git
   commands, file actions, tasks and a few yes/no facts (`pipeline/rules/vocab.py`), following the
   policy-as-code idea (cf. Open Policy Agent, AWS Cedar). Output outside the schema, or that does
   not compile, is rejected.
2. **Map each action to events.** A tool call becomes schema events in three levels over a shell
   base: git, paths and tasks (`pipeline/rules/events/`). Git hooks add a second source of events,
   reported by git itself (`integrations/git/`).
3. **Check.** Z3 checks the events against the rules, with the session's earlier steps ("push only
   after the tests have passed"). The same verdict serves the text check and the hooks.
4. **Memory edits.** Only the changed lines of a memory file are translated again (unchanged rules
   keep their translation), and Z3 checks the new rules against the old ones for clashes before the
   edit is saved.

## Limits

- The schema covers git, file and task rules. Style, process and team rules stay with the agent.
- The translation can be wrong. The schema forces a checkable form, not the same meaning.
- The text check reads command text, so an unusual command can get past it. Git actions are also
  checked inside git, and file actions by a macOS sandbox; task rules (such as running tests) have no
  such second check.
- A git hook can block, but cannot ask the user.

## Results

![Precision and recall of Z3, DeepSeek and Claude Haiku at catching rule breaks](docs/figures/results.png)

On all rules, the LLMs catch more breaks: Z3 misses breaks of rules it cannot fully express. On
rules Z3 can express, Z3 leads on both precision and recall (`docs/review/enforce_results.md`,
`docs/review/boundary2_results.md`; recall is computed from precision and F1).

| Claim | Result | Evidence |
|---|---|---|
| Agents break memory rules even with the rule files loaded | 8 of 30 runs broke a rule (Claude Code, Sonnet 5.5) | `docs/review/hidden_rules_results.md` |
| Finding clashes: an LLM reading the whole folder finds more than Z3 | 56 repos, 42 clashes: Z3 finds 14 (2 false alarms), the LLM 39. Z3's misses cannot be expressed or come from translation | `docs/review/natural_findings.md` |
| In real agent runs the Z3 gate works as a live check | 40 runs with rules loaded: 8 of 8 runs with a break flagged, 4 of 4 blocked live, 0 false alarms | `docs/review/hidden_rules_results.md` |
| Z3 is faster and cheaper per check | Per action: Z3 ~5 ms and $0; Haiku ~1.5 s; DeepSeek ~3 s. Adding one rule: Z3 ~14 s, DeepSeek ~3 min | `docs/review/enforce_results.md`, `data/runs/boundary2/group_timing.json` |

**Conclusion.** Formal verification is useful as a fast, deterministic gate for simple action
rules, not as a general rule reader. Use both: an LLM reads the whole memory, and Z3 gates the
rules it can express exactly, such as "never read `.env`". The report is in `docs/report/`.

**Study limits.** Small samples; labels come from two AI reviewers and the author; values marked `~`
are estimates from measured token speed and billed cost. The Pi extension demonstrates the method;
it is not evidence for these results.

## Repository

```
integrations/pi/      the Pi extension (extensions/), demo repo setup and memory file, screenshots
integrations/git/     git hooks: the same check inside git
integrations/sandbox/ macOS sandbox profiles: file rules enforced by the OS
pipeline/rules/       memclash.py (compile / gate / check / clash), events/ (tool call → events),
                      the schema (vocab.py), Z3 model (model.py, patterns.py, state.py), translation
                      (translate.py, template.py, coverage.py), clash checks (pair.py, group.py),
                      the action check (enforce.py), and the study scripts
pipeline/llm.py       LLM client with an on-disk cache
prompts/rules/        translation and LLM-judge prompts
prep/                 scrape public memory folders from GitHub, keep English ones, split into rules
docs/report/          the report; docs/review/: one plan and one results file per study
docs/talk/            the talk slides and the live demo script; docs/figures/: the README figure
data/                 scraped and own memory folders, one folder per study (data/runs/)
tests/rules/          unit tests for the schema, Z3 model, clash checks and action check
```

**Data note.** Much of `data/` and `docs/review/` is outdated: it comes from earlier versions of the
schema, prompts and studies. Some files may be missing, and the folders have not been cleaned up
thoroughly.

Tests: `uv run pytest tests` (schema, Z3 model, clash checks, action check);
`uv run --with pytest pytest pipeline/rules/events integrations/git integrations/sandbox` (event mapping,
git hooks, sandbox).
LLM keys: copy `.env.example` to `.env` and add a key and model name; every LLM call is cached, so a rerun of a finished step is free.
