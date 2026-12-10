import argparse

from workbook.cli import build_parser, main
from workbook.guide import HELP_TEXT


def subcommands() -> list[str]:
    parser = build_parser()
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return list(action.choices)
    return []


def test_guide_lists_every_subcommand():
    names = subcommands()
    assert names
    for name in names:
        assert f"workbook {name}" in HELP_TEXT, name


def test_guide_explains_learn():
    for word in ("/learn", "low", "medium-low", "medium-high", "high", "TUI keys"):
        assert word in HELP_TEXT, word


def test_guide_explains_the_single_learn_command():
    for word in ("a note id", "a plan or a branch", "step N", "now, or save a draft for later", "<note id>", "origin: ai"):
        assert word in HELP_TEXT, word
    assert "When two readings fit" in HELP_TEXT


def test_guide_has_no_old_learn_keywords_or_italian():
    for word in ("/learn qui", "/learn recupera", "approfondisci", "adesso", "recupera", "Tasti della TUI", "Da fare tue"):
        assert word not in HELP_TEXT, word
    for word in (" qui ", " dopo ", " adesso "):
        assert word not in HELP_TEXT, word


def test_help_command_prints_guide(capsys):
    assert main(["help"]) == 0
    assert capsys.readouterr().out.strip() == HELP_TEXT.strip()


def test_guide_mentions_every_binding():
    from workbook.tui.app import WorkbookApp

    section = HELP_TEXT.split("TUI keys", 1)[1].split("Where the files are", 1)[0]
    keys = {line.split()[0] for line in section.splitlines() if line.startswith("  ") and line.split()}
    for binding in WorkbookApp.BINDINGS:
        shown = binding.key_display or binding.key
        assert shown in keys, shown


def test_guide_says_a_copies_learn_with_the_note_id():
    section = HELP_TEXT.split("TUI keys", 1)[1].split("Where the files are", 1)[0]
    assert '"/learn <note id>"' in section


def test_guide_explains_pieces_and_done():
    for word in ("workbook new piece", "done", "piece", "/workbook-close"):
        assert word in HELP_TEXT, word


def test_guide_explains_tags_colors_and_filter():
    for word in ("workbook tags", "  t    ", "dim", "◆"):
        assert word in HELP_TEXT, word


def test_guide_explains_keyboard_reading_and_vim_editing():
    for word in ("Enter", "READING", "INSERT", ":wq", ":q!", ":w!", "dd"):
        assert word in HELP_TEXT, word


def test_guide_explains_doctor_and_merge():
    for word in ("workbook doctor", "--merge"):
        assert word in HELP_TEXT, word


def test_guide_explains_migrate():
    for word in ("workbook migrate", "--dry-run", "--yes", "D/R prefixes"):
        assert word in HELP_TEXT, word


def test_guide_explains_learning_while_doing():
    for word in ("origin", "branch", "To make yours", "✎", "Progress", "AI choices", "Verification"):
        assert word in HELP_TEXT, word


def test_guide_search_example_holds():
    """The stemming example in the guide is what store.term_pattern really does."""
    import re

    from workbook.store import fold, term_pattern

    match = re.search(r'"(\w+)" also finds (\w+) and (\w+)\.', " ".join(HELP_TEXT.split()))
    assert match
    pattern = term_pattern(fold(match[1]))
    assert pattern.search(fold(match[2])) and pattern.search(fold(match[3]))


def test_doctor_help_mentions_italian_headings():  # COMPAT(0.6): remove
    parser = build_parser()
    commands = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    help_text = next(a.help for a in commands._choices_actions if a.dest == "doctor")
    assert "notes still using Italian headings" in help_text


def test_doctor_help_mentions_book_problems():
    parser = build_parser()
    commands = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    help_text = next(a.help for a in commands._choices_actions if a.dest == "doctor")
    assert "book problems" in help_text


def test_guide_describes_the_book_in_the_tui():
    text = " ".join(HELP_TEXT.split())
    for phrase in (
        'the overview starts with "Book: x of y studied"',
        "book (3/7)",
        "first under the project",
        "✎ while it is an AI draft, ✓ when you studied it, ↻ when it was updated since you studied it",
        '"Title (retired)"',
        "the chapters are written by /learn",
    ):
        assert phrase in text, phrase


def test_guide_describes_the_book():
    text = " ".join(HELP_TEXT.split())
    for phrase in (
        "workbook book --project <p> [--json]",
        "--kind chapter",
        "builds the project's book",
        "studies the next chapter",
        "a chapter's id or title studies that one",
        "updates the book",
        "~/workbook/<project>/book/<note>.md",
        "book problems",
    ):
        assert phrase in text, phrase
