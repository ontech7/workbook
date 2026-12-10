import json
import os
import subprocess
import sys

from conftest import read, write
from textual.widgets import Tree

from workbook.cli import main
from workbook.store import Workbook
from workbook.tui.app import WorkbookApp

NOTE = "---\ntitle: Dunning\nkind: concept\ntags: [billing]\n---\n## Summary\n\nInitial text\n"


def find_node(tree: Tree, note_id: str):
    stack = [tree.root]
    while stack:
        node = stack.pop()
        entry = node.data
        if entry is not None and entry.note_id == note_id:
            return node
        stack.extend(node.children)
    raise AssertionError(f"node {note_id} not found")


async def open_note(pilot, app: WorkbookApp, note_id: str) -> None:
    tree = app.query_one(Tree)
    node = find_node(tree, note_id)
    node.parent.expand()
    await pilot.pause()
    tree.move_cursor(node)
    await pilot.pause()


async def test_tree_shows_projects(root):
    write(root, "ledger/invoicing/dunning.md", NOTE)
    write(root, "atlas/badge/b.md", "---\ntitle: Badge\n---\n")
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await pilot.pause()
        top = [str(node.label) for node in app.query_one(Tree).root.children]
        assert top == ["★ Bookmarks (0)", "atlas", "ledger"]


async def test_selecting_note_shows_header_and_body(root):
    write(root, "ledger/invoicing/dunning.md", NOTE)
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await open_note(pilot, app, "ledger/dunning")
        assert app.current_id == "ledger/dunning"
        assert app.header_text.splitlines()[0] == "Dunning"
        assert "tag: billing" in app.header_text
        assert "Initial text" in app.shown_body


async def test_external_change_refreshes(root):
    path = write(root, "ledger/invoicing/dunning.md", NOTE)
    app = WorkbookApp(Workbook(root), poll_seconds=0.1)
    async with app.run_test() as pilot:
        await open_note(pilot, app, "ledger/dunning")
        write(root, "ledger/invoicing/dunning.md", NOTE.replace("Initial text", "Changed text"))
        os.utime(path, ns=(10**18, 10**18))
        write(root, "ledger/invoicing/overdue.md", "---\ntitle: Overdue\n---\n")
        await pilot.pause(0.4)
        assert "Changed text" in app.shown_body
        assert app.current_id == "ledger/dunning"
        invoicing = app.query_one(Tree).root.children[1].children[0]
        assert [str(child.label) for child in invoicing.children] == ["Dunning", "Overdue"]


def test_no_args_runs_app(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setenv("WORKBOOK_HOME", str(tmp_path))
    monkeypatch.setattr(WorkbookApp, "run", lambda self, *args, **kwargs: calls.append(self.wb.root))
    assert main([]) == 0
    assert calls == [tmp_path]


def test_commands_do_not_import_textual(tmp_path):
    code = (
        "import sys; from workbook.cli import main; "
        "main(['search', 'x', '--json']); print('textual' in sys.modules)"
    )
    env = {**os.environ, "WORKBOOK_HOME": str(tmp_path)}
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=True)
    lines = result.stdout.strip().splitlines()
    assert lines[-1] == "False"
    json.loads("\n".join(lines[:-1]))


TASK = (
    "---\ntitle: Card\nkind: task\nartifact: https://claude.ai/artifact/x\n"
    "concepts: [ledger/dunning]\n---\n## Goal\n\nUnderstand\n"
)


async def test_search_screen_opens_result(root):
    from textual.widgets import Input

    from workbook.tui.screens import SearchScreen

    write(root, "ledger/invoicing/dunning.md", NOTE)
    write(root, "atlas/badge/b.md", "---\ntitle: Badge\n---\nOther\n")
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("slash")
        assert isinstance(app.screen, SearchScreen)
        app.screen.query_one(Input).value = "dunning"
        await pilot.pause()
        from textual.widgets import OptionList

        first = app.screen.query_one(OptionList).get_option_at_index(0)
        assert "Initial text" in str(first.prompt)
        await pilot.press("enter")
        await pilot.pause()
        assert not isinstance(app.screen, SearchScreen)
        assert app.current_id == "ledger/dunning"
        assert "Initial text" in app.shown_body


