import zlib
from dataclasses import dataclass, field
from datetime import date

from workbook.book import STATE_LABELS, Book, Chapter, build_book, chapter_state
from workbook.note import BOOK_FOLDER, TASKS_FOLDER, Note
from workbook.projects import GENERAL
from workbook.review import as_date as _as_date
from workbook.review import due_for_review
from workbook.store import Workbook, WorkbookError, note_tags

BOOKMARKS_KEY = "bookmarks"


@dataclass
class TreeEntry:
    label: str
    note_id: str | None
    children: list["TreeEntry"] = field(default_factory=list)
    warning: bool = False
    project: str | None = None
    topic: str | None = None
    key: str = ""
    is_tasks: bool = False
    is_book: bool = False
    style: str = ""


def _is_bookmarked(note: Note) -> bool:
    return note.meta.get("bookmark") is True


PIECE_MARK = "◆ "
AI_MARK = " ✎"
AI_LINE = "written by the AI, make it yours: press a to study it"
DONE_MARK = " ✓"
TAG_COLORS = ("primary", "secondary", "accent", "warning", "success", "error")
TASK_STYLES = {"learning": "bold $text-warning", "ready": "$text-success", "done": "$text-muted"}
MUTED = "$text-muted"
PIECE_STYLE = "$text-primary"


def note_style(note: Note) -> str:
    """Theme-variable style for a note in the tree: kind by color, base fainter than solid, task by status."""
    if note.kind == "task":
        return TASK_STYLES.get(str(note.meta.get("status")), "")
    base = note.meta.get("understanding") != "solid"
    if note.kind == "piece":
        return f"dim {PIECE_STYLE}" if base else PIECE_STYLE
    return MUTED if base else ""


def tag_color(tag: str) -> str:
    """The theme color of a tag: always the same for the same tag."""
    return TAG_COLORS[zlib.crc32(tag.encode("utf-8")) % len(TAG_COLORS)]


def note_entry(note: Note, key_prefix: str = "n") -> TreeEntry:
    label = (PIECE_MARK if note.kind == "piece" else "") + note.title
    if note.ai_written:
        label += AI_MARK
    if note.kind == "task" and note.meta.get("status") == "done":
        label += DONE_MARK
    if _is_bookmarked(note):
        label += " ★"
    if note.warning:
        label += " ⚠"
    return TreeEntry(
        label=label,
        note_id=note.id,
        warning=note.warning is not None,
        project=note.project,
        topic=note.topic,
        key=f"{key_prefix}:{note.id}",
        style=note_style(note),
    )


CHAPTER_MARKS = {"ai_draft": AI_MARK, "studied": DONE_MARK, "solid": DONE_MARK, "changed": " ↻"}
CHAPTER_STYLES = {
    "ai_draft": MUTED,
    "studied": "",
    "solid": "bold",
    "changed": "$text-warning",
    "retired": f"dim {MUTED}",
}


def chapter_entry(chapter: Chapter) -> TreeEntry:
    """A chapter in the book: «<number>. <title>» and its state's mark; a retired one has no number."""
    note = chapter.note
    if chapter.number is None:
        label = f"{note.title} (retired)"
    else:
        label = f"{chapter.number}. {note.title}{CHAPTER_MARKS.get(chapter.state, '')}"
    if _is_bookmarked(note):
        label += " ★"
    if note.warning:
        label += " ⚠"
    return TreeEntry(
        label=label,
        note_id=note.id,
        warning=note.warning is not None,
        project=note.project,
        key=f"n:{note.id}",
        style=CHAPTER_STYLES.get(chapter.state, ""),
    )


def book_entry(book: Book, tag: str | None = None) -> TreeEntry | None:
    """The project's book, «book (studied/total)», with its chapters in index order; None without chapters to show."""
    chapters = [item for item in book.chapters if tag is None or tag in note_tags(item.note)]
    if not chapters:
        return None
    return TreeEntry(
        label=f"book ({book.studied}/{book.total})",
        note_id=None,
        children=[chapter_entry(item) for item in chapters],
        project=book.project,
        key=f"book:{book.project}",
        is_book=True,
    )


def _by_title(notes: list[Note]) -> list[Note]:
    return sorted(notes, key=lambda note: (note.title.casefold(), note.id))


def _folder(note: Note, root) -> str | None:
    parts = note.path.relative_to(root).parts
    return parts[1] if len(parts) > 2 else None


