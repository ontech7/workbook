import pytest
from conftest import write

from workbook.note import parse_note
from workbook.store import (
    SUMMARY_LENGTH,
    AmbiguousNoteId,
    NoteNotFound,
    Workbook,
    note_summary,
)


def concept(title: str, body: str = "", updated: str = "2026-12-01", **extra: str) -> str:
    lines = [f"title: {title}", "kind: concept", f"updated: {updated}"]
    lines += [f"{key}: {value}" for key, value in extra.items()]
    return "---\n" + "\n".join(lines) + "\n---\n" + body


def test_notes_skip_root_files_and_dot_dirs(root):
    write(root, "projects.toml", "[folders]\n")
    write(root, ".trash/ledger/x.md", "x\n")
    write(root, "ledger/.drafts/y.md", "y\n")
    write(root, "loose.md", "z\n")
    assert Workbook(root).notes() == []


def test_projects_and_topics(root):
    write(root, "ledger/invoicing/a.md", "a\n")
    write(root, "ledger/customer-data/b.md", "b\n")
    write(root, "ledger/tasks/c.md", "c\n")
    write(root, "atlas/devices/d.md", "d\n")
    wb = Workbook(root)
    assert wb.projects() == ["atlas", "ledger"]
    assert wb.topics("ledger") == ["customer-data", "invoicing"]
    assert wb.topics("nobody") == []


def test_get_ignores_topic_folder(root):
    write(root, "ledger/invoicing/r-and-d.md", concept("R&D"))
    note = Workbook(root).get("ledger/r-and-d")
    assert note.path.parts[-2:] == ("invoicing", "r-and-d.md")


def test_get_missing_raises(root):
    with pytest.raises(NoteNotFound):
        Workbook(root).get("ledger/missing")


def test_same_stem_in_two_topics_is_ambiguous(root):
    write(root, "ledger/invoicing/x.md", "a\n")
    write(root, "ledger/other/x.md", "b\n")
    with pytest.raises(AmbiguousNoteId) as error:
        Workbook(root).get("ledger/x")
    assert len(error.value.paths) == 2


def test_search_all_terms_accent_insensitive(root):
    write(root, "ledger/invoicing/a.md", concept("Deal", "The café R&D\n"))
    wb = Workbook(root)
    assert [hit.note.id for hit in wb.search("cafe r&d")] == ["ledger/a"]
    assert wb.search("cafe totals") == []


def test_search_ranks_title_over_body(root):
    write(root, "ledger/data/body.md", concept("Vendors", "We use Fixerio for the rates\n", updated="2026-12-03"))
    write(root, "ledger/data/title.md", concept("Fixerio", "Currency data vendor\n", updated="2026-11-01"))
    hits = Workbook(root).search("fixerio")
    assert [hit.note.id for hit in hits] == ["ledger/title", "ledger/body"]
    assert hits[0].score > hits[1].score


def test_search_filters(root):
    write(root, "ledger/invoicing/a.md", concept("Roles Ledger"))
    write(root, "atlas/access/b.md", concept("Roles Atlas"))
    write(root, "atlas/tasks/2026-12-03-c.md", "---\ntitle: Roles in the task\nkind: task\n---\n")
    wb = Workbook(root)
    assert {hit.note.id for hit in wb.search("roles", project="atlas")} == {"atlas/b", "atlas/2026-12-03-c"}
    assert [hit.note.id for hit in wb.search("roles", kind="task")] == ["atlas/2026-12-03-c"]


def test_search_finds_ticket(root):
    write(root, "ledger/tasks/2026-12-03-x.md", "---\ntitle: Report\nkind: task\nticket: LDG-3670\n---\n")
    assert [hit.note.id for hit in Workbook(root).search("ldg-3670")] == ["ledger/2026-12-03-x"]


def test_search_includes_broken_notes(root):
    write(root, "ledger/invoicing/broken.md", "---\ntitle: [open\n---\nTotals explained\n")
    hits = Workbook(root).search("totals")
    assert [hit.note.id for hit in hits] == ["ledger/broken"]
    assert hits[0].note.warning.startswith("invalid header")


def test_snippet_is_matching_line(root):
    long_line = "The Totals line " + "x" * 200
    write(root, "ledger/invoicing/a.md", concept("Margins", f"First line\n{long_line}\nLast\n"))
    snippet = Workbook(root).search("totals")[0].snippet
    assert snippet.startswith("The Totals line")
    assert len(snippet) <= 120


