import difflib
import subprocess
from pathlib import Path

GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.com", "-c", "init.defaultBranch=main"]


def git(path: Path, *args: str) -> str:
    result = subprocess.run([*GIT, "-C", str(path), *args], check=True, capture_output=True, text=True)
    return result.stdout.strip()


def git_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run([*GIT, "init", "-q", str(path)], check=True)
    return path


def commit_all(path: Path, message: str = "init") -> str:
    """Commit everything in the repo; return the short hash."""
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", message)
    return git(path, "rev-parse", "--short", "HEAD")


def assert_insert_only(old: str, new: str) -> None:
    """Every line of old survives in new, unchanged and in order; new only adds lines.

    The one tolerated change: a last line without a newline may gain one.
    """
    if old and not old.endswith("\n"):
        old += "\n"
    a, b = old.splitlines(keepends=True), new.splitlines(keepends=True)
    ops = difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()
    assert all(tag in ("equal", "insert") for tag, *_ in ops), ops