def build_tree(wb: Workbook, tag: str | None = None) -> list[TreeEntry]:
    """The tree; with a tag, only its notes, and only the folders and projects that hold some."""
    every_note = wb.notes()
    notes = every_note
    if tag is not None:
        notes = [note for note in notes if tag in note_tags(note)]
    bookmarks = _by_title([note for note in notes if _is_bookmarked(note)])
    entries = [
        TreeEntry(
            label=f"★ Bookmarks ({len(bookmarks)})",
            note_id=None,
            children=[note_entry(note, "b") for note in bookmarks],
            key=BOOKMARKS_KEY,
        )
    ]
    projects = sorted(wb.projects(), key=lambda name: (name == GENERAL, name))
    for project in projects:
        own = [note for note in notes if note.project == project]
        children: list[TreeEntry] = []
        book = book_entry(build_book(wb, project, every_note), tag)
        if book is not None:
            children.append(book)
        for topic in wb.topics(project):
            topic_notes = _by_title([note for note in own if _folder(note, wb.root) == topic])
            if tag is not None and not topic_notes:
                continue
            children.append(
                TreeEntry(
                    label=topic,
                    note_id=None,
                    children=[note_entry(note) for note in topic_notes],
                    project=project,
                    topic=topic,
                    key=f"t:{project}/{topic}",
                )
            )
        # A note in book/ whose header says it is not a chapter is shown loose, so it never goes missing.
        loose = _by_title([
            note for note in own
            if _folder(note, wb.root) is None or (_folder(note, wb.root) == BOOK_FOLDER and note.kind != "chapter")
        ])
        children += [note_entry(note) for note in loose]
        tasks = _by_title([note for note in own if _folder(note, wb.root) == TASKS_FOLDER])
        if tasks or (tag is None and (wb.root / project / TASKS_FOLDER).is_dir()):
            children.append(
                TreeEntry(
                    label=TASKS_FOLDER,
                    note_id=None,
                    children=[note_entry(note) for note in tasks],
                    project=project,
                    key=f"tasks:{project}",
                    is_tasks=True,
                )
            )
        if tag is not None and not children:
            continue
        entries.append(TreeEntry(label=project, note_id=None, children=children, project=project, key=f"p:{project}"))
    return entries


def _date_text(value: object) -> str | None:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            return value
    return None


def header_lines(note: Note, chapter: Chapter | None = None) -> list[str]:
    """Title, details, then the AI line, the goal, the tags and the warning when there are any.

    A chapter shows its number and state in the details («chapter 2 · studied») when its `Chapter` is given, and
    the date it was last compared with its sources, like a piece. A retired chapter's title has no ✎.
    """
    retired = note.kind == "chapter" and chapter_state(note) == "retired"
    marked = note.ai_written and not retired
    title = note.title + (AI_MARK if marked else "") + (" ★" if _is_bookmarked(note) else "")
    updated = _date_text(note.meta.get("updated"))
    kind: str | None = note.kind
    state: str | None = None
    if chapter is not None:
        kind = "chapter" if chapter.number is None else f"chapter {chapter.number}"
        state = STATE_LABELS.get(chapter.state, chapter.state)
    details = [note.project, kind, state, note.topic, f"updated {updated}" if updated else None]
    if note.kind in ("piece", "chapter"):
        checked = _date_text(note.meta.get("checked"))
        details.append(f"checked {checked}" if checked else None)
    lines = [title, " · ".join(part for part in details if part)]
    if note.ai_written:
        lines.append(AI_LINE)
    goal = note.meta.get("goal")
    if note.kind == "chapter" and isinstance(goal, str) and goal.strip():
        lines.append(f"goal: {goal.strip()}")
    tags = note.meta.get("tags")
    if isinstance(tags, list) and tags:
        lines.append("tag: " + ", ".join(str(tag) for tag in tags))
    if note.warning:
        lines.append(f"⚠ {note.warning}")
    return lines


def snapshot(wb: Workbook) -> dict[str, int]:
    result: dict[str, int] = {}
    for path in wb.note_paths():
        try:
            result[str(path)] = path.stat().st_mtime_ns
        except FileNotFoundError:
            continue
    return result


@dataclass
class LinkTarget:
    label: str
    url: str | None = None
    note_id: str | None = None


URL_FIELDS = (("artifact", "artifact"), ("source", "ticket"), ("sources", "source"))
NOTE_FIELDS = (
    ("links", "linked"),
    ("concepts", "concept"),
    ("pieces", "piece"),
    ("used_in", "used in"),
    ("requires", "requires"),
    ("chapters", "chapter"),
    ("superseded_by", "superseded by"),
)


def _values(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item]
    return [str(value)] if value else []


def link_targets(note: Note, wb: Workbook) -> list[LinkTarget]:
    targets: list[LinkTarget] = []
    seen: set[str] = set()
    for field_name, label in URL_FIELDS:
        for url in _values(note.meta.get(field_name)):
            if url not in seen:
                seen.add(url)
                targets.append(LinkTarget(label=f"{label}: {url}", url=url))
    for field_name, label in NOTE_FIELDS:
        for note_id in _values(note.meta.get(field_name)):
            if note_id in seen:
                continue
            try:
                linked = wb.get(note_id)
            except WorkbookError:
                continue
            seen.add(note_id)
            targets.append(LinkTarget(label=f"{linked.title} ({label})", note_id=note_id))
    for other, _field in backlinks(note, wb):
        if other.id not in seen:
            seen.add(other.id)
            targets.append(LinkTarget(label=f"{other.title} (cited by)", note_id=other.id))
    return targets


BACKLINK_FIELDS = ("links", "concepts", "pieces", "used_in", "requires", "chapters")
OUT_LINK_FIELDS = ("links", "concepts", "pieces")
RECENT_DAYS = 7


