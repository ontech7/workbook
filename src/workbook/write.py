import re
import unicodedata
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

from workbook.book import valid_order
from workbook.note import BOOK_FOLDER, TASKS_FOLDER, Note, parse_note, render_note
from workbook.store import BrokenHeader, InvalidValue, NoteExists, Workbook, note_tags
from workbook.sync import wait_for_rebase
from workbook.templates import (
    BOOL_FIELDS,
    CLEARABLE_FIELDS,
    DATE_FIELDS,
    ENUM_FIELDS,
    INT_FIELDS,
    KINDS,
    LIST_FIELDS,
    PROTECTED_FIELDS,
    TOPIC_KINDS,
    canonical_heading,  # COMPAT(0.6): remove
    default_meta,
    heading_indexes,
    heading_name,
    render_body,
    same_heading,
)

PROJECT_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]*")
KEY_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
LIST_ITEM = re.compile(r"\s*([-*+]|\d+[.)])\s")
ORDER_ERROR = "order needs a whole number from 1 up, not {!r}"


def slugify(text: str, max_len: int = 60) -> str:
    decomposed = unicodedata.normalize("NFKD", text.replace("&", " and "))
    ascii_text = "".join(char for char in decomposed if not unicodedata.combining(char)).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    return slug[:max_len].rstrip("-")


def parse_assignment(raw: str) -> tuple[str, str, str]:
    position = raw.find("=")
    if position <= 0:
        raise InvalidValue(f"invalid assignment: {raw!r} (use key=value, key+=value or key-=value)")
    key, op = raw[:position], "="
    if key[-1] in "+-":
        key, op = key[:-1], key[-1] + "="
    key = key.strip()
    if not KEY_PATTERN.fullmatch(key):
        raise InvalidValue(f"invalid key: {key!r}")
    return key, op, raw[position + 1 :].strip()


def _coerce(key: str, value: str) -> Any:
    if key in BOOL_FIELDS:
        lowered = value.lower()
        if lowered not in ("true", "false"):
            raise InvalidValue(f"{key} takes only true or false, not {value!r}")
        return lowered == "true"
    if key in ENUM_FIELDS:
        allowed = ENUM_FIELDS[key]
        if value not in allowed:
            raise InvalidValue(f"invalid value for {key}: {value!r} (allowed: {', '.join(sorted(allowed))})")
        return value
    if key in INT_FIELDS:
        try:
            return int(value)
        except ValueError as error:
            raise InvalidValue(f"{key} needs a whole number, not {value!r}") from error
    if key in DATE_FIELDS:
        try:
            return date.fromisoformat(value)
        except ValueError as error:
            raise InvalidValue(f"{key} needs a date as YYYY-MM-DD, not {value!r}") from error
    return value or None


def apply_assignments(meta: dict[str, Any], assignments: Sequence[str]) -> dict[str, Any]:
    result = dict(meta)
    for raw in assignments:
        key, op, value = parse_assignment(raw)
        if key in PROTECTED_FIELDS:
            raise InvalidValue(f"the field {key} is not changed by hand")
        if key in LIST_FIELDS:
            current = result.get(key)
            items = list(current) if isinstance(current, list) else ([] if current is None else [current])
            if op == "=":
                items = [item.strip() for item in value.split(",") if item.strip()]
            elif op == "+=":
                if value and value not in items:
                    items.append(value)
            else:
                items = [item for item in items if item != value]
            result[key] = items
            continue
        if op != "=":
            raise InvalidValue(f"{op} works only on list fields, not on {key}")
        if key in CLEARABLE_FIELDS and not value:
            result.pop(key, None)
            continue
        result[key] = _coerce(key, value)
    return result


def write_text(path: Path, text: str) -> None:
    wait_for_rebase()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def next_order(wb: Workbook, project: str) -> int:
    """The `order` a new chapter gets: one more than the highest valid `order` among the project's chapters, else 1."""
    orders = [
        note.meta["order"]
        for note in wb.notes()
        if note.project == project and note.kind == "chapter" and valid_order(note.meta.get("order"))
    ]
    return max(orders, default=0) + 1


def new_note(
    wb: Workbook,
    kind: str,
    project: str,
    title: str,
    *,
    topic: str | None = None,
    slug: str | None = None,
    assignments: Sequence[str] = (),
    body: str | None = None,
    today: date,
) -> Note:
    if kind not in KINDS:
        raise InvalidValue(f"invalid kind: {kind!r} (allowed: {', '.join(KINDS)})")
    if not PROJECT_PATTERN.fullmatch(project):
        raise InvalidValue(f"invalid project: {project!r} (lowercase letters, digits and hyphens only)")
    if not title.strip():
        raise InvalidValue("a title is needed")
    slug_value = slugify(slug or title)
    if not slug_value:
        raise InvalidValue("the title gives no slug: pass --slug")
    if kind in TOPIC_KINDS:
        topic_slug = slugify(topic or "")
        if not topic_slug:
            raise InvalidValue("--topic is needed for a concept or a piece")
        if topic_slug in (BOOK_FOLDER, TASKS_FOLDER):
            raise InvalidValue(
                f"{topic_slug!r} cannot be a topic: that folder holds the project's {topic_slug}, pick another name"
            )
        folder, stem = topic_slug, slug_value
    elif kind == "chapter":
        topic_slug = None
        folder, stem = BOOK_FOLDER, slug_value
    else:
        topic_slug = None
        folder, stem = TASKS_FOLDER, f"{today.isoformat()}-{slug_value}"

    note_id = f"{project}/{stem}"
    existing = wb.paths_for(note_id)
    if existing:
        raise NoteExists(f"the note {note_id} already exists: {existing[0]}", existing[0])

    meta = apply_assignments(default_meta(kind, project, title, topic_slug, today), assignments)
    if kind == "chapter":
        meta["origin"] = "ai"
        if meta.get("order") is None:
            meta["order"] = next_order(wb, project)
        elif not valid_order(meta["order"]):
            raise InvalidValue(ORDER_ERROR.format(meta["order"]))
    path = wb.root / project / folder / f"{stem}.md"
    write_text(path, render_note(meta, render_body(kind, body)))
    return parse_note(path, wb.root)


