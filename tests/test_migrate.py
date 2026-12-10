import errno
import io
import json
import os
import subprocess
from pathlib import Path

import pytest
from conftest import read, write
from helpers import git

from workbook import migrate, sync
from workbook.cli import main
from workbook.migrate import (
    LineChange,
    MigrationError,
    apply_migration,
    migrate_text,
    plan_migration,
)
from workbook.paths import config_dir
from workbook.review import QA_LINE, questions_of
from workbook.store import Workbook, summary
from workbook.sync import SyncStatus, init_repo, locked_notebook, run_sync
from workbook.templates import DATED_HEADINGS, ITALIAN_HEADINGS

HEADER = "---\ntitle: Idempotency key\nkind: concept\nproject: ledger\ntopic: payments\n---\n"

CONCEPT = HEADER + (
    "## In breve\n"
    "\n"
    "A key makes a retried request safe.\n"
    "\n"
    "## Domande e risposte\n"
    "\n"
    "- **D:** Why a key? · **R:** To spot retries · ✅ right\n"
    "- **D:** Where is it kept? · **R:** In the invoicing table · ⚠️ partly\n"
    "\n"
    "## Aggiornamento (08/12/2026)\n"
    "\n"
    "Keys expire after a day.\n"
    "\n"
    "## Fonti\n"
    "\n"
    "- [code: ledger/api.py]\n"
)

CONCEPT_MIGRATED = HEADER + (
    "## Summary\n"
    "\n"
    "A key makes a retried request safe.\n"
    "\n"
    "## Questions and answers\n"
    "\n"
    "- **Q:** Why a key? · **A:** To spot retries · ✅ right\n"
    "- **Q:** Where is it kept? · **A:** In the invoicing table · ⚠️ partly\n"
    "\n"
    "## Update (2026-12-08)\n"
    "\n"
    "Keys expire after a day.\n"
    "\n"
    "## Sources\n"
    "\n"
    "- [code: ledger/api.py]\n"
)

ENGLISH = "---\ntitle: Retries\nkind: concept\n---\n## Summary\n\nAlready English.\n"


@pytest.fixture(autouse=True)
def _no_real_notebook(tmp_path, monkeypatch):
    """No test here reaches the real notebook, even one that forgets to point WORKBOOK_HOME somewhere."""
    monkeypatch.setenv("WORKBOOK_HOME", str(tmp_path / "unused-notebook"))


@pytest.fixture(autouse=True)
def _git_identity(monkeypatch):
    for key, value in {
        "GIT_AUTHOR_NAME": "test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }.items():
        monkeypatch.setenv(key, value)


@pytest.fixture
def pi(tmp_path: Path) -> Path:
    path = tmp_path / "pi" / "workbook.git"
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "--bare", str(path)], check=True)
    return path


def machine(tmp_path: Path, name: str) -> Path:
    path = tmp_path / name / "workbook"
    path.mkdir(parents=True)
    return path


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def run(capsys, monkeypatch, home: Path, argv: list[str], stdin: io.StringIO | None = None):
    monkeypatch.setenv("WORKBOOK_HOME", str(home))
    monkeypatch.setattr("sys.stdin", stdin if stdin is not None else io.StringIO(""))
    code = main(argv)
    out, err = capsys.readouterr()
    return code, out, err


def snapshot(home: Path) -> dict[str, bytes]:
    return {str(path.relative_to(home)): path.read_bytes() for path in sorted(home.rglob("*.md")) if ".git" not in path.parts}


def assert_only_lines_changed(old: str, new: str, changes: list[LineChange]) -> None:
    """Same number of lines; a line not in changes is byte-identical; a changed line keeps its own ending."""
    old_lines, new_lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
    assert len(old_lines) == len(new_lines)
    changed = {change.line for change in changes}
    for number, (before, after) in enumerate(zip(old_lines, new_lines, strict=True), 1):
        if number in changed:
            assert before[len(before.splitlines()[0]) :] == after[len(after.splitlines()[0]) :]
        else:
            assert before == after, number


# --- migrate_text -----------------------------------------------------------


def test_structural_headings_become_english():
    text = "".join(f"## {italian}\n\nabout {italian}\n\n" for italian in ITALIAN_HEADINGS)
    expected = "".join(f"## {english}\n\nabout {italian}\n\n" for italian, english in ITALIAN_HEADINGS.items())
    migrated, changes = migrate_text(text)
    assert migrated == expected
    assert len(changes) == len(ITALIAN_HEADINGS)
    assert migrate_text("##  in  BREVE  \nx\n")[0] == "## Summary\nx\n"