async def test_typing_q_in_search_does_not_quit(root):
    from textual.widgets import Input

    write(root, "ledger/invoicing/dunning.md", NOTE)
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("slash", "q")
        await pilot.pause()
        assert app.is_running
        assert app.screen.query_one(Input).value == "q"


async def test_open_single_url_calls_browser(root, monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda url, *args, **kwargs: opened.append(url))
    write(root, "ledger/tasks/t.md", "---\ntitle: Card\nkind: task\nartifact: https://claude.ai/artifact/x\n---\n")
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await open_note(pilot, app, "ledger/t")
        await pilot.press("o")
        await pilot.pause()
        assert opened == ["https://claude.ai/artifact/x"]


async def test_open_mixed_shows_picker(root, monkeypatch):
    from textual.widgets import OptionList

    from workbook.tui.screens import LinkPickerScreen

    opened = []
    monkeypatch.setattr("webbrowser.open", lambda url, *args, **kwargs: opened.append(url))
    write(root, "ledger/invoicing/dunning.md", NOTE)
    write(root, "ledger/tasks/t.md", TASK)
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await open_note(pilot, app, "ledger/t")
        await pilot.press("o")
        await pilot.pause()
        assert isinstance(app.screen, LinkPickerScreen)
        assert app.screen.query_one(OptionList).option_count == 2
        await pilot.press("down", "enter")
        await pilot.pause()
        assert app.current_id == "ledger/dunning"
        assert opened == []


async def test_help_screen_shows_guide(root):
    from workbook.guide import HELP_TEXT
    from workbook.tui.screens import HelpScreen

    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("question_mark")
        await pilot.pause()
        assert isinstance(app.screen, HelpScreen)
        assert app.screen.text == HELP_TEXT
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, HelpScreen)


def bookmark_label(app: WorkbookApp) -> str:
    return str(app.query_one(Tree).root.children[0].label)


async def test_bookmark_toggles_file_and_tree(root):
    path = write(root, "ledger/invoicing/dunning.md", NOTE)
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await open_note(pilot, app, "ledger/dunning")
        await pilot.press("b")
        await pilot.pause()
        assert "bookmark: true" in path.read_text(encoding="utf-8")
        assert bookmark_label(app) == "★ Bookmarks (1)"
        assert app.current_id == "ledger/dunning"
        await pilot.press("b")
        await pilot.pause()
        assert "bookmark: false" in path.read_text(encoding="utf-8")
        assert bookmark_label(app) == "★ Bookmarks (0)"


async def test_bookmark_on_broken_header_notifies_and_keeps_file(root):
    text = "---\ntitle: [open\n---\nbody\n"
    path = write(root, "ledger/invoicing/broken.md", text)
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await open_note(pilot, app, "ledger/broken")
        await pilot.press("b")
        await pilot.pause()
        assert path.read_text(encoding="utf-8") == text
        assert "header" in app.last_message


async def test_edit_runs_editor_and_reloads(root, monkeypatch):
    path = write(root, "ledger/invoicing/dunning.md", NOTE)
    calls = []

    def fake_run(command, *args, **kwargs):
        calls.append(command)
        write(root, "ledger/invoicing/dunning.md", NOTE.replace("Initial text", "Written in the editor"))

    monkeypatch.setenv("EDITOR", "fake-editor --wait")
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.setattr("subprocess.run", fake_run)
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await open_note(pilot, app, "ledger/dunning")
        await pilot.press("e")
        await pilot.pause()
        assert calls == [["fake-editor", "--wait", str(path)]]
        assert "Written in the editor" in app.shown_body


async def test_new_concept_prefills_topic_from_selection(root, monkeypatch):
    from textual.widgets import Input

    from workbook.tui.screens import NewNoteScreen

    write(root, "ledger/invoicing/dunning.md", NOTE)
    calls = []
    monkeypatch.setenv("EDITOR", "fake-editor")
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.setattr("subprocess.run", lambda command, *args, **kwargs: calls.append(command))
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one(Tree)
        invoicing = tree.root.children[1].children[0]
        tree.move_cursor(invoicing)
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        assert isinstance(app.screen, NewNoteScreen)
        assert app.screen.query_one("#topic", Input).value == "invoicing"
        app.screen.query_one("#title", Input).value = "Reminders"
        app.screen.query_one("#title", Input).focus()
        await pilot.press("enter")
        await pilot.pause()
        created = root / "ledger" / "invoicing" / "reminders.md"
        assert created.is_file()
        assert calls == [["fake-editor", str(created)]]
        assert app.current_id == "ledger/reminders"