def backlinks(note: Note, wb: Workbook) -> list[tuple[Note, str]]:
    """The notes that cite this one, with the field that cites it."""
    found: list[tuple[Note, str]] = []
    for other in wb.notes():
        if other.id == note.id:
            continue
        for field_name in BACKLINK_FIELDS:
            if note.id in _values(other.meta.get(field_name)):
                found.append((other, field_name))
                break
    return found


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def connections_line(note: Note, wb: Workbook) -> str | None:
    """«used in N tasks · linked to N notes · cited by N notes · N notes with the same tags», non-zero parts only."""
    used_in = len(_values(note.meta.get("used_in")))
    linked = len({target for name in OUT_LINK_FIELDS for target in _values(note.meta.get(name))})
    cited = len(backlinks(note, wb))
    tags = set(note_tags(note))
    same_tags = sum(
        1 for other in wb.notes() if other.id != note.id and other.project == note.project and tags & set(note_tags(other))
    )
    parts = []
    if used_in:
        parts.append(f"used in {_plural(used_in, 'task', 'tasks')}")
    if linked:
        parts.append(f"linked to {_plural(linked, 'note', 'notes')}")
    if cited:
        parts.append(f"cited by {_plural(cited, 'note', 'notes')}")
    if same_tags:
        parts.append(f"{_plural(same_tags, 'note', 'notes')} with the same tags")
    return " · ".join(parts) or None


@dataclass
class ProjectOverview:
    project: str
    learning: list[Note]
    ready: list[Note]
    due: list[Note]
    recent: list[Note]
    pieces: list[Note]
    ai_written: list[Note] = field(default_factory=list)
    book: Book | None = None


def project_overview(wb: Workbook, project: str, today: date) -> ProjectOverview:
    own = [note for note in wb.notes() if note.project == project]
    tasks = [note for note in own if note.kind == "task"]
    recent = [
        note for note in own if (updated := _as_date(note.meta.get("updated"))) and (today - updated).days < RECENT_DAYS
    ]
    recent.sort(key=lambda note: (_as_date(note.meta.get("updated")) or today, note.title), reverse=True)
    book = build_book(wb, project, own)
    return ProjectOverview(
        project=project,
        learning=_by_title([note for note in tasks if note.meta.get("status") == "learning"]),
        ready=_by_title([note for note in tasks if note.meta.get("status") == "ready"]),
        due=_by_title([note for note in own if due_for_review(note, today)]),
        recent=recent,
        pieces=_by_title([note for note in own if note.kind == "piece"]),
        ai_written=_by_title([note for note in own if note.kind in ("concept", "piece") and note.ai_written]),
        book=book if book.chapters else None,
    )


def book_lines(book: Book) -> list[str]:
    """The overview's «Book» section: progress, the next chapter (or why there is none), what changed."""
    lines = [f"## Book: {book.studied} of {book.total} studied", ""]
    if book.next is not None:
        lines.append(f"- next: {book.next.number}. {book.next.note.title}")
    elif any(item.in_cycle and item.state == "ai_draft" for item in book.chapters):
        lines.append("- some chapters require each other: run workbook doctor")
    elif book.total == 0:
        lines.append("- every chapter is retired")
    elif book.studied == book.total:
        lines.append("- every chapter is studied")
    else:
        lines.append("- the remaining chapters wait on others")
    if book.changed:
        lines.append("- updated since you studied it: " + ", ".join(item.note.title for item in book.changed))
    return lines + [""]


def overview_markdown(data: ProjectOverview, pieces_status: str | list[str] | None = None) -> str:
    """The overview as Markdown; pieces_status is a message, or one line per piece once checked."""
    def items(notes: list[Note], empty: str) -> list[str]:
        return [f"- {note.title}" for note in notes] or [f"- {empty}"]

    lines = book_lines(data.book) if data.book is not None else []
    lines += ["## Tasks in progress", ""]
    lines += items(data.learning, "none")
    lines += ["", "## Ready to execute", ""]
    lines += items(data.ready, "none")
    lines += ["", f"## Notes to review: {len(data.due)}", ""]
    lines += items(data.due[:10], "nothing to review today")
    if len(data.due) > 10:
        lines.append(f"- … and {len(data.due) - 10} more")
    lines += ["", f"## To make yours: {len(data.ai_written)}", ""]
    lines += items(data.ai_written[:10], "none")
    if len(data.ai_written) > 10:
        lines.append(f"- … and {len(data.ai_written) - 10} more")
    lines += ["", "## Pieces", ""]
    if not data.pieces:
        lines.append("- no pieces")
    elif isinstance(pieces_status, list):
        lines += pieces_status
    else:
        lines.append(f"- {_plural(len(data.pieces), 'piece', 'pieces')}: {pieces_status or ''}".rstrip(": "))
    lines += ["", f"## Updated in the last {RECENT_DAYS} days", ""]
    lines += items(data.recent, "none")
    return "\n".join(lines) + "\n"
