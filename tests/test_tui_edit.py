import os

from conftest import read, write
from textual.app import App
from textual.widgets import Input, Tree

from workbook.store import Workbook
from workbook.tui.app import WorkbookApp

LONG = "---\ntitle: Long\nkind: concept\n---\n## Summary\n\n" + "".join(f"line {n}\n\n" for n in range(80))
SHORT = "---\ntitle: Short\nkind: concept\n---\n## Summary\n\nfirst\nsecond\n"
HEADER, BODY = SHORT[: SHORT.index("## ")], SHORT[SHORT.index("## ") :]


def at_body(text: str) -> str:
    """SHORT with text typed where the editor opens: the first line of the body, under the header."""
    return HEADER + text + BODY


def find(tree: Tree, note_id: str):
    stack = [tree.root]
    while stack:
        node = stack.pop()
        if node.data is not None and node.data.note_id == note_id:
            return node
        stack.extend(node.children)
    raise AssertionError(note_id)


async def open_reading(pilot, app: WorkbookApp, note_id: str) -> None:
    tree = app.query_one(Tree)
    node = find(tree, note_id)
    node.parent.expand()
    await pilot.pause()
    tree.move_cursor(node)
    tree.focus()
    await pilot.pause()
    await pilot.press("enter")
    await pilot.pause()


async def command(pilot, text: str) -> None:
    await pilot.press("colon")
    await pilot.pause()
    for char in text:
        await pilot.press(char)
    await pilot.press("enter")
    await pilot.pause()


async def test_enter_reads_scrolls_and_escape_goes_back(root):
    write(root, "ledger/rm/l.md", LONG)
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await open_reading(pilot, app, "ledger/l")
        view = app.query_one("#side")
        assert app.focused is view and app.mode == "read"
        assert "READING" in app.status_text
        await pilot.press("j", "j", "j")
        await pilot.pause()
        assert view.scroll_y > 0
        await pilot.press("G")
        await pilot.pause()
        assert view.scroll_y == view.max_scroll_y
        await pilot.press("g")
        await pilot.pause()
        assert view.scroll_y == 0
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.focused, Tree) and app.mode == "tree"


async def test_insert_type_save_and_quit(root):
    path = write(root, "ledger/rm/c.md", SHORT)
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await open_reading(pilot, app, "ledger/c")
        await pilot.press("i")
        await pilot.pause()
        assert app.mode == "insert" and "INSERT" in app.status_text
        await pilot.press("q", "t", "slash", "n")
        await pilot.pause()
        assert app.is_running and app.mode == "insert"
        await pilot.press("escape")
        await pilot.pause()
        assert app.mode == "normal" and "[+]" in app.status_text
        await command(pilot, "w")
        assert read(path) == at_body("qt/n")
        assert "[+]" not in app.status_text
        await command(pilot, "q")
        assert app.mode == "read"
        assert app.query_one("#side").display and not app.query_one("#editor").display


async def test_quit_with_changes_is_refused_and_q_bang_discards(root):
    path = write(root, "ledger/rm/c.md", SHORT)
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await open_reading(pilot, app, "ledger/c")
        await pilot.press("i", "x", "escape")
        await command(pilot, "q")
        assert app.mode == "normal"
        assert "unsaved" in app.last_message
        await command(pilot, "q!")
        assert app.mode == "read"
        assert read(path) == SHORT


async def test_wq_saves_and_leaves(root):
    path = write(root, "ledger/rm/c.md", SHORT)
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await open_reading(pilot, app, "ledger/c")
        await pilot.press("i", "z", "escape")
        await command(pilot, "wq")
        assert app.mode == "read"
        assert read(path) == at_body("z")


async def test_write_refused_when_the_file_changed_on_disk(root):
    path = write(root, "ledger/rm/c.md", SHORT)
    app = WorkbookApp(Workbook(root), poll_seconds=3600)
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await open_reading(pilot, app, "ledger/c")
        await pilot.press("i", "z", "escape")
        external = SHORT + "\n## Added by /learn\n\nx\n"
        write(root, "ledger/rm/c.md", external)
        stat = path.stat()
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
        await command(pilot, "w")
        assert read(path) == external
        assert "changed on disk" in app.last_message
        await command(pilot, "w!")
        assert read(path) == at_body("z")


