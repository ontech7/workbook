from dataclasses import dataclass
from datetime import date
from typing import ClassVar

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, Label, Markdown, OptionList, Select, Static
from textual.widgets.option_list import Option

from workbook.guide import HELP_TEXT
from workbook.review import record_answer
from workbook.store import Workbook, WorkbookError
from workbook.tui.model import LinkTarget
from workbook.write import set_fields

MAX_RESULTS = 50

DIALOG_CSS = """
#dialog {
    width: 90%;
    height: 80%;
    border: round $accent;
    background: $surface;
    padding: 0 1;
}
"""


class SearchScreen(ModalScreen[str | None]):
    """Search the whole workbook; returns the chosen note ID."""

    DEFAULT_CSS = DIALOG_CSS + """
    #results {
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "close", "close")]

    def __init__(self, wb: Workbook) -> None:
        super().__init__()
        self.wb = wb

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label("Search the whole workbook (titles, aliases, tags, topics, tickets, text)")
            yield Input(placeholder="search…", id="query")
            yield OptionList(id="results")

    def on_mount(self) -> None:
        self.refresh_results("")
        self.query_one(Input).focus()

    def refresh_results(self, query: str) -> None:
        results = self.query_one(OptionList)
        results.clear_options()
        for hit in self.wb.search(query)[:MAX_RESULTS]:
            prompt = Text(hit.note.title, style="bold")
            prompt.append(f"  · {hit.note.project} · {hit.note.kind}", style="dim")
            if hit.summary:
                prompt.append(f"\n  {hit.summary}", style="dim")
            results.add_option(Option(prompt, id=hit.note.id))
        if results.option_count:
            results.highlighted = 0

    def on_input_changed(self, event: Input.Changed) -> None:
        self.refresh_results(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        results = self.query_one(OptionList)
        if results.highlighted is not None:
            self.dismiss(results.get_option_at_index(results.highlighted).id)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(event.option.id)

    def action_close(self) -> None:
        self.dismiss(None)


class TagPickerScreen(ModalScreen[str | None]):
    """Pick a tag to filter the tree by; returns the tag."""

    DEFAULT_CSS = DIALOG_CSS
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "close", "close")]

    def __init__(self, tags: list[tuple[str, int]]) -> None:
        super().__init__()
        self.tags = tags

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label("Filter the tree by tag (Enter to choose · Esc to cancel)")
            yield OptionList(*[Option(Text(f"{tag} ({count})"), id=tag) for tag, count in self.tags])

    def on_mount(self) -> None:
        options = self.query_one(OptionList)
        if options.option_count:
            options.highlighted = 0
        options.focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(event.option.id)

    def action_close(self) -> None:
        self.dismiss(None)


class ReviewScreen(ModalScreen[None]):
    """One question at a time: space shows the answer, s «I know it», n «review again»; esc closes."""

    DEFAULT_CSS = DIALOG_CSS + """
    #review-body {
        height: 1fr;
        padding: 1 0;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("space", "reveal", "show the answer", show=False),
        Binding("s", "yes", "I know it / yes", show=False),
        Binding("n", "no", "review again / no", show=False),
        Binding("escape", "close", "close", show=False),
    ]

    def __init__(self, wb: Workbook, questions: list, today) -> None:
        super().__init__()
        self.wb = wb
        self.questions = questions
        self.today = today
        self.index = 0
        self.state = "question" if questions else "end"
        self.known = 0
        self.again = 0
        self.shown = ""

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label("Review", id="review-title")
            yield Markdown("", id="review-body")
            yield Label("", id="review-hint")

    def on_mount(self) -> None:
        self.render_state()

    def render_state(self) -> None:
        hints = {
            "question": "space shows the answer · esc closes",
            "answer": "s I know it · n review again · esc closes",
            "solid": "s yes · n no",
            "end": "esc closes",
        }
        if self.state == "end":
            if not self.questions:
                text = "Nothing to review today."
            else:
                text = (
                    f"Review finished: {len(self.questions)} questions, "
                    f"{self.known} known, {self.again} to review again."
                )
        else:
            question = self.questions[self.index]
            text = f"**{self.index + 1} of {len(self.questions)} · {question.title}**\n\n❓ {question.question}"
            if self.state in ("answer", "solid"):
                text += f"\n\n{question.answer}"
                if question.feedback:
                    text += f"\n{question.feedback}"
            if self.state == "solid":
                text += f"\n\nYou know «{question.title}» by now: mark it solid?"
        self.shown = text
        self.query_one("#review-body", Markdown).update(text)
        self.query_one("#review-hint", Label).update(hints[self.state])

    def action_reveal(self) -> None:
        if self.state == "question":
            self.state = "answer"
            self.render_state()

    def _answer(self, knew: bool) -> None:
        question = self.questions[self.index]
        try:
            _, propose_solid = record_answer(self.wb, question.note_id, knew=knew, today=self.today)
        except WorkbookError as error:
            self.notify(str(error), severity="error")
            propose_solid = False
        if knew:
            self.known += 1
        else:
            self.again += 1
        if propose_solid:
            self.state = "solid"
            self.render_state()
            return
        self._next()

    def _next(self) -> None:
        self.index += 1
        self.state = "question" if self.index < len(self.questions) else "end"
        self.render_state()

    def action_yes(self) -> None:
        if self.state == "answer":
            self._answer(True)
        elif self.state == "solid":
            question = self.questions[self.index]
            try:
                set_fields(self.wb, question.note_id, ["understanding=solid"], today=date.today(), keep_updated=True)
            except WorkbookError as error:
                self.notify(str(error), severity="error")
            self._next()

    def action_no(self) -> None:
        if self.state == "answer":
            self._answer(False)
        elif self.state == "solid":
            self._next()

    def action_close(self) -> None:
        self.dismiss(None)


