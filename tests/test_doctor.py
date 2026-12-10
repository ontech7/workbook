from conftest import write
from helpers import commit_all, git, git_repo

from workbook.doctor import render, run_doctor
from workbook.migrate import apply_migration, plan_migration
from workbook.store import Workbook


def note(title: str, kind: str = "concept", heading: str = "Summary", **extra: str) -> str:
    lines = [f"title: {title}", f"kind: {kind}"] + [f"{key}: {value}" for key, value in extra.items()]
    return "---\n" + "\n".join(lines) + f"\n---\n## {heading}\n\nx\n"


def test_doctor_finds_broken_lonely_tags_and_dangling_links(root):
    write(root, "ledger/billing/a.md", note("A", tags="[search-filters, export]", links="[ledger/b, ledger/gone]"))
    write(root, "ledger/billing/b.md", note("B", tags="[search-filters, export]"))
    write(root, "ledger/billing/c.md", note("C", tags="[search]"))
    write(root, "ledger/tasks/2026-12-01-t.md", note("T", kind="task", pieces="[ledger/p-gone]"))
    write(root, "ledger/billing/broken.md", "---\ntitle: [broken\n---\n")
    write(root, "atlas/x/d.md", note("D", tags="[alone]"))
    [report] = run_doctor(Workbook(root), project="ledger", roots={})
    assert report.project == "ledger"
    assert [item["id"] for item in report.broken] == ["ledger/broken"]
    assert report.lonely_tags == [{"tag": "search", "note": "ledger/c", "similar": ["search-filters"]}]
    assert report.dangling == [
        {"id": "ledger/a", "field": "links", "target": "ledger/gone"},
        {"id": "ledger/2026-12-01-t", "field": "pieces", "target": "ledger/p-gone"},
    ]
    assert report.pieces == [] and report.pieces_skipped is None
    write(root, "ledger/billing/p.md", note("P", kind="piece", files="[a.ts]"))
    [report] = run_doctor(Workbook(root), project="ledger", roots={})
    assert "project folder" in report.pieces_skipped


def test_doctor_checks_pieces_when_the_root_is_known(tmp_path, root):
    repo = git_repo(tmp_path / "mono")
    (repo / "a.ts").write_text("a\n")
    head = commit_all(repo)
    git(repo, "branch", "-m", "staging")
    (repo / "a.ts").write_text("b\n")
    commit_all(repo, "change")
    write(root, "ledger/billing/p.md", note("P", kind="piece", files="[a.ts]", commits=f"['.@{head}']"))
    write(root, "ledger/billing/q.md", note("Q", kind="piece", files="[a.ts]", commits="['.@deadbeef']", checked="2099-01-01"))
    [report] = run_doctor(Workbook(root), project="ledger", roots={"ledger": repo})
    assert report.pieces_skipped is None
    assert [(item["id"], item["status"]) for item in report.pieces] == [("ledger/p", "changed")]
    assert report.pieces_checked == 2


def test_doctor_on_every_project_and_a_clean_one(root):
    write(root, "ledger/billing/a.md", note("A", tags="[x]"))
    write(root, "ledger/billing/b.md", note("B", tags="[x]"))
    write(root, "general/db/c.md", note("C"))
    reports = run_doctor(Workbook(root), roots={})
    assert [report.project for report in reports] == ["general", "ledger"]
    assert all(report.clean for report in reports)


def test_doctor_finds_conflict_markers(root):
    write(root, "ledger/billing/a.md", note("A") + "<<<<<<< HEAD\nmine\n=======\ntheirs\n>>>>>>> abc (x)\n")
    write(root, "ledger/billing/b.md", note("B") + "```\n=======\n```\n")
    [report] = run_doctor(Workbook(root), project="ledger", roots={})
    assert report.conflict_markers == ["ledger/a"] and not report.clean


