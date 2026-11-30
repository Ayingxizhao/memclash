"""Base level: split a shell command line into simple commands (word lists)."""

import re

from rules.trial_events import simple_commands as _split

HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\s*\2\s*(?=\n|$)", re.S)


def strip_heredocs(script):
    """Drop heredoc bodies (file contents written with `cat > f <<EOF ... EOF`): they are data, not commands."""
    return HEREDOC.sub(lambda m: m.group(0).split("\n", 1)[0], script)


def strip_env(w):
    """Drop `VAR=value` prefixes from a simple command."""
    while w and "=" in w[0] and not w[0].startswith("-"):
        w = w[1:]
    return w


def simple_commands(script):
    """The simple commands of a command line, heredoc bodies and VAR=value prefixes removed."""
    return [w for w in (strip_env(w) for w in _split(strip_heredocs(script))) if w]
