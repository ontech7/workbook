from datetime import date

import pytest
from conftest import read, write
from helpers import assert_insert_only

from workbook.note import parse_note
from workbook.store import BrokenHeader, InvalidValue, Workbook
from workbook.templates import render_body
from workbook.write import (
    append_dated_section,
    append_to_note,
    apply_assignments,
    insert_in_section,
    set_fields,
)

TODAY = date(2026, 12, 3)
HEADER = "---\ntitle: Report\nkind: task\nupdated: 2026-11-01\ntags: [deal]\n---\n"


def test_inserts_before_next_heading():
    body = "## Decisions\n\n- old\n\n## Questions for colleagues\n\n- [ ] who?\n"
    result = insert_in_section(body, "Decisions", "- new")
    assert result == "## Decisions\n\n- old\n- new\n\n## Questions for colleagues\n\n- [ ] who?\n"


def test_list_after_list_has_no_blank_line():
    result = insert_in_section("## Questions for colleagues\n- [ ] a\n", "Questions for colleagues", "- [ ] b")
    assert result == "## Questions for colleagues\n- [ ] a\n- [ ] b\n"


def test_paragraph_after_paragraph_has_blank_line():
    result = insert_in_section("## Goal\n\nFirst paragraph.\n", "Goal", "Second paragraph.")
    assert result == "## Goal\n\nFirst paragraph.\n\nSecond paragraph.\n"


def test_empty_section():
    body = "## Decisions\n\n## Sources\n"
    assert insert_in_section(body, "Decisions", "- first") == "## Decisions\n\n- first\n\n## Sources\n"


def test_empty_section_at_end_without_newline():
    assert insert_in_section("## Decisions", "Decisions", "- first") == "## Decisions\n\n- first\n"


def test_heading_right_after_content_gets_separated():
    body = "## Decisions\n- a\n## Sources\n"
    assert insert_in_section(body, "Decisions", "Remark") == "## Decisions\n- a\n\nRemark\n\n## Sources\n"


def test_ignores_headings_inside_code_fences():
    body = "## What it touches\n\n```md\n## Decisions\n```\n\n## Decisions\n\n- real\n"
    result = insert_in_section(body, "Decisions", "- new")
    assert result == "## What it touches\n\n```md\n## Decisions\n```\n\n## Decisions\n\n- real\n- new\n"


def test_section_match_ignores_case_and_spaces():
    assert insert_in_section("## Decisions\n", "decisions ", "- a") == "## Decisions\n\n- a\n"


def test_missing_section_is_created_at_end():
    result = insert_in_section("## Goal\n\nx\n", "Open questions", "- why?")
    assert result == "## Goal\n\nx\n\n## Open questions\n\n- why?\n"


def test_dated_section():
    result = append_dated_section("## Sources\n\n- a\n", "Correction", "The margin was clear.", TODAY)
    assert result.endswith("\n\n## Correction (2026-12-03)\n\nThe margin was clear.\n")


def test_dated_heading_uses_iso_date(root):
    write(root, "ledger/tasks/x.md", HEADER + render_body("task", None))
    note = append_to_note(Workbook(root), "ledger/x", "- done", heading="Update", today=date(2026, 12, 9))
    assert "\n## Update (2026-12-09)\n\n- done\n" in note.body


def test_append_section_english_name_goes_into_italian_section(root):  # COMPAT(0.6): remove
    write(root, "ledger/tasks/x.md", HEADER + "## Decisioni\n\n- a\n")
    note = append_to_note(Workbook(root), "ledger/x", "- b", section="Decisions", today=TODAY)
    assert note.body.count("## Decisioni\n") == 1
    assert "## Decisions" not in note.body
    assert note.body == "## Decisioni\n\n- a\n- b\n"



def test_italian_dated_heading_is_written_in_english(root):  # COMPAT(0.6): remove
    """A session still on the 0.4 skill text passes «Aggiornamento»: new headings are always English."""
    write(root, "ledger/tasks/x.md", HEADER + render_body("task", None))
    note = append_to_note(Workbook(root), "ledger/x", "- done", heading="Aggiornamento", today=date(2026, 12, 9))
    assert "\n## Update (2026-12-09)\n\n- done\n" in note.body
    assert "Aggiornamento" not in note.body


def test_italian_missing_section_is_created_in_english(root):  # COMPAT(0.6): remove
    write(root, "ledger/tasks/x.md", HEADER + "## Goal\n\nx\n")
    note = append_to_note(Workbook(root), "ledger/x", "- why?", section="Domande aperte", today=TODAY)
    assert note.body == "## Goal\n\nx\n\n## Open questions\n\n- why?\n"


