"""How the notebook is doing, per project: broken notes, lonely tags, dangling links, stale pieces, book. Read-only."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from workbook.book import Book, build_book, chapter_order
from workbook.freshness import check_piece
from workbook.migrate import pending_changes  # COMPAT(0.6): remove
from workbook.note import Note
from workbook.store import Workbook, fold, note_tags

LINK_FIELDS = ("links", "concepts", "pieces", "used_in", "requires", "chapters", "superseded_by")
FINE_PIECES = frozenset({"unchanged", "not_merged"})
NO_ROOT = "open workbook once from the project folder (or run `workbook project`): then doctor checks the pieces"


@dataclass
class DoctorReport:
    project: str
    broken: list[dict[str, Any]] = field(default_factory=list)
    lonely_tags: list[dict[str, Any]] = field(default_factory=list)
    dangling: list[dict[str, Any]] = field(default_factory=list)
    pieces: list[dict[str, Any]] = field(default_factory=list)
    book: list[dict[str, str]] = field(default_factory=list)
    pieces_checked: int = 0
    pieces_skipped: str | None = None
    conflict_markers: list[str] = field(default_factory=list)
    unmigrated: list[str] = field(default_factory=list)  # COMPAT(0.6): remove

    @property
    def clean(self) -> bool:
        return not (
            self.broken
            or self.lonely_tags
            or self.dangling
            or self.book
            or self.pieces
            or self.conflict_markers
            or self.unmigrated  # COMPAT(0.6): remove
        )

    def as_json(self) -> dict[str, Any]:
        return {
            "project": self.project,
            "clean": self.clean,
            "broken": self.broken,
            "lonely_tags": self.lonely_tags,
            "dangling": self.dangling,
            "book": self.book,
            "pieces": self.pieces,
            "pieces_checked": self.pieces_checked,
            "pieces_skipped": self.pieces_skipped,
            "conflict_markers": self.conflict_markers,
            "unmigrated": self.unmigrated,  # COMPAT(0.6): remove
        }


def _stem(tag: str) -> str:
    folded = fold(tag)
    return folded[:-1] if len(folded) >= 5 and folded[-1] in "aeiou" else folded


def similar_tags(tag: str, others: list[str]) -> list[str]:
    """Other tags that share the stem of tag at a start: «search» ~ «search-filters», «invoice» ~ «invoices»."""
    mine, stem = fold(tag), _stem(tag)
    return [other for other in others if other != tag and (fold(other).startswith(stem) or mine.startswith(_stem(other)))]


def has_conflict_markers(path: Path) -> bool:
    """Lines git leaves in a file with an unresolved conflict (a sloppy manual resolution can commit them)."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return False
    return any(line.startswith("<<<<<<< ") for line in lines) and any(line.startswith(">>>>>>> ") for line in lines)


def is_unmigrated(path: Path) -> bool:  # COMPAT(0.6): remove
    """`workbook migrate` would change the note: exactly the notes it would migrate. Unreadable ones don't count."""
    try:
        return bool(pending_changes(path))
    except OSError:
        return False


def _values(value: object) -> list[str]:
    items = value if isinstance(value, list) else [value]
    return [str(item).strip() for item in items if item is not None and str(item).strip()]


def _cycle_through(start: str, edges: dict[str, list[str]], members: set[str]) -> list[str]:
    """The shortest way from start back to start inside members (ties by ID): [start, …, start]."""
    queue = [[start]]
    seen: set[str] = set()
    for path in queue:
        for other in sorted(edges.get(path[-1], [])):
            if other == start:
                return [*path, start]
            if other in members and other not in seen:
                seen.add(other)
                queue.append([*path, other])
    return [start, start]


def _dependency_cycles(book: Book) -> list[list[str]]:
    """One cycle per knot of chapters that require each other, starting from the knot's smallest ID."""
    cyclic = {item.note.id for item in book.chapters if item.in_cycle}
    edges = {item.note.id: [other for other in item.requires if other in cyclic] for item in book.chapters if item.in_cycle}

    def reach(start: str) -> set[str]:
        found: set[str] = set()
        stack = list(edges[start])
        while stack:
            current = stack.pop()
            if current not in found:
                found.add(current)
                stack.extend(edges[current])
        return found

    reached = {start: reach(start) for start in edges}
    cycles: list[list[str]] = []
    done: set[str] = set()
    for start in sorted(edges):
        if start in done:
            continue
        knot = {start} | {other for other in reached[start] if start in reached[other]}
        done |= knot
        cycles.append(_cycle_through(start, edges, knot))
    return cycles


