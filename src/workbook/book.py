"""The book of a project: its chapters in reading order, their states, and the next one to study.

Pure: it reads notes through `Workbook` and never writes. The CLI, the TUI, the MCP server and `doctor` all
read the book through here, so a number or a state is the same everywhere.
"""

from dataclasses import dataclass, field
from typing import Any

from workbook.note import Note
from workbook.store import Workbook

STATES = ("ai_draft", "studied", "solid", "changed", "retired")
STATE_LABELS = {
    "ai_draft": "AI draft ✎",
    "studied": "studied",
    "solid": "solid",
    "changed": "updated since you studied it",
    "retired": "retired",
}
STUDIED_STATES = ("studied", "solid", "changed")


def chapter_state(note: Note) -> str:
    """retired > ai_draft > changed > solid > studied: «studied» is a chapter whose `origin` is gone.

    A chapter whose header is broken or missing has no `origin` to read, so it counts as an AI draft: knowledge
    the AI wrote is never passed off as the user's because a header could not be read.
    """
    meta = note.meta
    if note.header_broken or not note.has_header:
        return "ai_draft"
    if meta.get("retired") not in (None, "", False):
        return "retired"
    if note.ai_written:
        return "ai_draft"
    if meta.get("changed_since_studied") is True:
        return "changed"
    if meta.get("understanding") == "solid":
        return "solid"
    return "studied"


def is_studied(state: str) -> bool:
    return state in STUDIED_STATES


def valid_order(value: Any) -> bool:
    """An `order` value is valid when it is a real integer from 1 up (not text, 0, a bool or a float)."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def chapter_order(note: Note) -> int | None:
    """The chapter's `order` when it is valid (see `valid_order`), else None."""
    value = note.meta.get("order")
    return value if valid_order(value) else None


def _id_list(value: Any) -> list[str]:
    """A header field that should be a list of IDs, read leniently: a lone ID counts, junk is dropped."""
    items = value if isinstance(value, list) else [value]
    found = [item.strip() for item in items if isinstance(item, str) and item.strip()]
    return list(dict.fromkeys(found))


@dataclass
class Chapter:
    note: Note
    number: int | None
    state: str
    requires: list[str]
    waiting_on: list[str]
    in_cycle: bool = field(default=False)


@dataclass
class Book:
    project: str
    chapters: list[Chapter]
    next: Chapter | None

    @property
    def total(self) -> int:
        return sum(1 for item in self.chapters if item.state != "retired")

    @property
    def studied(self) -> int:
        return sum(1 for item in self.chapters if item.state != "retired" and is_studied(item.state))

    @property
    def changed(self) -> list[Chapter]:
        return [item for item in self.chapters if item.state == "changed"]


def _cyclic(edges: dict[str, list[str]]) -> set[str]:
    """The IDs that sit on a dependency cycle (a self-requirement counts), found without recursion."""
    found: set[str] = set()
    for start, first in edges.items():
        seen: set[str] = set()
        stack = list(first)
        while stack:
            current = stack.pop()
            if current == start:
                found.add(start)
                break
            if current in seen:
                continue
            seen.add(current)
            stack.extend(edges.get(current, []))
    return found


def build_book(wb: Workbook, project: str, notes: list[Note] | None = None) -> Book:
    """The project's chapters in index order, with state, number and what each one waits on.

    Index order: `order` ascending, chapters without a valid one last, ties by ID. The number is the position
    among the non-retired chapters. The next chapter is the first AI draft, outside any cycle, whose requirements
    are all met: a requirement is met when it names a chapter that is studied or retired, or no chapter at all.
    """
    pool = wb.notes() if notes is None else notes
    found = [note for note in pool if note.project == project and note.kind == "chapter"]
    found.sort(key=lambda note: (chapter_order(note) is None, chapter_order(note) or 0, note.id))
    states: dict[str, str] = {}
    for note in found:
        states.setdefault(note.id, chapter_state(note))
    live = {note_id for note_id, state in states.items() if state != "retired"}
    requires = {note.id: _id_list(note.meta.get("requires")) for note in found}
    in_cycle = _cyclic({note_id: [other for other in requires[note_id] if other in live] for note_id in live})

    chapters: list[Chapter] = []
    number = 0
    for note in found:
        state = states[note.id]
        if state == "retired":
            position = None
            waiting: list[str] = []
        else:
            number += 1
            position = number
            waiting = [other for other in requires[note.id] if other in live and not is_studied(states[other])]
        chapters.append(
            Chapter(
                note=note,
                number=position,
                state=state,
                requires=requires[note.id],
                waiting_on=waiting,
                in_cycle=note.id in in_cycle,
            )
        )
    following = next(
        (item for item in chapters if item.state == "ai_draft" and not item.in_cycle and not item.waiting_on), None
    )
    return Book(project=project, chapters=chapters, next=following)


def chapter_numbers(wb: Workbook, project: str) -> dict[str, int]:
    """Chapter ID to its number, for the project's non-retired chapters."""
    return {item.note.id: item.number for item in build_book(wb, project).chapters if item.number is not None}


def book_json(book: Book) -> dict[str, Any]:
    """The book as `workbook book --json` and the MCP server show it."""
    return {
        "project": book.project,
        "total": book.total,
        "studied": book.studied,
        "next": book.next.note.id if book.next else None,
        "chapters": [
            {
                "id": item.note.id,
                "title": item.note.title,
                "number": item.number,
                "order": chapter_order(item.note),
                "state": item.state,
                "goal": item.note.meta.get("goal"),
                "requires": item.requires,
                "waiting_on": item.waiting_on,
                "in_cycle": item.in_cycle,
                "superseded_by": _id_list(item.note.meta.get("superseded_by")),
                "checked": None if item.note.meta.get("checked") is None else str(item.note.meta["checked"]),
            }
            for item in book.chapters
        ],
    }
