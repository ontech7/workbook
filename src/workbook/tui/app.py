import os
import shlex
import shutil
import subprocess
import webbrowser
from datetime import date
from pathlib import Path
from typing import ClassVar

from rich.style import Style
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult, SuspendNotSupported
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.widgets import Footer, Markdown, Static, Tree
from textual.widgets.tree import TreeNode
from textual.worker import get_current_worker

from workbook.book import build_book
from workbook.clipboard import copy as copy_to_clipboard
from workbook.doctor import NO_ROOT
from workbook.freshness import check_piece
from workbook.note import split_front_matter
from workbook.projects import load_roots
from workbook.review import review_session
from workbook.store import Workbook, WorkbookError, note_tags
from workbook.sync import (
    SyncStatus,
    has_local_changes,
    spawn_background_sync,
    status_line,
)
from workbook.sync import is_enabled as sync_enabled
from workbook.sync import load_status as load_sync_status
from workbook.tui.editor import INSERT, NORMAL, CommandLine, NoteView, VimEditor
from workbook.tui.model import (
    BOOKMARKS_KEY,
    LinkTarget,
    ProjectOverview,
    TreeEntry,
    build_tree,
    connections_line,
    header_lines,
    link_targets,
    overview_markdown,
    project_overview,
    snapshot,
    tag_color,
)
from workbook.tui.screens import (
    HelpScreen,
    LinkPickerScreen,
    NewNoteRequest,
    NewNoteScreen,
    ReviewScreen,
    SearchScreen,
    TagPickerScreen,
)
from workbook.write import new_note, set_fields, write_text

SYNC_RETRY_SECONDS = 60.0
CHAPTERS_BY_LEARN = "Chapters are written by /learn: ask it to build or update the book"

PIECE_LABELS = {
    "unchanged": "same as the code",
    "not_merged": "not merged yet",
    "changed": "changed, re-read it",
    "maybe_changed": "maybe changed",
    "unknown": "unknown",
}

MODE_LABELS = {
    "tree": "TREE · Enter opens the note",
    "read": "READING · j/k scroll · space/b page · g/G top and bottom · i edit · esc tree",
    NORMAL: "NORMAL · i type · :w save · :q quit · :wq save and quit · :q! quit without saving",
    INSERT: "INSERT · esc for normal mode",
}


def _all_keys(entries: list[TreeEntry]) -> set[str]:
    keys: set[str] = set()
    for entry in entries:
        if entry.note_id is None:
            keys.add(entry.key)
            keys |= _all_keys(entry.children)
    return keys


def _body_start_row(text: str) -> int:
    """The first line under the header, so typing never lands inside the YAML by accident."""
    header_text, header_yaml, _ = split_front_matter(text)
    return header_text.count("\n") if header_yaml is not None else 0


def _is_windows() -> bool:
    return os.name == "nt"


def editor_command() -> list[str]:
    """$VISUAL or $EDITOR split like a shell would; else notepad on Windows, vi elsewhere."""
    windows = _is_windows()
    value = os.environ.get("VISUAL") or os.environ.get("EDITOR") or ("notepad" if windows else "vi")
    if not windows:
        return shlex.split(value)
    parts = [part[1:-1] if len(part) > 1 and part[0] == part[-1] == '"' else part for part in shlex.split(value, posix=False)]
    resolved = shutil.which(parts[0]) if parts else None
    return [resolved, *parts[1:]] if resolved else parts


