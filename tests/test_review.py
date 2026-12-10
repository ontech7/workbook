from datetime import date, timedelta

from conftest import read, write

from workbook.review import (
    INTERVALS,
    due_for_review,
    questions_of,
    record_answer,
    review_session,
)
from workbook.store import Workbook

TODAY = date(2026, 12, 4)
QA = (
    "## Summary\n\nA reminder goes out at each of 3 steps. More.\n\n## Questions and answers\n\n"
    "- **Q:** (round 3) Why 3 steps? · **A:** Because each step has its own tone and deadline · ✅ Holds.\n"
    "- **Q:** What is a grace period? · **A:** Days after the due date with no reminder\n"
)


def concept(title: str, body: str, **extra: str) -> str:
    lines = [f"title: {title}", "kind: concept", "updated: 2026-11-01"] + [f"{k}: {v}" for k, v in extra.items()]
    return "---\n" + "\n".join(lines) + "\n---\n" + body


def test_questions_come_from_the_rounds(root):
    path = write(root, "ledger/billing/a.md", concept("Dunning", QA))
    questions = questions_of(Workbook(root).get("ledger/a"))
    assert [(q.question, q.answer, q.feedback) for q in questions] == [
        ("(round 3) Why 3 steps?", "Because each step has its own tone and deadline", "✅ Holds."),
        ("What is a grace period?", "Days after the due date with no reminder", ""),
    ]
    assert path.exists()


def test_a_note_without_rounds_asks_what_it_is(root):
    write(root, "ledger/billing/b.md", concept("Dunning", "## Summary\n\nText.\n"))
    [question] = questions_of(Workbook(root).get("ledger/b"))
    assert question.question == "What is «Dunning»?"
    assert question.answer == "Text."


def test_review_fallback_reads_an_italian_summary(root):  # COMPAT(0.6): remove
    write(root, "ledger/billing/b.md", concept("Dunning", "## In breve\n\nI solleciti dopo la scadenza. Esempio.\n"))
    [question] = questions_of(Workbook(root).get("ledger/b"))
    assert question.question == "What is «Dunning»?"
    assert question.answer == "I solleciti dopo la scadenza. Esempio."


def test_review_reads_both_qa_prefixes(root):  # COMPAT(0.6): remove
    body = (
        "## Questions and answers\n\n"
        "- **Q:** x · **A:** y\n"
        "- **D:** u · **R:** v · ✅ ok\n"
    )
    write(root, "ledger/billing/b.md", concept("B", body))
    questions = questions_of(Workbook(root).get("ledger/b"))
    assert [(q.question, q.answer, q.feedback) for q in questions] == [("x", "y", ""), ("u", "v", "✅ ok")]


def test_session_takes_one_question_per_due_note(root):
    write(root, "ledger/billing/a.md", concept("A", QA, understanding="base"))
    write(root, "ledger/billing/b.md", concept("B", QA, understanding="base", next_review="2026-12-01"))
    write(root, "ledger/billing/c.md", concept("C", QA, understanding="base", next_review="2026-12-20"))
    write(root, "ledger/billing/d.md", concept("D", QA, understanding="solid"))
    write(root, "atlas/scheduling/e.md", concept("E", QA, understanding="base"))
    session = review_session(Workbook(root), TODAY, project="ledger")
    assert sorted(q.note_id for q in session) == ["ledger/a", "ledger/b"]
    assert len(review_session(Workbook(root), TODAY)) == 3
    assert len(review_session(Workbook(root), TODAY, limit=1)) == 1


def test_knowing_moves_the_interval_and_keeps_updated(root):
    path = write(root, "ledger/billing/a.md", concept("A", QA, understanding="base"))
    body = read(path).split("---\n", 2)[2]
    note, propose_solid = record_answer(Workbook(root), "ledger/a", knew=True, today=TODAY)
    assert note.meta["review_step"] == 1 and note.meta["reviewed"] == TODAY
    assert note.meta["next_review"] == TODAY + timedelta(days=INTERVALS[0])
    assert str(note.meta["updated"]) == "2026-11-01" and not propose_solid
    assert read(path).split("---\n", 2)[2] == body
    note, _ = record_answer(Workbook(root), "ledger/a", knew=True, today=TODAY)
    assert note.meta["review_step"] == 2 and note.meta["next_review"] == TODAY + timedelta(days=INTERVALS[1])


