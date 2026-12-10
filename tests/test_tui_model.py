import os

from conftest import write

from workbook.note import parse_note
from workbook.store import Workbook
from workbook.tui.model import build_tree, header_lines, snapshot


def concept(title: str, **extra: str) -> str:
    lines = [f"title: {title}", "kind: concept"] + [f"{key}: {value}" for key, value in extra.items()]
    return "---\n" + "\n".join(lines) + "\n---\nbody\n"


def labels(entries) -> list[str]:
    return [entry.label for entry in entries]


def test_bookmarks_group_first_with_count(root):
    write(root, "ledger/invoicing/a.md", concept("Alfa", bookmark="true"))
    write(root, "atlas/badge/b.md", concept("Beta", bookmark="true"))
    write(root, "ledger/invoicing/c.md", concept("Gamma"))
    tree = build_tree(Workbook(root))
    assert tree[0].label == "★ Bookmarks (2)"
    assert [child.note_id for child in tree[0].children] == ["ledger/a", "atlas/b"]


def test_general_last_and_tasks_last(root):
    write(root, "general/backend/celery.md", concept("Celery"))
    write(root, "ledger/tasks/2026-12-03-t.md", "---\ntitle: Task\nkind: task\n---\n")
    write(root, "ledger/loose.md", concept("Loose"))
    write(root, "ledger/zeta/z.md", concept("Zeta"))
    write(root, "ledger/invoicing/m.md", concept("Dunning"))
    write(root, "atlas/badge/b.md", concept("Badge"))
    tree = build_tree(Workbook(root))
    assert labels(tree[1:]) == ["atlas", "ledger", "general"]
    ledger = tree[2]
    assert labels(ledger.children) == ["invoicing", "zeta", "Loose", "tasks"]
    assert ledger.children[0].project == "ledger"
    assert ledger.children[0].topic == "invoicing"
    assert ledger.children[-1].children[0].note_id == "ledger/2026-12-03-t"


def test_empty_topic_folder_is_listed(root):
    (root / "ledger" / "empty").mkdir(parents=True)
    tree = build_tree(Workbook(root))
    assert labels(tree[1].children) == ["empty"]


def test_notes_sorted_by_title(root):
    write(root, "ledger/invoicing/x.md", concept("Balance"))
    write(root, "ledger/invoicing/y.md", concept("Assets"))
    invoicing = build_tree(Workbook(root))[1].children[0]
    assert labels(invoicing.children) == ["Assets", "Balance"]


def test_broken_note_flagged(root):
    write(root, "ledger/invoicing/broken.md", "---\ntitle: [open\n---\n")
    note_entry = build_tree(Workbook(root))[1].children[0].children[0]
    assert note_entry.warning
    assert note_entry.label.endswith("⚠")


def test_header_lines(root):
    path = write(
        root, "ledger/invoicing/m.md",
        "---\ntitle: Dunning\nkind: concept\nbookmark: true\ntags: [billing, invoicing]\nupdated: 2026-12-03\n---\n",
    )
    lines = header_lines(parse_note(path, root))
    assert lines[0] == "Dunning ★"
    assert lines[1] == "ledger · concept · invoicing · updated 2026-12-03"
    assert lines[2] == "tag: billing, invoicing"
    broken = write(root, "ledger/invoicing/r.md", "---\ntitle: [open\n---\n")
    assert header_lines(parse_note(broken, root))[-1].startswith("⚠ invalid header")


def test_snapshot_changes_when_a_note_changes(root):
    path = write(root, "ledger/invoicing/m.md", "a\n")
    wb = Workbook(root)
    before = snapshot(wb)
    write(root, "ledger/invoicing/m.md", "b\n")
    os.utime(path, ns=(1, 1))
    assert snapshot(wb) != before
    assert set(before) == {str(path)}


def test_link_targets_urls_and_notes(root):
    from workbook.tui.model import link_targets

    write(root, "ledger/invoicing/dunning.md", concept("Dunning"))
    path = write(
        root, "ledger/tasks/2026-12-03-t.md",
        "---\ntitle: Task\nkind: task\nartifact: https://claude.ai/a\nsource: https://notion.so/t\n"
        "concepts: [ledger/dunning, ledger/gone]\n---\n",
    )
    wb = Workbook(root)
    targets = link_targets(parse_note(path, root), wb)
    assert [target.url for target in targets if target.url] == ["https://claude.ai/a", "https://notion.so/t"]
    assert [target.note_id for target in targets if target.note_id] == ["ledger/dunning"]
    assert any("Dunning" in target.label for target in targets)


