from workbook import clipboard


def test_command_per_system(monkeypatch):
    monkeypatch.setattr(clipboard.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(clipboard.sys, "platform", "darwin")
    assert clipboard.copy_command() == ["pbcopy"]
    monkeypatch.setattr(clipboard.sys, "platform", "win32")
    assert clipboard.copy_command() == ["clip"]
    monkeypatch.setattr(clipboard.sys, "platform", "linux")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert clipboard.copy_command() == ["wl-copy"]
    monkeypatch.delenv("WAYLAND_DISPLAY")
    assert clipboard.copy_command() == ["xclip", "-selection", "clipboard"]
    monkeypatch.setattr(clipboard.shutil, "which", lambda name: None)
    assert clipboard.copy_command() is None


def test_copy_runs_the_command(monkeypatch):
    calls = []
    monkeypatch.setattr(clipboard, "copy_command", lambda: ["pbcopy"])
    monkeypatch.setattr(clipboard.subprocess, "run", lambda cmd, **kw: calls.append((cmd, kw["input"])) or type("R", (), {"returncode": 0})())
    assert clipboard.copy("/learn ledger/x")
    assert calls == [(["pbcopy"], b"/learn ledger/x")]
    monkeypatch.setattr(clipboard, "copy_command", lambda: None)
    assert not clipboard.copy("x")


def test_copy_does_not_wait_on_forked_clipboard_owners(monkeypatch):
    seen = {}
    monkeypatch.setattr(clipboard, "copy_command", lambda: ["xclip", "-selection", "clipboard"])
    monkeypatch.setattr(clipboard.subprocess, "run", lambda cmd, **kw: seen.update(kw) or type("R", (), {"returncode": 0})())
    clipboard.copy("x")
    assert seen["stdout"] == clipboard.subprocess.DEVNULL and seen["stderr"] == clipboard.subprocess.DEVNULL
    assert "capture_output" not in seen