def book_problems(book: Book, notes_by_id: dict[str, Note]) -> list[dict[str, str]]:
    """What is wrong with the project's chapters, as {id, problem}; retired chapters are left alone."""
    problems: list[dict[str, str]] = []
    first_with_order: dict[int, str] = {}
    chapter_ids = {item.note.id: item for item in book.chapters}
    for item in book.chapters:
        if item.state == "retired":
            continue
        note_id = item.note.id
        if not item.note.has_header and not item.note.header_broken:
            problems.append({"id": note_id, "problem": "no header: it counts as an AI draft"})
        order = chapter_order(item.note)
        if order is None:
            problems.append({"id": note_id, "problem": "no valid order"})
        elif order in first_with_order:
            problems.append({"id": note_id, "problem": f"same order as {first_with_order[order]}"})
        else:
            first_with_order[order] = note_id
        for target in item.requires:
            other = chapter_ids.get(target)
            if other is not None and other.state == "retired":
                problems.append({"id": note_id, "problem": f"requires a retired chapter: {target}"})
            elif other is None and target in notes_by_id:
                found = notes_by_id[target]
                if found.kind == "chapter" and found.project != book.project:
                    problems.append({"id": note_id, "problem": f"requires {target}, a chapter of another project"})
                else:
                    problems.append({"id": note_id, "problem": f"requires {target}, which is not a chapter"})
    for cycle in _dependency_cycles(book):
        problems.append({"id": cycle[0], "problem": "dependency cycle: " + " → ".join(cycle)})
    return problems


def run_doctor(wb: Workbook, project: str | None = None, roots: dict[str, Path] | None = None) -> list[DoctorReport]:
    roots = roots or {}
    projects = [project] if project else wb.projects()
    notes = wb.notes()
    notes_by_id = {note.id: note for note in notes}
    known_ids = set(notes_by_id)
    reports: list[DoctorReport] = []
    for name in projects:
        report = DoctorReport(project=name)
        own = [note for note in notes if note.project == name]
        for note in own:
            if note.header_broken or not note.writable:
                report.broken.append({"id": note.id, "warning": note.warning})
            if is_unmigrated(note.path):  # COMPAT(0.6): remove
                report.unmigrated.append(note.id)
            if has_conflict_markers(note.path):
                report.conflict_markers.append(note.id)
            for field_name in LINK_FIELDS:
                for target in _values(note.meta.get(field_name)):
                    if target not in known_ids:
                        report.dangling.append({"id": note.id, "field": field_name, "target": target})
        report.book = book_problems(build_book(wb, name, notes), notes_by_id)
        counted = wb.tags(name)
        all_tags = [tag for tag, _ in counted]
        for tag, count in counted:
            if count == 1:
                holder = next(note.id for note in own if tag in note_tags(note))
                report.lonely_tags.append({"tag": tag, "note": holder, "similar": similar_tags(tag, all_tags)})
        pieces = [note for note in own if note.kind == "piece"]
        if pieces:
            root = roots.get(name)
            if root is None or not root.is_dir():
                report.pieces_skipped = NO_ROOT if root is None else f"the folder {root} is gone: {NO_ROOT}"
            else:
                for note in pieces:
                    result = check_piece(note, root)
                    report.pieces_checked += 1
                    if result.status not in FINE_PIECES:
                        detail = "; ".join(repo.detail for repo in result.repos if repo.detail)
                        report.pieces.append({"id": note.id, "status": result.status, "detail": detail})
        reports.append(report)
    return reports


def render(reports: list[DoctorReport]) -> str:
    """The reports as text, one block per project."""
    lines: list[str] = []
    for report in reports:
        if report.clean:
            suffix = f" (pieces not checked: {report.pieces_skipped})" if report.pieces_skipped else ""
            lines.append(f"{report.project}: all good{suffix}")
            continue
        lines.append(report.project)
        for item in report.broken:
            lines.append(f"  broken header: {item['id']} — {item['warning']}")
        if report.unmigrated:  # COMPAT(0.6): remove
            count = len(report.unmigrated)
            noun = "note still uses" if count == 1 else "notes still use"
            lines.append(f"  {count} {noun} Italian headings: run `workbook migrate` ({', '.join(report.unmigrated)})")
        for note_id in report.conflict_markers:
            lines.append(f"  conflict markers left in the text (<<<<<<< … >>>>>>>): {note_id}")
        if report.lonely_tags:
            names = ", ".join(item["tag"] for item in report.lonely_tags)
            lines.append(f"  tags used by only one note ({len(report.lonely_tags)}): {names}")
        for item in report.lonely_tags:
            if item["similar"]:
                lines.append(
                    f"  «{item['tag']}» looks like «{item['similar'][0]}» ({item['note']}): "
                    f"workbook tags --project {report.project} --merge {item['tag']} {item['similar'][0]}"
                )
        for item in report.dangling:
            lines.append(f"  link to a note that does not exist: {item['id']} → {item['field']}: {item['target']}")
        for item in report.book:
            lines.append(f"  book: {item['id']} — {item['problem']}")
        for item in report.pieces:
            lines.append(f"  piece to recheck: {item['id']} ({item['status']}) — {item['detail']}")
        if report.pieces_skipped:
            lines.append(f"  pieces not checked: {report.pieces_skipped}")
    return "\n".join(lines)