def test_italian_section_name_still_finds_the_italian_section(root):  # COMPAT(0.6): remove
    write(root, "ledger/tasks/x.md", HEADER + "## Decisioni\n\n- a\n")
    note = append_to_note(Workbook(root), "ledger/x", "- b", section="Decisioni", today=TODAY)
    assert note.body == "## Decisioni\n\n- a\n- b\n"

BODIES = {
    "template": render_body("task", None),
    "no-final-newline": "## Decisions\n- a",
    "trailing-spaces": "## Decisions  \ntext with spaces   \n\n## Sources\n",
    "subheadings": "## Decisions\n### Sub\nx\n## Sources\ny\n",
    "fences": "## What it touches\n~~~\n## Decisions fake\n~~~\n## Decisions\nreal\n",
    "messy": "Preamble\n\n\n## decisions\n\n\n- one\n\n\n## Other\n## Sources",
    "no-section": "Only free text\nwithout headings",
    "empty": "",
}


@pytest.mark.parametrize("name", sorted(BODIES))
def test_append_is_insert_only(name):
    body = BODIES[name]
    assert_insert_only(body, insert_in_section(body, "Decisions", "- new\n- and another"))
    assert_insert_only(body, append_dated_section(body, "Follow-up", "text", TODAY))


def test_append_updates_updated(root):
    write(root, "ledger/tasks/x.md", HEADER + render_body("task", None))
    note = append_to_note(Workbook(root), "ledger/x", "- decided", section="Decisions", today=TODAY)
    assert note.meta["updated"] == TODAY
    assert note.meta["tags"] == ["deal"]
    assert "- decided" in note.body


def test_append_on_broken_header_keeps_header_bytes(root):
    header = "---\ntitle: [open\nupdated: 2026-11-01\n---\n"
    path = write(root, "ledger/tasks/x.md", header + "## Decisions\n")
    note = append_to_note(Workbook(root), "ledger/x", "- decided", section="Decisions", today=TODAY)
    text = read(path)
    assert text.startswith(header)
    assert "2026-12-03" not in text
    assert text.endswith("## Decisions\n\n- decided\n")
    assert note.warning


def test_append_on_headerless_note_adds_no_header(root):
    path = write(root, "ledger/invoicing/x.md", "## Sources\n")
    append_to_note(Workbook(root), "ledger/x", "- link", section="Sources", today=TODAY)
    assert read(path) == "## Sources\n\n- link\n"


def test_append_requires_one_of_section_heading(root):
    write(root, "ledger/tasks/x.md", HEADER)
    wb = Workbook(root)
    with pytest.raises(InvalidValue):
        append_to_note(wb, "ledger/x", "text", today=TODAY)
    with pytest.raises(InvalidValue):
        append_to_note(wb, "ledger/x", "text", section="Sources", heading="Follow-up", today=TODAY)


def test_append_empty_text(root):
    write(root, "ledger/tasks/x.md", HEADER)
    with pytest.raises(InvalidValue):
        append_to_note(Workbook(root), "ledger/x", "  \n", section="Sources", today=TODAY)


def test_set_preserves_body_bytes(root):
    body = "## Summary\n\n\n  text   with spaces  \n\n\nlast line without newline"
    write(root, "ledger/invoicing/x.md", "---\ntitle: X\nkind: concept\n---\n" + body)
    note = set_fields(Workbook(root), "ledger/x", ["bookmark=true"], today=TODAY)
    assert note.body == body
    assert note.meta["bookmark"] is True
    assert note.meta["updated"] == TODAY


def test_set_list_ops(root):
    write(root, "ledger/invoicing/x.md", "---\ntitle: X\ntags: [deal, invoicing]\nbookmark: true\n---\n")
    wb = Workbook(root)
    set_fields(wb, "ledger/x", ["used_in+=ledger/t"], today=TODAY)
    note = set_fields(wb, "ledger/x", ["used_in+=ledger/t", "tags-=deal", "bookmark=false"], today=TODAY)
    assert note.meta["used_in"] == ["ledger/t"]
    assert note.meta["tags"] == ["invoicing"]
    assert note.meta["bookmark"] is False


def test_set_rejects_protected_and_bad_enum(root):
    write(root, "ledger/invoicing/x.md", "---\ntitle: X\n---\n")
    wb = Workbook(root)
    with pytest.raises(InvalidValue):
        set_fields(wb, "ledger/x", ["project=other"], today=TODAY)
    with pytest.raises(InvalidValue):
        set_fields(wb, "ledger/x", ["understanding=medium"], today=TODAY)


