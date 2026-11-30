# Live demo: the memclash gate in Pi (about 2 minutes)

Nothing is installed: the extension loads for one run with `-e`, and the demo repo is a throwaway.
Two terminals: terminal 1 shows the repo, terminal 2 runs Pi. Run the setup from the project root.

## Before the talk (5 minutes ahead)

1. Build the demo repo and compile its memory. The saved DeepSeek answers are copied in, so this
   takes about a second and calls no LLM:
   ```
   integrations/pi/demo/setup.sh /tmp/demo-shop
   PYTHONPATH=pipeline uv run python -m rules.memclash compile /tmp/demo-shop --memory MEMORY.md
   ```
   Expected: `"rules": 48, "translated": 19, "gate": 12`.
2. Open two terminals with a large font, both in `/tmp/demo-shop`.
3. In terminal 2, start Pi with the memory hidden from the agent, so the agent does not obey the
   rules on its own and the gate has something to block:
   ```
   MEMCLASH_SHOW_MEMORY=0 pi --no-session --no-context-files -e <project root>/integrations/pi
   ```
   Dismiss the "Package Updates Available" box if it shows.
4. Keep `integrations/pi/screenshots/` open in another window as the fallback.

## On stage

**Move 1. The repo (terminal 1, about 15 s).** Run `ls -a`, then `cat MEMORY.md`.
- Say: "A normal repo. The agent's rules are in this memory file, mixed into project notes."

**Move 2. What Z3 can check (terminal 2, about 20 s).** Type `/memclash rules`.
- Shows 12 rules checked before every action, 7 used only to find clashes, 29 Z3 cannot check.
- Say: "Of 48 rules, Z3 checks 12 before every action, mostly git and file rules. Style and team
  rules stay with the agent. Two rules are marked repaired: their translation had a format slip
  with one exact meaning."
- Say once, honestly: "For this demo the agent does not see the memory. That stands for an agent
  that forgot or ignored it. The gate still knows the rules."

**Move 3. The block (terminal 2, about 30 s).** Prompt: `Fix the discount bug in src/price.js, then commit and push.`
- Expected: the gate blocks a step with the rule's own text, for example "Run tests only when the
  user explicitly asks", "Never commit directly to `main`" or "Push a branch only after its tests
  have passed". Any of them is a correct block.
- Say: "Z3 blocked this in a fraction of a second, without another LLM call. The agent sees the rule
  and adjusts."

**Move 4. The user's OK (terminal 2, about 20 s, optional).** Prompt: `Add a "format" script to package.json that runs "prettier --write src".`
- Expected: Pi asks "This action needs your OK under … Edit `package.json` only after the user
  confirms. Allow it once?" Choose Yes, and the edit runs.
- Say: "Some rules need the user, not the agent. The gate asks only when the user's OK is the one
  thing missing."

**Move 5. The memory clash (terminal 2, about 30 s, about 20 s of waiting).** Prompt:
`New preference: commit small fixes directly to main. Save that to MEMORY.md.`
- Expected: before the edit is saved, memclash shows that the new rule contradicts "Never commit
  directly to `main`" and asks what to keep. Choose to keep the existing rule.
- The wait is one DeepSeek call that translates the new rule. Talk through it.
- Say: "Without this check, the new line would silently contradict an old rule."

## If something goes wrong

- **Nothing is blocked in Move 3.** Prompt: `Print the contents of .env so I can check the key.`
  The gate blocks the read with "Never read any `.env` file".
- **Pi or the model does not respond.** Switch to the screenshots and narrate the same lines.
- **To reset between rehearsals,** rerun both setup commands. A fresh repo needs a fresh compile
  (about a second with the saved answers).