class HelpScreen(ModalScreen[None]):
    """The same guide as `workbook help`, read-only."""

    DEFAULT_CSS = DIALOG_CSS
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("escape", "close", "close"),
        Binding("question_mark", "close", "close", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.text = HELP_TEXT

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="dialog"):
            yield Static(self.text, markup=False)

    def action_close(self) -> None:
        self.dismiss(None)


class LinkPickerScreen(ModalScreen[LinkTarget | None]):
    """Choose one of the note's links."""

    DEFAULT_CSS = DIALOG_CSS
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "close", "close")]

    def __init__(self, targets: list[LinkTarget]) -> None:
        super().__init__()
        self.targets = targets

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label("Open a link of the note")
            yield OptionList(*[Option(Text(target.label), id=str(index)) for index, target in enumerate(self.targets)])

    def on_mount(self) -> None:
        options = self.query_one(OptionList)
        options.highlighted = 0
        options.focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(self.targets[int(event.option.id or 0)])

    def action_close(self) -> None:
        self.dismiss(None)


@dataclass
class NewNoteRequest:
    kind: str
    title: str
    topic: str | None


KIND_OPTIONS = [("concept", "concept"), ("piece", "piece"), ("task", "task")]


class NewNoteScreen(ModalScreen[NewNoteRequest | None]):
    """Ask kind, title and topic of a new note; Enter creates it."""

    DEFAULT_CSS = """
    #dialog {
        width: 70;
        height: auto;
        border: round $accent;
        background: $surface;
        padding: 0 1;
    }
    #dialog Label.hint {
        color: $text-muted;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "close", "close")]

    def __init__(self, project: str, kind: str, topic: str | None) -> None:
        super().__init__()
        self.project = project
        self.kind = kind
        self.topic = topic

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label(f"New note in {self.project}")
            yield Select(KIND_OPTIONS, value=self.kind, allow_blank=False, id="kind")
            yield Input(placeholder="title", id="title")
            yield Input(value=self.topic or "", placeholder="topic (folder)", id="topic", disabled=self.kind == "task")
            yield Label("Enter to create · Esc to cancel", classes="hint")

    def on_mount(self) -> None:
        self.query_one("#title", Input).focus()

    def on_select_changed(self, event: Select.Changed) -> None:
        self.query_one("#topic", Input).disabled = event.value == "task"

    def on_input_submitted(self, event: Input.Submitted) -> None:
        title = self.query_one("#title", Input).value.strip()
        kind = str(self.query_one("#kind", Select).value)
        topic = self.query_one("#topic", Input).value.strip() or None
        if not title:
            self.notify("A title is required", severity="warning")
            return
        if kind != "task" and not topic:
            self.notify("A concept or a piece needs a topic", severity="warning")
            return
        self.dismiss(NewNoteRequest(kind=kind, title=title, topic=topic if kind != "task" else None))

    def action_close(self) -> None:
        self.dismiss(None)
