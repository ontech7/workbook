from datetime import date

from conftest import write

from workbook.book import (
    STATE_LABELS,
    STATES,
    build_book,
    chapter_numbers,
    chapter_order,
    chapter_state,
    is_studied,
)
from workbook.store import Workbook
from workbook.write import new_note, set_fields

TODAY = date(2026, 12, 9)


def chapter(wb, title, *assignments):
    return new_note(wb, "chapter", "ledger", title, assignments=list(assignments), today=TODAY)


def study(wb, note, *assignments):
    set_fields(wb, note.id, ["origin=", *assignments], today=TODAY)


def ids(book):
    return [item.note.id for item in book.chapters]


def test_states(root):
    wb = Workbook(root)
    note = chapter(wb, "Roles")
    assert chapter_state(wb.get(note.id)) == "ai_draft"
    set_fields(wb, note.id, ["origin="], today=TODAY)
    assert chapter_state(wb.get(note.id)) == "studied"
    set_fields(wb, note.id, ["understanding=solid"], today=TODAY)
    assert chapter_state(wb.get(note.id)) == "solid"
    set_fields(wb, note.id, ["changed_since_studied=true"], today=TODAY)
    assert chapter_state(wb.get(note.id)) == "changed"
    set_fields(wb, note.id, ["retired=2026-12-09"], today=TODAY)
    assert chapter_state(wb.get(note.id)) == "retired"

    draft = chapter(wb, "Draft", "retired=2026-12-09")
    assert chapter_state(wb.get(draft.id)) == "retired"

    changed_draft = chapter(wb, "Changed draft", "changed_since_studied=true")
    assert wb.get(changed_draft.id).meta["origin"] == "ai"
    assert chapter_state(wb.get(changed_draft.id)) == "ai_draft"


def test_state_vocabulary():
    assert set(STATE_LABELS) == set(STATES)
    assert STATE_LABELS["ai_draft"] == "AI draft ✎"
    assert [is_studied(state) for state in STATES] == [False, True, True, True, False]


def test_order_and_numbers(root):
    wb = Workbook(root)
    third = chapter(wb, "Third", "order=3")
    first = chapter(wb, "First", "order=1")
    write(root, "ledger/book/missing.md", "---\ntitle: Missing\nkind: chapter\norigin: ai\n---\n")
    retired = chapter(wb, "Retired", "order=2", "retired=2026-12-09")
    book = build_book(wb, "ledger")
    assert ids(book) == [first.id, retired.id, third.id, "ledger/missing"]
    assert [item.number for item in book.chapters] == [1, None, 2, 3]
    assert book.total == 3
    assert chapter_numbers(wb, "ledger") == {first.id: 1, third.id: 2, "ledger/missing": 3}


def test_bad_orders_go_last(root):
    wb = Workbook(root)
    for name, order in (("a-string", '"3"'), ("zero", "0"), ("negative", "-1"), ("true", "true"), ("a-float", "2.5")):
        write(root, f"ledger/book/{name}.md", f"---\ntitle: {name}\nkind: chapter\norder: {order}\n---\n")
    write(root, "ledger/book/absent.md", "---\ntitle: absent\nkind: chapter\n---\n")
    good = chapter(wb, "Good", "order=5")
    notes = {note.id: note for note in wb.notes()}
    for name in ("a-string", "zero", "negative", "true", "a-float", "absent"):
        assert chapter_order(notes[f"ledger/{name}"]) is None
    assert chapter_order(notes[good.id]) == 5
    book = build_book(wb, "ledger")
    assert ids(book) == [
        good.id, "ledger/a-float", "ledger/a-string", "ledger/absent", "ledger/negative", "ledger/true", "ledger/zero",
    ]


def test_equal_orders_go_by_id(root):
    wb = Workbook(root)
    write(root, "ledger/book/b.md", "---\ntitle: b\nkind: chapter\norder: 1\n---\n")
    write(root, "ledger/book/a.md", "---\ntitle: a\nkind: chapter\norder: 1\n---\n")
    assert ids(build_book(wb, "ledger")) == ["ledger/a", "ledger/b"]


def test_next_chapter(root):
    wb = Workbook(root)
    a = chapter(wb, "A", "order=1")
    b = chapter(wb, "B", "order=2", "requires=ledger/a")
    c = chapter(wb, "C", "order=3", "requires=ledger/b")
    study(wb, a)
    book = build_book(wb, "ledger")
    assert book.next.note.id == b.id
    assert book.studied == 1
    study(wb, b)
    assert build_book(wb, "ledger").next.note.id == c.id
    study(wb, c)
    book = build_book(wb, "ledger")
    assert book.next is None
    assert book.studied == 3