def test_piece_and_done_labels(root):
    write(root, "ledger/rm/p.md", "---\ntitle: Selector\nkind: piece\nchecked: 2026-12-04\n---\n")
    write(root, "ledger/tasks/2026-12-03-t.md", "---\ntitle: Task\nkind: task\nstatus: done\n---\n")
    flat = {entry.label for project in build_tree(Workbook(root))[1:] for child in project.children for entry in child.children}
    assert "◆ Selector" in flat and "Task ✓" in flat
    assert "checked 2026-12-04" in header_lines(Workbook(root).get("ledger/p"))[1]
    assert header_lines(Workbook(root).get("ledger/p"))[1].startswith("ledger · piece · rm")


def test_link_targets_include_pieces(root):
    from workbook.tui.model import link_targets

    write(root, "ledger/rm/p.md", "---\ntitle: Selector\nkind: piece\n---\n")
    path = write(root, "ledger/tasks/2026-12-03-t.md", "---\ntitle: Task\nkind: task\npieces: [ledger/p]\n---\n")
    targets = link_targets(parse_note(path, root), Workbook(root))
    assert [(target.note_id, target.label) for target in targets] == [("ledger/p", "Selector (piece)")]


def test_entry_styles_tell_kind_status_and_understanding(root):
    from workbook.tui.model import note_entry

    write(root, "ledger/rm/base.md", concept("Base", understanding="base"))
    write(root, "ledger/rm/solid.md", concept("Solid", understanding="solid"))
    write(root, "ledger/rm/p.md", "---\ntitle: P\nkind: piece\nunderstanding: base\n---\n")
    write(root, "ledger/tasks/2026-12-01-l.md", "---\ntitle: L\nkind: task\nstatus: learning\n---\n")
    write(root, "ledger/tasks/2026-12-01-r.md", "---\ntitle: R\nkind: task\nstatus: ready\n---\n")
    write(root, "ledger/tasks/2026-12-01-d.md", "---\ntitle: D\nkind: task\nstatus: done\n---\n")
    wb = Workbook(root)
    style = {note_id: note_entry(wb.get(note_id)).style for note_id in (
        "ledger/base", "ledger/solid", "ledger/p", "ledger/2026-12-01-l", "ledger/2026-12-01-r", "ledger/2026-12-01-d")}
    assert style["ledger/solid"] == ""
    assert "$text-muted" in style["ledger/base"]
    assert "$text-primary" in style["ledger/p"] and "dim" in style["ledger/p"]
    assert "$text-warning" in style["ledger/2026-12-01-l"]
    assert "$text-success" in style["ledger/2026-12-01-r"]
    assert "$text-muted" in style["ledger/2026-12-01-d"]


def test_tag_color_is_stable_and_from_the_theme():
    from workbook.tui.model import TAG_COLORS, tag_color

    assert tag_color("export") == tag_color("export")
    assert {tag_color(name) for name in ("a", "b", "c", "d", "e", "f", "g", "h")} <= set(TAG_COLORS)


def test_tree_filtered_by_tag(root):
    write(root, "ledger/rm/a.md", concept("Alfa", tags="[export]"))
    write(root, "ledger/rm/b.md", concept("Beta", tags="[ux]"))
    write(root, "ledger/altro/c.md", concept("Gamma", tags="[ux]"))
    write(root, "ledger/tasks/2026-12-01-t.md", "---\ntitle: T\nkind: task\ntags: [export]\n---\n")
    write(root, "atlas/x/d.md", concept("Delta", tags="[ux]"))
    entries = build_tree(Workbook(root), tag="export")
    assert labels(entries[1:]) == ["ledger"]
    ledger = entries[1]
    assert labels(ledger.children) == ["rm", "tasks"]
    assert labels(ledger.children[0].children) == ["Alfa"]
    assert labels(ledger.children[1].children) == ["T"]


