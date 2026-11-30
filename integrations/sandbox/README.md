# memclash file sandbox (macOS)

A runtime check for file rules. The text check reads command text, so `python -c "open('.env')"`
or `cp .env /tmp` can get past it. Here macOS itself refuses the file action, for every program a
command starts.

Z3 decides, the sandbox enforces: for each path a gate rule names and each file action (read, edit,
create, delete, move), the same Z3 verdict as the gate says whether it is blocked *now*, given the
session history (`.memclash/session.json`). Each blocked pair becomes one deny line in Apple's
sandbox language (SBPL); an exception the rule names (`.env.example`) becomes an allow line. Nothing
is written by hand per repo, and "edit `package.json` only after the user confirms" is lifted for the
one command the user allowed.

```
uv run python integrations/sandbox/profile.py <repo>                 # print the profile
uv run python integrations/sandbox/profile.py <repo> --out FILE      # write it, print a JSON summary
sandbox-exec -f FILE /bin/bash -c '<command>'                        # run a command inside it
```

| schema action | SBPL operation |
|---|---|
| read | `file-read-data` |
| edit | `file-write*` (in place, truncate, or replace by rename as `sed -i` does) |
| create | `file-write-create` |
| delete, move | `file-write-unlink` |

Path patterns follow the schema (`pipeline/rules/patterns.py`): a bare name such as `.env` matches at
any depth, `*` stays inside one folder level, `**` crosses levels, `X/` is a folder and its contents.

The Pi extension wraps each bash call in the sandbox (`integrations/pi/extensions/sandbox.ts`) and
adds the rule's text to an "Operation not permitted" result. `MEMCLASH_SANDBOX=0` turns it off.

## Limits

- macOS only (`sandbox-exec`, deprecated by Apple but still shipped and used by coding agents).
  Linux would need another backend (Landlock or bubblewrap).
- Decided before the command starts: it cannot ask the user mid-command.
- Pi's own read / edit / write tools run inside Pi, not in the sandbox; the gate checks them exactly,
  since those calls carry the path.
- An edit rule also blocks deleting or renaming that file (`file-write*`).

Tests: `uv run --with pytest pytest integrations/sandbox -q`
