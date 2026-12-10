from conftest import write

from workbook.note import BOOK_FOLDER, parse_note, render_note, split_front_matter
from workbook.templates import (
    ITALIAN_HEADINGS,
    SYSTEM_HEADINGS,
    canonical_heading,
    same_heading,
    sections_for,
)


def test_parses_header_and_body(root):
    text = "---\ntitle: R&D\nkind: concept\n---\n## Summary\nx\n"
    note = parse_note(write(root, "ledger/invoicing/r-and-d.md", text), root)
    assert note.meta["title"] == "R&D"
    assert note.body == "## Summary\nx\n"
    assert note.header_text == "---\ntitle: R&D\nkind: concept\n---\n"
    assert note.has_header and not note.header_broken and note.warning is None


def test_missing_header_uses_file_stem(root):
    text = "## Summary\n"
    note = parse_note(write(root, "ledger/invoicing/r-and-d.md", text), root)
    assert note.title == "r-and-d"
    assert note.warning == "missing header"
    assert not note.has_header and not note.header_broken
    assert note.body == text


def test_unclosed_header_is_broken(root):
    text = "---\ntitle: x\n## Summary\n"
    note = parse_note(write(root, "ledger/invoicing/x.md", text), root)
    assert note.header_broken
    assert note.body == text
    assert note.warning.startswith("unclosed header")


def test_invalid_yaml_keeps_raw_header(root):
    text = "---\ntitle: [open\n---\nbody\n"
    note = parse_note(write(root, "ledger/invoicing/x.md", text), root)
    assert note.header_broken
    assert note.warning.startswith("invalid header")
    assert note.header_text == "---\ntitle: [open\n---\n"
    assert note.body == "body\n"


def test_non_mapping_header_is_broken(root):
    note = parse_note(write(root, "ledger/invoicing/x.md", "---\n- a\n---\n"), root)
    assert note.header_broken
    assert note.warning.startswith("invalid header")


def test_bom_and_crlf(root):
    text = "﻿---\r\ntitle: X\r\n---\r\nbody\r\n"
    note = parse_note(write(root, "ledger/invoicing/x.md", text), root)
    assert note.meta["title"] == "X"
    assert note.body == "body\r\n"
    assert note.header_text == "﻿---\r\ntitle: X\r\n---\r\n"


def test_empty_file(root):
    note = parse_note(write(root, "ledger/invoicing/empty.md", ""), root)
    assert note.title == "empty"
    assert note.warning == "missing header"
    assert note.body == ""


def test_id_project_topic_kind_from_path(root):
    concept = parse_note(write(root, "ledger/invoicing/r-and-d.md", "x\n"), root)
    assert concept.id == "ledger/r-and-d"
    assert concept.project == "ledger"
    assert concept.topic == "invoicing"
    assert concept.kind == "concept"
    task = parse_note(write(root, "ledger/tasks/2026-12-03-x.md", "x\n"), root)
    assert task.id == "ledger/2026-12-03-x"
    assert task.kind == "task"
    assert task.topic is None


def test_file_directly_in_project_has_no_topic(root):
    note = parse_note(write(root, "ledger/loose.md", "x\n"), root)
    assert note.topic is None
    assert note.kind == "concept"


def test_header_kind_wins_over_folder(root):
    text = "---\nkind: task\n---\n"
    note = parse_note(write(root, "ledger/invoicing/x.md", text), root)
    assert note.kind == "task"


def test_render_roundtrip():
    text = render_note({"title": "é", "aliases": ["R&D", "research"]}, "body\n")
    assert "aliases: [R&D, research]" in text
    assert "title: é" in text
    _, _, body = split_front_matter(text)
    assert body == "body\n"


def test_render_scalar_only_header_is_block_style():
    text = render_note({"title": "x", "kind": "concept", "bookmark": False}, "")
    assert text == "---\ntitle: x\nkind: concept\nbookmark: false\n---\n"


def test_render_never_writes_yaml_aliases():
    from datetime import date

    same_day = date(2026, 12, 3)
    tags = ["deal"]
    text = render_note({"created": same_day, "updated": same_day, "tags": tags, "aliases": tags}, "")
    assert "&id" not in text and "*id" not in text
    assert "created: 2026-12-03\nupdated: 2026-12-03\n" in text
    assert "tags: [deal]\naliases: [deal]\n" in text


def test_impossible_date_is_a_broken_header(root):
    from workbook.store import Workbook

    write(root, "ledger/invoicing/x.md", "---\ntitle: X\nupdated: 2026-02-30\n---\nTotals\n")
    note = parse_note(root / "ledger/invoicing/x.md", root)
    assert note.header_broken
    assert note.warning.startswith("invalid header")
    assert [hit.note.id for hit in Workbook(root).search("totals")] == ["ledger/x"]


def test_non_utf8_file_is_readable_and_flagged(root):
    path = root / "ledger" / "invoicing" / "latin.md"
    path.parent.mkdir(parents=True)
    path.write_bytes("---\ntitle: Café\n---\ncafé\n".encode("latin-1"))
    note = parse_note(path, root)
    assert not note.writable
    assert "UTF-8" in note.warning


def test_date_keys_become_strings(root):
    note = parse_note(write(root, "ledger/invoicing/x.md", "---\ntitle: X\n2026-12-03: note\n---\n"), root)
    assert note.meta["2026-12-03"] == "note"


def test_piece_kind_from_header(root):
    path = write(root, "ledger/search-filters/p.md", "---\ntitle: P\nkind: piece\n---\n")
    assert parse_note(path, root).kind == "piece"


def test_unknown_kind_falls_back_to_folder(root):
    path = write(root, "ledger/search-filters/p.md", "---\ntitle: P\nkind: gadget\n---\n")
    assert parse_note(path, root).kind == "concept"


def test_same_heading_matches_italian_and_english():
    assert same_heading("Decisioni", "Decisions") and same_heading("domande  e risposte", "Questions and answers")
    assert same_heading("Decisions", "decisions ")
    assert not same_heading("Nel progetto (ledger)", "In the project")
    assert not same_heading("Decisioni", "Goal")


def test_canonical_heading():
    assert canonical_heading(" scelte  dell'AI ") == "AI choices"
    assert canonical_heading("Free text") == "Free text"
    assert canonical_heading("Aggiornamento (09/12/2026)") == "Aggiornamento (09/12/2026)"


def test_italian_headings_cover_every_structural_name():
    english = {name for kind in ("concept", "task", "piece") for name in sections_for(kind)} | set(SYSTEM_HEADINGS)
    assert set(ITALIAN_HEADINGS.values()) == english


def test_book_folder_kind(root):
    bare = parse_note(write(root, "ledger/book/x.md", "x\n"), root)
    assert bare.kind == "chapter"
    assert bare.topic is None
    assert bare.id == "ledger/x"
    concept = parse_note(write(root, "ledger/book/y.md", "---\ntitle: Y\nkind: concept\n---\n"), root)
    assert concept.kind == "concept"
    assert concept.topic is None
    assert BOOK_FOLDER == "book"