async def test_new_task_from_tasks_group(root, monkeypatch):
    from textual.widgets import Input, Select

    write(root, "ledger/tasks/2026-12-01-old.md", "---\ntitle: Old\nkind: task\n---\n")
    monkeypatch.setattr("subprocess.run", lambda *args, **kwargs: None)
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one(Tree)
        tasks = tree.root.children[1].children[0]
        tree.move_cursor(tasks)
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        assert app.screen.query_one(Select).value == "task"
        assert app.screen.query_one("#topic", Input).disabled
        app.screen.query_one("#title", Input).value = "New task"
        app.screen.query_one("#title", Input).focus()
        await pilot.press("enter")
        await pilot.pause()
        assert any(path.name.endswith("-new-task.md") for path in (root / "ledger" / "tasks").iterdir())


def test_editor_command_order(monkeypatch):
    from workbook.tui.app import editor_command

    monkeypatch.setenv("VISUAL", "code --wait")
    monkeypatch.setenv("EDITOR", "nano")
    assert editor_command() == ["code", "--wait"]
    monkeypatch.delenv("VISUAL")
    assert editor_command() == ["nano"]
    monkeypatch.delenv("EDITOR")
    assert editor_command() == ["vi"]


async def test_failed_note_clears_selection(root):
    alfa = write(root, "ledger/invoicing/alfa.md", "---\ntitle: Alfa\n---\n")
    write(root, "ledger/invoicing/dup.md", "---\ntitle: Dup\n---\n")
    write(root, "ledger/altro/dup.md", "---\ntitle: Dup due\n---\n")
    before = alfa.read_text(encoding="utf-8")
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await open_note(pilot, app, "ledger/alfa")
        await open_note(pilot, app, "ledger/dup")
        assert app.current_id is None
        await pilot.press("b")
        await pilot.pause()
        assert alfa.read_text(encoding="utf-8") == before


async def test_missing_editor_does_not_crash(root, monkeypatch):
    write(root, "ledger/invoicing/dunning.md", NOTE)
    monkeypatch.setenv("EDITOR", "missing-editor-xyz")
    monkeypatch.delenv("VISUAL", raising=False)
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await open_note(pilot, app, "ledger/dunning")
        await pilot.press("e")
        await pilot.pause()
        assert app.is_running
        assert "editor" in app.last_message.lower()


async def test_new_piece_from_a_piece_note(root, monkeypatch):
    from textual.widgets import Input, Select

    write(root, "ledger/rm/p.md", "---\ntitle: Selector\nkind: piece\n---\n## What it does\n\nx\n")
    monkeypatch.setattr("subprocess.run", lambda *args, **kwargs: None)
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await pilot.pause()
        await open_note(pilot, app, "ledger/p")
        await pilot.press("n")
        await pilot.pause()
        assert app.screen.query_one(Select).value == "piece"
        topic = app.screen.query_one("#topic", Input)
        assert not topic.disabled and topic.value == "rm"
        app.screen.query_one("#title", Input).value = "Selector two"
        app.screen.query_one("#title", Input).focus()
        await pilot.press("enter")
        await pilot.pause()
        created = root / "ledger" / "rm" / "selector-two.md"
        assert created.is_file()
        assert Workbook(root).get("ledger/selector-two").meta["kind"] == "piece"


