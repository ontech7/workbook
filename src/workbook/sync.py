"""Sync the notebook with a bare git repo on the Pi: commit, pull --rebase, push.

A conflict aborts the rebase: local commits stay, unsent, and no note keeps conflict markers.
The state of the last sync lives in a per-machine file (config_dir()), read by the TUI.
"""

import json
import os
import platform
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from workbook.paths import config_dir

STATUS_FILE = "sync-status.json"
LOCK_FILE = "sync.lock"
BRANCH = "main"
REMOTE = "origin"
GITATTRIBUTES = "* -text\n"
IGNORED = (".DS_Store", "Thumbs.db", "*.swp", "*.swo", "*~", ".#*")
GITIGNORE = "".join(f"{pattern}\n" for pattern in IGNORED)
REBASE_LOCK = "rebase.lock"
REBASE_WAIT_SECONDS = 10
NETWORK_TIMEOUT = 30
STALE_SECONDS = 300
LOCK_WAIT_SECONDS = 120
OFFLINE_MARKERS = (
    "could not resolve hostname",
    "could not resolve host",
    "connection timed out",
    "operation timed out",
    "connection refused",
    "no route to host",
    "network is unreachable",
    "connection closed by",
    "connection reset",
    "host is down",
    "non risponde",
)
RETRY_STATES = frozenset({"offline", "pending"})


class SyncError(Exception):
    pass


@dataclass
class SyncStatus:
    """state: syncing, ok, offline, failed, conflict, or off (the notebook is not linked)."""

    state: str
    at: str | None = None
    last_ok: str | None = None
    pending: int = 0
    message: str = ""
    files: list[str] = field(default_factory=list)