def _text_lines(text: str) -> list[str]:
    return [line if line.endswith("\n") else line + "\n" for line in text.strip("\n").splitlines(keepends=True)]


def _with_final_newline(text: str) -> str:
    return text if not text or text.endswith("\n") else text + "\n"


def _append_block(body: str, heading: str, text: str) -> str:
    base = _with_final_newline(body)
    separator = "" if not base or base.endswith("\n\n") else "\n"
    return base + separator + f"## {heading}\n\n" + "".join(_text_lines(text))


def insert_in_section(body: str, section: str, text: str) -> str:
    """Insert text at the end of the level-2 section named `section`; existing lines are never changed."""
    lines = _with_final_newline(body).splitlines(keepends=True)
    indexes = heading_indexes(lines)
    start = next((index for index in indexes if same_heading(heading_name(lines[index]), section)), None)
    if start is None:
        # COMPAT(0.6): remove canonical_heading — a skill still on the 0.4 text passes an Italian name.
        return _append_block(body, canonical_heading(section.strip()), text)

    end = next((index for index in indexes if index > start), len(lines))
    content = [index for index in range(start + 1, end) if lines[index].strip()]
    new_lines = _text_lines(text)
    if content:
        position = content[-1] + 1
        both_lists = LIST_ITEM.match(lines[content[-1]]) and LIST_ITEM.match(new_lines[0])
        block = new_lines if both_lists else ["\n", *new_lines]
    else:
        position = start + 1
        block = ["\n", *new_lines]
    if position < len(lines) and lines[position].startswith("## "):
        block.append("\n")
    return "".join(lines[:position] + block + lines[position:])


def append_dated_section(body: str, heading: str, text: str, today: date) -> str:
    """A new `## <heading> (YYYY-MM-DD)` section at the end; an Italian heading name is written in English."""
    name = canonical_heading(heading.strip())  # COMPAT(0.6): remove canonical_heading
    return _append_block(body, f"{name} ({today.isoformat()})", text)


def _ensure_writable(note: Note) -> None:
    if not note.writable:
        raise BrokenHeader(f"{note.path} is not in UTF-8: convert it before changing it")


def _write_note(note: Note, meta: dict[str, Any] | None, body: str) -> None:
    if meta is not None:
        text = render_note(meta, body)
    elif note.header_broken:
        text = note.header_text + body
    else:
        text = body
    write_text(note.path, text)


def append_to_note(
    wb: Workbook,
    note_id: str,
    text: str,
    *,
    section: str | None = None,
    heading: str | None = None,
    today: date,
) -> Note:
    if (section is None) == (heading is None):
        raise InvalidValue("pass exactly one of --section and --heading")
    if not text.strip():
        raise InvalidValue("empty text: nothing to add")
    note = wb.get(note_id)
    _ensure_writable(note)
    if section is not None:
        body = insert_in_section(note.body, section, text)
    else:
        body = append_dated_section(note.body, heading or "", text, today)
    meta = {**note.meta, "updated": today} if note.has_header else None
    _write_note(note, meta, body)
    return parse_note(note.path, wb.root)


def set_fields(
    wb: Workbook, note_id: str, assignments: Sequence[str], *, today: date, keep_updated: bool = False
) -> Note:
    """Change header fields; the body is kept byte for byte. keep_updated: leave `updated` alone (review only)."""
    if not assignments:
        raise InvalidValue("nothing to change: pass at least one field=value")
    note = wb.get(note_id)
    _ensure_writable(note)
    if note.header_broken:
        raise BrokenHeader(f"broken header in {note.path} ({note.warning}): fix it by hand")
    if note.has_header:
        base = dict(note.meta)
    else:
        base = {"title": note.path.stem, "kind": note.kind, "project": note.project}
        if note.topic:
            base["topic"] = note.topic
    meta = apply_assignments(base, assignments)
    assigns_order = any(parse_assignment(raw)[0] == "order" for raw in assignments)
    if note.kind == "chapter" and assigns_order and not valid_order(meta.get("order")):
        raise InvalidValue(ORDER_ERROR.format(meta.get("order")))
    if not keep_updated:
        meta["updated"] = today
    _write_note(note, meta, note.body)
    return parse_note(note.path, wb.root)


def merge_tags(wb: Workbook, project: str, old: str, new: str, *, today: date) -> tuple[list[str], list[str]]:
    """Replace tag old with new in every note of project; only headers change. Returns (changed, skipped) IDs."""
    if not old.strip() or not new.strip():
        raise InvalidValue("need two tags: --merge <old> <new>")
    changed: list[str] = []
    skipped: list[str] = []
    for note in wb.notes():
        if note.project != project:
            continue
        tags = note_tags(note)
        if old not in tags:
            continue
        if note.header_broken or not note.writable:
            skipped.append(note.id)
            continue
        merged = list(dict.fromkeys(new if tag == old else tag for tag in tags))
        set_fields(wb, note.id, [f"tags={','.join(merged)}"], today=today)
        changed.append(note.id)
    return changed, skipped
