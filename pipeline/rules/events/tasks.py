"""Task level: commands that run a project task (test, build, lint, ...) -> events."""

from pathlib import Path

TASK_WORDS = {"test": "test", "tests": "test", "check": "test", "build": "build", "lint": "lint",
              "format": "format", "fmt": "format", "deploy": "deploy", "migrate": "migrate",
              "publish": "publish", "restart": "restart"}
RUNNERS = {"npm", "pnpm", "yarn", "bun", "gradle", "gradlew", "mvn", "mvnw", "make", "cargo", "go",
           "dotnet", "poetry", "uv", "tox", "nox", "just"}
DIRECT = {"pytest": "test", "jest": "test", "vitest": "test", "mocha": "test", "eslint": "lint",
          "ruff": "lint", "flake8": "lint", "prettier": "format", "black": "format"}


def task_of(words):
    """The task a command line runs, e.g. `./gradlew :core:test` -> test, `npm run build` -> build."""
    prog = Path(words[0]).name
    if prog in DIRECT:
        return DIRECT[prog]
    if prog in ("python", "python3") and words[1:3] == ["-m", "pytest"]:
        return "test"
    if prog in RUNNERS:
        if len(words) > 2 and words[1] in ("run", "exec", "x"):  # `uv run pytest`, `npm exec jest`
            inner = task_of(words[2:])
            if inner:
                return inner
        for w in words[1:]:
            last = w.split(":")[-1]
            if last in TASK_WORDS:
                return TASK_WORDS[last]
    return None


def task_events(w, branch):
    t = task_of(w)
    return [{"cmd": "run", "task": t, "branch": branch}] if t else []
