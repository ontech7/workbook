import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from conftest import read, write
from helpers import git

from workbook import sync
from workbook.sync import (
    SyncStatus,
    classify_failure,
    init_repo,
    load_status,
    run_sync,
    status_line,
)

NOTE = "---\ntitle: A\nkind: concept\n---\n## Summary\n\none\n"


@pytest.fixture(autouse=True)
def _git_identity(monkeypatch):
    for key, value in {
        "GIT_AUTHOR_NAME": "test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }.items():
        monkeypatch.setenv(key, value)


@pytest.fixture
def pi(tmp_path: Path) -> Path:
    path = tmp_path / "pi" / "workbook.git"
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "--bare", str(path)], check=True)
    return path


def machine(tmp_path: Path, name: str) -> Path:
    path = tmp_path / name / "workbook"
    path.mkdir(parents=True)
    return path


def test_init_publishes_the_notebook(tmp_path, pi):
    mac = machine(tmp_path, "mac")
    write(mac, "ledger/billing/a.md", NOTE)
    status = init_repo(mac, str(pi))
    assert status.state == "ok" and status.pending == 0
    assert read(mac / ".gitattributes") == "* -text\n"
    assert git(mac, "config", "core.autocrlf") == "false"
    assert git(pi, "ls-tree", "-r", "--name-only", "main").splitlines() == [".gitattributes", ".gitignore", "ledger/billing/a.md"]
    assert sync.is_enabled(mac)


def test_second_machine_keeps_its_notes_and_gets_the_others(tmp_path, pi):
    mac, pc = machine(tmp_path, "mac"), machine(tmp_path, "pc")
    write(mac, "ledger/billing/a.md", NOTE)
    init_repo(mac, str(pi))
    write(pc, "atlas/x/b.md", NOTE.replace("A", "B"))
    status = init_repo(pc, str(pi))
    assert status.state == "ok"
    assert (pc / "ledger/billing/a.md").exists() and (pc / "atlas/x/b.md").exists()
    assert run_sync(mac).state == "ok"
    assert read(mac / "atlas/x/b.md") == NOTE.replace("A", "B")


def test_sync_commits_pulls_and_pushes(tmp_path, pi):
    mac, pc = machine(tmp_path, "mac"), machine(tmp_path, "pc")
    write(mac, "ledger/billing/a.md", NOTE)
    init_repo(mac, str(pi))
    init_repo(pc, str(pi))
    write(pc, "ledger/billing/a.md", NOTE + "\ndue\n")
    status = run_sync(pc)
    assert status.state == "ok" and status.pending == 0 and status.last_ok
    assert git(pc, "log", "-1", "--format=%s").startswith("workbook: ")
    assert run_sync(mac).state == "ok"
    assert read(mac / "ledger/billing/a.md").endswith("due\n")
    assert load_status().state == "ok"


def test_conflict_aborts_and_leaves_no_markers(tmp_path, pi):
    mac, pc = machine(tmp_path, "mac"), machine(tmp_path, "pc")
    write(mac, "ledger/billing/a.md", NOTE)
    init_repo(mac, str(pi))
    init_repo(pc, str(pi))
    write(mac, "ledger/billing/a.md", NOTE.replace("one", "from the mac"))
    assert run_sync(mac).state == "ok"
    write(pc, "ledger/billing/a.md", NOTE.replace("one", "from the pc"))
    status = run_sync(pc)
    assert status.state == "conflict"
    assert status.files == ["ledger/billing/a.md"]
    assert "<<<<<<<" not in read(pc / "ledger/billing/a.md")
    assert "from the pc" in read(pc / "ledger/billing/a.md")
    assert status.pending == 1
    assert not (pc / ".git" / "rebase-merge").exists()
    assert load_status().state == "conflict"


def test_background_sync_after_a_conflict_only_commits(tmp_path, pi):
    mac, pc = machine(tmp_path, "mac"), machine(tmp_path, "pc")
    write(mac, "ledger/billing/a.md", NOTE)
    init_repo(mac, str(pi))
    init_repo(pc, str(pi))
    write(mac, "ledger/billing/a.md", NOTE.replace("one", "from the mac"))
    run_sync(mac)
    write(pc, "ledger/billing/a.md", NOTE.replace("one", "from the pc"))
    run_sync(pc)
    write(pc, "ledger/billing/b.md", NOTE)
    status = run_sync(pc, background=True)
    assert status.state == "conflict" and status.pending == 2
    assert git(pc, "status", "--porcelain") == ""