async def test_tag_filter_narrows_the_tree_and_t_clears_it(root):
    from textual.widgets import OptionList, Static

    from workbook.tui.screens import TagPickerScreen

    write(root, "ledger/rm/a.md", "---\ntitle: Alfa\ntags: [export]\n---\n")
    write(root, "ledger/rm/b.md", "---\ntitle: Beta\ntags: [ux]\n---\n")
    write(root, "atlas/x/d.md", "---\ntitle: Delta\ntags: [ux]\n---\n")
    app = WorkbookApp(Workbook(root))
    async with app.run_test() as pilot:
        await pilot.pause()
        await pilot.press("t")
        await pilot.pause()
        assert isinstance(app.screen, TagPickerScreen)
        options = app.screen.query_one(OptionList)
        assert [str(options.get_option_at_index(i).prompt) for i in range(options.option_count)] == ["ux (2)", "export (1)"]
        options.highlighted = 1
        await pilot.press("enter")
        await pilot.pause()
        top = [str(node.label) for node in app.query_one(Tree).root.children]
        assert top == ["★ Bookmarks (0)", "ledger"]
        ledger = app.query_one(Tree).root.children[1]
        assert ledger.is_expanded and all(child.is_expanded for child in ledger.children)
        banner = app.query_one("#filter", Static)
        assert banner.display and "export" in str(banner.render())
        await pilot.press("t")
        await pilot.pause()
        top = [str(node.label) for node in app.query_one(Tree).root.children]
        assert top == ["★ Bookmarks (0)", "atlas", "ledger"]
        assert not app.query_one("#filter", Static).display


async def test_project_node_shows_the_overview_and_piece_status(root):
    write(root, "ledger/rm/a.md", "---\ntitle: Alfa\nkind: concept\nunderstanding: base\n---\n")
    write(root, "ledger/tasks/2026-12-01-l.md", "---\ntitle: Ongoing task\nkind: task\nstatus: learning\n---\n")
    write(root, "ledger/rm/p.md", "---\ntitle: Selector\nkind: piece\nfiles: [a.ts]\n---\n")
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        tree = app.query_one(Tree)
        ledger = next(node for node in tree.root.children if str(node.label) == "ledger")
        tree.move_cursor(ledger)
        await pilot.pause()
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert app.current_id is None
        assert "Ongoing task" in app.shown_body and "Notes to review: 2" in app.shown_body
        assert "project folder" in app.shown_body


async def test_review_screen_asks_reveals_and_records(root):
    from workbook.tui.screens import ReviewScreen

    path = write(root, "ledger/rm/a.md", "---\ntitle: Alfa\nkind: concept\nunderstanding: base\nreview_step: 3\n---\n## Questions and answers\n\n- **Q:** Why? · **A:** Because · ✅ Holds.\n")
    write(root, "ledger/rm/b.md", "---\ntitle: Beta\nkind: concept\nunderstanding: solid\n---\n")
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await pilot.press("r")
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, ReviewScreen)
        assert "Why?" in screen.shown and "Because" not in screen.shown
        await pilot.press("space")
        await pilot.pause()
        assert "Because" in screen.shown and "Holds" in screen.shown
        await pilot.press("s")
        await pilot.pause()
        assert "solid" in screen.shown
        await pilot.press("s")
        await pilot.pause()
        meta = Workbook(root).get("ledger/a").meta
        assert meta["understanding"] == "solid" and meta["review_step"] == 4
        assert "1 of 1" in screen.shown or "finished" in screen.shown
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, ReviewScreen)
    assert path.exists()


async def test_deepen_copies_learn_with_the_note_id(root, monkeypatch):
    write(root, "ledger/rm/dunning.md", NOTE)
    write(root, "ledger/tasks/2026-12-01-t.md", "---\ntitle: Task\nkind: task\n---\n")
    copied = []
    monkeypatch.setattr("workbook.tui.app.copy_to_clipboard", lambda text: copied.append(text) or True)
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await open_note(pilot, app, "ledger/dunning")
        await pilot.press("a")
        await pilot.pause()
        assert copied == ["/learn ledger/dunning"]
        assert "/learn ledger/dunning" in app.last_message
        await open_note(pilot, app, "ledger/2026-12-01-t")
        await pilot.press("a")
        await pilot.pause()
        assert copied[-1] == "/learn ledger/2026-12-01-t"