def test_dated_headings_become_iso():
    dated = {italian: english for italian, english in ITALIAN_HEADINGS.items() if english in DATED_HEADINGS}
    assert set(dated) == {"Aggiornamento", "Approfondimento", "Correzione", "Verifica"}
    for italian, english in dated.items():
        migrated, changes = migrate_text(f"## {italian} (08/12/2026)\n\ntext\n")
        assert migrated == f"## {english} (2026-12-08)\n\ntext\n"
        assert changes == [LineChange(1, f"## {italian} (08/12/2026)", f"## {english} (2026-12-08)")]
    assert migrate_text("## aggiornamento (09/12/2026)\n")[0] == "## Update (2026-12-09)\n"


def test_free_text_headings_are_left_alone():
    text = (
        "## Aggiunte del 04/12 (04/12/2026)\n"
        "## Nel progetto (ledger)\n"
        "## Aggiornamento del (08/12/2026)\n"
        "## Aggiornamento (8/12/2026)\n"
        "## Aggiornamento (31/02/2026)\n"
        "## Aggiornamento (2026-12-08)\n"
        "## Update (08/12/2026)\n"
        "## Avanzamento (08/12/2026)\n"
        "## In breve, per ora\n"
        "### In breve\n"
        "# Fonti\n"
        "##Fonti\n"
        " ## Fonti\n"
        "In breve\n"
    )
    assert migrate_text(text) == (text, [])


def test_qa_prefixes_become_q_and_a():
    text = (
        "## Domande e risposte\n"
        "\n"
        "- **D:** What is it? · **R:** A key · ✅ right\n"
        "- **D:** Still open, no answer yet\n"
        "- **D:** Is · **R:** a marker? · **R:** twice · ❌ no\n"
        "Plain text quoting **D:** and · **R:** stays.\n"
        "\n"
        "## Questions and answers\n"
        "\n"
        "- **D:** Old line under the English heading · **R:** yes\n"
    )
    expected = (
        "## Questions and answers\n"
        "\n"
        "- **Q:** What is it? · **A:** A key · ✅ right\n"
        "- **D:** Still open, no answer yet\n"
        "- **Q:** Is · **A:** a marker? · **R:** twice · ❌ no\n"
        "Plain text quoting **D:** and · **R:** stays.\n"
        "\n"
        "## Questions and answers\n"
        "\n"
        "- **Q:** Old line under the English heading · **A:** yes\n"
    )
    migrated, changes = migrate_text(text)
    assert migrated == expected
    assert [change.line for change in changes] == [1, 3, 5, 10]
    assert changes[1] == LineChange(
        3, "- **D:** What is it? · **R:** A key · ✅ right", "- **Q:** What is it? · **A:** A key · ✅ right"
    )


def test_every_line_review_reads_is_converted_keeping_its_spacing():
    pairs = [
        ("- **D:** q ·**R:** a · ✅ ok", "- **Q:** q ·**A:** a · ✅ ok"),
        ("- **D:**q·**R:**a", "- **Q:**q·**A:**a"),
        ("* **D:** star · **R:** a", "* **Q:** star · **A:** a"),
        ("+ **D:** plus · **R:** a · ⚠️ partly", "+ **Q:** plus · **A:** a · ⚠️ partly"),
        ("  - **D:** indented · **R:** a", "  - **Q:** indented · **A:** a"),
        ("-  **D:**  two spaces  ·  **R:**  a  ", "-  **Q:**  two spaces  ·  **A:**  a  "),
        ("\t- **D:** tab · **R:** a", "\t- **Q:** tab · **A:** a"),
        ("- **Q:** half done ·**R:** a", "- **Q:** half done ·**A:** a"),
        ("- **D:** other half · **A:** a", "- **Q:** other half · **A:** a"),
    ]
    text = "## Domande e risposte\r\n\r\n" + "".join(f"{before}\r\n" for before, _ in pairs)
    expected = "## Questions and answers\r\n\r\n" + "".join(f"{after}\r\n" for _, after in pairs)
    migrated, changes = migrate_text(text)
    assert migrated == expected
    assert [(change.before, change.after) for change in changes[1:]] == pairs
    assert_only_lines_changed(text, migrated, changes)
    assert migrate_text(migrated) == (migrated, [])
    for _, after in pairs:
        assert QA_LINE.match(after)


