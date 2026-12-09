"""Kernel-enforced limits on what bash can touch.

One policy - read anything, write only inside the project, no network - and a
different enforcement mechanism per OS. The idea ports; the mechanism never does.

The macOS profile is adapted from openai/codex (Apache-2.0), simplified.
https://github.com/openai/codex
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT = Path.cwd().resolve()

PROFILE = f"""(version 1)
(deny default)
(allow process-exec process-fork signal)
(allow file-read*)
(allow sysctl-read)
(deny network*)
(allow file-write* (subpath "{PROJECT}") (literal "/dev/null"))
(deny file-write* (subpath "{PROJECT}/.git"))
"""


def wrap(command):
    """Wrap a shell command in an OS sandbox. None means we have no sandbox."""
    if sys.platform == "darwin":
        profile = Path(tempfile.gettempdir()) / "keel.sb"
        profile.write_text(PROFILE)
        return ["sandbox-exec", "-f", str(profile), "/bin/sh", "-c", command]

    if sys.platform.startswith("linux") and shutil.which("bwrap"):
        return [
            "bwrap",
            "--ro-bind", "/", "/",
            *_hide_home(),
            "--bind", str(PROJECT), str(PROJECT),
            *(["--ro-bind", str(PROJECT / ".git"), str(PROJECT / ".git")] if (PROJECT / ".git").exists() else []),
            "--dev", "/dev",
            # Own PID namespace + matching /proc. Without it the sandboxed shell
            # could read /proc/<agent-pid>/environ and steal the API key even
            # though clean_env() removed it from the child (verified by test).
            "--unshare-pid", "--proc", "/proc",
            "--unshare-net", "--unshare-ipc", "--new-session", "--die-with-parent",
            "/bin/sh", "-c", command,
        ]

    return None  # Windows, or Linux without bubblewrap


# Toolchains under $HOME that verification commands legitimately need (read-only).
HOME_TOOLS = (".local", ".pyenv", ".cargo", ".rustup", ".nvm", ".volta")


def _hide_home():
    """Mask $HOME with an empty tmpfs so host credentials (~/.ssh, ~/.aws,
    ~/.agents/env ...) are unreadable from inside the sandbox, then re-expose
    only toolchain directories read-only. If the project lives under $HOME it is
    bind-mounted back afterwards. Set KEEL_SANDBOX_HOME=visible to opt out
    (weaker: documented in SECURITY.md)."""
    import os
    home = Path.home()
    if "visible" in (os.environ.get("KEEL_SANDBOX_HOME"), os.environ.get("NEURALCODE_SANDBOX_HOME")) or not home.is_dir() or home == Path("/"):
        return []
    args = ["--tmpfs", str(home)]
    for tool in HOME_TOOLS:
        if (home / tool).exists() and not (PROJECT == home / tool or (home / tool) in PROJECT.parents):
            args += ["--ro-bind-try", str(home / tool), str(home / tool)]
    return args


def name():
    if sys.platform == "darwin":
        return "seatbelt"
    if sys.platform.startswith("linux") and shutil.which("bwrap"):
        return "bubblewrap"
    return "none"


SECRET_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "AUTH")
SECRET_NAMES = {"BASE_URL"}


def clean_env(environ=None):
    """Child-process environment without credentials.

    Application-level hygiene, not OS isolation: the model's commands never
    need the provider key, so they never receive it.
    """
    import os
    source = os.environ if environ is None else environ
    return {k: v for k, v in source.items()
            if k not in SECRET_NAMES and not any(m in k.upper() for m in SECRET_MARKERS)}


def run(command, timeout=60):
    """Run a command, sandboxed when the OS lets us."""
    sandboxed = wrap(command)
    if sandboxed is None:
        raise PermissionError("No supported OS sandbox; refusing shell execution")
    return subprocess.run(
        sandboxed,
        shell=sandboxed is None,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=clean_env(),
    )