def test_empty_query_lists_all_by_updated_desc(root):
    write(root, "ledger/a/old.md", concept("Old", updated="2026-10-01"))
    write(root, "ledger/a/new.md", concept("New", updated="2026-12-01"))
    write(root, "atlas/b/mid.md", concept("Mid", updated="2026-11-01"))
    ids = [hit.note.id for hit in Workbook(root).search("")]
    assert ids == ["ledger/new", "atlas/mid", "ledger/old"]


def test_search_scores_tickets_and_files(root):
    write(root, "ledger/billing/p.md", concept("Picker", tickets="[LDG-3085]", files="[services/x/year-select.tsx]").replace("kind: concept", "kind: piece"))
    hits = Workbook(root).search("ldg-3085")
    assert [hit.note.id for hit in hits] == ["ledger/p"] and hits[0].score == 3
    assert Workbook(root).search("year-select")[0].score == 2
    assert [hit.note.id for hit in Workbook(root).search("", kind="piece")] == ["ledger/p"]


def ids(hits) -> list[str]:
    return sorted(hit.note.id for hit in hits)


def test_search_finds_word_forms(root):
    write(root, "ledger/billing/a.md", concept("A", "the invoices of the month\n"))
    write(root, "ledger/billing/b.md", concept("B", "a single invoice\n"))
    write(root, "ledger/billing/c.md", concept("C", "invoicing on request\n"))
    write(root, "ledger/billing/d.md", concept("D", "invite a guest\n"))
    wb = Workbook(root)
    assert ids(wb.search("invoice")) == ["ledger/a", "ledger/b", "ledger/c"]
    assert ids(wb.search("invoices")) == ["ledger/a"]


def test_short_terms_match_as_before(root):
    write(root, "ledger/billing/a.md", concept("A", "the UI and the API\n"))
    write(root, "ledger/billing/b.md", concept("B", "rapid\n"))
    assert ids(Workbook(root).search("api")) == ["ledger/a", "ledger/b"]
    assert ids(Workbook(root).search("ui")) == ["ledger/a"]


def test_search_still_matches_inside_words(root):
    write(root, "ledger/billing/a.md", concept("A", aliases="[YearRangeSelect]"))
    assert ids(Workbook(root).search("rangeselect")) == ["ledger/a"]


def test_hyphens_and_spaces_are_equal_and_topic_counts(root):
    write(root, "ledger/search-filters/a.md", concept("Catalog", "nothing\n"))
    write(root, "ledger/other/b.md", concept("Other", "the search filters, in short\n"))
    hits = Workbook(root).search("search filters")
    assert [(hit.note.id, hit.score) for hit in hits] == [("ledger/a", 4), ("ledger/b", 2)]
    assert ids(Workbook(root).search("search-filters")) == ["ledger/a", "ledger/b"]


def test_ties_go_to_the_note_that_mentions_the_term_more(root):
    write(root, "ledger/billing/a.md", concept("A", "invoices\n", updated="2026-12-04"))
    write(root, "ledger/billing/b.md", concept("B", "invoices, invoice and more invoices\n", updated="2026-12-01"))
    assert [hit.note.id for hit in Workbook(root).search("invoices")] == ["ledger/b", "ledger/a"]


def test_summary_is_the_first_sentence_of_the_lead_section(root):
    write(root, "ledger/billing/a.md", concept("A", "## Analogia\n\nCome casa.\n\n## In breve\n\nPrima frase. Seconda frase.\n"))
    write(root, "ledger/tasks/2026-12-03-t.md", "---\ntitle: T\nkind: task\n---\n## Obiettivo\n\n- Rendere semplice la MR? Sì.\n")
    write(root, "ledger/billing/p.md", "---\ntitle: P\nkind: piece\n---\n## Cosa fa\n\n**Sceglie** gli anni per l'Excel\n")
    write(root, "ledger/billing/x.md", concept("X", "\nsolo una riga, senza sezioni\n"))
    summaries = {hit.note.id: hit.summary for hit in Workbook(root).search("")}
    assert summaries == {
        "ledger/a": "Prima frase.",
        "ledger/2026-12-03-t": "Rendere semplice la MR?",
        "ledger/p": "Sceglie gli anni per l'Excel",
        "ledger/x": "solo una riga, senza sezioni",
    }