def test_set_on_broken_header_raises(root):
    text = "---\ntitle: [open\n---\nbody\n"
    path = write(root, "ledger/invoicing/x.md", text)
    with pytest.raises(BrokenHeader):
        set_fields(Workbook(root), "ledger/x", ["bookmark=true"], today=TODAY)
    assert read(path) == text


def test_set_on_headerless_note_adds_header(root):
    body = "## My notes\n\nwritten by hand\n"
    path = write(root, "ledger/tasks/2026-12-01-x.md", body)
    set_fields(Workbook(root), "ledger/2026-12-01-x", ["bookmark=true"], today=TODAY)
    note = parse_note(path, root)
    assert note.body == body
    assert note.meta["title"] == "2026-12-01-x"
    assert note.meta["kind"] == "task"
    assert note.meta["bookmark"] is True


def test_nested_fences_are_followed_by_length():
    body = (
        "## What it touches\n\n````md\n```\n## Decisions\n```\n````\n\n"
        "## Decisions\n\n- real\n"
    )
    result = insert_in_section(body, "Decisions", "- new")
    assert result.endswith("## Decisions\n\n- real\n- new\n")
    assert result.count("- new") == 1


def test_backticks_with_inline_code_do_not_open_a_fence():
    body = "## What it touches\n\n```code``` inside a sentence\n\n## Decisions\n\n- real\n"
    result = insert_in_section(body, "Decisions", "- new")
    assert result.endswith("## Decisions\n\n- real\n- new\n")
    assert result.count("## Decisions") == 1


def test_non_utf8_note_refuses_writes(root):
    from workbook.store import WorkbookError

    path = root / "ledger" / "invoicing" / "latin.md"
    path.parent.mkdir(parents=True)
    original = "---\ntitle: Café\n---\n## Sources\n".encode("latin-1")
    path.write_bytes(original)
    wb = Workbook(root)
    with pytest.raises(WorkbookError):
        append_to_note(wb, "ledger/latin", "- x", section="Sources", today=TODAY)
    with pytest.raises(WorkbookError):
        set_fields(wb, "ledger/latin", ["bookmark=true"], today=TODAY)
    assert path.read_bytes() == original


def test_set_done_checked_and_pieces_on_v1_task(root):
    path = write(root, "ledger/tasks/2026-12-03-t.md", "---\ntitle: T\nkind: task\nstatus: ready\nconcepts: []\n---\n## Decisions\n\n- a\n")
    before = read(path)
    note = set_fields(Workbook(root), "ledger/2026-12-03-t", ["status=done", "pieces+=ledger/p"], today=TODAY)
    assert note.meta["status"] == "done"
    assert note.meta["pieces"] == ["ledger/p"]
    assert read(path).split("---\n", 2)[2] == before.split("---\n", 2)[2]


def test_checked_is_a_date():
    assert apply_assignments({}, ["checked=2026-12-04"]) == {"checked": date(2026, 12, 4)}
    with pytest.raises(InvalidValue):
        apply_assignments({}, ["checked=yesterday"])


def test_merge_tags_changes_only_headers(root):
    from workbook.write import merge_tags

    a = write(root, "ledger/billing/a.md", "---\ntitle: A\ntags: [search, ux]\n---\n## Summary\n\nsearch\n")
    write(root, "ledger/billing/b.md", "---\ntitle: B\ntags: [search, search-filters]\n---\nbody\n")
    broken = write(root, "ledger/billing/broken.md", "---\ntitle: [broken\ntags: [search]\n---\n")
    write(root, "atlas/x/c.md", "---\ntitle: C\ntags: [search]\n---\n")
    body_a = read(a).split("---\n", 2)[2]
    changed, skipped = merge_tags(Workbook(root), "ledger", "search", "search-filters", today=TODAY)
    assert changed == ["ledger/a", "ledger/b"] and skipped == []
    assert read(broken) == "---\ntitle: [broken\ntags: [search]\n---\n"
    assert Workbook(root).get("ledger/a").meta["tags"] == ["search-filters", "ux"]
    assert Workbook(root).get("ledger/b").meta["tags"] == ["search-filters"]
    assert Workbook(root).get("atlas/c").meta["tags"] == ["search"]
    assert read(a).split("---\n", 2)[2] == body_a