async def test_cannot_edit_a_note_that_is_not_utf8(root):
    path = root / "ledger" / "rm" / "latin.md"
    path.parent.mkdir(parents=True)
    path.write_bytes("---\ntitle: Café\n---\nx\n".encode("latin-1"))
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await open_reading(pilot, app, "ledger/latin")
        await pilot.press("i")
        await pilot.pause()
        assert app.mode == "read"
        assert "UTF-8" in app.last_message


async def test_escape_in_command_line_cancels_without_touching_the_filter(root):
    write(root, "ledger/rm/c.md", SHORT.replace("kind: concept", "kind: concept\ntags: [x]"))
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        app.set_tag_filter("x")
        await pilot.pause()
        await open_reading(pilot, app, "ledger/c")
        await pilot.press("i", "escape", "colon")
        await pilot.pause()
        assert isinstance(app.focused, Input) and app.focused.value == ":"
        await pilot.press("escape")
        await pilot.pause()
        assert app.mode == "normal" and app.tag_filter == "x"


class EditorApp(App):
    def compose(self):
        from workbook.tui.editor import VimEditor

        yield VimEditor("one\ntwo\nsix", id="editor")


async def test_normal_mode_keys():
    from workbook.tui.editor import VimEditor

    app = EditorApp()
    async with app.run_test() as pilot:
        editor = app.query_one(VimEditor)
        editor.focus()
        editor.set_mode("normal")
        await pilot.press("j", "d", "d")
        assert editor.text == "one\nsix"
        await pilot.press("u")
        assert editor.text == "one\ntwo\nsix"
        await pilot.press("g", "g", "x")
        assert editor.text == "ne\ntwo\nsix"
        await pilot.press("G", "dollar_sign")
        assert editor.cursor_location == (2, 3)
        await pilot.press("o", "q", "escape")
        assert editor.text == "ne\ntwo\nsix\nq" and editor.mode == "normal"
        await pilot.press("k", "0", "a", "Z", "escape")
        assert editor.text == "ne\ntwo\nsZix\nq"
        await pilot.press("w", "b", "h", "l")
        assert editor.mode == "normal"


async def test_tree_cannot_switch_the_note_while_editing(root):
    write(root, "ledger/rm/c.md", SHORT)
    write(root, "ledger/rm/d.md", SHORT.replace("Short", "Other"))
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await open_reading(pilot, app, "ledger/c")
        await pilot.press("i", "z")
        tree = app.query_one(Tree)
        tree.move_cursor(find(tree, "ledger/d"))
        tree.focus()
        await pilot.pause()
        assert app.current_id == "ledger/c"
        await pilot.press("enter")
        await pilot.pause()
        assert app.current_id == "ledger/c" and app.mode == "insert"
        assert "you are editing" in app.last_message


async def test_status_follows_focus(root):
    write(root, "ledger/rm/c.md", SHORT)
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await open_reading(pilot, app, "ledger/c")
        assert app.mode == "read"
        app.query_one(Tree).focus()
        await pilot.pause()
        assert app.mode == "tree" and "TREE" in app.status_text


async def test_command_line_keeps_the_colon_while_typing(root):
    write(root, "ledger/rm/c.md", SHORT)
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await open_reading(pilot, app, "ledger/c")
        await pilot.press("i", "escape", "colon", "w")
        await pilot.pause()
        assert app.focused.value == ":w"


async def test_quitting_the_app_with_unsaved_changes_is_refused(root):
    write(root, "ledger/rm/c.md", SHORT)
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await open_reading(pilot, app, "ledger/c")
        await pilot.press("i", "z", "ctrl+q")
        await pilot.pause()
        assert app.is_running
        assert "unsaved" in app.last_message


async def test_saving_starts_a_sync(root, monkeypatch):
    spawned = []
    monkeypatch.setattr("workbook.tui.app.sync_enabled", lambda path: True)
    monkeypatch.setattr("workbook.tui.app.spawn_background_sync", lambda path: spawned.append(path) or True)
    write(root, "ledger/rm/c.md", SHORT)
    app = WorkbookApp(Workbook(root), poll_seconds=3600)
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        before = len(spawned)
        await open_reading(pilot, app, "ledger/c")
        await pilot.press("i", "z", "escape")
        await command(pilot, "w")
        assert len(spawned) == before + 1
