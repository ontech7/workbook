import os
import time

from workbook import cli


def pipe_with(data: str | None, close: bool = True):
    read_fd, write_fd = os.pipe()
    if data:
        os.write(write_fd, data.encode("utf-8"))
    if close:
        os.close(write_fd)
        return os.fdopen(read_fd, encoding="utf-8"), None
    return os.fdopen(read_fd, encoding="utf-8"), write_fd


def test_thread_read_returns_a_heredoc():
    stream, _ = pipe_with("## Summary\nhello é\n")
    assert cli._read_with_timeout(stream, 0.5) == "## Summary\nhello é\n"


def test_thread_read_gives_up_on_an_open_empty_pipe():
    stream, write_fd = pipe_with(None, close=False)
    start = time.monotonic()
    try:
        assert cli._read_with_timeout(stream, 0.3) is None
        assert time.monotonic() - start < 2
    finally:
        os.close(write_fd)


def test_thread_read_of_a_closed_empty_pipe_is_none():
    stream, _ = pipe_with(None)
    assert cli._read_with_timeout(stream, 0.5) is None


def test_read_stdin_uses_the_thread_on_windows(monkeypatch):
    stream, _ = pipe_with("text\n")
    monkeypatch.setattr(cli, "_is_windows", lambda: True)
    monkeypatch.setattr(cli.select, "select", lambda *args: (_ for _ in ()).throw(OSError("sockets only on Windows")))
    monkeypatch.setattr("sys.stdin", stream)
    assert cli.read_stdin() == "text\n"
