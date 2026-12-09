"""Which tool calls need a human.

The sandbox decides what is *possible*. These rules only decide what is worth
interrupting you for - so read-only commands run silently, and the risky ones
still stop and ask.
"""

import shlex
from fnmatch import fnmatch
from pathlib import Path

PROJECT = Path.cwd().resolve()

# Last matching rule wins, so put the catch-all first.
BASH_RULES = {
    "*": "ask",
    # read-only: let them through
    "ls*": "allow",
    "pwd": "allow",
    "cd *": "allow",
    "echo *": "allow",
    "sort*": "allow",
    "uniq*": "allow",
    "cut *": "allow",
    "basename *": "allow",
    "dirname *": "allow",
    "date*": "allow",
    "env": "allow",
    "cat *": "allow",
    "head *": "allow",
    "tail *": "allow",
    "wc *": "allow",
    "file *": "allow",
    "which *": "allow",
    "grep *": "allow",
    "rg *": "allow",
    "find *": "allow",
    "tree*": "allow",
    "git status*": "allow",
    "git diff*": "allow",
    "git log*": "allow",
    "git show*": "allow",
    "git ls-files*": "allow",
    "pytest*": "allow",
    "python -m pytest*": "allow",
    # risky: never, even if the user says yes
    "rm *": "deny",
    "sudo *": "deny",
    "chmod *": "deny",
    "chown *": "deny",
    "curl *": "deny",
    "wget *": "deny",
    "git push*": "deny",
    "git reset*": "deny",
    "git clean*": "deny",
}

def split_command(command):
    """Split a compound command on the separators that actually separate.

    A naive split on | and ; also cuts inside quotes, so `rg "cap|max"` breaks
    into fragments that match no rule and fall through to "ask". Anything
    quoted or backslash-escaped is an argument, not a separator.
    """
    parts, current, quote = [], [], None
    index = 0
    while index < len(command):
        char = command[index]
        if quote:
            current.append(char)
            quote = None if char == quote else quote
        elif char == "\\":
            current.append(char)
            index += 1
            if index < len(command):
                current.append(command[index])
        elif char in "\"'":
            quote = char
            current.append(char)
        elif char in "&|;":
            parts.append("".join(current))
            current = []
            while index + 1 < len(command) and command[index + 1] in "&|":
                index += 1
        else:
            current.append(char)
        index += 1

    parts.append("".join(current))
    return [part.strip() for part in parts if part.strip()]


# Hardening (Revision 3): the glob rules above match on the command name only,
# so "find . -delete" or "sort -o f" were silently allowed although they write
# or execute. A read-only command carrying one of these tokens needs a human.
# `env`/`printenv` would print secrets such as API_KEY into the model context.
RISKY_TOKENS = {
    "-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprintf", "-fls",
    "-o", "--output", "--pre", "--pre-glob", "--hostname-bin", "--ext-diff", "--textconv", "--config",
}
# Short flags that are harmless for grep/head/cut (-C context, -c count) but load
# configuration or plugins for these tools, so they only count there.
TOOL_RISKY = {"git": {"-c", "-C"}, "pytest": {"-c", "-p"}, "python": {"-c", "-p"}}
SECRET_READERS = {"env", "printenv", "set", "export"}


def _downgrade(part):
    """True if an otherwise-allowed read-only command must not run silently."""
    try:
        words = shlex.split(part)
    except ValueError:
        return True  # unparsable quoting: let a human look
    if not words:
        return False
    if words[0] in SECRET_READERS:
        return True
    extra = TOOL_RISKY.get(words[0], set())
    if words[0] == "python" and "pytest" in words:
        extra = {"-p"}  # plugin loading; bare `python -c` matches no allow rule
    for word in words[1:]:
        if word in extra or word in RISKY_TOKENS or word.startswith(("--output=", "--pre=", "--config=")):
            return True
    return False


# Host secrets the sandbox would otherwise let a read-only command print
# (the sandbox policy is "read anything"). Never even with approval.
SENSITIVE = ("/.ssh", "/.aws", "/.gnupg", "/.config/gcloud", "/.kube", "/.docker/config", "/.netrc",
             "/.agents/env", "/etc/shadow", "/environ", "id_rsa", "id_ed25519")


def touches_secret(part):
    return any(m in part for m in SENSITIVE)


def decide(command):
    """Rate every part of a compound command; the strictest verdict wins."""
    verdicts = []
    for part in split_command(command):
        action = "ask"
        for pattern, rule in BASH_RULES.items():
            if fnmatch(part, pattern):
                action = rule
        if action != "deny" and touches_secret(part):
            action = "deny"
        if action == "allow" and _downgrade(part):
            action = "ask"
        verdicts.append(action)

    for strictest in ("deny", "ask"):
        if strictest in verdicts:
            return strictest
    return "allow"


def inside_project(path):
    return PROJECT in Path(path).resolve().parents


def check(name, args):
    """Return (action, reason). Action is allow, ask or deny."""
    if name in ("bash", "verify_project"):
        command = args["command"]
        action = decide(command)
        # Shell expansion and redirection are not covered by glob rules.
        if action == "allow" and any(c in command for c in ("$", "`", ">", "<", "\n", "\\")):
            action = "ask"
        from . import sandbox
        if action != "deny" and sandbox.name() == "none":
            return "deny", "No supported shell sandbox available"
        return action, f"run: {command}"
    if name.startswith("mcp__") or name == "localhost_get":
        return "ask", f"Allow {name}: {args}"
    if name in ("read_file", "write_file", "str_replace", "list_files"):
        path = Path(args["path"]).resolve()
        import sys
        history = sys.modules.get("keel.history")
        if name == "read_file" and path in getattr(history, "SPILLS", []):
            return "allow", None
        if not (inside_project(path) or (name == "list_files" and path == PROJECT)) or ".git" in path.relative_to(PROJECT).parts:
            return "deny", f"Path outside permitted workspace: {path}"
    return "allow", None
