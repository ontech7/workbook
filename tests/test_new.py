from datetime import date

import pytest
from conftest import read, write

from workbook.store import InvalidValue, NoteExists, Workbook
from workbook.templates import (
    CHAPTER_KEYS,
    CHAPTER_SECTIONS,
    CONCEPT_KEYS,
    CONCEPT_SECTIONS,
    PIECE_KEYS,
    PIECE_SECTIONS,
    TASK_SECTIONS,
)
from workbook.write import apply_assignments, new_note, next_order, slugify

TODAY = date(2026, 12, 3)


def headings(body: str) -> list[str]:
    return [line[3:].strip() for line in body.splitlines() if line.startswith("## ")]


def test_slugify():
    assert slugify("R&D (research and development)") == "r-and-d-research-and-development"
    assert slugify("Café déjà") == "cafe-deja"
    assert slugify("  --x--  ") == "x"
    long_slug = slugify("word " * 15)
    assert len(long_slug) <= 60
    assert not long_slug.endswith("-")


def test_new_concept(root):
    note = new_note(
        Workbook(root), "concept", "ledger", "R&D (research and development)",
        topic="Invoicing", slug="r-and-d", today=TODAY,
    )
    assert note.path == root / "ledger" / "invoicing" / "r-and-d.md"
    assert note.id == "ledger/r-and-d"
    assert tuple(note.meta) == CONCEPT_KEYS
    assert note.meta["understanding"] == "base"
    assert note.meta["topic"] == "invoicing"
    assert note.meta["created"] == TODAY
    assert note.meta["updated"] == TODAY
    assert headings(note.body) == list(CONCEPT_SECTIONS)


def test_new_task_path(root):
    note = new_note(
        Workbook(root), "task", "ledger", "Column report (LDG-3670)",
        slug="ldg-3670-column-report", assignments=["ticket=LDG-3670"], today=TODAY,
    )
    assert note.path == root / "ledger" / "tasks" / "2026-12-03-ldg-3670-column-report.md"
    assert note.meta["ticket"] == "LDG-3670"
    assert note.meta["status"] == "learning"
    assert note.meta["level"] is None
    assert headings(note.body) == list(TASK_SECTIONS)


def test_task_slug_defaults_to_title(root):
    note = new_note(Workbook(root), "task", "ledger", "Column report", today=TODAY)
    assert note.id == "ledger/2026-12-03-column-report"


def test_concept_requires_topic(root):
    with pytest.raises(InvalidValue):
        new_note(Workbook(root), "concept", "ledger", "R&D", today=TODAY)


def test_refuses_existing_id_in_any_topic(root):
    existing = write(root, "ledger/other/r-and-d.md", "x\n")
    with pytest.raises(NoteExists) as error:
        new_note(Workbook(root), "concept", "ledger", "R&D", topic="invoicing", slug="r-and-d", today=TODAY)
    assert error.value.path == existing
    assert read(existing) == "x\n"


def test_fills_sections_from_given_body(root):
    note = new_note(
        Workbook(root), "concept", "ledger", "R&D", topic="invoicing", today=TODAY,
        body="Preamble\n\n## analogy \nLike buying a house\n\n## Extra\nz\n",
    )
    names = headings(note.body)
    assert names == [*CONCEPT_SECTIONS, "Extra"]
    analogy = note.body.split("## Analogy\n", 1)[1].split("## ", 1)[0]
    assert "Like buying a house" in analogy
    assert note.body.startswith("Preamble\n")
    assert note.body.rstrip("\n").endswith("z")


def test_new_concept_has_english_sections(root):
    note = new_note(Workbook(root), "concept", "ledger", "R&D", topic="invoicing", today=TODAY)
    assert headings(note.body) == [
        "Summary", "Analogy", "Real example", "In the project", "Questions and answers", "Sources",
    ]


def test_italian_given_headings_land_under_english_template_sections(root):
    note = new_note(
        Workbook(root), "task", "ledger", "Scheda", today=TODAY,
        body="## Obiettivo\nSemplificare\n\n## Decisioni\n- scelta\n",
    )
    assert headings(note.body) == [*TASK_SECTIONS]
    assert "## Goal\n\nSemplificare\n" in note.body
    assert "## Decisions\n\n- scelta\n" in note.body


def test_assignments():
    meta = apply_assignments({"aliases": []}, ["aliases=R&D, research,", "bookmark=true"])
    assert meta["aliases"] == ["R&D", "research"]
    assert meta["bookmark"] is True
    with pytest.raises(InvalidValue):
        apply_assignments({}, ["level=medium"])
    with pytest.raises(InvalidValue):
        apply_assignments({}, ["kind=task"])
    with pytest.raises(InvalidValue):
        apply_assignments({}, ["no-equals"])


def test_unknown_keys_are_strings():
    assert apply_assignments({}, ["color=blue"]) == {"color": "blue"}


def test_bad_project_slug(root):
    with pytest.raises(InvalidValue):
        new_note(Workbook(root), "concept", "Ledger!", "R&D", topic="invoicing", today=TODAY)


def test_new_piece(root):
    note = new_note(
        Workbook(root), "piece", "ledger", "Year picker for the export",
        topic="search-filters", slug="year-picker-export",
        assignments=["files=services/ledger-api/src/a.tsx", "commits=services/ledger-api@2a4bfa1c"],
        today=TODAY,
    )
    assert note.path == root / "ledger" / "search-filters" / "year-picker-export.md"
    assert note.kind == "piece"
    assert tuple(note.meta) == PIECE_KEYS
    assert note.meta["files"] == ["services/ledger-api/src/a.tsx"]
    assert note.meta["commits"] == ["services/ledger-api@2a4bfa1c"]
    assert note.meta["checked"] == TODAY
    assert note.meta["understanding"] == "base"
    assert headings(note.body) == list(PIECE_SECTIONS)


