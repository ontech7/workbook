import io
import json
import re
from pathlib import Path

import pytest

from workbook.cli import main

SEARCH_KEYS = {
    "id", "title", "kind", "project", "topic", "path", "ticket", "status",
    "understanding", "bookmark", "snippet", "summary", "warning", "branch", "origin", "chapter",
}


class TtyStdin(io.StringIO):
    def isatty(self) -> bool:
        return True

    def read(self, *args, **kwargs):
        raise AssertionError("stdin read from a terminal")


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "wb"
    monkeypatch.setenv("WORKBOOK_HOME", str(path))
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    return path


def run(capsys, monkeypatch, argv, stdin=""):
    monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
    code = main(argv)
    out, err = capsys.readouterr()
    return code, out, err


def new_concept(capsys, monkeypatch, body="## Summary\nx\n"):
    argv = [
        "new", "concept", "--project", "ledger", "--topic", "invoicing", "--title", "R&D",
        "--slug", "r-and-d", "--meta", "aliases=R&D,research", "--json",
    ]
    return run(capsys, monkeypatch, argv, body)


def test_version(home, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == "workbook 0.5.1"


def test_new_show_roundtrip(home, capsys, monkeypatch):
    code, out, _ = new_concept(capsys, monkeypatch)
    assert code == 0
    assert json.loads(out)["id"] == "ledger/r-and-d"
    code, out, _ = run(capsys, monkeypatch, ["show", "ledger/r-and-d", "--json"])
    shown = json.loads(out)
    assert code == 0
    assert shown["meta"]["aliases"] == ["R&D", "research"]
    assert "x" in shown["body"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", shown["meta"]["created"])
    assert set(shown) == {"id", "path", "project", "topic", "kind", "title", "meta", "body", "warning"}


def test_new_with_tty_stdin_does_not_read(home, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", TtyStdin())
    code = main(["new", "task", "--project", "ledger", "--title", "Report", "--json"])
    assert code == 0
    assert json.loads(capsys.readouterr().out)["id"].startswith("ledger/")


def test_append_requires_body(home, capsys, monkeypatch):
    new_concept(capsys, monkeypatch)
    code, _, err = run(capsys, monkeypatch, ["append", "ledger/r-and-d", "--section", "Sources"], "  \n")
    assert code == 2
    assert err.startswith("workbook: ")


def test_append_and_set_via_cli(home, capsys, monkeypatch):
    new_concept(capsys, monkeypatch)
    code, out, _ = run(capsys, monkeypatch, ["append", "ledger/r-and-d", "--section", "Sources", "--json"], "- https://x\n")
    assert code == 0
    assert set(json.loads(out)) == {"id", "path", "warning"}
    code, out, _ = run(capsys, monkeypatch, ["set", "ledger/r-and-d", "bookmark=true", "used_in+=ledger/t", "--json"])
    assert code == 0
    _, out, _ = run(capsys, monkeypatch, ["show", "ledger/r-and-d", "--json"])
    shown = json.loads(out)
    assert shown["meta"]["bookmark"] is True
    assert shown["meta"]["used_in"] == ["ledger/t"]
    assert "- https://x" in shown["body"]


def test_search_and_topics_json_shapes(home, capsys, monkeypatch):
    new_concept(capsys, monkeypatch)
    _, out, _ = run(capsys, monkeypatch, ["search", "research", "--json"])
    found = json.loads(out)
    assert set(found) == {"query", "results"}
    assert set(found["results"][0]) == SEARCH_KEYS
    _, out, _ = run(capsys, monkeypatch, ["topics", "--project", "ledger", "--json"])
    assert json.loads(out) == {"project": "ledger", "topics": ["invoicing"]}


def test_project_json_shape(home, capsys, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _, out, _ = run(capsys, monkeypatch, ["project", "--json"])
    assert set(json.loads(out)) == {"project", "folder", "suggestion", "in_repo", "home", "root"}
    _, out, _ = run(capsys, monkeypatch, ["project", "--set", "demo", "--json"])
    assert json.loads(out)["project"] == "demo"


def test_every_json_command_prints_one_document(home, capsys, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    new_concept(capsys, monkeypatch)
    commands = [
        (["project", "--json"], ""),
        (["topics", "--project", "ledger", "--json"], ""),
        (["search", "--json"], ""),
        (["search", "r&d", "--project", "ledger", "--kind", "concept", "--json"], ""),
        (["show", "ledger/r-and-d", "--json"], ""),
        (["append", "ledger/r-and-d", "--heading", "Follow-up", "--json"], "text\n"),
        (["set", "ledger/r-and-d", "understanding=solid", "--json"], ""),
        (["new", "task", "--project", "ledger", "--title", "T", "--json"], ""),
    ]
    for argv, stdin in commands:
        code, out, _ = run(capsys, monkeypatch, argv, stdin)
        assert code == 0, argv
        json.loads(out)


def test_exit_codes(home, capsys, monkeypatch):
    new_concept(capsys, monkeypatch)
    code, out, err = run(capsys, monkeypatch, ["show", "ledger/missing"])
    assert code == 1
    assert out == ""
    assert err.startswith("workbook: ")
    code, _, err = run(capsys, monkeypatch, ["set", "ledger/r-and-d", "level=medium"])
    assert code == 2
    assert err.startswith("workbook: ")


def test_human_output_without_json(home, capsys, monkeypatch):
    new_concept(capsys, monkeypatch)
    code, out, _ = run(capsys, monkeypatch, ["search", "research"])
    assert "    x" in out
    assert code == 0
    assert "ledger/r-and-d" in out
    _, out, _ = run(capsys, monkeypatch, ["show", "ledger/r-and-d"])
    assert out.startswith("---\n")


def _run_with_open_pipe(tmp_path, argv):
    import os
    import subprocess
    import sys

    read_end, write_end = os.pipe()
    try:
        env = {**os.environ, "WORKBOOK_HOME": str(tmp_path / "wb")}
        return subprocess.run(
            [sys.executable, "-m", "workbook.cli", *argv],
            stdin=read_end, capture_output=True, text=True, env=env, timeout=20, check=False,
        )
    finally:
        os.close(read_end)
        os.close(write_end)


def test_new_with_open_empty_pipe_does_not_hang(tmp_path):
    result = _run_with_open_pipe(tmp_path, ["new", "task", "--project", "ledger", "--title", "T", "--json"])
    assert result.returncode == 0
    assert json.loads(result.stdout)["id"].startswith("ledger/")


def test_append_with_open_empty_pipe_exits_2(tmp_path):
    _run_with_open_pipe(tmp_path, ["new", "task", "--project", "ledger", "--title", "T", "--slug", "t", "--json"])
    task_id = next((tmp_path / "wb" / "ledger" / "tasks").iterdir()).stem
    result = _run_with_open_pipe(tmp_path, ["append", f"ledger/{task_id}", "--section", "Sources"])
    assert result.returncode == 2


def test_body_through_a_real_pipe_is_read(tmp_path):
    import os
    import subprocess
    import sys

    env = {**os.environ, "WORKBOOK_HOME": str(tmp_path / "wb")}
    result = subprocess.run(
        [sys.executable, "-m", "workbook.cli", "new", "concept", "--project", "ledger", "--topic", "f",
         "--title", "X", "--json"],
        input="## Summary\nread from the pipe\n", capture_output=True, text=True, env=env, timeout=20, check=False,
    )
    assert result.returncode == 0
    path = json.loads(result.stdout)["path"]
    assert "read from the pipe" in Path(path).read_text(encoding="utf-8")


def test_show_json_with_date_key(home, capsys, monkeypatch):
    from conftest import write

    write(home, "ledger/invoicing/x.md", "---\ntitle: X\n2026-12-03: note\n---\n")
    code, out, _ = run(capsys, monkeypatch, ["show", "ledger/x", "--json"])
    assert code == 0
    assert json.loads(out)["meta"]["2026-12-03"] == "note"


def test_search_survives_a_broken_note(home, capsys, monkeypatch):
    from conftest import write

    write(home, "ledger/invoicing/x.md", "---\ntitle: X\nupdated: 2026-02-30\n---\nTotals\n")
    path = home / "ledger" / "invoicing" / "latin.md"
    path.write_bytes("---\ntitle: Café\n---\nTotals\n".encode("latin-1"))
    code, out, _ = run(capsys, monkeypatch, ["search", "totals", "--json"])
    assert code == 0
    assert len(json.loads(out)["results"]) == 2


def test_new_piece_via_cli(home, capsys, monkeypatch):
    argv = ["new", "piece", "--project", "ledger", "--topic", "billing", "--title", "X", "--json"]
    code, out, _ = run(capsys, monkeypatch, argv)
    assert code == 0
    assert json.loads(out)["id"] == "ledger/x"
    code, _, err = run(capsys, monkeypatch, ["new", "piece", "--project", "ledger", "--title", "Y"])
    assert code == 2
    assert err.startswith("workbook: ")


def mapped_repo_with_piece(home, tmp_path):
    import subprocess

    from conftest import write
    from helpers import commit_all, git, git_repo

    repo = git_repo(tmp_path / "acme-local-dev")
    (repo / "src").mkdir()
    (repo / "src" / "a.ts").write_text("a\n")
    head = commit_all(repo)
    git(repo, "branch", "-m", "staging")
    write(home, "projects.toml", '[folders]\n"acme-local-dev" = "acme"\n')
    write(home, "acme/billing/p.md", f"---\ntitle: P\nkind: piece\nfiles: [src/a.ts]\ncommits: ['.@{head}']\nchecked: 2026-12-01\n---\n")
    write(home, "acme/billing/c.md", "---\ntitle: C\nkind: concept\n---\n")
    worktree = tmp_path / "acme-wt-LDG-2"
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", str(worktree)], check=True, capture_output=True)
    return repo, worktree, head


def test_check_from_external_worktree_matches_root(home, capsys, monkeypatch, tmp_path):
    repo, worktree, _head = mapped_repo_with_piece(home, tmp_path)
    monkeypatch.chdir(repo)
    code, from_root, _ = run(capsys, monkeypatch, ["check", "acme/p", "--json"])
    assert code == 0
    data = json.loads(from_root)
    assert data["status"] == "unchanged" and data["root"] == str(repo) and data["id"] == "acme/p"
    assert set(data["repos"][0]) == {"repo", "branch", "commit", "head", "status", "files", "detail"}
    monkeypatch.chdir(worktree)
    code, from_worktree, _ = run(capsys, monkeypatch, ["check", "acme/p", "--json"])
    assert code == 0
    assert from_worktree == from_root


def test_check_refuses_a_concept_and_another_project(home, capsys, monkeypatch, tmp_path):
    from conftest import write

    repo, _, _ = mapped_repo_with_piece(home, tmp_path)
    monkeypatch.chdir(repo)
    code, out, err = run(capsys, monkeypatch, ["check", "acme/c", "--json"])
    assert code == 1 and out == "" and err.startswith("workbook: ")
    write(home, "ledger/billing/q.md", "---\ntitle: Q\nkind: piece\nfiles: [a]\n---\n")
    code, _, err = run(capsys, monkeypatch, ["check", "ledger/q"])
    assert code == 1 and "ledger" in err


def test_check_outside_a_repo_exits_1(home, capsys, monkeypatch, tmp_path):
    from conftest import write

    write(home, "acme/billing/p.md", "---\ntitle: P\nkind: piece\nfiles: [a]\n---\n")
    folder = tmp_path / "scratch"
    folder.mkdir()
    monkeypatch.chdir(folder)
    code, _, err = run(capsys, monkeypatch, ["check", "acme/p", "--json"])
    assert code == 1
    assert "run it from the project folder" in err


def test_check_human_output(home, capsys, monkeypatch, tmp_path):
    repo, _, _head = mapped_repo_with_piece(home, tmp_path)
    monkeypatch.chdir(repo)
    code, out, _ = run(capsys, monkeypatch, ["check", "acme/p"])
    assert code == 0
    assert "unchanged" in out and "staging" in out


def test_tags_json_and_human(home, capsys, monkeypatch):
    new_concept(capsys, monkeypatch)
    run(capsys, monkeypatch, ["set", "ledger/r-and-d", "tags=deal,invoicing"])
    code, out, _ = run(capsys, monkeypatch, ["tags", "--project", "ledger", "--json"])
    assert code == 0
    assert json.loads(out) == {"project": "ledger", "tags": [{"tag": "deal", "count": 1}, {"tag": "invoicing", "count": 1}]}
    code, out, _ = run(capsys, monkeypatch, ["tags", "--project", "ledger"])
    assert "deal (1)" in out


def test_project_and_check_remember_the_root(home, capsys, monkeypatch, tmp_path):
    from workbook.projects import load_roots

    repo, worktree, _ = mapped_repo_with_piece(home, tmp_path)
    monkeypatch.chdir(worktree)
    run(capsys, monkeypatch, ["project", "--json"])
    assert load_roots() == {"acme": repo}


def test_doctor_and_tags_merge_via_cli(home, capsys, monkeypatch):
    from conftest import write

    write(home, "ledger/billing/a.md", "---\ntitle: A\ntags: [search]\nlinks: [ledger/gone]\n---\n")
    write(home, "ledger/billing/b.md", "---\ntitle: B\ntags: [search-filters]\n---\n")
    code, out, _ = run(capsys, monkeypatch, ["doctor", "--project", "ledger", "--json"])
    assert code == 0
    data = json.loads(out)["projects"][0]
    assert data["project"] == "ledger" and data["dangling"] and data["lonely_tags"]
    code, out, _ = run(capsys, monkeypatch, ["doctor"])
    assert code == 0 and "ledger/gone" in out and "search" in out
    code, out, _ = run(capsys, monkeypatch, ["tags", "--project", "ledger", "--merge", "search", "search-filters", "--json"])
    assert code == 0
    assert json.loads(out) == {"project": "ledger", "from": "search", "to": "search-filters", "changed": ["ledger/a"], "skipped": []}


def test_review_lists_todays_questions(home, capsys, monkeypatch):
    from conftest import write

    write(home, "ledger/billing/a.md", "---\ntitle: A\nkind: concept\nunderstanding: base\n---\n## Questions and answers\n\n- **Q:** Why? · **A:** Because\n")
    code, out, _ = run(capsys, monkeypatch, ["review", "--project", "ledger", "--json"])
    assert code == 0
    data = json.loads(out)
    assert data["questions"] == [{"id": "ledger/a", "title": "A", "question": "Why?", "answer": "Because", "feedback": ""}]
    code, out, _ = run(capsys, monkeypatch, ["review"])
    assert "Why?" in out
    assert "Review in the TUI: workbook, then r." in out


def test_writes_start_a_background_sync(home, capsys, monkeypatch):
    spawned = []
    monkeypatch.setattr("workbook.cli.spawn_background_sync", lambda path: spawned.append(path) or True)
    new_concept(capsys, monkeypatch)
    assert spawned == [home]
    code, _, _ = run(capsys, monkeypatch, ["set", "ledger/r-and-d", "understanding=solid", "--json"])
    assert code == 0
    run(capsys, monkeypatch, ["search", "research", "--json"])
    assert spawned == [home, home]


def test_sync_command(home, capsys, monkeypatch, tmp_path):
    import subprocess

    from conftest import write

    for key in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(key, "test")
    for key in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(key, "test@example.com")
    code, _, err = run(capsys, monkeypatch, ["sync"])
    assert code != 0 and "sync --init" in err
    pi = tmp_path / "pi.git"
    subprocess.run(["git", "init", "-q", "--bare", str(pi)], check=True)
    write(home, "ledger/billing/a.md", "---\ntitle: A\n---\n")
    code, out, _ = run(capsys, monkeypatch, ["sync", "--init", str(pi), "--json"])
    assert code == 0 and json.loads(out)["state"] == "ok"
    code, out, _ = run(capsys, monkeypatch, ["sync"])
    assert code == 0 and "✓ synced" in out
    code, out, _ = run(capsys, monkeypatch, ["sync", "--status", "--json"])
    assert json.loads(out)["state"] == "ok"
    code, out, _ = run(capsys, monkeypatch, ["doctor", "--json"])
    assert json.loads(out)["sync"]["state"] == "ok"


def test_doctor_reports_a_sync_conflict(home, capsys, monkeypatch):
    from conftest import write

    from workbook.sync import SyncStatus, save_status

    write(home, "ledger/billing/a.md", "---\ntitle: A\n---\n")
    save_status(SyncStatus(state="conflict", files=["ledger/billing/a.md"], pending=2))
    monkeypatch.setattr("workbook.cli.sync_enabled", lambda path: True)
    _code, out, _ = run(capsys, monkeypatch, ["doctor"])
    assert "conflict on ledger/billing/a.md" in out and "rebase --continue" in out


def test_serve_reads_its_settings(home, capsys, monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr("workbook.server.serve", lambda root, **kw: seen.update(kw, root=root))
    token = tmp_path / "token"
    monkeypatch.setenv("WORKBOOK_TOKEN_FILE", str(token))
    monkeypatch.setenv("WORKBOOK_ALLOWED_HOSTS", "rpi.example:*, 100.1.2.3:*")
    code, _, _ = run(capsys, monkeypatch, ["serve", "--port", "9000", "--allowed-host", "pi.home:*"])
    assert code == 0
    assert seen == {
        "root": home,
        "host": "127.0.0.1",
        "port": 9000,
        "token_file": token,
        "allowed_hosts": ["rpi.example:*", "100.1.2.3:*", "pi.home:*"],
    }
    monkeypatch.delenv("WORKBOOK_TOKEN_FILE")
    code, _, err = run(capsys, monkeypatch, ["serve"])
    assert code != 0 and "token" in err


def test_cli_does_not_load_the_mcp_sdk():
    import subprocess
    import sys

    probe = "import sys, workbook.cli; print('mcp' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "False"


def test_piped_stdin_and_stdout_are_utf8_even_on_a_windows_code_page(home, capsys, monkeypatch):
    import io

    raw = io.TextIOWrapper(io.BytesIO("## Summary\n\ncrème brûlée ✅\n".encode()), encoding="cp1252")
    monkeypatch.setattr("sys.stdin", raw)
    argv = ["new", "concept", "--project", "ledger", "--topic", "t", "--title", "Café", "--json"]
    assert main(argv) == 0
    note = next(home.rglob("*.md"))
    assert "crème brûlée ✅" in note.read_text(encoding="utf-8")


def make_book(home, capsys, monkeypatch):
    """ledger's book: A studied, B waits on C (a draft), C a draft, checked on the 1st, 2nd and 3rd. Numbers 1, 2, 3."""
    chapters = (
        ("A", "order=1", "checked=2026-12-01"),
        ("B", "order=2", "requires=ledger/c", "checked=2026-12-02"),
        ("C", "order=3", "checked=2026-12-03"),
    )
    for title, *meta in chapters:
        argv = ["new", "chapter", "--project", "ledger", "--title", title, "--json"]
        for item in meta:
            argv += ["--meta", item]
        assert run(capsys, monkeypatch, argv)[0] == 0
    assert run(capsys, monkeypatch, ["set", "ledger/a", "origin="])[0] == 0


def test_book_command_text(home, capsys, monkeypatch):
    from conftest import write

    make_book(home, capsys, monkeypatch)
    code, out, _ = run(capsys, monkeypatch, ["book", "--project", "ledger"])
    assert code == 0
    assert out.splitlines() == [
        "ledger · book: 1 of 3 studied",
        "  1. A  studied · checked 2026-12-01",
        "  2. B  AI draft ✎ · checked 2026-12-02",
        "  3. C  AI draft ✎ · checked 2026-12-03",
        "next: 3. C (ledger/c)",
    ]
    run(capsys, monkeypatch, ["set", "ledger/c", "retired=2026-12-09"])
    _, out, _ = run(capsys, monkeypatch, ["book", "--project", "ledger"])
    assert out.splitlines() == [
        "ledger · book: 1 of 2 studied",
        "  1. A  studied · checked 2026-12-01",
        "  2. B  AI draft ✎ · checked 2026-12-02",
        "  C  retired · checked 2026-12-03",
        "next: 2. B (ledger/b)",
    ]
    run(capsys, monkeypatch, ["set", "ledger/c", "retired=", "superseded_by="])
    _, out, _ = run(capsys, monkeypatch, ["book", "--project", "ledger"])
    assert "  3. C  AI draft ✎ · checked 2026-12-03" in out.splitlines()
    write(home, "ledger/book/d.md", "## Scope\n\nno header\n")
    _, out, _ = run(capsys, monkeypatch, ["book", "--project", "ledger"])
    assert out.splitlines()[:2] == ["ledger · book: 1 of 4 studied", "  1. A  studied · checked 2026-12-01"]
    assert "  4. d  AI draft ✎" in out.splitlines()


def test_book_command_text_without_a_next_chapter(home, capsys, monkeypatch):
    make_book(home, capsys, monkeypatch)
    run(capsys, monkeypatch, ["set", "ledger/b", "requires=ledger/c"])
    run(capsys, monkeypatch, ["set", "ledger/c", "requires=ledger/b"])
    _, out, _ = run(capsys, monkeypatch, ["book", "--project", "ledger"])
    assert out.splitlines()[-1] == "next: none, some chapters require each other: run workbook doctor"
    for chapter_id in ("b", "c"):
        run(capsys, monkeypatch, ["set", f"ledger/{chapter_id}", "origin="])
    _, out, _ = run(capsys, monkeypatch, ["book", "--project", "ledger"])
    assert out.splitlines()[0] == "ledger · book: 3 of 3 studied"
    assert out.splitlines()[-1] == "next: none, every chapter is studied"


def test_book_command_json(home, capsys, monkeypatch):
    make_book(home, capsys, monkeypatch)
    code, out, _ = run(capsys, monkeypatch, ["book", "--project", "ledger", "--json"])
    assert code == 0
    data = json.loads(out)
    assert set(data) == {"project", "total", "studied", "next", "chapters"}
    assert (data["project"], data["total"], data["studied"], data["next"]) == ("ledger", 3, 1, "ledger/c")
    assert set(data["chapters"][0]) == {
        "id", "title", "number", "order", "state", "goal", "requires", "waiting_on", "in_cycle", "superseded_by",
        "checked",
    }
    second = data["chapters"][1]
    assert (second["id"], second["number"], second["order"], second["state"]) == ("ledger/b", 2, 2, "ai_draft")
    assert (second["requires"], second["waiting_on"]) == (["ledger/c"], ["ledger/c"])
    assert data["chapters"][0]["state"] == "studied"
    assert [item["in_cycle"] for item in data["chapters"]] == [False, False, False]


def test_book_command_no_book(home, capsys, monkeypatch):
    new_concept(capsys, monkeypatch)
    code, out, _ = run(capsys, monkeypatch, ["book", "--project", "ledger"])
    assert (code, out) == (0, "ledger has no book yet: ask /learn to build one\n")
    code, out, _ = run(capsys, monkeypatch, ["book", "--project", "ledger", "--json"])
    assert code == 0
    data = json.loads(out)
    assert data["chapters"] == [] and data["next"] is None and data["total"] == 0
    code, out, _ = run(capsys, monkeypatch, ["book", "--project", "nowhere"])
    assert code == 0 and "has no book yet" in out


def test_book_requires_a_project(home, capsys, monkeypatch):
    with pytest.raises(SystemExit) as stopped:
        main(["book"])
    assert stopped.value.code == 2


def test_search_shows_the_chapter_number(home, capsys, monkeypatch):
    make_book(home, capsys, monkeypatch)
    new_concept(capsys, monkeypatch)
    _, out, _ = run(capsys, monkeypatch, ["search", "--kind", "chapter"])
    lines = {line for line in out.splitlines() if not line.startswith(" ")}
    assert lines == {"ledger/a  1. A", "ledger/b  2. B", "ledger/c  3. C"}
    _, out, _ = run(capsys, monkeypatch, ["search", "--json"])
    chapters = {hit["id"]: hit["chapter"] for hit in json.loads(out)["results"]}
    assert chapters == {"ledger/a": 1, "ledger/b": 2, "ledger/c": 3, "ledger/r-and-d": None}
    _, out, _ = run(capsys, monkeypatch, ["search", "R&D"])
    assert out.splitlines()[0].startswith("ledger/r-and-d  R&D")
    run(capsys, monkeypatch, ["set", "ledger/c", "retired=2026-12-09"])
    _, out, _ = run(capsys, monkeypatch, ["search", "--kind", "chapter", "--json"])
    chapters = {hit["id"]: hit["chapter"] for hit in json.loads(out)["results"]}
    assert chapters == {"ledger/a": 1, "ledger/b": 2, "ledger/c": None}


def test_book_command_cycle_with_nothing_waiting(home, capsys, monkeypatch):
    make_book(home, capsys, monkeypatch)
    run(capsys, monkeypatch, ["set", "ledger/b", "requires=ledger/c"])
    run(capsys, monkeypatch, ["set", "ledger/c", "requires=ledger/b"])
    run(capsys, monkeypatch, ["set", "ledger/b", "origin="])
    _, out, _ = run(capsys, monkeypatch, ["book", "--project", "ledger"])
    assert out.splitlines()[-1] == "next: none, some chapters require each other: run workbook doctor"
    _, out, _ = run(capsys, monkeypatch, ["book", "--project", "ledger", "--json"])
    data = json.loads(out)
    assert data["next"] is None
    assert {item["id"]: item["in_cycle"] for item in data["chapters"]} == {
        "ledger/a": False, "ledger/b": True, "ledger/c": True,
    }
    assert [item["waiting_on"] for item in data["chapters"] if item["id"] == "ledger/c"] == [[]]


def test_book_command_every_chapter_retired(home, capsys, monkeypatch):
    make_book(home, capsys, monkeypatch)
    for chapter_id in ("a", "b", "c"):
        run(capsys, monkeypatch, ["set", f"ledger/{chapter_id}", "retired=2026-12-09"])
    _, out, _ = run(capsys, monkeypatch, ["book", "--project", "ledger"])
    assert out.splitlines()[0] == "ledger · book: 0 of 0 studied"
    assert out.splitlines()[-1] == "next: none, every chapter is retired"