def test_lines_review_does_not_read_are_left_alone():
    text = (
        "## Domande e risposte\n"
        "- **D:** no answer at all\n"
        "- **D:** no answer · **R:**\n"
        "1. **D:** numbered · **R:** a\n"
        "- **Q:** already done · **A:** a\n"
    )
    assert migrate_text(text)[0] == text.replace("## Domande e risposte", "## Questions and answers")


def test_qa_lines_elsewhere_are_left_alone():
    qa = "- **D:** q · **R:** a\n"
    text = qa + "\n## Fonti\n\n" + qa + "\n## Domande aperte\n\n" + qa + "\n## Nel progetto (ledger)\n\n" + qa
    expected = qa + "\n## Sources\n\n" + qa + "\n## Open questions\n\n" + qa + "\n## Nel progetto (ledger)\n\n" + qa
    assert migrate_text(text)[0] == expected


def test_fenced_code_is_left_alone():
    text = (
        "## In breve\n"
        "\n"
        "```markdown\n"
        "## Domande e risposte\n"
        "- **D:** in code · **R:** a\n"
        "```\n"
        "\n"
        "## Domande e risposte\n"
        "\n"
        "~~~\n"
        "- **D:** in code too · **R:** a\n"
        "## Fonti\n"
        "~~~\n"
        "- **D:** real · **R:** a\n"
    )
    expected = (
        "## Summary\n"
        "\n"
        "```markdown\n"
        "## Domande e risposte\n"
        "- **D:** in code · **R:** a\n"
        "```\n"
        "\n"
        "## Questions and answers\n"
        "\n"
        "~~~\n"
        "- **D:** in code too · **R:** a\n"
        "## Fonti\n"
        "~~~\n"
        "- **Q:** real · **A:** a\n"
    )
    assert migrate_text(text)[0] == expected


def test_every_other_byte_is_identical():
    text = (
        "---\r\ntitle: Caffè\r\nkind: concept\r\n---\r\n"
        "Preamble with trailing spaces   \r\n"
        "## In breve\r\n"
        "\r\n"
        "Tabs\tand ünïcödé — «quotes» 🙂\r\n"
        "## Domande e risposte\n"
        "- **D:** mixed endings · **R:** kept\r\n"
        "\n"
        "\n"
        "## Decisioni\r"
        "old mac ending\r"
        "## Fonti"
    )
    migrated, changes = migrate_text(text)
    assert_only_lines_changed(text, migrated, changes)
    assert [change.line for change in changes] == [6, 9, 10, 13, 15]
    assert "## Summary\r\n" in migrated and "## Questions and answers\n" in migrated
    assert "- **Q:** mixed endings · **A:** kept\r\n" in migrated and "## Decisions\r" in migrated
    assert migrated.endswith("old mac ending\r## Sources")


def test_header_is_untouched():
    header = (
        "---\r\n"
        "## In breve\r\n"
        "title: '## Fonti'\r\n"
        "kind: concept\r\n"
        "---\r\n"
    )
    text = header + "## In breve\r\n\r\ntext\r\n"
    migrated, changes = migrate_text(text)
    assert migrated == header + "## Summary\r\n\r\ntext\r\n"
    assert changes == [LineChange(6, "## In breve", "## Summary")]


def test_line_numbers_point_at_the_file_lines():
    for text in (CONCEPT, CONCEPT.removeprefix(HEADER), "﻿" + CONCEPT):
        _, changes = migrate_text(text)
        lines = text.splitlines()
        assert changes and all(lines[change.line - 1] == change.before for change in changes)


def test_italian_and_english_twins_lose_nothing():
    text = "## Decisioni\n\n- old one\n\n## Decisions\n\n- new one\n"
    migrated, changes = migrate_text(text)
    assert migrated == "## Decisions\n\n- old one\n\n## Decisions\n\n- new one\n"
    assert_only_lines_changed(text, migrated, changes)