def test_piece_requires_topic(root):
    with pytest.raises(InvalidValue):
        new_note(Workbook(root), "piece", "ledger", "X", today=TODAY)


def test_piece_refuses_existing_concept_id(root):
    existing = write(root, "ledger/search-filters/search-with-synonyms.md", "---\ntitle: Synonyms\nkind: concept\n---\n")
    with pytest.raises(NoteExists) as error:
        new_note(Workbook(root), "piece", "ledger", "Synonyms", topic="search-filters", slug="search-with-synonyms", today=TODAY)
    assert error.value.path == existing


def test_task_has_pieces_key(root):
    note = new_note(Workbook(root), "task", "ledger", "T", today=TODAY)
    keys = list(note.meta)
    assert keys.index("pieces") == keys.index("concepts") + 1
    assert note.meta["pieces"] == []


def test_new_notes_have_no_origin_unless_given(root):
    plain = new_note(Workbook(root), "concept", "ledger", "A", topic="billing", today=TODAY)
    assert "origin" not in plain.meta
    ai = new_note(Workbook(root), "piece", "ledger", "B", topic="billing", assignments=["origin=ai"], today=TODAY)
    assert ai.meta["origin"] == "ai"


def test_task_has_branch_after_ticket(root):
    note = new_note(
        Workbook(root), "task", "atlas", "Rework", assignments=["branch=feat/frontend-rework"], today=TODAY
    )
    keys = list(note.meta)
    assert keys.index("branch") == keys.index("ticket") + 1
    assert note.meta["branch"] == "feat/frontend-rework"


def test_new_chapter_goes_to_the_book(root):
    note = new_note(Workbook(root), "chapter", "ledger", "I ruoli", today=TODAY)
    assert note.path == root / "ledger" / "book" / "i-ruoli.md"
    assert note.id == "ledger/i-ruoli"
    assert note.kind == "chapter"
    assert note.topic is None
    assert note.meta["order"] == 1
    assert note.meta["origin"] == "ai"
    assert note.meta["requires"] == []
    assert note.meta["checked"] == TODAY
    assert headings(note.body) == list(CHAPTER_SECTIONS)
    assert [key for key in note.meta if key != "origin"] == list(CHAPTER_KEYS)


def test_new_chapter_ignores_topic(root):
    note = new_note(Workbook(root), "chapter", "ledger", "I ruoli", topic="billing", today=TODAY)
    assert note.path == root / "ledger" / "book" / "i-ruoli.md"
    assert "topic" not in note.meta


def test_new_chapter_orders_after_the_last(root):
    wb = Workbook(root)
    first = new_note(wb, "chapter", "ledger", "Uno", today=TODAY)
    second = new_note(wb, "chapter", "ledger", "Due", today=TODAY)
    assert (first.meta["order"], second.meta["order"]) == (1, 2)
    seven = new_note(wb, "chapter", "ledger", "Sette", assignments=["order=7"], today=TODAY)
    assert seven.meta["order"] == 7
    assert new_note(wb, "chapter", "ledger", "Otto", today=TODAY).meta["order"] == 8
    assert new_note(wb, "chapter", "atlas", "Primo", today=TODAY).meta["order"] == 1


def test_next_order_skips_invalid_orders(root):
    write(root, "ledger/book/a.md", "---\ntitle: A\nkind: chapter\norder: 3\n---\n")
    write(root, "ledger/book/b.md", "---\ntitle: B\nkind: chapter\norder: '9'\n---\n")
    write(root, "ledger/book/c.md", "---\ntitle: C\nkind: chapter\norder: true\n---\n")
    write(root, "ledger/book/d.md", "---\ntitle: D\nkind: chapter\norder: -4\n---\n")
    write(root, "ledger/book/e.md", "---\ntitle: E\nkind: chapter\n---\n")
    write(root, "ledger/billing/f.md", "---\ntitle: F\nkind: concept\norder: 50\n---\n")
    assert next_order(Workbook(root), "ledger") == 4
    assert next_order(Workbook(root), "atlas") == 1


def test_new_chapter_is_always_a_draft(root):
    note = new_note(Workbook(root), "chapter", "ledger", "I ruoli", assignments=["origin="], today=TODAY)
    assert note.meta["origin"] == "ai"


@pytest.mark.parametrize("value", ["0", "-1", "abc"])
def test_new_chapter_rejects_a_bad_order(root, value):
    with pytest.raises(InvalidValue):
        new_note(Workbook(root), "chapter", "ledger", "I ruoli", assignments=[f"order={value}"], today=TODAY)
    assert not (root / "ledger").exists()


def test_new_chapter_slug_taken_by_a_concept(root):
    existing = write(root, "ledger/access/i-ruoli.md", "---\ntitle: I ruoli\nkind: concept\n---\n")
    with pytest.raises(NoteExists) as error:
        new_note(Workbook(root), "chapter", "ledger", "I ruoli", today=TODAY)
    assert error.value.path == existing
    assert not (root / "ledger" / "book").exists()


def test_task_has_chapters_key(root):
    note = new_note(Workbook(root), "task", "ledger", "T", today=TODAY)
    keys = list(note.meta)
    assert keys.index("chapters") == keys.index("pieces") + 1
    assert note.meta["chapters"] == []


@pytest.mark.parametrize("kind", ["concept", "piece"])
@pytest.mark.parametrize("topic", ["book", "tasks", "Book"])
def test_book_and_tasks_are_not_topics(root, kind, topic):
    with pytest.raises(InvalidValue, match="cannot be a topic"):
        new_note(Workbook(root), kind, "ledger", "Roles", topic=topic, today=TODAY)
    assert not (root / "ledger").exists()