def _is_windows() -> bool:
    return os.name == "nt"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _git(home: Path, *args: str, network: bool = False) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    if network and "GIT_SSH_COMMAND" not in env:
        env["GIT_SSH_COMMAND"] = "ssh -o ConnectTimeout=8 -o BatchMode=yes"
    try:
        return subprocess.run(
            ["git", "-C", str(home), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=NETWORK_TIMEOUT if network else None,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "connection timed out")


def _ok(home: Path, *args: str) -> str:
    result = _git(home, *args)
    if result.returncode != 0:
        raise SyncError(_first_line(result.stderr) or f"git {args[0]} failed")
    return result.stdout.strip()


def _first_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines:
        if line.lower().startswith(("fatal:", "error:", "ssh:")):
            return line
    return lines[0] if lines else ""


def classify_failure(stderr: str) -> str:
    """offline when the connection to the Pi did not start, failed otherwise."""
    lowered = stderr.lower()
    return "offline" if any(marker in lowered for marker in OFFLINE_MARKERS) else "failed"


def is_enabled(home: Path) -> bool:
    """The notebook is a git repo with a remote: read .git/config, no subprocess."""
    config = home / ".git" / "config"
    try:
        return f'[remote "{REMOTE}"]' in config.read_text(encoding="utf-8")
    except OSError:
        return False


# --- status file ------------------------------------------------------------


def load_status() -> SyncStatus:
    path = config_dir() / STATUS_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        status = SyncStatus(**{key: data[key] for key in SyncStatus.__dataclass_fields__ if key in data})
    except (OSError, ValueError, TypeError):
        return SyncStatus(state="off")
    if status.state == "syncing" and status.at:
        try:
            age = (datetime.now() - datetime.fromisoformat(status.at)).total_seconds()
        except ValueError:
            age = STALE_SECONDS + 1
        if age > STALE_SECONDS:
            status.state = "failed"
            status.message = "sync interrupted"
    return status


def save_status(status: SyncStatus) -> None:
    folder = config_dir()
    folder.mkdir(parents=True, exist_ok=True)
    temp = folder / f".{STATUS_FILE}.{os.getpid()}.tmp"
    temp.write_text(json.dumps(asdict(status), ensure_ascii=False), encoding="utf-8")
    for attempt in range(3):
        try:
            os.replace(temp, folder / STATUS_FILE)
            return
        except OSError:
            if attempt == 2:
                temp.unlink(missing_ok=True)
                return
            time.sleep(0.1)


def status_line(status: SyncStatus) -> str:
    def changes(count: int) -> str:
        return f"{count} {'change' if count == 1 else 'changes'} to send"

    if status.state == "syncing":
        return "⟳ syncing…"
    if status.state == "ok":
        if status.pending:
            return f"⚠ {changes(status.pending)}"
        when = ""
        if status.last_ok:
            try:
                when = f" at {datetime.fromisoformat(status.last_ok):%H:%M}"
            except ValueError:
                when = ""
        return f"✓ synced{when}"
    if status.state == "offline":
        return f"○ offline: {changes(status.pending)}" if status.pending else "○ offline"
    if status.state == "conflict":
        return f"✗ sync failed: conflict on {', '.join(status.files) or 'some notes'}"
    if status.state == "failed":
        return f"✗ sync failed: {status.message or 'git error'}"
    return ""


# --- lock -------------------------------------------------------------------


class _Lock:
    def __init__(self, wait: float) -> None:
        self.path = config_dir() / LOCK_FILE
        self.wait = wait
        self.held = False

    def __enter__(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > STALE_SECONDS:
                        self.path.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.3)
                continue
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            self.held = True
            return True

    def __exit__(self, *exc) -> None:
        if self.held:
            self.path.unlink(missing_ok=True)


# --- git steps --------------------------------------------------------------


def _machine() -> str:
    return platform.node().split(".")[0] or "machine"


def _commit_all(home: Path, message: str | None = None) -> bool:
    """Commit every change in the notebook; False when there was nothing to commit."""
    _ok(home, "add", "-A")
    if _git(home, "diff", "--cached", "--quiet").returncode != 1:
        return False
    _ok(home, "commit", "-q", "-m", message or f"workbook: {_machine()} {datetime.now():%Y-%m-%d %H:%M}")
    return True


@contextmanager
def locked_notebook(home: Path) -> Iterator[Callable[[str], bool]]:
    """Hold the sync lock for a block, so no sync (background, TUI) commits halfway through it.

    Yields commit(message) -> bool, which commits every change in the notebook (no pull, no push);
    False when there was nothing to commit.
    """
    with _Lock(LOCK_WAIT_SECONDS) as acquired:
        if not acquired:
            raise SyncError("another sync is still running: try again in a moment")
        yield lambda message: _commit_all(home, message)


def _pending(home: Path) -> int:
    upstream = f"{REMOTE}/{BRANCH}"
    if _git(home, "rev-parse", "--verify", "-q", upstream).returncode == 0:
        result = _git(home, "rev-list", "--count", f"{upstream}..HEAD")
    else:
        result = _git(home, "rev-list", "--count", "HEAD")
    try:
        return int(result.stdout.strip())
    except ValueError:
        return 0


def _rebase_in_progress(home: Path) -> bool:
    git_dir = home / ".git"
    return (git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists()


def _conflicted(home: Path) -> list[str]:
    return [line for line in _git(home, "diff", "--name-only", "--diff-filter=U").stdout.splitlines() if line]


class _RebaseGuard:
    """Held only around the local rebase (milliseconds): writers wait for it, so `rebase --abort` never drops a note."""

    def __enter__(self) -> None:
        self.path = config_dir() / REBASE_LOCK
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(str(os.getpid()), encoding="utf-8")

    def __exit__(self, *exc) -> None:
        self.path.unlink(missing_ok=True)


def wait_for_rebase(timeout: float = REBASE_WAIT_SECONDS) -> None:
    """Called before every note write: wait while a sync is rebasing (a stale lock is ignored)."""
    path = config_dir() / REBASE_LOCK
    deadline = time.monotonic() + timeout
    while path.exists() and time.monotonic() < deadline:
        try:
            if time.time() - path.stat().st_mtime > STALE_SECONDS:
                return
        except FileNotFoundError:
            return
        time.sleep(0.05)


def _unfinished(home: Path) -> list[str] | None:
    """Files of a merge, cherry-pick or revert left half done by hand; None when there is none."""
    git_dir = home / ".git"
    unmerged = sorted({line.split("\t", 1)[1] for line in _git(home, "ls-files", "-u").stdout.splitlines() if "\t" in line})
    markers = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")
    if unmerged or any((git_dir / name).exists() for name in markers):
        return unmerged
    return None


def _ensure_ignores(home: Path) -> None:
    path = home / ".gitignore"
    try:
        present = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        present = []
    missing = [pattern for pattern in IGNORED if pattern not in present]
    if missing:
        text = "".join(f"{line}\n" for line in [*present, *missing])
        path.write_text(text, encoding="utf-8", newline="")


def _pull(home: Path) -> SyncStatus | None:
    """Fetch (network, unlocked), then rebase on the remote branch under the guard. None when it worked."""
    fetched = _git(home, "fetch", "-q", REMOTE, network=True)
    if fetched.returncode != 0:
        return SyncStatus(state=classify_failure(fetched.stderr), message=_first_line(fetched.stderr))
    with _RebaseGuard():
        _commit_all(home)
        upstream = f"{REMOTE}/{BRANCH}"
        if _git(home, "rev-parse", "--verify", "-q", upstream).returncode != 0:
            return None
        result = _git(home, "rebase", "-q", "--no-autostash", upstream)
        if result.returncode == 0:
            return None
        if _rebase_in_progress(home):
            files = _conflicted(home)
            _git(home, "rebase", "--abort")
            return SyncStatus(state="conflict", files=files, message="conflict")
        return SyncStatus(state="failed", message=_first_line(result.stderr))


def _push(home: Path) -> subprocess.CompletedProcess:
    return _git(home, "push", "-q", "-u", REMOTE, f"HEAD:{BRANCH}", network=True)


def _finish(status: SyncStatus, home: Path, previous: SyncStatus) -> SyncStatus:
    status.at = _now()
    status.pending = _pending(home)
    if status.state == "ok":
        status.last_ok = status.at
        status.message = ""
    else:
        status.last_ok = status.last_ok or previous.last_ok
    save_status(status)
    return status


def run_sync(home: Path, *, background: bool = False, wait: float = LOCK_WAIT_SECONDS) -> SyncStatus:
    """Commit local changes, pull --rebase, push. background: only commit while a conflict is open."""
    if not is_enabled(home):
        return SyncStatus(state="off")
    with _Lock(wait) as acquired:
        if not acquired:
            return load_status()
        previous = load_status()
        save_status(SyncStatus(state="syncing", at=_now(), last_ok=previous.last_ok, pending=previous.pending))
        try:
            if _rebase_in_progress(home):
                return _finish(
                    SyncStatus(state="conflict", files=_conflicted(home), message="manual resolution in progress"),
                    home,
                    previous,
                )
            unfinished = _unfinished(home)
            if unfinished is not None:
                return _finish(
                    SyncStatus(state="conflict", files=unfinished, message="merge left half done"), home, previous
                )
            _ensure_ignores(home)
            _commit_all(home)
            if background and previous.state == "conflict":
                return _finish(SyncStatus(state="conflict", files=previous.files, message=previous.message), home, previous)
            pushed = subprocess.CompletedProcess([], 1, "", "")
            for _attempt in range(2):
                failure = _pull(home)
                if failure is not None:
                    return _finish(failure, home, previous)
                pushed = _push(home)
                if pushed.returncode == 0:
                    return _finish(SyncStatus(state="ok"), home, previous)
                lowered = pushed.stderr.lower()
                if "rejected" not in lowered and "fetch first" not in lowered:
                    break
            return _finish(
                SyncStatus(state=classify_failure(pushed.stderr), message=_first_line(pushed.stderr)), home, previous
            )
        except SyncError as error:
            return _finish(SyncStatus(state="failed", message=str(error)), home, previous)


def init_repo(home: Path, remote: str) -> SyncStatus:
    """Make the notebook a git repo linked to remote; a second machine keeps its notes and gets the others."""
    home.mkdir(parents=True, exist_ok=True)
    if not (home / ".git").is_dir():
        _ok(home, "init", "-q")
        _ok(home, "symbolic-ref", "HEAD", f"refs/heads/{BRANCH}")
    fresh = _git(home, "rev-parse", "--verify", "-q", "HEAD").returncode != 0
    _ok(home, "config", "core.autocrlf", "false")
    _ok(home, "config", "core.quotepath", "false")
    if _git(home, "config", "user.email").returncode != 0:
        _ok(home, "config", "user.name", "workbook")
        _ok(home, "config", "user.email", "workbook@localhost")
    for name, text in ((".gitattributes", GITATTRIBUTES), (".gitignore", GITIGNORE)):
        if not (home / name).exists():
            (home / name).write_text(text, encoding="utf-8", newline="")
    if _git(home, "remote", "get-url", REMOTE).returncode == 0:
        _ok(home, "remote", "set-url", REMOTE, remote)
    else:
        _ok(home, "remote", "add", REMOTE, remote)
    if fresh:
        fetched = _git(home, "fetch", "-q", REMOTE, network=True)
        if fetched.returncode != 0:
            raise SyncError(_first_line(fetched.stderr) or "the Pi does not answer")
        if _git(home, "rev-parse", "--verify", "-q", f"{REMOTE}/{BRANCH}").returncode == 0:
            _ok(home, "reset", "-q", f"{REMOTE}/{BRANCH}")
            _ok(home, "add", "--ignore-removal", ".")
            if _git(home, "diff", "--cached", "--quiet").returncode == 1:
                _ok(home, "commit", "-q", "-m", f"workbook: {_machine()} first notes")
            _ok(home, "checkout", "--", ".")
        else:
            _commit_all(home)
    return run_sync(home)


# --- background -------------------------------------------------------------


def _start(command: list[str], options: dict) -> None:
    subprocess.Popen(command, **options)


def spawn_background_sync(home: Path) -> bool:
    """Start `workbook sync --background` detached, silent; False when the notebook is not linked."""
    if os.environ.get("WORKBOOK_AUTOSYNC") == "0" or not is_enabled(home):
        return False
    options: dict = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "cwd": str(home),
        "env": dict(os.environ, WORKBOOK_HOME=str(home)),
        "close_fds": True,
    }
    if _is_windows():
        # A hidden console (not DETACHED_PROCESS): the git.exe it starts inherit it, so no window flashes.
        options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200
        )
    else:
        options["start_new_session"] = True
    try:
        _start([sys.executable, "-m", "workbook", "sync", "--background"], options)
    except OSError:
        return False
    return True


def has_local_changes(home: Path) -> bool:
    """Uncommitted changes in the notebook (a write the sync has not picked up yet)."""
    result = _git(home, "--no-optional-locks", "status", "--porcelain")
    return result.returncode == 0 and bool(result.stdout.strip())