def test_idempotent():
    text = CONCEPT + "".join(f"\n## {italian}\n\n- **D:** q · **R:** a\n" for italian in ITALIAN_HEADINGS)
    migrated, changes = migrate_text(text)
    assert changes
    assert migrate_text(migrated) == (migrated, [])
    migrated, changes = migrate_text(CONCEPT)
    assert migrated == CONCEPT_MIGRATED
    assert [change.line for change in changes] == [7, 11, 13, 14, 16, 20]
    assert changes[3] == LineChange(
        14,
        "- **D:** Where is it kept? · **R:** In the invoicing table · ⚠️ partly",
        "- **Q:** Where is it kept? · **A:** In the invoicing table · ⚠️ partly",
    )
    assert migrate_text(CONCEPT_MIGRATED) == (CONCEPT_MIGRATED, [])


# --- plan and apply ---------------------------------------------------------


def test_plan_lists_only_notes_with_changes(root):
    write(root, "ledger/payments/idempotency.md", CONCEPT)
    write(root, "ledger/payments/retries.md", ENGLISH)
    plan = plan_migration(Workbook(root))
    assert [(item.id, item.path) for item in plan] == [("ledger/idempotency", root / "ledger/payments/idempotency.md")]
    assert [change.line for change in plan[0].changes] == [7, 11, 13, 14, 16, 20]


def test_apply_keeps_the_bytes_on_disk(root):
    path = root / "atlas/tasks/2026-12-01-export.md"
    path.parent.mkdir(parents=True)
    raw = "﻿---\r\ntitle: Export\r\nkind: task\r\n---\r\n## Obiettivo\r\n\r\nCSV è pronto\r\n## Decisioni\n- keep it\n## Fonti"
    path.write_bytes(raw.encode("utf-8"))
    apply_migration(plan_migration(Workbook(root)))
    expected = raw.replace("## Obiettivo", "## Goal").replace("## Decisioni", "## Decisions").replace("## Fonti", "## Sources")
    assert path.read_bytes() == expected.encode("utf-8")


def test_a_note_not_in_utf8_is_skipped(root):
    path = root / "atlas/topic/latin.md"
    path.parent.mkdir(parents=True)
    raw = "## In breve\n\nperché\n".encode("latin-1")
    path.write_bytes(raw)
    plan = plan_migration(Workbook(root))
    assert plan == []
    apply_migration(plan)
    assert path.read_bytes() == raw


def test_apply_migrates_the_file_as_it_is_when_written(root, monkeypatch):
    path = write(root, "ledger/payments/idempotency.md", CONCEPT)
    plan = plan_migration(Workbook(root))
    write(root, "ledger/payments/idempotency.md", CONCEPT + "\n## Approfondimento (09/12/2026)\n\nadded meanwhile\n")
    written: list[Path] = []
    real = migrate.write_text
    monkeypatch.setattr(migrate, "write_text", lambda target, text: (written.append(target), real(target, text)))
    applied = apply_migration(plan)
    assert written == [path]
    assert read(path) == CONCEPT_MIGRATED + "\n## Deep dive (2026-12-09)\n\nadded meanwhile\n"
    assert [(item.id, item.path) for item in applied] == [("ledger/idempotency", path)]
    assert [change.line for change in applied[0].changes] == [7, 11, 13, 14, 16, 20, 24]


def test_apply_returns_only_what_it_wrote(root):
    gone = write(root, "atlas/scheduling/slots.md", "## Fonti\n")
    latin = write(root, "atlas/scheduling/latin.md", "## Fonti\n")
    done = write(root, "atlas/scheduling/done.md", "## Fonti\n")
    kept = write(root, "ledger/payments/idempotency.md", CONCEPT)
    plan = plan_migration(Workbook(root))
    assert len(plan) == 4
    gone.unlink()
    latin.write_bytes("## Fonti\n\nperché\n".encode("latin-1"))
    write(root, "atlas/scheduling/done.md", "## Sources\n")
    applied = apply_migration(plan)
    assert [item.path for item in applied] == [kept]
    assert not gone.exists() and latin.read_bytes() == "## Fonti\n\nperché\n".encode("latin-1")
    assert read(done) == "## Sources\n"