def test_backlinks_and_connections_line(root):
    from workbook.tui.model import backlinks, connections_line

    write(root, "ledger/rm/a.md", "---\ntitle: A\nkind: concept\ntags: [mr]\nused_in: [ledger/2026-12-01-t]\nlinks: [ledger/b]\n---\n")
    write(root, "ledger/rm/b.md", "---\ntitle: B\nkind: concept\ntags: [mr]\nlinks: [ledger/a]\n---\n")
    write(root, "ledger/rm/c.md", "---\ntitle: C\nkind: concept\ntags: [mr, other]\n---\n")
    write(root, "ledger/tasks/2026-12-01-t.md", "---\ntitle: T\nkind: task\nconcepts: [ledger/a]\n---\n")
    wb = Workbook(root)
    a = wb.get("ledger/a")
    assert sorted((note.id, field) for note, field in backlinks(a, wb)) == [("ledger/2026-12-01-t", "concepts"), ("ledger/b", "links")]
    assert connections_line(a, wb) == "used in 1 task · linked to 1 note · cited by 2 notes · 2 notes with the same tags"
    assert connections_line(wb.get("ledger/c"), wb) == "2 notes with the same tags"
    lone = write(root, "general/x/z.md", "---\ntitle: Z\n---\n")
    assert connections_line(parse_note(lone, root), wb) is None


def test_link_targets_include_backlinks(root):
    from workbook.tui.model import link_targets

    write(root, "ledger/rm/a.md", "---\ntitle: A\nkind: concept\n---\n")
    write(root, "ledger/rm/b.md", "---\ntitle: B\nkind: concept\nlinks: [ledger/a]\n---\n")
    targets = link_targets(Workbook(root).get("ledger/a"), Workbook(root))
    assert [(target.note_id, target.label) for target in targets] == [("ledger/b", "B (cited by)")]


def test_project_overview(root):
    from datetime import date

    from workbook.tui.model import due_for_review, overview_markdown, project_overview

    today = date(2026, 12, 4)
    write(root, "ledger/rm/a.md", "---\ntitle: Alfa\nkind: concept\nunderstanding: base\nupdated: 2026-12-03\n---\n")
    write(root, "ledger/rm/b.md", "---\ntitle: Beta\nkind: concept\nunderstanding: solid\nupdated: 2026-11-01\n---\n")
    write(root, "ledger/rm/c.md", "---\ntitle: Gamma\nkind: concept\nunderstanding: base\nnext_review: 2026-12-10\nupdated: 2026-11-01\n---\n")
    write(root, "ledger/rm/p.md", "---\ntitle: Parser\nkind: piece\nunderstanding: base\nnext_review: 2026-12-04\nupdated: 2026-11-01\n---\n")
    write(root, "ledger/tasks/2026-12-01-l.md", "---\ntitle: Ongoing\nkind: task\nstatus: learning\nupdated: 2026-12-02\n---\n")
    write(root, "ledger/tasks/2026-12-01-r.md", "---\ntitle: Ready\nkind: task\nstatus: ready\nupdated: 2026-11-01\n---\n")
    write(root, "ledger/tasks/2026-12-01-d.md", "---\ntitle: Finished\nkind: task\nstatus: done\nupdated: 2026-11-01\n---\n")
    write(root, "ledger/rm/ai.md", "---\ntitle: By the AI\nkind: concept\norigin: ai\nupdated: 2026-11-01\n---\n")
    wb = Workbook(root)
    assert due_for_review(wb.get("ledger/a"), today) and not due_for_review(wb.get("ledger/b"), today)
    assert not due_for_review(wb.get("ledger/c"), today) and due_for_review(wb.get("ledger/p"), today)
    data = project_overview(wb, "ledger", today)
    assert [note.title for note in data.learning] == ["Ongoing"]
    assert [note.title for note in data.ready] == ["Ready"]
    assert [note.title for note in data.due] == ["Alfa", "Parser"]
    assert [note.title for note in data.recent] == ["Alfa", "Ongoing"]
    assert [note.title for note in data.pieces] == ["Parser"]
    assert [note.title for note in data.ai_written] == ["By the AI"]
    assert "By the AI" not in [note.title for note in data.due]
    assert "To make yours: 1" in overview_markdown(data)
    text = overview_markdown(data, pieces_status="checking…")
    for word in ("Ongoing", "Ready", "Notes to review: 2", "Alfa", "checking…"):
        assert word in text, word


