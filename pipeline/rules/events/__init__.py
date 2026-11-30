"""Tool call -> schema events, in three levels over a shell base:
  shell.py  split a command line into simple commands
  git.py    git / gh commands
  paths.py  what a command does to files (read, edit, create, delete, move)
  tasks.py  commands that run a project task (test, build, lint, ...)
The same mapping the Claude Code trial used, extended to git, tasks and file commands run through bash.
"""

from rules.events.git import current_branch, git_events, is_git, switched_to
from rules.events.paths import file_events, is_file_command, read_paths, rel, tool_events, write_events
from rules.events.shell import simple_commands, strip_heredocs
from rules.events.tasks import task_events, task_of

__all__ = ["events", "current_branch", "is_file_command", "is_git", "read_paths", "rel", "simple_commands",
           "strip_heredocs", "task_of"]


def events(call, repo):
    """Map one agent tool call to schema events."""
    tool, inp = call.get("tool", ""), call.get("input", {}) or {}
    branch = current_branch(repo)
    if tool != "bash":
        return tool_events(tool, inp, repo, branch)
    script = inp.get("command", "")
    evs = write_events(script, repo, branch)
    for w in simple_commands(script):
        for ev in file_events(w, repo, branch):
            if ev["cmd"] != "read" or ev not in evs:  # each read once
                evs.append(ev)
        if is_git(w):
            new = git_events(w, branch, repo)
            evs += new
            branch = switched_to(w, new) or branch  # later steps of the line run on the new branch
        elif not is_file_command(w):
            evs += task_events(w, branch)
    return evs