def test_a_write_error_stops_and_names_the_file(root, capsys, monkeypatch):
    first = write(root, "atlas/scheduling/slots.md", "## Fonti\n")
    second = write(root, "ledger/payments/idempotency.md", CONCEPT)
    real = migrate.write_text

    def failing(target, text):
        if target == second:
            raise PermissionError(13, "Permission denied", str(target))
        real(target, text)

    monkeypatch.setattr(migrate, "write_text", failing)
    with pytest.raises(MigrationError) as raised:
        apply_migration(plan_migration(Workbook(root)))
    assert raised.value.path == second and [item.path for item in raised.value.applied] == [first]
    code, out, err = run(capsys, monkeypatch, root, ["migrate", "--yes"])
    assert code == 1 and out == ""
    assert str(second) in err and "Permission denied" in err and "again is safe" in err
    assert "Traceback" not in err
    assert read(second) == CONCEPT
    monkeypatch.setattr(migrate, "write_text", real)
    code, out, _ = run(capsys, monkeypatch, root, ["migrate", "--yes"])
    assert code == 0 and out.strip() == "Migrated 1 note (6 lines)."
    assert read(second) == CONCEPT_MIGRATED


def test_readers_see_the_same_note_after_migration(root):
    path = write(root, "ledger/payments/idempotency.md", CONCEPT)
    wb = Workbook(root)
    note = wb.get("ledger/idempotency")
    before = (questions_of(note), summary(note.body))
    apply_migration(plan_migration(wb))
    note = wb.get("ledger/idempotency")
    assert read(path) == CONCEPT_MIGRATED
    assert (questions_of(note), summary(note.body)) == before
    assert len(before[0]) == 2 and before[1] == "A key makes a retried request safe."


# --- CLI --------------------------------------------------------------------


def test_cli_dry_run_writes_nothing(root, capsys, monkeypatch):
    write(root, "ledger/payments/idempotency.md", CONCEPT)
    write(root, "ledger/payments/retries.md", ENGLISH)
    before = snapshot(root)
    code, out, _ = run(capsys, monkeypatch, root, ["migrate", "--dry-run"])
    assert code == 0
    assert "ledger/idempotency" in out and "ledger/retries" not in out
    assert "- ## In breve" in out and "+ ## Summary" in out
    assert "+ - **Q:** Why a key? · **A:** To spot retries · ✅ right" in out
    code, out, _ = run(capsys, monkeypatch, root, ["migrate", "--dry-run", "--json"])
    data = json.loads(out)
    assert code == 0 and data["dry_run"] is True
    assert data["notes"][0]["id"] == "ledger/idempotency"
    assert data["notes"][0]["changes"][0] == {"line": 7, "before": "## In breve", "after": "## Summary"}
    assert (data["changed_notes"], data["changed_lines"]) == (1, 6)
    assert snapshot(root) == before


def test_cli_without_sync_needs_yes(root, capsys, monkeypatch):
    write(root, "ledger/payments/idempotency.md", CONCEPT)
    before = snapshot(root)
    code, out, err = run(capsys, monkeypatch, root, ["migrate"])
    assert code == 1 and out == ""
    assert "--yes" in err and "no git history" in err and "Copy the notebook folder" in err
    assert snapshot(root) == before


def test_cli_without_sync_asks_on_a_terminal(root, capsys, monkeypatch):
    write(root, "ledger/payments/idempotency.md", CONCEPT)
    write(root, "atlas/scheduling/slots.md", "## Fonti\n\n- [call: planning]\n")
    before = snapshot(root)
    code, out, err = run(capsys, monkeypatch, root, ["migrate"], Terminal("n\n"))
    assert code == 1 and "Migrate 2 notes? [y/N]" in err
    assert snapshot(root) == before
    code, out, err = run(capsys, monkeypatch, root, ["migrate"], Terminal("y\n"))
    assert code == 0
    assert out.strip() == "Migrated 2 notes (7 lines)."
    assert read(root / "ledger/payments/idempotency.md") == CONCEPT_MIGRATED


def test_cli_with_yes_and_json(root, capsys, monkeypatch):
    path = write(root, "ledger/payments/idempotency.md", CONCEPT)
    code, out, err = run(capsys, monkeypatch, root, ["migrate", "--yes", "--json"])
    data = json.loads(out)
    assert code == 0 and data["dry_run"] is False
    assert (data["changed_notes"], data["changed_lines"], data["sync"]) == (1, 6, None)
    assert "no git history" in err
    assert read(path) == CONCEPT_MIGRATED
    code, out, _ = run(capsys, monkeypatch, root, ["migrate", "--yes"])
    assert code == 0 and out.strip() == "Nothing to migrate."