def test_doctor_reports_italian_headings(root):  # COMPAT(0.6): remove
    write(root, "ledger/billing/a.md", note("A", heading="In breve"))
    write(root, "ledger/billing/b.md", note("B"))
    write(root, "ledger/billing/qa.md", note("Q") + "## Questions and answers\n\n- **D:** perché? · **R:** così · ✅ 2026-12-01\n")  # COMPAT(0.6): remove (D/R)
    [report] = run_doctor(Workbook(root), project="ledger", roots={})
    assert report.unmigrated == ["ledger/a", "ledger/qa"]
    assert not report.clean
    assert report.as_json()["unmigrated"] == ["ledger/a", "ledger/qa"]
    assert "run `workbook migrate`" in render([report])


def test_doctor_skips_unreadable_notes_when_looking_for_italian_headings(root):  # COMPAT(0.6): remove
    path = root / "ledger" / "billing" / "latin.md"
    path.parent.mkdir(parents=True)
    path.write_bytes(note("L", heading="In breve").encode("utf-8") + b"\xff\xfe\n")
    [report] = run_doctor(Workbook(root), project="ledger", roots={})
    assert report.unmigrated == []


def test_doctor_lists_exactly_what_migrate_would_change(root):  # COMPAT(0.6): remove
    """A broken header doesn't stop migrate, so doctor lists that note too (and as broken)."""
    write(root, "ledger/tasks/broken.md", "---\ntitle: [unclosed\n---\n## Decisioni\n\n- yes\n")
    write(root, "ledger/tasks/open.md", "---\ntitle: Open\n## Decisioni\n\n- yes\n")
    write(root, "ledger/billing/a.md", note("A", heading="In breve"))
    write(root, "ledger/billing/b.md", note("B"))
    wb = Workbook(root)
    [report] = run_doctor(wb, project="ledger", roots={})
    assert report.unmigrated == sorted(item.id for item in plan_migration(wb))
    assert report.unmigrated == ["ledger/a", "ledger/broken", "ledger/open"]
    assert {item["id"] for item in report.broken} == {"ledger/broken", "ledger/open"}


def test_doctor_clean_after_migration(root):  # COMPAT(0.6): remove
    write(root, "ledger/billing/a.md", note("A", heading="In breve"))
    wb = Workbook(root)
    assert run_doctor(wb, project="ledger", roots={})[0].unmigrated == ["ledger/a"]
    apply_migration(plan_migration(wb))
    [report] = run_doctor(Workbook(root), project="ledger", roots={})
    assert report.unmigrated == [] and report.clean


def test_doctor_counts_unmigrated_notes_in_singular_and_plural(root):  # COMPAT(0.6): remove
    write(root, "ledger/billing/a.md", note("A", heading="In breve"))
    [report] = run_doctor(Workbook(root), project="ledger", roots={})
    assert "  1 note still uses Italian headings" in render([report])
    write(root, "ledger/billing/b.md", note("B", heading="In breve"))
    [report] = run_doctor(Workbook(root), project="ledger", roots={})
    assert "  2 notes still use Italian headings" in render([report])


def chapter(root, name: str, project: str = "ledger", **extra: str) -> None:
    lines = [f"title: {name}", "kind: chapter"] + [f"{key}: {value}" for key, value in extra.items()]
    write(root, f"{project}/book/{name}.md", "---\n" + "\n".join(lines) + "\n---\n## Scope\n\nx\n")


def book_problems(root) -> list[tuple[str, str]]:
    [report] = run_doctor(Workbook(root), project="ledger", roots={})
    return [(item["id"], item["problem"]) for item in report.book]


