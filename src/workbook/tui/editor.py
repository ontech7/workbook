"""A note editor with vim's keys: normal and insert modes on top of Textual's TextArea."""

from typing import ClassVar

from textual import events
from textual.binding import Binding, BindingType
from textual.containers import VerticalScroll
from textual.message import Message
from textual.widgets import Input, TextArea

INSERT = "insert"
NORMAL = "normal"


class VimEditor(TextArea):
    """Insert mode types like a TextArea; normal mode reads vim's keys; ':' asks for the command line."""

    class ModeChanged(Message):
        def __init__(self, mode: str) -> None:
            super().__init__()
            self.mode = mode

    class CommandRequested(Message):
        pass

    def __init__(self, text: str = "", **kwargs) -> None:
        super().__init__(text, soft_wrap=True, **kwargs)
        self.mode = INSERT
        self._pending = ""

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self._pending = ""
        self.post_message(self.ModeChanged(mode))

    def check_consume_key(self, key: str, character: str | None = None) -> bool:
        """Every printable key and Esc stay here: the TUI's own keys (q, t, /, n…) never fire while editing."""
        if key == "escape" or (character is not None and character.isprintable()):
            return True
        return super().check_consume_key(key, character)

    async def _on_key(self, event: events.Key) -> None:
        if self.mode == INSERT:
            if event.key == "escape":
                event.stop()
                event.prevent_default()
                if self.cursor_location[1] > 0:
                    self.action_cursor_left()
                self.set_mode(NORMAL)
                return
            await super()._on_key(event)
            return
        if event.key == "escape":
            event.stop()
            event.prevent_default()
            self._pending = ""
            return
        if event.character is None or not event.character.isprintable():
            return
        event.stop()
        event.prevent_default()
        self._normal(event.character)

    def _normal(self, char: str) -> None:
        pending, self._pending = self._pending, ""
        if pending == "g":
            if char == "g":
                self.move_cursor((0, 0))
            return
        if pending == "d":
            if char == "d":
                self.action_delete_line()
            return
        moves = {
            "h": self.action_cursor_left,
            "l": self.action_cursor_right,
            "j": self.action_cursor_down,
            "k": self.action_cursor_up,
            "w": self.action_cursor_word_right,
            "b": self.action_cursor_word_left,
            "0": self.action_cursor_line_start,
            "$": self.action_cursor_line_end,
            "x": self.action_delete_right,
            "u": self.undo,
        }
        if char in moves:
            moves[char]()
        elif char in ("g", "d"):
            self._pending = char
        elif char == "G":
            last = self.document.line_count - 1
            self.move_cursor((last, 0))
        elif char == "i":
            self.set_mode(INSERT)
        elif char == "a":
            row, column = self.cursor_location
            if column < len(self.document[row]):
                self.action_cursor_right()
            self.set_mode(INSERT)
        elif char == "o":
            self.action_cursor_line_end()
            self.insert("\n")
            self.set_mode(INSERT)
        elif char == "O":
            self.action_cursor_line_start()
            self.insert("\n")
            self.action_cursor_up()
            self.set_mode(INSERT)
        elif char == ":":
            self.post_message(self.CommandRequested())


class NoteView(VerticalScroll):
    """The note as rendered Markdown, scrolled from the keyboard."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("j", "scroll_down", "down", show=False),
        Binding("k", "scroll_up", "up", show=False),
        Binding("space", "page_down", "page down", show=False),
        Binding("b", "page_up", "page up", show=False),
        Binding("g", "scroll_home", "top", show=False),
        Binding("G", "scroll_end", "bottom", show=False),
        Binding("i", "app.start_edit", "edit here", show=False),
        Binding("escape", "app.back_to_tree", "tree", show=False),
    ]


class CommandLine(Input):
    """The ':' line of the editor; Esc cancels it."""

    class Cancelled(Message):
        pass

    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "cancel", show=False)]

    def __init__(self, **kwargs) -> None:
        super().__init__(select_on_focus=False, **kwargs)

    def action_cancel(self) -> None:
        self.post_message(self.Cancelled())