def test_summary_from_english_lead_sections(root):
    write(root, "ledger/billing/a.md", concept("A", "## Analogy\n\nLike a house.\n\n## Summary\n\nFirst. Second.\n"))
    write(root, "ledger/tasks/2026-12-03-t.md", "---\ntitle: T\nkind: task\n---\n## Goal\n\nMake it simple. More.\n")
    write(root, "ledger/billing/p.md", "---\ntitle: P\nkind: piece\n---\n## What it does\n\nPicks years. More.\n")
    summaries = {hit.note.id: hit.summary for hit in Workbook(root).search("")}
    assert summaries == {"ledger/a": "First.", "ledger/2026-12-03-t": "Make it simple.", "ledger/p": "Picks years."}


def test_summary_from_italian_in_breve(root):
    write(root, "ledger/billing/a.md", concept("A", "## Analogia\n\nCome casa.\n\n## In breve\n\nPrima frase. Seconda.\n"))
    assert [hit.summary for hit in Workbook(root).search("")] == ["Prima frase."]


def test_long_summary_ends_on_a_whole_word(root):
    sentence = "Make " + "very " * 40 + "simple"
    write(root, "ledger/billing/a.md", concept("A", f"## Summary\n\n{sentence}\n"))
    text = Workbook(root).search("")[0].summary
    assert text.endswith("…") and len(text) <= 161
    assert text[:-1].rstrip() in sentence and text[-2] != " " and sentence.startswith(text[:-1])
    assert text[:-1].split()[-1] == "very"


def test_tags_counted_most_used_first(root):
    write(root, "ledger/billing/a.md", concept("A", tags="[search-filters, export]"))
    write(root, "ledger/billing/b.md", concept("B", tags="[search-filters]"))
    write(root, "ledger/billing/c.md", concept("C", tags="[ux, export]"))
    write(root, "atlas/x/d.md", concept("D", tags="[ux]"))
    write(root, "ledger/billing/e.md", concept("E", tags="not-a-list"))
    assert Workbook(root).tags("ledger") == [("export", 2), ("search-filters", 2), ("not-a-list", 1), ("ux", 1)]
    assert Workbook(root).tags() == [("export", 2), ("search-filters", 2), ("ux", 2), ("not-a-list", 1)]


def test_search_finds_a_task_by_branch(root):
    write(
        root, "atlas/tasks/2026-12-04-rework.md",
        "---\ntitle: Frontend rework\nkind: task\nbranch: feat/frontend-rework\n---\n",
    )
    write(root, "atlas/tasks/2026-12-04-other.md", "---\ntitle: Other\nkind: task\n---\nnothing\n")
    hits = Workbook(root).search("feat/frontend-rework", kind="task")
    assert [hit.note.id for hit in hits] == ["atlas/2026-12-04-rework"]


def test_book_is_not_a_topic(root):
    write(root, "ledger/book/x.md", "x\n")
    write(root, "ledger/billing/y.md", "y\n")
    assert Workbook(root).topics("ledger") == ["billing"]


def chapter(body: str) -> str:
    return f"---\ntitle: I ruoli\nkind: chapter\n---\n{body}"


def test_chapter_summary(root):
    scope_only = write(root, "ledger/book/a.md", chapter("## Scope\n\nChi vede cosa. Altro.\n\n## Explanation\n\n"))
    note = parse_note(scope_only, root)
    assert note_summary(note) == "Chi vede cosa."
    both = write(
        root, "ledger/book/b.md", chapter("## Scope\n\nChi vede cosa. Altro.\n\n## Explanation\n\nSei ruoli. Il resto.\n")
    )
    assert note_summary(parse_note(both, root)) == "Chi vede cosa. · Sei ruoli."
    long_text = "parola " * 40
    long = write(root, "ledger/book/c.md", chapter(f"## Scope\n\n{long_text}\n\n## Explanation\n\n{long_text}\n"))
    shortened = note_summary(parse_note(long, root))
    assert len(shortened) <= SUMMARY_LENGTH + 1 and shortened.endswith("…")
    empty = write(root, "ledger/book/d.md", chapter("## Scope\n\n## Explanation\n\nSolo spiegazione.\n"))
    assert note_summary(parse_note(empty, root)) == "Solo spiegazione."


def test_concept_summary_is_unchanged(root):
    path = write(root, "ledger/billing/a.md", concept("A", "## Summary\n\nFirst. Second.\n"))
    note = parse_note(path, root)
    assert note_summary(note) == "First."


def test_search_hit_summary_for_a_chapter(root):
    write(root, "ledger/book/a.md", chapter("## Scope\n\nChi vede cosa. Altro.\n\n## Explanation\n\nSei ruoli.\n"))
    hits = Workbook(root).search("ruoli", kind="chapter")
    assert [hit.summary for hit in hits] == ["Chi vede cosa. · Sei ruoli."]
