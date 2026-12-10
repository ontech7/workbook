"""`workbook migrate`: move notes from the Italian structure to the English one, once.

Only three kinds of line change: an Italian structural heading, an Italian dated system heading
(`Aggiornamento (dd/mm/yyyy)` → `Update (yyyy-mm-dd)`), and the `**D:**`/`**R:**` prefixes of the Q&A
lines in «Domande e risposte». Every other byte of a note, its YAML header included, stays the same.
"""

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from workbook.note import parse_note, split_front_matter
from workbook.review import QA_LINE
from workbook.store import Workbook, WorkbookError
from workbook.templates import (
    DATED_HEADINGS,
    _fence_closes,
    _fence_open,
    canonical_heading,
    heading_indexes,
    heading_name,
    same_heading,
)
from workbook.write import write_text

QA_SECTION = "Questions and answers"
DATED = re.compile(r"^(?P<name>.+) \((?P<day>\d{2})/(?P<month>\d{2})/(?P<year>\d{4})\)$")


@dataclass(frozen=True)
class LineChange:
    line: int  # 1-based, in the note file
    before: str  # without its line ending
    after: str


@dataclass
class NoteMigration:
    id: str
    path: Path
    changes: list[LineChange]


class MigrationError(WorkbookError):
    """A note could not be read or written; `applied` holds the notes migrated before it.

    writing: the failure came from the write, so the note may have been cut short.
    """

    def __init__(
        self, path: Path, error: OSError, applied: list[NoteMigration] | None = None, *, writing: bool = False
    ) -> None:
        self.reason = error.strerror or str(error)
        super().__init__(f"{path}: {self.reason}")
        self.path = path
        self.applied = applied or []
        self.writing = writing


def _split_ending(line: str) -> tuple[str, str]:
    content = line.splitlines()[0]
    return content, line[len(content) :]


def _english_heading(content: str) -> str | None:
    """The English heading line for an Italian structural or dated heading line, else None."""
    name = heading_name(content)
    english = canonical_heading(name)
    if english != name:
        return f"## {english}"
    match = DATED.match(name)
    if not match:
        return None
    italian = match["name"]
    english = canonical_heading(italian)
    if english == italian or english not in DATED_HEADINGS:
        return None
    try:
        day = date(int(match["year"]), int(match["month"]), int(match["day"]))
    except ValueError:
        return None
    return f"## {english} ({day.isoformat()})"


def _english_qa_line(content: str) -> str | None:
    """A line review reads as Q&A, with its question token as **Q:** and its answer token as **A:**.

    Only the two tokens change (a half-converted line is completed); separators and spacing stay.
    """
    match = QA_LINE.match(content)
    if not match:
        return None
    # Each slice holds exactly one token: before the question, and between question and answer.
    head = content[: match.start("q")].replace("**D:**", "**Q:**")
    middle = content[match.end("q") : match.start("a")].replace("**R:**", "**A:**")
    return head + match["q"] + middle + content[match.start("a") :]


def _code_lines(lines: list[str]) -> set[int]:
    """Indexes of the lines of fenced code blocks, fences included (the same rule as heading_indexes)."""
    inside: set[int] = set()
    fence: str | None = None
    for index, line in enumerate(lines):
        if fence:
            inside.add(index)
            if _fence_closes(line, fence):
                fence = None
            continue
        fence = _fence_open(line)
        if fence:
            inside.add(index)
    return inside


def _qa_lines(lines: list[str], headings: list[int]) -> list[int]:
    """Indexes of the lines inside a «Questions and answers» section (Italian or English), code excluded."""
    code = _code_lines(lines)
    found: list[int] = []
    for position, start in enumerate(headings):
        if not same_heading(heading_name(lines[start]), QA_SECTION):
            continue
        end = headings[position + 1] if position + 1 < len(headings) else len(lines)
        found += [index for index in range(start + 1, end) if index not in code]
    return found


def migrate_text(text: str) -> tuple[str, list[LineChange]]:
    """The note text with the English structure, and the lines changed. Pure; the YAML header is copied as is."""
    header_text, _, body = split_front_matter(text)
    offset = len(header_text.splitlines(keepends=True))
    lines = body.splitlines(keepends=True)
    headings = heading_indexes(lines)
    rewrites = {index: _english_heading for index in headings}
    rewrites.update({index: _english_qa_line for index in _qa_lines(lines, headings)})

    changes: list[LineChange] = []
    for index in sorted(rewrites):
        before, ending = _split_ending(lines[index])
        after = rewrites[index](before)
        if after is None or after == before:
            continue
        lines[index] = after + ending
        changes.append(LineChange(offset + index + 1, before, after))
    return header_text + "".join(lines), changes


def _read(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as handle:
        return handle.read()


def pending_changes(path: Path) -> list[LineChange]:
    """The lines `workbook migrate` would change in the note at path, whatever its header.

    The one test of «not migrated yet», shared with doctor. A note that is gone or not in UTF-8 has none
    (doctor reports it as broken); any other read failure raises OSError.
    """
    try:
        text = _read(path)
    except (FileNotFoundError, UnicodeDecodeError):
        return []
    return migrate_text(text)[1]


def plan_migration(wb: Workbook) -> list[NoteMigration]:
    """The notes that would change, with their lines. Notes not in UTF-8 are skipped (doctor reports them).

    A note that can't be read stops the plan with MigrationError, before anything is written.
    """
    plan: list[NoteMigration] = []
    for path in wb.note_paths():
        try:
            changes = pending_changes(path)
            if changes:
                plan.append(NoteMigration(parse_note(path, wb.root).id, path, changes))
        except FileNotFoundError:
            continue
        except OSError as error:
            raise MigrationError(path, error) from error
    return plan


def apply_migration(plan: list[NoteMigration]) -> list[NoteMigration]:
    """Rewrite each planned note from its text as it is now (it may have changed since the plan).

    Returns the migrations actually written, with their changes computed at write time. A note that is
    gone, no longer UTF-8 or no longer needs a change is left out. Any other read or write failure stops
    with MigrationError, which carries the notes written before it.
    """
    applied: list[NoteMigration] = []
    for item in plan:
        try:
            text = _read(item.path)
        except (FileNotFoundError, UnicodeDecodeError):
            continue
        except OSError as error:
            raise MigrationError(item.path, error, applied) from error
        migrated, changes = migrate_text(text)
        if not changes:
            continue
        try:
            write_text(item.path, migrated)
        except OSError as error:
            raise MigrationError(item.path, error, applied, writing=True) from error
        applied.append(NoteMigration(item.id, item.path, changes))
    return applied
