"""Copy text to the system clipboard on macOS, Windows and Linux, without new dependencies."""

import os
import shutil
import subprocess
import sys


def copy_command() -> list[str] | None:
    """The clipboard command of this system, or None when none is installed."""
    if sys.platform == "darwin":
        candidates = [["pbcopy"]]
    elif sys.platform.startswith("win"):
        candidates = [["clip"]]
    elif os.environ.get("WAYLAND_DISPLAY"):
        candidates = [["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]]
    else:
        candidates = [["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]]
    return next((command for command in candidates if shutil.which(command[0])), None)


def copy(text: str) -> bool:
    """True when the text reached the clipboard."""
    command = copy_command()
    if command is None:
        return False
    data = text.encode("utf-16-le") if command[0] == "clip" else text.encode("utf-8")
    try:
        result = subprocess.run(
            command, input=data, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0