def test_editor_command_per_system(monkeypatch):
    from workbook.tui import app as app_module

    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.delenv("EDITOR", raising=False)
    monkeypatch.setattr(app_module, "_is_windows", lambda: False)
    assert app_module.editor_command() == ["vi"]
    monkeypatch.setattr(app_module, "_is_windows", lambda: True)
    assert app_module.editor_command() == ["notepad"]
    monkeypatch.setenv("EDITOR", r'"C:\Program Files\Notepad++\notepad++.exe" -multiInst')
    assert app_module.editor_command() == [r"C:\Program Files\Notepad++\notepad++.exe", "-multiInst"]
    monkeypatch.setattr(app_module, "_is_windows", lambda: False)
    monkeypatch.setenv("EDITOR", "code --wait")
    assert app_module.editor_command() == ["code", "--wait"]


async def test_sync_status_in_the_status_bar(root, monkeypatch):
    from datetime import datetime

    from textual.widgets import Static

    from workbook.sync import SyncStatus, save_status

    spawned = []
    monkeypatch.setattr("workbook.tui.app.sync_enabled", lambda path: True)
    monkeypatch.setattr("workbook.tui.app.spawn_background_sync", lambda path: spawned.append(path) or True)
    monkeypatch.setattr("workbook.tui.app.has_local_changes", lambda path: True)
    save_status(SyncStatus(state="ok", last_ok=datetime(2026, 12, 4, 18, 42).isoformat()))
    write(root, "ledger/rm/a.md", NOTE)
    app = WorkbookApp(Workbook(root), poll_seconds=3600)
    said = []
    async with app.run_test(size=(120, 30)) as pilot:
        app.say = lambda message, severity="information": said.append((message, severity))
        await pilot.pause()
        assert spawned == [root]
        assert app.sync_text == "✓ synced at 18:42"
        assert "synced" in str(app.query_one("#sync", Static).render())
        save_status(SyncStatus(state="offline", pending=2))
        app.refresh_sync()
        app.refresh_sync()
        assert app.sync_text == "○ offline: 2 changes to send"
        assert [severity for _, severity in said] == ["warning"]
        app.retry_sync()
        assert len(spawned) == 2
        save_status(SyncStatus(state="ok", last_ok=datetime.now().isoformat()))
        app.refresh_sync()
        assert said[-1][1] == "information" and "again" in said[-1][0].lower()
        save_status(SyncStatus(state="conflict", files=["ledger/rm/a.md"]))
        app.refresh_sync()
        assert said[-1][1] == "error" and "ledger/rm/a.md" in said[-1][0]
        app.retry_sync()
        assert len(spawned) == 2
        app.refresh_from_disk()
        assert len(spawned) == 3
        await pilot.press("q")
        await pilot.pause()
    assert len(spawned) == 4


async def test_no_sync_text_when_the_notebook_is_not_linked(root):
    write(root, "ledger/rm/a.md", NOTE)
    app = WorkbookApp(Workbook(root), poll_seconds=3600)
    async with app.run_test(size=(120, 30)) as pilot:
        await pilot.pause()
        assert app.sync_text == ""


async def test_a_change_on_disk_or_a_review_starts_a_sync(root, monkeypatch):
    spawned = []
    monkeypatch.setattr("workbook.tui.app.sync_enabled", lambda path: True)
    monkeypatch.setattr("workbook.tui.app.spawn_background_sync", lambda path: spawned.append(path) or True)
    monkeypatch.setattr("workbook.tui.app.has_local_changes", lambda path: True)
    path = write(root, "ledger/rm/a.md", "---\ntitle: Alfa\nkind: concept\nunderstanding: base\n---\n## Summary\n\nx\n")
    app = WorkbookApp(Workbook(root), poll_seconds=3600)
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        start = len(spawned)
        write(root, "ledger/rm/a.md", read(path) + "\nmore\n")
        os.utime(path, ns=(path.stat().st_mtime_ns + 10**9,) * 2)
        app.check_for_changes()
        assert len(spawned) == start + 1
        await pilot.press("r")
        await pilot.pause()
        await pilot.press("space", "s")
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()
        assert len(spawned) == start + 2


