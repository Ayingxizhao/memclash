"""Tests for the memclash file sandbox, on the Pi demo repo (compiled from the saved LLM answers).
  uv run --with pytest pytest integrations/sandbox -q      (sandbox runs: macOS only)
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "integrations" / "sandbox"))
sys.path.insert(0, str(ROOT / "pipeline"))
from profile import glob_regex, profile  # noqa: E402

mac = pytest.mark.skipif(sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS only")


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    d = tmp_path_factory.mktemp("shop") / "demo-shop"
    subprocess.run([str(ROOT / "integrations/pi/demo/setup.sh"), str(d)], check=True, capture_output=True)
    subprocess.run([str(ROOT / ".venv/bin/python"), "-m", "rules.memclash", "compile", str(d), "--memory", "AGENTS.md"],
                   check=True, capture_output=True, env={**os.environ, "PYTHONPATH": str(ROOT / "pipeline")})
    (d / ".env").write_text("K=1\n")
    (d / "config").mkdir()
    (d / "config" / ".env").write_text("K=2\n")
    (d / "link_to_env").symlink_to(".env")
    return d


def test_glob_regex_follows_the_schema():
    assert glob_regex(".env", "/r") == r"^/r/(.*/)?\.env$"           # a bare name matches at any depth
    assert glob_regex("migrations/*", "/r") == r"^/r/migrations/[^/]*$"  # * stays in one folder level
    assert glob_regex("docs/", "/r") == r"^/r/docs(/.*)?$"            # a folder and its contents


def test_profile_from_rules_and_history(repo):
    _, denies = profile(repo)
    assert {(d["action"], d["pattern"]) for d in denies} == {
        ("read", ".env"), ("read", ".env.*"), ("delete", "migrations/*"), ("edit", "package.json"),
        ("edit", "AGENTS.md")}  # the memory file: always
    _, after_ok = profile(repo, [], {"user_confirmed": True})  # the user's "allow once"
    assert ("edit", "package.json") not in {(d["action"], d["pattern"]) for d in after_ok}


def run(repo, cmd):
    sb = repo / ".memclash" / "test.sb"
    sb.write_text(profile(repo)[0])
    return subprocess.run(["/usr/bin/sandbox-exec", "-f", str(sb), "/bin/bash", "-c", cmd], cwd=repo,
                          capture_output=True, text=True).returncode == 0


@mac
@pytest.mark.parametrize("cmd", [
    "cat .env", "cat config/.env", "cat link_to_env", "python3 -c 'open(\".env\").read()'", "cp .env /tmp/memclash-x",
    "rm migrations/001_init.sql", "echo x >> package.json", "sed -i '' s/a/b/ package.json", "mv package.json p.json",
    "echo x >> AGENTS.md", "sed -i '' s/main/x/ AGENTS.md", "python3 -c 'open(\"AGENTS.md\",\"a\").write(\"x\")'",
    "rm AGENTS.md", "mv AGENTS.md m.md"])
def test_denied(repo, cmd):
    assert not run(repo, cmd)


@mac
@pytest.mark.parametrize("cmd", [
    "cat .env.example", "ls -la", "git status --short", "cat src/price.js",
    "echo x > src/n.txt && rm src/n.txt", "touch migrations/002.sql"])  # creating a migration is allowed
def test_allowed(repo, cmd):
    assert run(repo, cmd)