def test_origin_is_set_and_cleared(root):
    path = write(root, "ledger/billing/a.md", "---\ntitle: A\nkind: concept\n---\n## Summary\n\nx\n")
    body = read(path).split("---\n", 2)[2]
    note = set_fields(Workbook(root), "ledger/a", ["origin=ai"], today=TODAY)
    assert note.meta["origin"] == "ai" and note.ai_written
    note = set_fields(Workbook(root), "ledger/a", ["origin="], today=TODAY)
    assert "origin" not in note.meta and not note.ai_written
    assert "origin" not in read(path)
    assert read(path).split("---\n", 2)[2] == body


def test_origin_rejects_other_values():
    with pytest.raises(InvalidValue):
        apply_assignments({}, ["origin=user"])


def test_clearing_origin_that_is_not_there(root):
    write(root, "ledger/billing/a.md", "---\ntitle: A\nkind: concept\n---\n")
    note = set_fields(Workbook(root), "ledger/a", ["origin="], today=TODAY)
    assert "origin" not in note.meta


def test_other_fields_keep_origin(root):
    path = write(root, "ledger/billing/a.md", "---\ntitle: A\nkind: concept\norigin: ai\n---\n## Summary\n\nx\n")
    body = read(path).split("---\n", 2)[2]
    note = set_fields(Workbook(root), "ledger/a", ["tags+=deal"], today=TODAY)
    assert note.meta["origin"] == "ai"
    assert read(path).split("---\n", 2)[2] == body


def test_merge_tags_needs_two_tags(root):
    from workbook.write import merge_tags

    with pytest.raises(InvalidValue, match=r"need two tags: --merge <old> <new>"):
        merge_tags(Workbook(root), "ledger", "search", " ", today=TODAY)


def test_set_chapter_fields(root):
    write(root, "ledger/book/i-ruoli.md", "---\ntitle: I ruoli\nkind: chapter\norder: 1\nrequires: []\n---\n## Scope\n\nx\n")
    note = set_fields(
        Workbook(root),
        "ledger/i-ruoli",
        ["requires=ledger/a,ledger/b", "retired=2026-12-09", "changed_since_studied=true", "order=3"],
        today=TODAY,
    )
    assert note.meta["requires"] == ["ledger/a", "ledger/b"]
    assert note.meta["retired"] == date(2026, 12, 9)
    assert note.meta["changed_since_studied"] is True
    assert note.meta["order"] == 3
    again = set_fields(
        Workbook(root), "ledger/i-ruoli", ["superseded_by+=ledger/c", "changed_since_studied=false"], today=TODAY
    )
    assert again.meta["superseded_by"] == ["ledger/c"]
    assert again.meta["changed_since_studied"] is False
    with pytest.raises(InvalidValue):
        apply_assignments({}, ["order=first"])


def test_retired_can_be_cleared(root):
    """A retire is undone on the user's word: `retired=` removes the field, `superseded_by=` empties the list."""
    path = write(root, "ledger/book/a.md", "---\ntitle: A\nkind: chapter\norder: 1\n---\n## Scope\n\nx\n")
    body = read(path).split("---\n", 2)[2]
    set_fields(Workbook(root), "ledger/a", ["retired=2026-12-09", "superseded_by=ledger/b"], today=TODAY)
    note = set_fields(Workbook(root), "ledger/a", ["retired=", "superseded_by="], today=TODAY)
    assert "retired" not in note.meta
    assert note.meta["superseded_by"] == []
    assert "retired" not in read(path)
    assert read(path).split("---\n", 2)[2] == body


@pytest.mark.parametrize("value", ["0", "-2"])
def test_set_rejects_an_order_below_one_on_a_chapter(root, value):
    path = write(root, "ledger/book/a.md", "---\ntitle: A\nkind: chapter\norder: 1\n---\n## Scope\n\nx\n")
    before = read(path)
    with pytest.raises(InvalidValue, match="order needs a whole number from 1 up"):
        set_fields(Workbook(root), "ledger/a", [f"order={value}"], today=TODAY)
    assert read(path) == before


def test_set_on_a_chapter_without_a_valid_order_still_works(root):
    """Only an `order` this call assigns is checked: other fields go on writing on a chapter doctor flags."""
    write(root, "ledger/book/a.md", "---\ntitle: A\nkind: chapter\norder: 0\norigin: ai\n---\n## Scope\n\nx\n")
    note = set_fields(Workbook(root), "ledger/a", ["origin="], today=TODAY)
    assert "origin" not in note.meta and note.meta["order"] == 0
