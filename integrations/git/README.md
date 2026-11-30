# memclash git hooks

A second check inside git itself. The tool-call gate reads the command text before it runs; these
hooks run when git performs the action, so they also catch git calls inside scripts, `npm run …`,
`bash -c …`, and syntax the text check misreads (`git push origin +main`, `git -C . push`). Git names
the operation, so there is no guessing from command text. Both checks use the same Z3 verdict
(`verdict()` in `pipeline/rules/memclash.py`).

| hook | event |
|---|---|
| `pre-commit` | `commit` on the current branch |
| `pre-push` | `push_branch`; `force_push` when the remote commit is not an ancestor of the local one; `push_delete` |
| `reference-transaction` | `branch_delete` (checked before the change is applied) |
| `pre-rebase` | `rebase` |
| `pre-merge-commit` | `local_merge` |

## Use

For one session only, through the environment (nothing is written to the repo's git config):
```
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=<project root>/integrations/git/hooks
```
The Pi extension does this itself (`integrations/pi/extensions/git-hooks.ts`; `MEMCLASH_GIT_HOOKS=0`
turns it off). A repo without `.memclash/rules.json` is not checked.

## Session history: `.memclash/session.json`

Rules like "push only after the tests have passed" need the session's earlier steps. The agent host
writes them; the hook reads them:
```json
{"prior": [{"cmd": "run", "task": "test", "ok": true, "branch": "fix/x"}], "flags": {"user_asked": false}}
```
The steps of the command now running that the gate already accepted count as done (as in the gate,
`npm run lint && git commit` passes). Without the file, the history is empty.

## Limits

- No blocking hook exists for checkout, `reset --hard`, cherry-pick or a fast-forward merge; the
  text check handles those.
- `--no-verify` (or `commit -n`) and a `core.hooksPath` / `GIT_CONFIG_*` override switch hooks off.
  The Pi extension blocks such commands before they run.
- A blocked hook stops git and prints the rule; it cannot ask the user. The user's "allow once"
  from the gate is passed through `session.json` for that one command.
- `cmd1 ; cmd2`: a failed earlier step still counts as done (the same approximation as the gate).

Tests: `uv run --with pytest pytest integrations/git -q`
