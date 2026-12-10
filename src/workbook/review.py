"""Review: the questions a note already holds, asked again at growing intervals (1, 3, 7, 14, 30 days)."""

import re
from dataclasses import dataclass
from datetime import date, timedelta

from workbook.book import chapter_state
from workbook.note import Note
from workbook.store import Workbook, summary
from workbook.templates import same_heading, split_sections
from workbook.write import set_fields


def as_date(value: object) -> date | None:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return None


def due_for_review(note: Note, today: date) -> bool:
    """A concept, piece or chapter not yet solid whose next review is today or earlier (or never set).

    A note the AI wrote (origin: ai) is never due: it was never studied, so there is nothing to review yet.
    A retired chapter is never due either, nor one that reads as a draft (its header is missing or broken), nor a
    chapter without «Q: … · A: …» lines: it has nothing to ask.
    """
    if note.kind not in ("concept", "piece", "chapter") or note.ai_written or note.meta.get("understanding") == "solid":
        return False
    if note.kind == "chapter" and (chapter_state(note) in ("retired", "ai_draft") or not questions_of(note)):
        return False
    next_review = as_date(note.meta.get("next_review"))
    return next_review is None or next_review <= today


INTERVALS = (1, 3, 7, 14, 30)
LAST_STEP = len(INTERVALS) - 1
SESSION_LIMIT = 10
QA_LINE = re.compile(
    r"^\s*[-*+]\s+\*\*(?:Q|D):\*\*\s*(?P<q>.+?)\s*·\s*\*\*(?:A|R):\*\*\s*(?P<a>.+?)"  # COMPAT(0.6): D/R
    r"(?:\s*·\s*(?P<f>(?:✅|⚠️|⚠|❌).*))?\s*$"
)


@dataclass
class Question:
    note_id: str
    title: str
    question: str
    answer: str
    feedback: str = ""


def _section(note: Note, name: str) -> str:
    _, sections = split_sections(note.body)
    return "\n".join(content for heading, content in sections if same_heading(heading, name))


def questions_of(note: Note) -> list[Question]:
    """The «Q: … · A: …» lines of «Questions and answers»; without any, «What is <title>?» answered by «Summary».

    A chapter has no fallback: without Q&A lines it asks nothing.
    """
    found = []
    for line in _section(note, "Questions and answers").splitlines():
        match = QA_LINE.match(line)
        if match:
            found.append(Question(note.id, note.title, match["q"], match["a"], (match["f"] or "").strip()))
    if found or note.kind == "chapter":
        return found
    lead = " ".join(_section(note, "Summary").split()) or summary(note.body)
    return [Question(note.id, note.title, f"What is «{note.title}»?", lead)] if lead else []


def _sort_key(note: Note) -> tuple[str, str]:
    next_review = note.meta.get("next_review")
    return (str(next_review) if next_review else "", note.title.casefold())


def review_session(wb: Workbook, today: date, project: str | None = None, limit: int = SESSION_LIMIT) -> list[Question]:
    """One question per note due today (never reviewed first), at most limit notes; the question rotates by day."""
    due = sorted(
        (note for note in wb.notes() if (project is None or note.project == project) and due_for_review(note, today)),
        key=_sort_key,
    )
    session: list[Question] = []
    for note in due:
        questions = questions_of(note)
        if questions:
            session.append(questions[today.toordinal() % len(questions)])
        if len(session) >= limit:
            break
    return session


def _step(note: Note) -> int:
    try:
        return max(0, min(LAST_STEP, int(note.meta.get("review_step") or 0)))
    except (TypeError, ValueError):
        return 0


def record_answer(wb: Workbook, note_id: str, *, knew: bool, today: date) -> tuple[Note, bool]:
    """Move the note's review dates; returns the note and whether to propose «solid» (it reached the last interval).

    Only reviewed, next_review and review_step change: never `updated`, never `understanding`.
    """
    note = wb.get(note_id)
    step = _step(note)
    if knew:
        next_review = today + timedelta(days=INTERVALS[step])
        new_step = min(step + 1, LAST_STEP)
    else:
        next_review = today + timedelta(days=INTERVALS[0])
        new_step = 0
    assignments = [f"reviewed={today.isoformat()}", f"next_review={next_review.isoformat()}", f"review_step={new_step}"]
    updated = set_fields(wb, note_id, assignments, today=today, keep_updated=True)
    return updated, knew and new_step == LAST_STEP and step < LAST_STEP