class WorkbookApp(App):
    TITLE = "workbook"
    CSS = """
    #left {
        width: 44;
        height: 1fr;
        border-right: solid $panel;
    }
    #tree {
        height: 1fr;
    }
    #filter {
        padding: 0 1;
        background: $accent-muted;
        color: $text-accent;
        display: none;
    }
    #side {
        height: 1fr;
    }
    #right {
        height: 1fr;
    }
    #editor {
        height: 1fr;
        display: none;
    }
    #command {
        display: none;
    }
    #statusbar {
        height: 1;
        background: $panel;
    }
    #status {
        width: 1fr;
        padding: 0 1;
        color: $text-muted;
    }
    #sync {
        width: auto;
        padding: 0 1;
    }
    #header {
        padding: 0 1;
        color: $text-muted;
    }
    #viewer {
        padding: 0 1;
    }
    SearchScreen, HelpScreen, LinkPickerScreen, NewNoteScreen, TagPickerScreen {
        align: center middle;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("slash", "search", "search", key_display="/"),
        Binding("b", "bookmark", "bookmark"),
        Binding("o", "open_link", "open link"),
        Binding("e", "edit", "edit"),
        Binding("n", "new_note", "new note"),
        Binding("t", "tag_filter", "filter by tag"),
        Binding("r", "review", "review"),
        Binding("a", "deepen", "deepen"),
        Binding("escape", "clear_filter", "clear the filter", show=False, key_display="esc"),
        Binding("question_mark", "help", "help", key_display="?"),
        Binding("q", "quit", "quit"),
    ]

    def __init__(self, wb: Workbook, poll_seconds: float = 2.0) -> None:
        super().__init__()
        self.wb = wb
        self.poll_seconds = poll_seconds
        self.current_id: str | None = None
        self.header_text = ""
        self.shown_body = ""
        self._snapshot: dict[str, int] = {}
        self._expanded: set[str] | None = None
        self.last_message = ""
        self.tag_filter: str | None = None
        self.mode = "tree"
        self.status_text = ""
        self.editing_path: Path | None = None
        self.editing_mtime: int | None = None
        self.saved_text = ""
        self.overview: ProjectOverview | None = None
        self.sync_on = sync_enabled(wb.root)
        self.sync_state: SyncStatus | None = None
        self.sync_settled: SyncStatus | None = None
        self.sync_text = ""

    def compose(self) -> ComposeResult:
        with Horizontal():
            with Vertical(id="left"):
                yield Static("", id="filter", markup=False)
                yield Tree("workbook", id="tree")
            with Vertical(id="right"):
                with NoteView(id="side"):
                    yield Static("", id="header", markup=False)
                    yield Markdown("", id="viewer")
                yield VimEditor(id="editor")
                yield CommandLine(placeholder=":", id="command")
        with Horizontal(id="statusbar"):
            yield Static("", id="status", markup=False)
            yield Static("", id="sync", markup=False)
        yield Footer()

    def on_mount(self) -> None:
        tree = self.query_one(Tree)
        tree.show_root = False
        self.rebuild()
        self.theme_changed_signal.subscribe(self, lambda _theme: self.rebuild())
        self._snapshot = snapshot(self.wb)
        self.set_interval(self.poll_seconds, self.check_for_changes)
        tree.focus()
        self.set_mode("tree")
        if self.sync_on:
            self.refresh_sync()
            spawn_background_sync(self.wb.root)
            self.set_interval(SYNC_RETRY_SECONDS, self.retry_sync)

    def _expanded_keys(self, tree: Tree) -> set[str]:
        keys: set[str] = set()
        stack = list(tree.root.children)
        while stack:
            node = stack.pop()
            entry = node.data
            if entry is not None and node.is_expanded:
                keys.add(entry.key)
            stack.extend(node.children)
        return keys

    def _add(self, parent: TreeNode, entry: TreeEntry, expanded: set[str]) -> None:
        label = Text(entry.label, style=self.rich_style(entry.style))
        if entry.note_id is not None:
            parent.add_leaf(label, data=entry)
            return
        node = parent.add(label, data=entry, expand=entry.key in expanded)
        for child in entry.children:
            self._add(node, child, expanded)

    def rich_style(self, style: str) -> Style:
        """A style written with theme variables ("dim $text-primary") as a Rich style for the tree labels."""
        parts: list[str] = []
        for token in style.split():
            if token == "$text-muted":
                parts.append("dim")
            elif token.startswith("$"):
                value = self.theme_variables.get(token[1:], "")
                if value.startswith("#"):
                    parts.append(value)
            else:
                parts.append(token)
        return Style.parse(" ".join(parts)) if parts else Style()

    def find_node(self, note_id: str) -> TreeNode | None:
        tree = self.query_one(Tree)
        stack = list(reversed(tree.root.children))
        while stack:
            node = stack.pop()
            entry = node.data
            if entry is not None and entry.note_id == note_id and not entry.key.startswith("b:"):
                return node
            stack.extend(reversed(node.children))
        return None

    def rebuild(self) -> None:
        tree = self.query_one(Tree)
        entries = build_tree(self.wb, tag=self.tag_filter)
        if self.tag_filter is not None:
            expanded = _all_keys(entries)
        elif self._expanded is None:
            expanded = {BOOKMARKS_KEY} | {entry.key for entry in entries[1:]}
        else:
            expanded = self._expanded_keys(tree)
        self._expanded = expanded
        tree.clear()
        for entry in entries:
            self._add(tree.root, entry, expanded)
        if self.current_id:
            node = self.find_node(self.current_id)
            if node is not None:
                parent = node.parent
                while parent is not None:
                    parent.expand()
                    parent = parent.parent
                self.call_after_refresh(tree.move_cursor, node)

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self.update_status()

    def update_status(self) -> None:
        text = MODE_LABELS[self.mode]
        if self.mode in (NORMAL, INSERT):
            editor = self.query_one(VimEditor)
            name = self.editing_path.name if self.editing_path else ""
            changed = " [+]" if editor.text != self.saved_text else ""
            text = f"{text} — {name}{changed}"
        self.status_text = text
        self.query_one("#status", Static).update(text)

    def on_tree_node_selected(self, event: Tree.NodeSelected) -> None:
        entry = event.node.data
        if self.editing_path is not None:
            self.say(f"you are editing {self.editing_path.name}: :w to save or :q to quit, then open the other note")
            self.query_one(VimEditor).focus()
            return
        if entry is not None and entry.note_id:
            self.show_note(entry.note_id)
            self.query_one(NoteView).focus()
            self.set_mode("read")

    async def action_quit(self) -> None:
        if self.editing_path is not None and self.query_one(VimEditor).text != self.saved_text:
            self.say("unsaved changes: :w to save them, :q! to discard them, then quit", "warning")
            return
        if self.sync_on:
            spawn_background_sync(self.wb.root)
        await super().action_quit()

    def action_back_to_tree(self) -> None:
        self.query_one(Tree).focus()
        self.set_mode("tree")

    def action_start_edit(self) -> None:
        if not self.current_id:
            return
        try:
            note = self.wb.get(self.current_id)
        except WorkbookError as error:
            self.say(str(error), "error")
            return
        if not note.writable:
            self.say(f"{note.path.name} is not UTF-8: convert it before editing it", "warning")
            return
        with note.path.open(encoding="utf-8", newline="") as handle:
            text = handle.read()
        self.editing_path = note.path
        self.editing_mtime = note.path.stat().st_mtime_ns
        self.saved_text = text
        editor = self.query_one(VimEditor)
        editor.load_text(text)
        editor.move_cursor((_body_start_row(text), 0))
        self.query_one(NoteView).display = False
        editor.display = True
        editor.focus()
        editor.set_mode(INSERT)

    def on_vim_editor_mode_changed(self, event: VimEditor.ModeChanged) -> None:
        if self.editing_path is not None:
            self.set_mode(event.mode)

    def on_text_area_changed(self, event: VimEditor.Changed) -> None:
        if self.mode in (NORMAL, INSERT):
            self.update_status()

    def on_vim_editor_command_requested(self, event: VimEditor.CommandRequested) -> None:
        line = self.query_one(CommandLine)
        line.value = ":"
        line.display = True
        line.focus()
        line.cursor_position = 1

    def _close_command_line(self) -> None:
        line = self.query_one(CommandLine)
        line.display = False
        line.value = ""
        if self.editing_path is not None:
            self.query_one(VimEditor).focus()

    def on_command_line_cancelled(self, event: CommandLine.Cancelled) -> None:
        self._close_command_line()

    def on_input_submitted(self, event: CommandLine.Submitted) -> None:
        if not isinstance(event.input, CommandLine):
            return
        event.stop()
        command = event.value.strip().removeprefix(":").strip()
        self._close_command_line()
        self.run_command(command)

    def run_command(self, command: str) -> None:
        if command in ("w", "w!"):
            self.save_edit(force=command == "w!")
        elif command in ("q", "q!"):
            self.leave_edit(force=command == "q!")
        elif command in ("wq", "x", "wq!"):
            if self.save_edit(force=command == "wq!"):
                self.leave_edit(force=True)
        elif command:
            self.say(f"unknown command: :{command} (use :w, :q, :wq, :q!)", "warning")

    def save_edit(self, force: bool = False) -> bool:
        path = self.editing_path
        if path is None:
            return False
        editor = self.query_one(VimEditor)
        try:
            current = path.stat().st_mtime_ns
        except FileNotFoundError:
            current = None
        if not force and current != self.editing_mtime:
            self.say("the note changed on disk while you were editing it: :w! to overwrite it, :q! to discard your changes", "warning")
            return False
        text = editor.text
        write_text(path, text)
        self.editing_mtime = path.stat().st_mtime_ns
        self.saved_text = text
        self.refresh_from_disk()
        self.rebuild()
        self.update_status()
        self.say(f"saved: {path.name}")
        return True

    def leave_edit(self, force: bool = False) -> None:
        editor = self.query_one(VimEditor)
        if not force and editor.text != self.saved_text:
            self.say("unsaved changes: :w to save them, :q! to quit without saving", "warning")
            return
        self.editing_path = None
        self.editing_mtime = None
        editor.display = False
        view = self.query_one(NoteView)
        view.display = True
        if self.current_id:
            self.show_note(self.current_id)
        view.focus()
        self.set_mode("read")

    def on_descendant_focus(self, event) -> None:
        widget = event.widget
        if isinstance(widget, Tree):
            self.set_mode("tree")
        elif isinstance(widget, NoteView):
            self.set_mode("read")
        elif isinstance(widget, VimEditor) and self.editing_path is not None:
            self.set_mode(widget.mode)

    def on_tree_node_highlighted(self, event: Tree.NodeHighlighted) -> None:
        if self.editing_path is not None:
            return
        entry = event.node.data
        if entry is not None and entry.note_id is None and entry.key.startswith("p:") and entry.project:
            self.show_overview(entry.project)
            return
        if entry is not None and entry.note_id:
            self.show_note(entry.note_id)

    def show_note(self, note_id: str) -> None:
        header = self.query_one("#header", Static)
        viewer = self.query_one("#viewer", Markdown)
        try:
            note = self.wb.get(note_id)
        except WorkbookError as error:
            self.current_id = None
            self.header_text, self.shown_body = f"⚠ {error}", ""
            header.update(Content.styled(self.header_text, "bold"))
        else:
            self.current_id = note_id
            self.overview = None
            chapter = None
            if note.kind == "chapter":
                chapters = build_book(self.wb, note.project).chapters
                chapter = next((item for item in chapters if item.note.id == note.id), None)
            lines = header_lines(note, chapter)
            connections = connections_line(note, self.wb)
            if connections:
                lines.append(connections)
            self.header_text = "\n".join(lines)
            self.shown_body = note.body
            header.update(self.header_content(lines, note_tags(note)))
        viewer.update(self.shown_body)

    @staticmethod
    def header_content(lines: list[str], tags: list[str]) -> Content:
        """Title in bold, details, then the tags as colored chips instead of the «tag:» line."""
        parts = [Content.styled(lines[0], "bold")]
        for line in lines[1:]:
            if tags and line.startswith("tag: "):
                chips = [Content.styled(f" {tag} ", f"$text-{tag_color(tag)} on ${tag_color(tag)}-muted") for tag in tags]
                parts.append(Content(" ").join(chips))
            else:
                parts.append(Content(line))
        return Content("\n").join(parts)

    def show_overview(self, project: str) -> None:
        self.current_id = None
        data = project_overview(self.wb, project, date.today())
        self.overview = data
        root = load_roots().get(project)
        status: str | None = None
        if data.pieces and (root is None or not root.is_dir()):
            status = NO_ROOT
        elif data.pieces and root is not None:
            status = "checking…"
            self.check_pieces(data, root)
        self.render_overview(data, status)

    def render_overview(self, data: ProjectOverview, pieces_status: str | list[str] | None) -> None:
        self.header_text = f"{data.project} · overview"
        self.query_one("#header", Static).update(Content.styled(self.header_text, "bold"))
        self.shown_body = overview_markdown(data, pieces_status)
        self.query_one("#viewer", Markdown).update(self.shown_body)

    @work(exclusive=True, thread=True, group="overview")
    def check_pieces(self, data: ProjectOverview, root: Path) -> None:
        lines = []
        for note in data.pieces:
            result = check_piece(note, root)
            lines.append(f"- {note.title}: {PIECE_LABELS.get(result.status, result.status)}")
        if not get_current_worker().is_cancelled:
            self.call_from_thread(self._pieces_checked, data, lines)

    def _pieces_checked(self, data: ProjectOverview, lines: list[str]) -> None:
        if self.current_id is None and self.overview is data:
            self.render_overview(data, lines)

    def refresh_sync(self) -> None:
        """Read the per-machine sync status; toast only when the state changes."""
        if not self.sync_on:
            return
        status = load_sync_status()
        self.sync_state = status
        self._show_sync(status)
        if status.state == "syncing":
            return
        previous = self.sync_settled
        self.sync_settled = status
        if previous is not None and previous.state == status.state and previous.files == status.files:
            return
        before = previous.state if previous is not None else None
        if status.state == "conflict":
            self.say(f"Sync stopped, conflict on {', '.join(status.files)}: run workbook sync for details", "error")
        elif status.state == "failed" and before not in (None, "failed"):
            self.say(f"Sync failed: {status.message}", "error")
        elif status.state == "offline" and before != "offline":
            self.say("Offline: your changes stay here and go out when the Pi is reachable again", "warning")
        elif status.state == "ok" and before in ("offline", "failed", "conflict"):
            self.say("Synced with the Pi again")

    def _show_sync(self, status: SyncStatus) -> None:
        text = status_line(status)
        self.sync_text = text
        styles = {"ok": "$text-success", "offline": "$text-muted", "failed": "$text-error", "conflict": "$text-error"}
        style = "$text-warning" if status.state == "ok" and status.pending else styles.get(status.state, "$text-muted")
        self.query_one("#sync", Static).update(Content.styled(text, style) if text else "")

    def retry_sync(self) -> None:
        state = self.sync_settled
        if state is not None and (state.state in ("offline", "failed") or (state.state == "ok" and state.pending)):
            spawn_background_sync(self.wb.root)

    def check_for_changes(self) -> None:
        self.refresh_sync()
        current = snapshot(self.wb)
        if current == self._snapshot:
            return
        self._snapshot = current
        if self.sync_on and has_local_changes(self.wb.root):
            spawn_background_sync(self.wb.root)
        self.rebuild()
        if self.current_id:
            self.show_note(self.current_id)
        elif self.overview is not None:
            self.show_overview(self.overview.project)

    def select_note(self, note_id: str | None) -> None:
        if not note_id:
            return
        node = self.find_node(note_id)
        if node is not None:
            parent = node.parent
            while parent is not None:
                parent.expand()
                parent = parent.parent
            self.call_after_refresh(self.query_one(Tree).move_cursor, node)
        self.show_note(note_id)

    def action_search(self) -> None:
        self.push_screen(SearchScreen(self.wb), self.select_note)

    def action_help(self) -> None:
        self.push_screen(HelpScreen())

    def action_review(self) -> None:
        node = self.query_one(Tree).cursor_node
        entry = node.data if node is not None else None
        project = entry.project if entry is not None else None
        today = date.today()
        self.push_screen(
            ReviewScreen(self.wb, review_session(self.wb, today, project=project), today),
            lambda _result: self.check_for_changes(),
        )

    def action_deepen(self) -> None:
        if not self.current_id:
            self.say("Select a note first")
            return
        command = f"/learn {self.current_id}"
        if copy_to_clipboard(command):
            self.say(f"Copied to the clipboard: {command} — paste it in Claude Code")
        else:
            self.say(f"Paste in Claude Code: {command}")

    def action_tag_filter(self) -> None:
        if self.tag_filter is not None:
            self.set_tag_filter(None)
            return
        tags = self.wb.tags()
        if not tags:
            self.say("No tags in the notebook")
            return
        self.push_screen(TagPickerScreen(tags), self.set_tag_filter)

    def action_clear_filter(self) -> None:
        if self.tag_filter is not None:
            self.set_tag_filter(None)

    def set_tag_filter(self, tag: str | None) -> None:
        self.tag_filter = tag
        banner = self.query_one("#filter", Static)
        banner.update(f"filter: {tag} · t or esc to clear it" if tag else "")
        banner.display = tag is not None
        if tag is None:
            self._expanded = None
        self.rebuild()

    def follow_link(self, target: LinkTarget | None) -> None:
        if target is None:
            return
        if target.url:
            webbrowser.open(target.url)
        else:
            self.select_note(target.note_id)

    def action_open_link(self) -> None:
        if not self.current_id:
            self.notify("No note selected")
            return
        try:
            note = self.wb.get(self.current_id)
        except WorkbookError as error:
            self.notify(str(error), severity="error")
            return
        targets = link_targets(note, self.wb)
        if not targets:
            self.notify("No links in this note")
        elif len(targets) == 1:
            self.follow_link(targets[0])
        else:
            self.push_screen(LinkPickerScreen(targets), self.follow_link)

    def say(self, message: str, severity: str = "information") -> None:
        self.last_message = message
        self.notify(message, severity=severity)

    def refresh_from_disk(self) -> None:
        self._snapshot = snapshot(self.wb)
        if self.sync_on:
            spawn_background_sync(self.wb.root)
        self.rebuild()
        if self.current_id:
            self.show_note(self.current_id)

    def run_editor(self, path: Path) -> None:
        command = [*editor_command(), str(path)]
        try:
            try:
                with self.suspend():
                    subprocess.run(command, check=False)
            except SuspendNotSupported:
                subprocess.run(command, check=False)
        except OSError as error:
            self.say(f"Can't open the editor «{command[0]}» ({error}): set $EDITOR", "error")
            return
        self.refresh_from_disk()

    def action_bookmark(self) -> None:
        if not self.current_id:
            self.say("No note selected")
            return
        try:
            note = self.wb.get(self.current_id)
            value = "false" if note.meta.get("bookmark") is True else "true"
            set_fields(self.wb, self.current_id, [f"bookmark={value}"], today=date.today())
        except WorkbookError as error:
            self.say(str(error), "error")
            return
        self.refresh_from_disk()

    def action_edit(self) -> None:
        if not self.current_id:
            self.say("No note selected")
            return
        try:
            note = self.wb.get(self.current_id)
        except WorkbookError as error:
            self.say(str(error), "error")
            return
        self.run_editor(note.path)

    def action_new_note(self) -> None:
        node = self.query_one(Tree).cursor_node
        entry = node.data if node is not None else None
        if entry is None or entry.project is None:
            self.say("Select a project, a topic or the tasks first")
            return
        project, kind, topic = entry.project, "concept", entry.topic
        if entry.is_tasks:
            kind = "task"
        elif entry.note_id:
            try:
                kind = self.wb.get(entry.note_id).kind
            except WorkbookError:
                pass
        if entry.is_book or kind == "chapter":
            self.say(CHAPTERS_BY_LEARN)
            return

        def create(request: NewNoteRequest | None) -> None:
            if request is None:
                return
            try:
                note = new_note(
                    self.wb, request.kind, project, request.title, topic=request.topic, today=date.today()
                )
            except WorkbookError as error:
                self.say(str(error), "error")
                return
            self.current_id = note.id
            self.refresh_from_disk()
            self.select_note(note.id)
            self.run_editor(note.path)

        self.push_screen(NewNoteScreen(project, kind, topic), create)