def test_forgetting_goes_back_to_one_day(root):
    write(root, "ledger/billing/a.md", concept("A", QA, understanding="base", review_step="3"))
    note, propose_solid = record_answer(Workbook(root), "ledger/a", knew=False, today=TODAY)
    assert note.meta["review_step"] == 0 and note.meta["next_review"] == TODAY + timedelta(days=1)
    assert not propose_solid


def test_reaching_the_last_interval_proposes_solid(root):
    write(root, "ledger/billing/a.md", concept("A", QA, understanding="base", review_step="3"))
    note, propose_solid = record_answer(Workbook(root), "ledger/a", knew=True, today=TODAY)
    assert note.meta["review_step"] == 4 and note.meta["next_review"] == TODAY + timedelta(days=INTERVALS[3])
    assert propose_solid and note.meta["understanding"] == "base"


def test_ai_notes_are_not_reviewed_until_made_yours(root):
    from workbook.review import due_for_review
    from workbook.write import set_fields

    write(
        root, "ledger/billing/a.md",
        "---\ntitle: A\nkind: concept\norigin: ai\nunderstanding: solid\nnext_review: 2026-11-01\n---\n",
    )
    write(root, "ledger/billing/b.md", "---\ntitle: B\nkind: piece\norigin: ai\n---\n")
    wb = Workbook(root)
    assert not due_for_review(wb.get("ledger/a"), TODAY)
    assert not due_for_review(wb.get("ledger/b"), TODAY)
    set_fields(wb, "ledger/b", ["origin="], today=TODAY)
    assert due_for_review(wb.get("ledger/b"), TODAY)


CHAPTER_QA = "## Scope\n\nx\n\n## Questions and answers\n\n- **Q:** Who pays? · **A:** The client\n"


def chapter_note(title: str, body: str, **extra: str) -> str:
    lines = [f"title: {title}", "kind: chapter", "order: 1", "updated: 2026-11-01"] + [f"{k}: {v}" for k, v in extra.items()]
    return "---\n" + "\n".join(lines) + "\n---\n" + body


def test_review_chapters(root):
    wb = Workbook(root)
    write(root, "ledger/book/studied.md", chapter_note("Studied", CHAPTER_QA))
    write(root, "ledger/book/bare.md", chapter_note("Bare", "## Scope\n\nSomething.\n"))
    write(root, "ledger/book/draft.md", chapter_note("Draft", CHAPTER_QA, origin="ai"))
    write(root, "ledger/book/old.md", chapter_note("Old", CHAPTER_QA, retired="2026-12-01"))
    write(root, "ledger/book/solid.md", chapter_note("Solid", CHAPTER_QA, understanding="solid"))
    [question] = questions_of(wb.get("ledger/studied"))
    assert (question.question, question.answer) == ("Who pays?", "The client")
    assert questions_of(wb.get("ledger/bare")) == []
    assert due_for_review(wb.get("ledger/studied"), TODAY)
    assert not due_for_review(wb.get("ledger/bare"), TODAY)  # nothing to ask: never due
    assert not any(due_for_review(wb.get(f"ledger/{name}"), TODAY) for name in ("draft", "old", "solid"))
    assert [q.note_id for q in review_session(wb, TODAY)] == ["ledger/studied"]


def test_chapter_without_a_header_is_never_due(root):
    """No header means no origin to read: the chapter counts as an AI draft, so review leaves it alone."""
    write(root, "ledger/book/bare.md", CHAPTER_QA)
    note = Workbook(root).get("ledger/bare")
    assert note.kind == "chapter" and questions_of(note)
    assert not due_for_review(note, TODAY)