def test_ai_notes_are_marked(root):
    from workbook.tui.model import note_entry

    path = write(root, "ledger/rm/a.md", "---\ntitle: A\nkind: piece\norigin: ai\nbookmark: true\n---\n")
    note = parse_note(path, root)
    assert note_entry(note).label == "◆ A ✎ ★"
    lines = header_lines(note)
    assert lines[0] == "A ✎ ★"
    assert lines[2] == "written by the AI, make it yours: press a to study it"


def chapter(title: str, order: int, **extra: str) -> str:
    lines = [f"title: {title}", "kind: chapter", f"order: {order}"] + [f"{key}: {value}" for key, value in extra.items()]
    return "---\n" + "\n".join(lines) + "\n---\n## Scope\n\nx\n"


def write_book(root) -> None:
    write(root, "ledger/book/roles.md", chapter("Roles", 1, understanding="solid"))
    write(root, "ledger/book/invoices.md", chapter("Invoices", 2, origin="ai", requires="[ledger/roles]"))
    write(root, "ledger/book/old.md", chapter("Old way", 3, retired="2026-12-01"))
    write(root, "ledger/book/export.md", chapter("Export", 4, changed_since_studied="true", tags="[export]"))
    write(root, "ledger/rm/a.md", concept("Alfa"))


def test_tree_book_first(root):
    write_book(root)
    ledger = build_tree(Workbook(root))[1]
    book = ledger.children[0]
    assert book.label == "book (2/3)"
    assert book.is_book and book.key == "book:ledger" and book.project == "ledger" and book.note_id is None
    assert labels(book.children) == ["1. Roles ✓", "2. Invoices ✎", "Old way (retired)", "3. Export ↻"]
    assert [child.note_id for child in book.children] == ["ledger/roles", "ledger/invoices", "ledger/old", "ledger/export"]
    assert [child.style for child in book.children] == ["bold", "$text-muted", "dim $text-muted", "$text-warning"]
    assert labels(ledger.children[1:]) == ["rm"]


def test_chapter_entry_studied_mark(root):
    from workbook.book import build_book
    from workbook.tui.model import chapter_entry

    write(root, "ledger/book/a.md", chapter("A", 1))
    wb = Workbook(root)
    entry = chapter_entry(build_book(wb, "ledger").chapters[0])
    assert (entry.label, entry.style, entry.note_id) == ("1. A ✓", "", "ledger/a")


def test_tree_no_book(root):
    write(root, "ledger/rm/a.md", concept("Alfa"))
    ledger = build_tree(Workbook(root))[1]
    assert labels(ledger.children) == ["rm"]
    assert not any(child.is_book for child in ledger.children)


def test_tree_tag_filter_book(root):
    write_book(root)
    ledger = build_tree(Workbook(root), tag="export")[1]
    assert labels(ledger.children) == ["book (2/3)"]
    assert labels(ledger.children[0].children) == ["3. Export ↻"]
    write(root, "ledger/rm/b.md", concept("Beta", tags="[ux]"))
    ledger = build_tree(Workbook(root), tag="ux")[1]
    assert labels(ledger.children) == ["rm"]


def test_chapter_header(root):
    from workbook.book import build_book

    write(root, "ledger/book/roles.md", chapter("Roles", 1))
    write(root, "ledger/book/invoices.md", chapter("Invoices", 2, goal="Read an invoice", updated="2026-12-03"))
    wb = Workbook(root)
    book = build_book(wb, "ledger")
    lines = header_lines(wb.get("ledger/invoices"), book.chapters[1])
    assert lines[0] == "Invoices"
    assert lines[1] == "ledger · chapter 2 · studied · updated 2026-12-03"
    assert "goal: Read an invoice" in lines
    assert "goal:" not in "\n".join(header_lines(wb.get("ledger/roles"), book.chapters[0]))
    assert header_lines(wb.get("ledger/invoices"))[1] == "ledger · chapter · updated 2026-12-03"