def test_cli_refuses_on_sync_conflict(tmp_path, pi, capsys, monkeypatch):
    mac, pc = machine(tmp_path, "mac"), machine(tmp_path, "pc")
    write(mac, "ledger/payments/idempotency.md", CONCEPT)
    init_repo(mac, str(pi))
    init_repo(pc, str(pi))
    write(mac, "ledger/payments/idempotency.md", CONCEPT.replace("after a day", "after an hour"))
    assert run_sync(mac).state == "ok"
    write(pc, "ledger/payments/idempotency.md", CONCEPT.replace("after a day", "after a week"))
    assert run_sync(pc).state == "conflict"
    before, log = snapshot(pc), git(pc, "log", "--format=%s")
    code, out, err = run(capsys, monkeypatch, pc, ["migrate", "--yes"])
    assert code == 1 and out == ""
    assert "conflict" in err and "ledger/payments/idempotency.md" in err
    assert snapshot(pc) == before and git(pc, "log", "--format=%s") == log


def failing_write(monkeypatch, path: Path, then=None):
    """Make the write of path fail with «No space left on device»; then() runs just before."""
    real = migrate.write_text

    def write_text(target, text):
        if target == path:
            if then:
                then()
            raise OSError(errno.ENOSPC, "No space left on device", str(target))
        real(target, text)

    monkeypatch.setattr(migrate, "write_text", write_text)


def test_a_write_error_with_sync_commits_what_was_written(tmp_path, pi, capsys, monkeypatch):
    mac = machine(tmp_path, "mac")
    first = write(mac, "atlas/scheduling/slots.md", "## Fonti\n")
    second = write(mac, "ledger/payments/idempotency.md", CONCEPT)
    init_repo(mac, str(pi))
    failing_write(monkeypatch, second)
    code, out, err = run(capsys, monkeypatch, mac, ["migrate"])
    assert code == 1 and out == ""
    assert f"could not migrate {second}: No space left on device." in err
    assert "1 note migrated before it, committed." in err
    assert f"Check {second}: the failed write may have cut it short (its previous version is in the git history)" in err
    assert "again is safe" in err
    assert git(mac, "log", "-1", "--format=%s") == "migrate notes to English structure"
    assert git(mac, "show", "--name-only", "--format=", "HEAD") == "atlas/scheduling/slots.md"
    assert read(first) == "## Sources\n" and read(second) == CONCEPT


def test_a_write_error_on_the_first_note_commits_nothing(tmp_path, pi, capsys, monkeypatch):
    mac = machine(tmp_path, "mac")
    first = write(mac, "atlas/scheduling/slots.md", "## Fonti\n")
    write(mac, "ledger/payments/idempotency.md", CONCEPT)
    init_repo(mac, str(pi))
    log = git(mac, "log", "--format=%H")
    failing_write(monkeypatch, first)
    code, _, err = run(capsys, monkeypatch, mac, ["migrate"])
    assert code == 1
    assert "No note was migrated before it." in err and "committed" not in err
    assert git(mac, "log", "--format=%H") == log


def test_a_write_error_then_a_failed_commit_reports_both(tmp_path, pi, capsys, monkeypatch):
    mac = machine(tmp_path, "mac")
    write(mac, "atlas/scheduling/slots.md", "## Fonti\n")
    second = write(mac, "ledger/payments/idempotency.md", CONCEPT)
    init_repo(mac, str(pi))

    def break_commits():
        def commit_all(home, message=None):
            raise sync.SyncError("fatal: unable to write new index file")

        monkeypatch.setattr(sync, "_commit_all", commit_all)

    failing_write(monkeypatch, second, then=break_commits)
    code, out, err = run(capsys, monkeypatch, mac, ["migrate"])
    assert code == 1 and out == ""
    assert f"could not migrate {second}: No space left on device." in err
    assert "1 note migrated before it." in err and "committed." not in err
    assert "The commit did not work: fatal: unable to write new index file." in err
    assert f"Check {second}" in err and "again is safe" in err