def test_offline_keeps_the_commit(tmp_path, pi, monkeypatch):
    mac = machine(tmp_path, "mac")
    write(mac, "ledger/billing/a.md", NOTE)
    init_repo(mac, str(pi))
    write(mac, "ledger/billing/a.md", NOTE + "\nnew line\n")
    real = sync._git

    def no_network(home, *args, network=False):
        if network:
            return subprocess.CompletedProcess(args, 128, "", "ssh: Could not resolve hostname rpi: nodename nor servname provided")
        return real(home, *args, network=network)

    monkeypatch.setattr(sync, "_git", no_network)
    status = run_sync(mac)
    assert status.state == "offline" and status.pending == 1
    assert git(mac, "status", "--porcelain") == ""
    monkeypatch.setattr(sync, "_git", real)
    assert run_sync(mac).state == "ok"


def test_classify_failure():
    assert classify_failure("ssh: connect to host rpi port 22: Operation timed out") == "offline"
    assert classify_failure("ssh: Could not resolve hostname rpi") == "offline"
    assert classify_failure("ssh: connect to host 100.1.2.3 port 22: No route to host") == "offline"
    assert classify_failure("pi-ssh-proxy: 192.0.2.10:22 non risponde, né su Tailscale né da un router") == "offline"
    assert classify_failure("kex_exchange_identification: Connection closed by remote host") == "offline"
    assert classify_failure("fatal: '/x' does not appear to be a git repository") == "failed"


def test_status_line():
    now = datetime(2026, 12, 4, 18, 42)
    assert status_line(SyncStatus(state="syncing")) == "⟳ syncing…"
    assert status_line(SyncStatus(state="ok", last_ok=now.isoformat())) == "✓ synced at 18:42"
    assert status_line(SyncStatus(state="ok", pending=2, last_ok=now.isoformat())) == "⚠ 2 changes to send"
    assert status_line(SyncStatus(state="offline", pending=3)) == "○ offline: 3 changes to send"
    assert status_line(SyncStatus(state="offline", pending=1)) == "○ offline: 1 change to send"
    assert status_line(SyncStatus(state="failed", message="git error")) == "✗ sync failed: git error"
    assert status_line(SyncStatus(state="conflict", files=["ledger/billing/a.md"])) == "✗ sync failed: conflict on ledger/billing/a.md"
    assert status_line(SyncStatus(state="off")) == ""