async def test_sync_toasts_only_on_settled_changes(root, monkeypatch):
    from workbook.sync import SyncStatus, save_status

    spawned = []
    monkeypatch.setattr("workbook.tui.app.sync_enabled", lambda path: True)
    monkeypatch.setattr("workbook.tui.app.spawn_background_sync", lambda path: spawned.append(path) or True)
    save_status(SyncStatus(state="offline", pending=1))
    app = WorkbookApp(Workbook(root), poll_seconds=3600)
    said = []
    async with app.run_test(size=(120, 30)) as pilot:
        app.say = lambda message, severity="information": said.append((message, severity))
        await pilot.pause()
        for state in ("syncing", "offline", "syncing", "offline"):
            save_status(SyncStatus(state=state, pending=1))
            app.refresh_sync()
        assert [s for _, s in said if s == "warning"] == []
        save_status(SyncStatus(state="syncing"))
        app.refresh_sync()
        save_status(SyncStatus(state="ok"))
        app.refresh_sync()
        assert "again" in said[-1][0].lower()
        save_status(SyncStatus(state="failed", message="x"))
        app.refresh_sync()
        before = len(spawned)
        app.retry_sync()
        assert len(spawned) == before + 1


async def test_review_solid_keeps_updated(root):
    write(root, "ledger/rm/a.md", "---\ntitle: Alfa\nkind: concept\nunderstanding: base\nreview_step: 3\nupdated: 2026-11-01\n---\n## Questions and answers\n\n- **Q:** Why? · **A:** Because\n")
    app = WorkbookApp(Workbook(root), poll_seconds=3600)
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await pilot.press("r")
        await pilot.pause()
        await pilot.press("space", "s")
        await pilot.pause()
        await pilot.press("s")
        await pilot.pause()
    meta = Workbook(root).get("ledger/a").meta
    assert meta["understanding"] == "solid" and str(meta["updated"]) == "2026-11-01"


def test_windows_editor_resolves_cmd_shims(monkeypatch):
    from workbook.tui import app as app_module

    monkeypatch.setattr(app_module, "_is_windows", lambda: True)
    monkeypatch.setenv("EDITOR", "code --wait")
    monkeypatch.setattr(app_module.shutil, "which", lambda name: r"C:\bin\code.cmd" if name == "code" else None)
    assert app_module.editor_command() == [r"C:\bin\code.cmd", "--wait"]


CHAPTER = "---\ntitle: Roles\nkind: chapter\norder: 1\norigin: ai\ngoal: Know who sees what\n---\n## Scope\n\nWho sees what.\n"


def book_node(app: WorkbookApp):
    ledger = next(node for node in app.query_one(Tree).root.children if str(node.label) == "ledger")
    return ledger.children[0]


async def test_new_note_on_book(root, monkeypatch):
    from workbook.tui.screens import NewNoteScreen

    write(root, "ledger/book/roles.md", CHAPTER)
    monkeypatch.setattr("subprocess.run", lambda *args, **kwargs: None)
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        tree = app.query_one(Tree)
        book = book_node(app)
        assert str(book.label) == "book (0/1)"
        tree.move_cursor(book)
        await pilot.pause()
        await pilot.press("n")
        await pilot.pause()
        assert not isinstance(app.screen, NewNoteScreen)
        assert app.last_message == "Chapters are written by /learn: ask it to build or update the book"
        app.last_message = ""
        await open_note(pilot, app, "ledger/roles")
        await pilot.press("n")
        await pilot.pause()
        assert not isinstance(app.screen, NewNoteScreen)
        assert app.last_message == "Chapters are written by /learn: ask it to build or update the book"
    assert sorted(path.name for path in (root / "ledger" / "book").iterdir()) == ["roles.md"]


async def test_deepen_chapter(root, monkeypatch):
    write(root, "ledger/book/roles.md", CHAPTER)
    copied = []
    monkeypatch.setattr("workbook.tui.app.copy_to_clipboard", lambda text: copied.append(text) or True)
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await open_note(pilot, app, "ledger/roles")
        assert app.header_text.splitlines()[1] == "ledger · chapter 1 · AI draft ✎"
        assert "goal: Know who sees what" in app.header_text
        await pilot.press("a")
        await pilot.pause()
        assert copied == ["/learn ledger/roles"]


async def test_book_stays_expanded_after_rebuild(root):
    write(root, "ledger/book/roles.md", CHAPTER)
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        assert not book_node(app).is_expanded
        book_node(app).expand()
        await pilot.pause()
        app.rebuild()
        await pilot.pause()
        assert book_node(app).is_expanded
        assert [str(child.label) for child in book_node(app).children] == ["1. Roles ✎"]