def test_a_failed_commit_alone_is_reported(tmp_path, pi, capsys, monkeypatch):
    mac = machine(tmp_path, "mac")
    path = write(mac, "ledger/payments/idempotency.md", CONCEPT)
    init_repo(mac, str(pi))
    real = migrate.write_text

    def broken_commit(home, message=None):
        raise sync.SyncError("boom")

    def write_then_break_commits(target, text):
        real(target, text)
        monkeypatch.setattr(sync, "_commit_all", broken_commit)

    monkeypatch.setattr(migrate, "write_text", write_then_break_commits)
    code, _, err = run(capsys, monkeypatch, mac, ["migrate"])
    assert code == 1 and "notes migrated, but the commit did not work: boom" in err
    assert read(path) == CONCEPT_MIGRATED


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="needs POSIX permissions and a non-root user")
def test_an_unreadable_note_stops_the_plan(root, capsys, monkeypatch):
    other = write(root, "atlas/scheduling/slots.md", "## Fonti\n")
    locked = write(root, "ledger/payments/idempotency.md", CONCEPT)
    locked.chmod(0)
    try:
        with pytest.raises(MigrationError) as raised:
            plan_migration(Workbook(root))
        assert raised.value.path == locked
        for argv in (["migrate", "--yes"], ["migrate", "--dry-run"]):
            code, out, err = run(capsys, monkeypatch, root, argv)
            assert code == 1 and out == ""
            assert f"could not read {locked}: Permission denied; nothing was changed" in err
            assert "Traceback" not in err
    finally:
        locked.chmod(0o644)
    assert read(other) == "## Fonti\n" and read(locked) == CONCEPT


def test_cli_stops_when_the_sync_lock_is_taken(tmp_path, pi, capsys, monkeypatch):
    mac = machine(tmp_path, "mac")
    path = write(mac, "ledger/payments/idempotency.md", CONCEPT)
    init_repo(mac, str(pi))
    log = git(mac, "log", "--format=%H")
    lock = config_dir() / sync.LOCK_FILE

    def plan_then_another_sync_starts(wb):
        plan = plan_migration(wb)
        lock.write_text("12345", encoding="utf-8")
        return plan

    monkeypatch.setattr("workbook.cli.plan_migration", plan_then_another_sync_starts)
    monkeypatch.setattr(sync, "LOCK_WAIT_SECONDS", 0)
    try:
        code, out, err = run(capsys, monkeypatch, mac, ["migrate"])
    finally:
        lock.unlink(missing_ok=True)
    assert code == 1 and out == ""
    assert "another sync is still running" in err and "nothing was changed" in err
    assert read(path) == CONCEPT and git(mac, "log", "--format=%H") == log


def test_cli_names_the_notes_it_skipped(root, capsys, monkeypatch):
    gone = write(root, "atlas/scheduling/slots.md", "## Fonti\n")
    kept = write(root, "ledger/payments/idempotency.md", CONCEPT)

    def plan_then_delete(wb):
        plan = plan_migration(wb)
        gone.unlink()
        return plan

    monkeypatch.setattr("workbook.cli.plan_migration", plan_then_delete)
    code, out, err = run(capsys, monkeypatch, root, ["migrate", "--yes", "--json"])
    data = json.loads(out)
    assert code == 0
    assert (data["changed_notes"], data["changed_lines"]) == (1, 6)
    assert [note["id"] for note in data["notes"]] == ["ledger/idempotency"]
    assert data["skipped"] == [{"id": "atlas/slots", "path": str(gone)}]
    assert f"skipped {gone}" in err
    write(root, "atlas/scheduling/slots.md", "## Fonti\n")
    write(root, "ledger/payments/idempotency.md", CONCEPT)
    code, out, err = run(capsys, monkeypatch, root, ["migrate", "--yes"])
    assert code == 0 and out.strip() == "Migrated 1 note (6 lines)."
    assert f"skipped {gone}" in err and read(kept) == CONCEPT_MIGRATED


def test_cli_dry_run_with_sync_does_not_sync(tmp_path, pi, capsys, monkeypatch):
    mac = machine(tmp_path, "mac")
    write(mac, "ledger/payments/idempotency.md", CONCEPT)
    init_repo(mac, str(pi))
    write(mac, "atlas/scheduling/slots.md", "## Fonti\n")
    before = snapshot(mac)
    local, remote = git(mac, "log", "--format=%H"), git(pi, "log", "--format=%H", "main")
    code, out, err = run(capsys, monkeypatch, mac, ["migrate", "--dry-run"])
    assert code == 0
    assert "not synced first" in err
    assert "atlas/slots" in out and "ledger/idempotency" in out
    assert snapshot(mac) == before
    assert git(mac, "log", "--format=%H") == local and git(pi, "log", "--format=%H", "main") == remote
    assert git(mac, "status", "--porcelain") == "?? atlas/"