def test_doctor_book_problems(root):
    chapter(root, "ok", order="1")
    chapter(root, "text", order="'3'")
    chapter(root, "zero", order="0")
    chapter(root, "bool", order="true")
    chapter(root, "none")
    chapter(root, "dup-a", order="7")
    chapter(root, "dup-b", order="7")
    chapter(root, "dup-c", order="7")
    chapter(root, "old", order="8", retired="2026-12-01")
    chapter(root, "needs-old", order="9", requires="[ledger/old]")
    write(root, "ledger/billing/c.md", note("C"))
    chapter(root, "needs-concept", order="10", requires="[ledger/c]")
    chapter(root, "needs-gone", order="11", requires="[ledger/gone]")
    chapter(root, "loop-b", order="12", requires="[ledger/loop-c]")
    chapter(root, "loop-a", order="13", requires="[ledger/loop-b]")
    chapter(root, "loop-c", order="14", requires="[ledger/loop-a]")
    chapter(root, "self", order="15", requires="[ledger/self]")
    chapter(root, "twin-y", order="16", requires="[ledger/twin-x]")
    chapter(root, "twin-x", order="17", requires="[ledger/twin-y]")
    [report] = run_doctor(Workbook(root), project="ledger", roots={})
    problems = sorted((item["id"], item["problem"]) for item in report.book)
    assert problems == sorted(
        [
            ("ledger/text", "no valid order"),
            ("ledger/zero", "no valid order"),
            ("ledger/bool", "no valid order"),
            ("ledger/none", "no valid order"),
            ("ledger/dup-b", "same order as ledger/dup-a"),
            ("ledger/dup-c", "same order as ledger/dup-a"),
            ("ledger/needs-old", "requires a retired chapter: ledger/old"),
            ("ledger/needs-concept", "requires ledger/c, which is not a chapter"),
            ("ledger/loop-a", "dependency cycle: ledger/loop-a → ledger/loop-b → ledger/loop-c → ledger/loop-a"),
            ("ledger/self", "dependency cycle: ledger/self → ledger/self"),
            ("ledger/twin-x", "dependency cycle: ledger/twin-x → ledger/twin-y → ledger/twin-x"),
        ]
    )
    assert report.dangling == [{"id": "ledger/needs-gone", "field": "requires", "target": "ledger/gone"}]
    assert not report.clean
    assert report.as_json()["book"] == report.book
    assert "  book: ledger/zero — no valid order" in render([report])


def test_doctor_reads_requires_written_by_hand(root):
    chapter(root, "a", order="1", requires="ledger/b")
    chapter(root, "b", order="2", requires="[3, '', ledger/a]")
    assert book_problems(root) == [("ledger/a", "dependency cycle: ledger/a → ledger/b → ledger/a")]


def test_doctor_checks_link_fields_of_the_book(root):
    chapter(root, "a", order="1", superseded_by="[ledger/gone]")
    write(root, "ledger/tasks/2026-12-01-t.md", note("T", kind="task", chapters="[ledger/a, ledger/nope]"))
    [report] = run_doctor(Workbook(root), project="ledger", roots={})
    assert report.dangling == [
        {"id": "ledger/a", "field": "superseded_by", "target": "ledger/gone"},
        {"id": "ledger/2026-12-01-t", "field": "chapters", "target": "ledger/nope"},
    ]


def test_doctor_clean_book(root):
    chapter(root, "a", order="1")
    chapter(root, "b", order="2", requires="[ledger/a]")
    chapter(root, "old", order="2", retired="2026-12-01")
    chapter(root, "other", project="atlas", order="1")
    reports = run_doctor(Workbook(root), roots={})
    assert all(report.clean and report.book == [] for report in reports)
    assert all(report.as_json()["book"] == [] for report in reports)
    assert "all good" in render(reports)


def test_doctor_flags_a_chapter_without_a_header(root):
    chapter(root, "a", order="1")
    write(root, "ledger/book/bare.md", "## Scope\n\nno header\n")
    write(root, "ledger/book/broken.md", "---\ntitle: [broken\n---\n## Scope\n\nx\n")
    [report] = run_doctor(Workbook(root), project="ledger", roots={})
    assert [item["id"] for item in report.broken] == ["ledger/broken"]
    problems = [(item["id"], item["problem"]) for item in report.book]
    assert ("ledger/bare", "no header: it counts as an AI draft") in problems
    assert not any(note_id == "ledger/broken" and "no header" in problem for note_id, problem in problems)
    assert "  book: ledger/bare — no header: it counts as an AI draft" in render([report])


def test_doctor_names_a_requirement_from_another_project(root):
    chapter(root, "a", order="1", requires="[atlas/intro]")
    chapter(root, "intro", project="atlas", order="1")
    assert book_problems(root) == [("ledger/a", "requires atlas/intro, a chapter of another project")]