def test_next_skips_unmet_requirements(root):
    wb = Workbook(root)
    chapter(wb, "B", "order=1", "requires=ledger/c")
    c = chapter(wb, "C", "order=2")
    book = build_book(wb, "ledger")
    assert book.next.note.id == c.id
    assert book.chapters[0].waiting_on == [c.id]
    assert book.chapters[1].waiting_on == []
    assert book.chapters[0].requires == [c.id]


def test_requirements_that_count_as_met(root):
    wb = Workbook(root)
    old = chapter(wb, "Old", "order=1", "retired=2026-12-09")
    chapter(wb, "B", "order=2", f"requires={old.id},ledger/ghost")
    write(root, "ledger/concept.md", "---\ntitle: Concept\nkind: concept\n---\n")
    chapter(wb, "C", "order=3", "requires=ledger/concept")
    book = build_book(wb, "ledger")
    by_id = {item.note.id: item for item in book.chapters}
    assert by_id["ledger/b"].waiting_on == []
    assert by_id["ledger/c"].waiting_on == []
    assert book.next.note.id == "ledger/b"


def test_cycle_never_next(root):
    wb = Workbook(root)
    chapter(wb, "A", "order=1", "requires=ledger/b")
    chapter(wb, "B", "order=2", "requires=ledger/a")
    book = build_book(wb, "ledger")
    assert book.next is None
    assert [item.in_cycle for item in book.chapters] == [True, True]


def test_self_requirement_is_a_cycle(root):
    wb = Workbook(root)
    chapter(wb, "A", "order=1", "requires=ledger/a")
    book = build_book(wb, "ledger")
    assert book.next is None
    assert book.chapters[0].in_cycle


def test_a_studied_chapter_in_a_cycle_does_not_make_the_other_next(root):
    wb = Workbook(root)
    a = chapter(wb, "A", "order=1", "requires=ledger/b")
    chapter(wb, "B", "order=2", "requires=ledger/a")
    study(wb, a)
    assert build_book(wb, "ledger").next is None


def test_a_cycle_does_not_hide_a_free_chapter(root):
    wb = Workbook(root)
    chapter(wb, "A", "order=1", "requires=ledger/b")
    chapter(wb, "B", "order=2", "requires=ledger/a")
    free = chapter(wb, "Free", "order=3")
    assert build_book(wb, "ledger").next.note.id == free.id


def test_requires_written_by_hand(root):
    wb = Workbook(root)
    write(root, "ledger/book/a.md", "---\ntitle: A\nkind: chapter\norigin: ai\norder: 1\nrequires: ledger/b\n---\n")
    write(root, "ledger/book/b.md", "---\ntitle: B\nkind: chapter\norigin: ai\norder: 2\nrequires: 7\n---\n")
    book = build_book(wb, "ledger")
    assert book.chapters[0].requires == ["ledger/b"]
    assert book.chapters[1].requires == []
    assert book.next.note.id == "ledger/b"


def test_no_book(root):
    wb = Workbook(root)
    new_note(wb, "concept", "ledger", "A concept", topic="billing", today=TODAY)
    book = build_book(wb, "ledger")
    assert book.chapters == []
    assert book.next is None
    assert book.total == 0
    assert book.studied == 0
    assert book.changed == []
    assert chapter_numbers(wb, "ledger") == {}
    assert build_book(wb, "nowhere").chapters == []


def test_only_the_projects_chapters_and_given_notes(root):
    wb = Workbook(root)
    mine = chapter(wb, "Mine")
    new_note(wb, "chapter", "atlas", "Other", today=TODAY)
    assert ids(build_book(wb, "ledger")) == [mine.id]
    assert ids(build_book(wb, "ledger", notes=[mine])) == [mine.id]
    assert build_book(wb, "ledger", notes=[]).chapters == []


def test_changed(root):
    wb = Workbook(root)
    a = chapter(wb, "A", "order=1")
    chapter(wb, "B", "order=2")
    study(wb, a, "changed_since_studied=true")
    book = build_book(wb, "ledger")
    assert [item.note.id for item in book.changed] == [a.id]
    assert book.studied == 1


def test_unreadable_header_reads_as_a_draft(root):
    """A chapter whose header is missing or broken has no origin to read: it is never counted as studied."""
    write(root, "ledger/book/bare.md", "## Scope\n\nno header\n")
    write(root, "ledger/book/broken.md", "---\ntitle: [broken\nkind: chapter\n---\n## Scope\n\nx\n")
    write(root, "ledger/book/unclosed.md", "---\ntitle: Unclosed\nkind: chapter\n## Scope\n")
    wb = Workbook(root)
    for name in ("bare", "broken", "unclosed"):
        assert chapter_state(wb.get(f"ledger/{name}")) == "ai_draft", name
    book = build_book(wb, "ledger")
    assert (book.total, book.studied) == (3, 0)