def test_cli_holds_the_sync_lock_while_writing_and_committing(tmp_path, pi, capsys, monkeypatch):
    mac = machine(tmp_path, "mac")
    write(mac, "ledger/payments/idempotency.md", CONCEPT)
    write(mac, "atlas/scheduling/slots.md", "## Fonti\n")
    init_repo(mac, str(pi))
    log = git(mac, "log", "--format=%H")
    real = migrate.write_text
    attempts: list[str] = []

    def write_then_sync(target, text):
        real(target, text)
        attempts.append(run_sync(mac, wait=0).state)  # a background sync arriving mid-migration
        assert git(mac, "log", "--format=%H") == log

    monkeypatch.setattr(migrate, "write_text", write_then_sync)
    code, out, err = run(capsys, monkeypatch, mac, ["migrate"])
    assert code == 0 and len(attempts) == 2 and out.strip() == "Migrated 2 notes (7 lines)."
    assert "not in its own commit" not in err
    assert git(mac, "log", "-1", "--format=%s") == "migrate notes to English structure"
    files = git(mac, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert sorted(files) == ["atlas/scheduling/slots.md", "ledger/payments/idempotency.md"]


def test_cli_warns_when_the_migration_has_no_commit_of_its_own(tmp_path, pi, capsys, monkeypatch):
    mac = machine(tmp_path, "mac")
    write(mac, "ledger/payments/idempotency.md", CONCEPT)
    init_repo(mac, str(pi))
    real = migrate.write_text

    def write_then_commit(target, text):
        real(target, text)
        git(mac, "add", "-A")
        git(mac, "commit", "-q", "-m", "someone else")

    monkeypatch.setattr(migrate, "write_text", write_then_commit)
    code, out, err = run(capsys, monkeypatch, mac, ["migrate"])
    assert code == 0 and out.strip() == "Migrated 1 note (6 lines)."
    assert "not in its own commit" in err


def test_locked_notebook_commits_with_the_message(tmp_path, pi):
    mac = machine(tmp_path, "mac")
    write(mac, "ledger/payments/idempotency.md", CONCEPT)
    init_repo(mac, str(pi))
    with locked_notebook(mac) as commit:
        assert commit("a message") is False
        write(mac, "ledger/payments/idempotency.md", CONCEPT_MIGRATED)
        assert commit("a message") is True
    assert git(mac, "log", "-1", "--format=%s") == "a message"
    assert git(mac, "status", "--porcelain") == ""


def test_cli_reports_a_final_sync_that_did_not_finish(tmp_path, pi, capsys, monkeypatch):
    mac = machine(tmp_path, "mac")
    path = write(mac, "ledger/payments/idempotency.md", CONCEPT)
    init_repo(mac, str(pi))
    results = iter([None, SyncStatus(state="offline", message="no route to host")])

    def fake_sync(home, **kwargs):
        result = next(results)
        return run_sync(home, **kwargs) if result is None else result

    monkeypatch.setattr("workbook.cli.run_sync", fake_sync)
    code, out, err = run(capsys, monkeypatch, mac, ["migrate"])
    assert code == 1
    assert out.strip() == "Migrated 1 note (6 lines)."
    assert "committed here" in err and "offline" in err
    assert read(path) == CONCEPT_MIGRATED
    assert git(mac, "log", "-1", "--format=%s") == "migrate notes to English structure"


def test_cli_with_sync_commits_and_pushes(tmp_path, pi, capsys, monkeypatch):
    mac = machine(tmp_path, "mac")
    write(mac, "ledger/payments/idempotency.md", CONCEPT)
    init_repo(mac, str(pi))
    write(mac, "atlas/scheduling/slots.md", "## Fonti\n\n- [call: planning]\n")
    code, out, _ = run(capsys, monkeypatch, mac, ["migrate"])
    assert code == 0
    assert out.strip() == "Migrated 2 notes (7 lines)."
    subjects = git(pi, "log", "--format=%s", "main").splitlines()
    assert subjects[0] == "migrate notes to English structure"
    assert subjects[1].startswith("workbook: ")
    assert git(pi, "show", "main:ledger/payments/idempotency.md") == CONCEPT_MIGRATED.strip()
    assert git(pi, "show", "main:atlas/scheduling/slots.md") == "## Sources\n\n- [call: planning]"
    assert git(mac, "status", "--porcelain") == ""