def test_chapter_header_checked_and_retired(root):
    from workbook.book import build_book

    write(root, "ledger/book/roles.md", chapter("Roles", 1, origin="ai", checked="2026-12-02", updated="2026-12-03"))
    write(root, "ledger/book/old.md", chapter("Old way", 2, origin="ai", retired="2026-12-01"))
    wb = Workbook(root)
    book = build_book(wb, "ledger")
    lines = header_lines(wb.get("ledger/roles"), book.chapters[0])
    assert lines[0] == "Roles ✎"
    assert lines[1] == "ledger · chapter 1 · AI draft ✎ · updated 2026-12-03 · checked 2026-12-02"
    old = header_lines(wb.get("ledger/old"), book.chapters[1])
    assert old[0] == "Old way"
    assert old[1] == "ledger · chapter · retired"
    assert header_lines(wb.get("ledger/old"))[0] == "Old way"


def test_overview_book(root):
    from datetime import date

    from workbook.tui.model import overview_markdown, project_overview

    today = date(2026, 12, 4)
    write_book(root)
    data = project_overview(Workbook(root), "ledger", today)
    assert data.book is not None and data.book.total == 3
    text = overview_markdown(data)
    assert text.startswith("## Book: 2 of 3 studied\n\n- next: 2. Invoices\n- updated since you studied it: Export\n\n")
    assert "Invoices" not in text.split("## To make yours")[1].split("##")[0]

    write(root, "ledger/book/invoices.md", chapter("Invoices", 2))
    text = overview_markdown(project_overview(Workbook(root), "ledger", today))
    assert text.startswith("## Book: 3 of 3 studied\n\n- every chapter is studied\n")

    write(root, "ledger/book/invoices.md", chapter("Invoices", 2, origin="ai", requires="[ledger/later]"))
    write(root, "ledger/book/later.md", chapter("Later", 5, origin="ai", requires="[ledger/invoices]"))
    text = overview_markdown(project_overview(Workbook(root), "ledger", today))
    assert "\n- some chapters require each other: run workbook doctor\n" in text


def test_overview_book_all_retired_or_waiting(root):
    from datetime import date

    from workbook.book import Book, Chapter
    from workbook.tui.model import overview_markdown, project_overview

    today = date(2026, 12, 4)
    write(root, "ledger/book/a.md", chapter("A", 1, retired="2026-12-01"))
    data = project_overview(Workbook(root), "ledger", today)
    assert overview_markdown(data).startswith("## Book: 0 of 0 studied\n\n- every chapter is retired\n")

    write(root, "ledger/book/a.md", chapter("A", 1, origin="ai"))
    note = Workbook(root).get("ledger/a")
    data.book = Book("ledger", [Chapter(note, 1, "ai_draft", ["ledger/b"], ["ledger/b"])], None)
    assert "\n- the remaining chapters wait on others\n" in overview_markdown(data)


def test_no_book_section_without_chapters(root):
    from datetime import date

    from workbook.tui.model import overview_markdown, project_overview

    write(root, "ledger/rm/a.md", concept("Alfa"))
    data = project_overview(Workbook(root), "ledger", date(2026, 12, 4))
    assert data.book is None
    assert "Book" not in overview_markdown(data)


def test_link_targets_chapter_fields(root):
    from workbook.tui.model import link_targets

    write(root, "ledger/book/roles.md", chapter("Roles", 1))
    write(root, "ledger/book/new.md", chapter("New roles", 3))
    write(root, "ledger/book/old.md", chapter("Old roles", 2, requires="[ledger/roles]", superseded_by="[ledger/new]"))
    path = write(root, "ledger/tasks/2026-12-01-t.md", "---\ntitle: T\nkind: task\nchapters: [ledger/old]\n---\n")
    wb = Workbook(root)
    targets = link_targets(wb.get("ledger/old"), wb)
    assert [(target.note_id, target.label) for target in targets] == [
        ("ledger/roles", "Roles (requires)"),
        ("ledger/new", "New roles (superseded by)"),
        ("ledger/2026-12-01-t", "T (cited by)"),
    ]
    assert [target.label for target in link_targets(parse_note(path, root), wb)] == ["Old roles (chapter)"]
    assert [target.label for target in link_targets(wb.get("ledger/roles"), wb)] == ["Old roles (cited by)"]


def test_concept_in_the_book_folder_stays_visible(root):
    write(root, "ledger/book/roles.md", chapter("Roles", 1))
    write(root, "ledger/book/stray.md", concept("Stray"))
    ledger = build_tree(Workbook(root))[1]
    assert labels(ledger.children) == ["book (1/1)", "Stray"]
    assert labels(ledger.children[0].children) == ["1. Roles ✓"]