def test_a_stale_syncing_status_is_not_shown_as_running():
    old = (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds")
    sync.save_status(SyncStatus(state="syncing", at=old, pending=1))
    assert load_status().state == "failed" and "interrupted" in load_status().message


def test_status_file_is_json_in_the_config_dir():
    sync.save_status(SyncStatus(state="ok", pending=0))
    data = json.loads((sync.config_dir() / sync.STATUS_FILE).read_text(encoding="utf-8"))
    assert data["state"] == "ok"


def test_spawn_background_only_when_enabled(tmp_path, pi, monkeypatch):
    calls = []
    monkeypatch.setattr(sync, "_start", lambda cmd, options: calls.append((cmd, options)))
    plain = machine(tmp_path, "plain")
    assert sync.spawn_background_sync(plain) is False
    mac = machine(tmp_path, "mac")
    write(mac, "ledger/billing/a.md", NOTE)
    init_repo(mac, str(pi))
    monkeypatch.setenv("WORKBOOK_AUTOSYNC", "0")
    assert sync.spawn_background_sync(mac) is False
    monkeypatch.delenv("WORKBOOK_AUTOSYNC")
    assert sync.spawn_background_sync(mac) is True
    [(command, options)] = calls
    assert command[1:] == ["-m", "workbook", "sync", "--background"]
    assert options["env"]["WORKBOOK_HOME"] == str(mac)
    assert options["stdout"] == subprocess.DEVNULL


def test_windows_spawn_is_detached(monkeypatch, tmp_path, pi):
    calls = []
    monkeypatch.setattr(sync, "_start", lambda cmd, options: calls.append(options))
    mac = machine(tmp_path, "mac")
    init_repo(mac, str(pi))
    monkeypatch.setattr(sync, "_is_windows", lambda: True)
    sync.spawn_background_sync(mac)
    assert calls[0]["creationflags"] != 0 and "start_new_session" not in calls[0]


def test_local_changes_never_take_the_index_lock(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(sync, "_git", lambda home, *args, network=False: seen.append(args) or subprocess.CompletedProcess(args, 0, "", ""))
    sync.has_local_changes(tmp_path)
    assert seen == [("--no-optional-locks", "status", "--porcelain")]


def test_windows_flags_hide_git_windows(monkeypatch, tmp_path, pi):
    calls = []
    monkeypatch.setattr(sync, "_start", lambda cmd, options: calls.append(options))
    mac = machine(tmp_path, "mac")
    init_repo(mac, str(pi))
    monkeypatch.setattr(sync, "_is_windows", lambda: True)
    sync.spawn_background_sync(mac)
    assert calls[0]["creationflags"] == 0x08000000 | 0x00000200


def test_status_save_survives_a_busy_file(monkeypatch):
    real = sync.os.replace
    attempts = []

    def busy_once(src, dst):
        attempts.append(dst)
        if len(attempts) == 1:
            raise PermissionError("in uso")
        real(src, dst)

    monkeypatch.setattr(sync.os, "replace", busy_once)
    monkeypatch.setattr(sync.time, "sleep", lambda seconds: None)
    sync.save_status(SyncStatus(state="ok"))
    assert load_status().state == "ok" and len(attempts) == 2
    monkeypatch.setattr(sync.os, "replace", lambda src, dst: (_ for _ in ()).throw(PermissionError("in uso")))
    sync.save_status(SyncStatus(state="failed"))
    assert load_status().state == "ok"


def test_a_write_during_the_rebase_waits_and_survives(tmp_path, pi, monkeypatch):
    import threading

    from workbook.write import write_text

    mac, pc = machine(tmp_path, "mac"), machine(tmp_path, "pc")
    write(mac, "ledger/billing/a.md", NOTE)
    write(mac, "ledger/billing/other.md", NOTE)
    init_repo(mac, str(pi))
    init_repo(pc, str(pi))
    write(mac, "ledger/billing/a.md", NOTE.replace("one", "from the mac"))
    run_sync(mac)
    write(pc, "ledger/billing/a.md", NOTE.replace("one", "from the pc"))
    real = sync._git
    writers = []

    def racing(home, *args, network=False):
        if args and args[0] == "rebase" and "--abort" not in args and not writers:
            thread = threading.Thread(target=write_text, args=(pc / "ledger/billing/other.md", "written during the rebase\n"))
            thread.start()
            writers.append(thread)
            thread.join(0.3)
        return real(home, *args, network=network)

    monkeypatch.setattr(sync, "_git", racing)
    status = run_sync(pc)
    writers[0].join(5)
    assert status.state == "conflict"
    assert read(pc / "ledger/billing/other.md") == "written during the rebase\n"


def test_an_open_merge_is_never_committed(tmp_path, pi):
    mac, pc = machine(tmp_path, "mac"), machine(tmp_path, "pc")
    write(mac, "ledger/billing/a.md", NOTE)
    init_repo(mac, str(pi))
    init_repo(pc, str(pi))
    write(mac, "ledger/billing/a.md", NOTE.replace("one", "from the mac"))
    run_sync(mac)
    write(pc, "ledger/billing/a.md", NOTE.replace("one", "from the pc"))
    git(pc, "commit", "-qam", "local")
    subprocess.run(["git", "-C", str(pc), "pull", "-q", "--no-rebase", "origin", "main"], check=False, capture_output=True)
    assert (pc / ".git" / "MERGE_HEAD").exists()
    head = git(pc, "rev-parse", "HEAD")
    status = run_sync(pc)
    assert status.state == "conflict" and status.files == ["ledger/billing/a.md"]
    assert git(pc, "rev-parse", "HEAD") == head


def test_init_retried_after_a_failed_fetch_still_merges(tmp_path, pi):
    mac, pc = machine(tmp_path, "mac"), machine(tmp_path, "pc")
    write(mac, "projects.toml", "[folders]\nmac = 'ledger'\n")
    write(mac, "ledger/billing/a.md", NOTE)
    init_repo(mac, str(pi))
    write(pc, "projects.toml", "[folders]\npc = 'ledger'\n")
    write(pc, "atlas/x/b.md", NOTE)
    with pytest.raises(sync.SyncError):
        init_repo(pc, str(tmp_path / "missing.git"))
    status = init_repo(pc, str(pi))
    assert status.state == "ok"
    assert (pc / "ledger/billing/a.md").exists() and (pc / "atlas/x/b.md").exists()


def test_editor_leftovers_are_ignored(tmp_path, pi):
    mac = machine(tmp_path, "mac")
    write(mac, "ledger/billing/a.md", NOTE)
    init_repo(mac, str(pi))
    for name in ("ledger/billing/.a.md.swp", "ledger/billing/a.md~", "ledger/billing/.#a.md"):
        write(mac, name, "x")
    assert sync.has_local_changes(mac) is False
