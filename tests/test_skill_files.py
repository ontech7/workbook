import argparse
import re
from pathlib import Path

import pytest
import yaml

from workbook.cli import build_parser
from workbook.guide import HELP_TEXT
from workbook.templates import (
    CHAPTER_SECTIONS,
    CONCEPT_SECTIONS,
    PIECE_SECTIONS,
    SYSTEM_HEADINGS,
    TASK_SECTIONS,
)

SKILL_DIR = Path(__file__).resolve().parent.parent / "skill" / "learn"
CLOSE_DIR = SKILL_DIR.parent / "workbook-close"
SKILL_DIRS = (SKILL_DIR, CLOSE_DIR)
REFERENCES = (
    "levels.md", "explaining.md", "rounds.md", "sources.md", "artifact.md", "pieces.md", "while-doing.md", "book.md",
)
COMMAND = re.compile(r"(?:^|[\s(`|;&])workbook\s+([^\s`]+)")
OPTION = re.compile(r"(?<![\w-])--[a-z][a-z-]*")
FENCE = re.compile(r"^\s*(```|~~~)")
SPAN = re.compile(r"`([^`\n]+)`")
GUIDE = SKILL_DIR.parent.parent / "src" / "workbook" / "guide.py"
MODE_KEYWORDS = re.compile(r"\b(qui|adesso|dopo|recupera|approfondisci)\b")
COMPAT = "# COMPAT(0.6): remove"
LEGACY = "# LEGACY-TEXT: keep"  # old note text that migrate never converts: read it after 0.6 too
README = SKILL_DIR.parent.parent / "README.md"
DOCS = [README, *(SKILL_DIR.parent.parent / "docs" / name for name in ("guide.md", "sync.md", "development.md"))]


def subparsers() -> dict[str, argparse.ArgumentParser]:
    for action in build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    return {}


def skill_files(directory: Path = SKILL_DIR) -> list[Path]:
    return sorted(directory.rglob("*.md"))


def code_lines(text: str) -> list[str]:
    """Lines of fenced blocks plus the content of inline code spans; prose is left out."""
    lines: list[str] = []
    fenced = False
    for line in text.splitlines():
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            lines.append(line)
        else:
            lines.extend(SPAN.findall(line))
    return lines


def invocations(directory: Path = SKILL_DIR) -> list[tuple[Path, str, str, str]]:
    """(file, line, subcommand, rest of the line after it) for every `workbook <word>` in code."""
    found = []
    for path in skill_files(directory):
        for line in code_lines(path.read_text(encoding="utf-8")):
            for match in COMMAND.finditer(line):
                word = match.group(1)
                if re.fullmatch(r"--?[a-z-]+|[a-z][a-z-]*", word):
                    found.append((path, line, word, line[match.end():]))
    return found


def rules(directory: Path) -> str:
    """SKILL.md from «Hard rules» on: the language and compatibility preamble names markers too, so it doesn't count."""
    return (directory / "SKILL.md").read_text(encoding="utf-8").split("## Hard rules", 1)[1]


def frontmatter(directory: Path = SKILL_DIR) -> dict:
    text = (directory / "SKILL.md").read_text(encoding="utf-8")
    _, header, _ = text.split("---\n", 2)
    return yaml.safe_load(header)


def context_step() -> str:
    """Step «1. The context» of /learn's SKILL.md, where the mode is inferred."""
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    return skill.split("## 1. The context", 1)[1].split("## 2.", 1)[0]


def test_frontmatter():
    meta = frontmatter()
    assert meta["name"] == "learn"
    assert meta["disable-model-invocation"] is True
    assert "workbook" in meta["description"]


def test_argument_hint():
    assert frontmatter()["argument-hint"] == (
        "[low|medium|high] [<ticket | link | path | note id | plan or branch [step N] | the book | next chapter | text>]"
    )


def test_guide_usage_matches_the_argument_hint():
    usage = re.search(r"Usage:\s+/learn (.+)", HELP_TEXT)
    assert usage and usage.group(1).strip() == frontmatter()["argument-hint"]


def test_asking_wins_over_the_order_of_the_checks():
    """The order picks the mode only when one reading fits; when a later check fits too, ask."""
    order = next(line for line in context_step().splitlines() if "**in this order**" in line)
    assert "the first that fits decides, unless a later check fits too" in order
    assert "ask one line with both readings" in order
    guide = " ".join(HELP_TEXT.split())
    assert "checked in this order: the first that fits decides, unless a later one fits too, and then it asks" in guide


def test_recover_reads_the_branch_it_was_given():
    """A recovered branch may not be checked out: its steps and its pieces' commits come from the branch, not HEAD."""
    doing = (SKILL_DIR / "references" / "while-doing.md").read_text(encoding="utf-8")
    recover = doing.split("## Recover", 1)[1].split("## The task note", 1)[0]
    assert "`git -C <repo> log --oneline <main branch>..<branch>`" in recover
    assert "`git -C <repo> rev-parse --short <branch>`" in recover
    assert "..HEAD`" not in recover
    assert "`git -C <repo> rev-parse --short <branch>`" in doing.split("## Two moments", 1)[1].split("## This session", 1)[0]


def test_now_or_later_is_not_asked_when_already_said():
    doing = " ".join((SKILL_DIR / "references" / "while-doing.md").read_text(encoding="utf-8").split())
    assert "unless their words already say it" in doing


def test_learn_has_no_mode_keywords():
    """/learn is one command: the old keywords survive only where old notes are read, on COMPAT or LEGACY lines."""
    files = [*skill_files(), *skill_files(CLOSE_DIR), GUIDE, *DOCS]
    found = [
        (path.name, line)
        for path in files
        for line in path.read_text(encoding="utf-8").splitlines()
        if MODE_KEYWORDS.search(line) and COMPAT not in line and LEGACY not in line
    ]
    assert found == []


def test_learn_infers_the_mode_in_order():
    """The spec's order: a note ID, this session's work, recover, then task / concept / area; two readings → ask."""
    step = context_step()
    checks = (
        "1. **A note ID**", "2. **This session's work**", "3. **Recover**", "4. **A task, a concept, an area or the book**",
    )
    positions = [step.index(check) for check in checks]
    assert positions == sorted(positions)
    assert "in this order" in step and "the first that fits decides" in step
    assert "ask one line with both readings" in step and "never guess" in step
    assert "what to learn" in step
    doing = " ".join((SKILL_DIR / "references" / "while-doing.md").read_text(encoding="utf-8").split())
    assert "study it now, or save a draft for later?" in doing
    assert "in their own words" in doing


def test_task_note_id_resumes_the_task():
    note_id = context_step().split("1. **A note ID**", 1)[1].split("2. **", 1)[0]
    assert "`workbook show <first word> --json`" in note_id
    assert "`task` → **resume that task**" in note_id
    assert "To resume, run `/learn <task id>`" in (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")


def test_concept_or_piece_id_deepens_it():
    note_id = context_step().split("1. **A note ID**", 1)[1].split("2. **", 1)[0]
    assert "`concept` or `piece` → **deepen it**" in note_id and "first study" in note_id
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert skill.split("## Deepening a note", 1)[1].lstrip().startswith("A concept or piece note ID")
    doing = (SKILL_DIR / "references" / "while-doing.md").read_text(encoding="utf-8")
    assert "`/learn <note id>`" in doing


@pytest.mark.parametrize("directory", SKILL_DIRS, ids=lambda path: path.name)
def test_skill_uses_only_real_commands(directory):
    allowed = set(subparsers()) | {"--version"}
    found = invocations(directory)
    assert found, "no workbook command found in the skill"
    wrong = [(path.name, line) for path, line, word, _ in found if word not in allowed]
    assert wrong == []


@pytest.mark.parametrize("directory", SKILL_DIRS, ids=lambda path: path.name)
def test_skill_uses_only_real_options(directory):
    parsers = subparsers()
    wrong = []
    for path, line, word, rest in invocations(directory):
        if word not in parsers:
            continue
        known = set(parsers[word]._option_string_actions)
        command_part = re.split(r"<<|\||&&|;", rest)[0]
        for option in OPTION.findall(command_part):
            if option not in known:
                wrong.append((path.name, word, option, line))
    assert wrong == []


def test_references_exist():
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    for name in REFERENCES:
        assert (SKILL_DIR / "references" / name).is_file(), name
        assert f"references/{name}" in skill, name


def test_url_lists_are_added_one_by_one():
    """`sources=a,b` splits on commas and would break a URL with a comma: use `sources+=` per URL."""
    wrong = [
        (path.name, line)
        for path in skill_files()
        for line in code_lines(path.read_text(encoding="utf-8"))
        if re.search(r"(?<![+-])\bsources=", line)
    ]
    assert wrong == []


def test_dry_run_rules_are_written():
    """Rules added after the 03/12 dry runs: read-only git, stopping before the map, hand-over of an unfinished note."""
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    rounds = (SKILL_DIR / "references" / "rounds.md").read_text(encoding="utf-8")
    assert "`git fetch`" in skill
    assert "(to ask)" in rules(SKILL_DIR) and "(to ask)" in rounds
    assert "To resume, run" in skill
    assert "placeholder" in skill


def test_learn_technical_side_is_written():
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    refs = {name: (SKILL_DIR / "references" / name).read_text(encoding="utf-8") for name in REFERENCES}
    assert "workbook check" in skill and "--kind piece" in skill
    assert "«Choices»" in skill and "## Choices (step 3b)" in refs["sources.md"]
    assert "status: done" in skill or "`done`" in skill
    for cap in ("2", "5", "8", "12"):
        assert re.search(rf"\b{cap}\b", refs["levels.md"].split("Technical side", 1)[1]), cap
    for state in ("unchanged", "not_merged", "changed", "maybe_changed", "unknown"):
        assert state in refs["pieces.md"], state
    assert "Where it could be reused" in refs["pieces.md"]
    assert "[pr:" in refs["explaining.md"] and "[commit:" in refs["explaining.md"]


def test_learn_map_rounds_and_area_are_written():
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    explaining = (SKILL_DIR / "references" / "explaining.md").read_text(encoding="utf-8")
    rounds = (SKILL_DIR / "references" / "rounds.md").read_text(encoding="utf-8")
    artifact = (SKILL_DIR / "references" / "artifact.md").read_text(encoding="utf-8")
    assert "What is already there" in explaining and "What is already there" in skill
    assert (
        explaining.index("What it touches") < explaining.index("What is already there") < explaining.index("What is unknown")
    )
    assert "(AI proposal)" in rounds and "Where it could be reused" in rounds
    for kind in ("reuse", "critique"):
        assert kind in rounds.lower(), kind
    assert "workbook new piece" in skill and "pieces=" in skill
    assert "area" in skill.lower() and "Concept-only sessions" not in skill
    assert "reuse" in artifact.lower()


def test_new_piece_examples_never_fill_reuse_section():
    blocks = 0
    for path in skill_files():
        text = path.read_text(encoding="utf-8")
        for block in re.findall(r"workbook new piece.*?\nEOF", text, flags=re.DOTALL):
            blocks += 1
            assert "## Where it could be reused" not in block, path.name
    assert blocks, "no `workbook new piece` example found"


def test_close_frontmatter():
    meta = frontmatter(CLOSE_DIR)
    assert meta["name"] == "workbook-close"
    assert not meta.get("disable-model-invocation")
    assert meta["argument-hint"] == "[note id]"
    assert "workbook" in meta["description"]


def test_close_writes_only_the_allowed_commands():
    lines = [line for path in skill_files(CLOSE_DIR) for line in code_lines(path.read_text(encoding="utf-8"))]
    appends = [line for line in lines if re.search(r"workbook\s+append", line)]
    assert appends and all(re.search(r'--heading "(Verification|Update)"', line) for line in appends)
    assert not any("--section" in line for line in lines)
    assert all(value == "done" for value in re.findall(r"status=(\w+)", "\n".join(lines)))


def test_close_rules_are_written():
    text = rules(CLOSE_DIR)
    for word in ("`git fetch`", "main session", "sub-agent", "⚪", "➖", "file:", "(AI choice)", "Decisions", "pieces.md"):
        assert word in text, word


def test_review_rules_on_reasons_and_existing_ids_are_written():
    """Final review: no unsourced why in the map; close never turns a v1 concept into a piece; AI reasons stay marked."""
    close = (CLOSE_DIR / "SKILL.md").read_text(encoding="utf-8")
    pieces = (SKILL_DIR / "references" / "pieces.md").read_text(encoding="utf-8")
    explaining = (SKILL_DIR / "references" / "explaining.md").read_text(encoding="utf-8")
    assert "never written in the map" in explaining
    assert "[note:" in explaining and "[note:" in rules(CLOSE_DIR)
    for text in (close, pieces):
        assert '"links=<concept id>"' in text
    assert "never copy `head`" in pieces
    piece_sets = [line for line in code_lines(close) if re.search(r"workbook set <piece id>", line)]
    assert piece_sets and all("work branch" in line for line in piece_sets)


def test_learn_reuses_existing_tags_and_topics():
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert "workbook tags --project" in skill and "workbook topics --project" in skill


def test_learn_deepens_an_existing_note():
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert "## Deepening a note" in skill
    assert any('--heading "Deep dive"' in line for line in code_lines(skill))


def test_learn_while_doing_is_written():
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    doing = (SKILL_DIR / "references" / "while-doing.md").read_text(encoding="utf-8")
    for phrase in ("while-doing.md", "origin=ai", '"origin="', "--kind task", "branch"):
        assert phrase in skill, phrase
    for phrase in ("**Now**", "**Later**", "Progress", "AI choices", "(AI choice, plan)",
                   "merge-base", "origin=ai", "branch=", "8", "status=ready"):
        assert phrase in doing, phrase


def test_progress_lines_use_english_words_and_still_read_the_old_ones():
    """New «Progress» lines say recover/session/now/later; old lines' Italian words are read for good."""
    doing = (SKILL_DIR / "references" / "while-doing.md").read_text(encoding="utf-8")
    examples = [line for line in code_lines(doing) if re.match(r"\s*- (recover|session) ", line)]
    assert examples and all(re.search(r" — (now|later) — notes:", line) for line in examples), examples
    legacy = [line for line in doing.splitlines() if LEGACY in line]
    for word in ("`recupera`", "`qui`", "`adesso`", "`dopo`", "`passo N`", "`dd/mm/yyyy`"):
        assert any(word in line for line in legacy), word
    assert not any(word in line for line in doing.splitlines() if COMPAT in line for word in ("`recupera`", "`qui`"))
    assert "no `recover` line" in doing and "inside a `session` line" in doing


def preamble_paragraphs(directory: Path) -> list[str]:
    text = (directory / "SKILL.md").read_text(encoding="utf-8").split("## Hard rules", 1)[0]
    return [" ".join(paragraph.split()) for paragraph in text.split("\n\n")]


def test_compat_sentences_carry_the_full_marker_and_the_old_date_format():
    for directory in SKILL_DIRS:
        preamble = " ".join(preamble_paragraphs(directory))
        assert COMPAT in preamble and LEGACY in preamble, directory.name
        assert "`dd/mm/yyyy`, day first" in preamble, directory.name


def test_migrated_names_are_compat_and_old_note_text_is_legacy():
    """Headings and Q&A prefixes go with migrate's 0.6 cleanup; markers inside old text are read for good."""
    names = {SKILL_DIR: ("`Decisioni`", "`Avanzamento`", "`Scelte dell'AI`", "`**D:**`/`**R:**`", "`--section`"),
             CLOSE_DIR: ("`Decisioni`", "`Avanzamento`", "`Scelte dell'AI`", "`Casi da coprire`")}
    markers = {SKILL_DIR: ("`(giro 3)`", "`(da chiedere)`", "`non decisa`", "«da decidere»", "`(scelta dell'AI)`",
                           "`(proposta AI)`", "`Ripresa del <date>`", "risolta nel giro N", "`[codice: …]`",
                           "`[memoria: …]`", "`[deduzione]`", "`[nota: …, giro n]`", "`dd/mm/yyyy`"),
               CLOSE_DIR: ("`(giro 3)`", "«da decidere»", "`(scelta dell'AI)`", "`[nota: …, giro n]`", "`dd/mm/yyyy`")}
    for directory in SKILL_DIRS:
        paragraphs = preamble_paragraphs(directory)
        [compat] = [paragraph for paragraph in paragraphs if COMPAT in paragraph]
        [legacy] = [paragraph for paragraph in paragraphs if LEGACY in paragraph]
        for name in names[directory]:
            assert name in compat and name not in legacy, (directory.name, name)
        for marker in markers[directory]:
            assert marker in legacy and marker not in compat, (directory.name, marker)


def test_rounds_keep_the_english_markers():
    rounds = (SKILL_DIR / "references" / "rounds.md").read_text(encoding="utf-8")
    for marker in ("(round", "undecided", "Resumed on", "**Q:**"):
        assert marker in rounds, marker


def test_approaches_sections_may_be_italian():
    """Other people's specs may be in Italian: the fact-finders look for both headings."""
    for name in ("SKILL.md", "references/sources.md"):
        text = " ".join((SKILL_DIR / name).read_text(encoding="utf-8").split())
        assert "the «Approaches» (or «Approcci») sections" in text, name


def test_close_links_new_pieces_from_the_task_chapters():
    """A new piece inside a task chapter's Scope is proposed, then linked on the yes, never before or without it."""
    text = (CLOSE_DIR / "SKILL.md").read_text(encoding="utf-8")
    pieces = flat(text.split("## 5. The pieces", 1)[1].split("## 6.", 1)[0])
    assert "when the task note has `chapters`" in pieces and "`workbook show <chapter id> --json`" in pieces
    assert "proposed in the message as linked from that chapter" in pieces
    message = text.split("## 6. The message", 1)[1].split("## 7.", 1)[0]
    assert "linked from chapter `" in message
    on_yes = text.split("## 7. On a yes", 1)[1]
    assert 'workbook set <chapter id> "links+=<piece id>" --json' in on_yes
    assert "a piece the user said no to is never linked" in flat(on_yes)
    before_yes = text.split("## 7. On a yes", 1)[0]
    assert '"links+=<piece id>"' not in before_yes


def test_close_marks_pieces_and_finds_by_branch():
    text = rules(CLOSE_DIR)
    for phrase in ('--meta "origin=ai"', '"<branch>"', "AI choices", "wrote during the work", "`/learn <piece id>`"):
        assert phrase in text, phrase


def test_branch_searches_are_scoped_to_the_project():
    """Branch names repeat across repos: a search by branch without --project can find another project's task."""
    texts = [path.read_text(encoding="utf-8") for path in (*skill_files(), *skill_files(CLOSE_DIR))]
    texts += [path.read_text(encoding="utf-8") for path in DOCS]
    lines = [line for text in texts for line in code_lines(text) if re.search(r'workbook search "?<branch>', line)]
    assert lines
    assert all("--project" in line for line in lines), lines


def test_learn_finds_the_task_by_ticket_or_branch_like_close():
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    doing = (SKILL_DIR / "references" / "while-doing.md").read_text(encoding="utf-8")
    assert "git rev-parse --abbrev-ref HEAD" in doing and "feat/LDG-3408" in doing
    assert "git rev-parse --abbrev-ref HEAD" in skill
    assert '--meta "branch=<branch>"' in skill


def test_while_doing_makes_studied_notes_yours_and_records_branch_head():
    doing = (SKILL_DIR / "references" / "while-doing.md").read_text(encoding="utf-8")
    now = doing.split("**Now**", 1)[1].split("**Later**", 1)[0]
    assert '"origin=" --json' in now
    assert "commits=<repo>@<HEAD of the work branch>" in doing.split("## Two moments", 1)[1].split("## Recover", 1)[0]


def test_learn_explains_ai_notes_as_new():
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert skill.index("`origin: ai` (written by the AI") < skill.index("`understanding: base` |")
    deepening = skill.split("## Deepening a note", 1)[1]
    steps = deepening.split("1. Read the note", 1)[1].split("4. Rounds", 1)[0]
    assert "`origin: ai`" in steps


def test_skills_speak_the_users_language():
    """The skills are English, but the agent talks and writes note content in the user's language."""
    for directory in SKILL_DIRS:
        text = (directory / "SKILL.md").read_text(encoding="utf-8")
        assert "Talk to the user, and write note content, in the language the user writes in." in text, directory.name
        # LEGACY-TEXT: keep — markers inside old note text are read for good.
        assert "Text written before 0.5 keeps its Italian markers for good" in text, directory.name
        # COMPAT(0.6): remove — old notes keep Italian headings until they are migrated.
        assert "Until 0.6, a note `workbook migrate` has not converted yet may still have" in text, directory.name
    assert "in the user's language" in (SKILL_DIR / "references" / "artifact.md").read_text(encoding="utf-8")


def test_skills_use_english_section_names():
    """Every --section/--heading value and every heading of a heredoc example is an English structural name."""
    names = {*CONCEPT_SECTIONS, *TASK_SECTIONS, *PIECE_SECTIONS, *CHAPTER_SECTIONS, *SYSTEM_HEADINGS}
    values, headings = [], []
    for directory in SKILL_DIRS:
        for path in skill_files(directory):
            lines = code_lines(path.read_text(encoding="utf-8"))
            values += [(path.name, value) for line in lines for value in re.findall(r'--(?:section|heading) "([^"]+)"', line)]
            headings += [(path.name, match.group(1)) for line in lines if (match := re.match(r"\s*## (.+)$", line))]
    assert values and headings
    assert [(name, value) for name, value in values if value not in names] == []
    assert [(name, heading) for name, heading in headings if heading not in names] == []


def test_code_fact_finder_reads_a_recovered_branch_from_git():
    sources = " ".join((SKILL_DIR / "references" / "sources.md").read_text(encoding="utf-8").split())
    code = sources.split("- **Code** (`Explore`)", 1)[1].split("- **Domain**", 1)[0]
    assert "`git -C <repo> show <branch>:<path>`" in code and "`git -C <repo> grep <pattern> <branch>`" in code
    assert "never from the files on disk" in code


def test_skill_examples_are_neutral():
    """No owner's path and the same concept example as the guide."""
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert "https://github.com/ontech7/workbook#install" in skill
    for path in (*skill_files(), *skill_files(CLOSE_DIR)):
        text = path.read_text(encoding="utf-8")
        assert "PersonalProjects" not in text and "EBITDA" not in text, path.name
    assert '("what dunning is")' in skill and '"what dunning is"' in HELP_TEXT


BOOK = SKILL_DIR / "references" / "book.md"


def flat(text: str) -> str:
    return " ".join(text.split())


def book_part(title: str) -> str:
    """The `## <title>` section of references/book.md, whitespace normalised."""
    text = BOOK.read_text(encoding="utf-8")
    return flat(text.split(f"\n## {title}\n", 1)[1].split("\n## ", 1)[0])


def test_chapter_id_is_studied():
    note_id = flat(context_step().split("1. **A note ID**", 1)[1].split("2. **", 1)[0])
    assert "`chapter` → **study it**" in note_id
    assert "`references/book.md`" in note_id


def test_learn_recognises_the_book_by_meaning():
    """Decision 8: the book, the next chapter and a chapter's title are meanings in any language, not keywords."""
    book = flat(context_step().split("4. **A task, a concept, an area or the book**", 1)[1].split("- No argument", 1)[0])
    for phrase in (
        "a request for the project's book → **the book**: build it when the project has none, update it when it has one",
        "a request for the next chapter → **study the next chapter**",
        (
            "a phrase that is a chapter's title (the titles are in the index, `workbook book --project <p> --json`) → "
            "**study that chapter**, or ask when it could also be read as an idea or an area"
        ),
        "in any language, never keywords",
    ):
        assert phrase in book, phrase


def test_building_the_book_never_marks_a_chapter_studied():
    assert "**Building or updating the book never marks a chapter studied.**" in rules(SKILL_DIR)


def test_book_reference_builds_with_a_yes():
    build = book_part("Build")
    assert build.index("**Propose the index**") < build.index("workbook new chapter")
    assert "Nothing is written before the user's yes." in build
    assert "aim at 6–15 chapters" in build
    assert re.search(r"business chapters first \(.+?\), then the domain \(.+?\), then the technical side \(.+?\)", build)
    assert "only `Scope`, `Sources` and the header fields" in build
    assert "`Explanation` is never written when building" in build
    assert "In `Scope`, name other chapters by title, never by number" in build
    assert "for the `general` project, or when `workbook project --json` gives no `root`" in build
    assert "A book needs a project folder" in build
    text = BOOK.read_text(encoding="utf-8")
    blocks = re.findall(r"workbook new chapter.*?\nEOF", text, flags=re.DOTALL)
    assert blocks and all("## Explanation" not in block for block in blocks)
    assert not any(re.search(r"\bchapters? \d", block) for block in blocks), "Scope names a chapter by number"
    lines = [line for path in skill_files() for line in code_lines(path.read_text(encoding="utf-8"))
             if "workbook new chapter" in line]
    assert lines and all('--meta "origin=ai"' in line for line in lines), lines


def test_book_reference_studies_a_chapter():
    study = book_part("Study a chapter")
    assert "`ai_draft` → steps 1–6 below" in study and "`studied`, `solid` or `changed` → «Studying it again»" in study
    assert "still `origin: ai` and its `Explanation` already has text" in study
    assert "offer to study that one first" in study and "The user may go on anyway." in study
    assert "Rounds as in `rounds.md`" in study
    assert "for a business chapter, judgment questions" in study
    assert "the answer goes to the chapter's `Questions and answers`" in study
    assert "whether the reasoning holds up against the facts" in study
    assert "`Explanation` is written once, on the first round" in study
    assert '--section "Explanation"' in study
    assert "only when the rounds held" in study
    assert study.index('"origin=" "checked=<today, YYYY-MM-DD>"') < study.index('"understanding=solid"')
    assert '"links+=<note id>"' in study and "never re-explained inside the chapter" in study
    deepening = study.split("**Studying it again**", 1)[1]
    assert '--heading "Deep dive"' in deepening and '"changed_since_studied=false"' in deepening


def test_book_reference_updates():
    update = book_part("Update")
    assert '`git -C <root>/<repo> log --since="<checked> 00:00"' in update
    assert "on every repo under the project's root" in update and "read-only" in update
    assert "`workbook check <piece id> --json`" in update
    assert "for the user's yes" in update and "Nothing is written before the yes" in update
    assert '--heading "Update"' in update and '"checked=<today, YYYY-MM-DD>"' in update
    assert '"changed_since_studied=true"' in update and "only when the chapter is studied" in update
    assert "Existing text is never rewritten" in update
    assert "the chapters of an index the user agreed to but that were never written" in update
    retire = update.split("### Retire", 1)[1]
    assert '"retired=<today, YYYY-MM-DD>" "superseded_by=<chapter id>' in retire
    assert "never deleted" in retire
    assert 'undone only on the user\'s word: `workbook set <chapter id> "retired=" "superseded_by=" --json`' in retire


def test_book_web_searches_are_generic():
    text = flat(BOOK.read_text(encoding="utf-8"))
    assert "web searches carry only the sector's generic terms, never the client's name" in text
    assert "every repo under the project's root" in book_part("Build")


def test_book_study_inside_a_task_points_to_the_map_step():
    close = book_part("Study a chapter")
    assert "nested inside a task" in close and "see `SKILL.md` step 4" in close
    assert "the hand-over is skipped" in close and "back to the task's rounds" in close


def test_task_names_its_chapters():
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    facts = skill.split("## 2. Gather the facts", 1)[1].split("## 3.", 1)[0]
    assert "`workbook book --project <p> --json`" in facts
    the_map = flat(skill.split("## 4. The map", 1)[1].split("## 5.", 1)[0])
    assert "the chapters the task touches, each with its state" in the_map
    assert "offer to study an unstudied one first" in the_map and "declining is fine" in the_map
    assert "Its hand-over is skipped" in the_map and "goes back to the task's rounds" in the_map
    close = flat(skill.split("## 7. Close", 1)[1].split("## 8.", 1)[0])
    assert "This is never a chapter: only the rounds of «Study a chapter» make a chapter the user's" in close
    doing = flat((SKILL_DIR / "references" / "while-doing.md").read_text(encoding="utf-8"))
    assert doing.count("`workbook book --project <p> --json`") >= 2
    assert "never a chapter" in doing
    assert "`SKILL.md` step 2 does" in doing and "`SKILL.md` step 5 does" in doing
    write = skill.split("## 5. Write the notes right away", 1)[1].split("## 6.", 1)[0]
    assert 'workbook set <task id> "chapters+=<chapter id>" --json' in write
    assert 'workbook set <chapter id> "used_in+=<task id>" --json' in write
    explaining = flat((SKILL_DIR / "references" / "explaining.md").read_text(encoding="utf-8"))
    assert "the chapters the task touches, each with its state" in explaining


def docs_text() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in DOCS)


def test_docs_describe_the_book():
    text = flat(docs_text())
    for phrase in (
        "workbook book --project <p> [--json]",
        "--kind chapter",
        "workbook_book",
        "/learn the book",
        "/learn next chapter",
        "book (studied/total)",
        "~/workbook/ledger/book/",
    ):
        assert phrase in text, phrase
    when = flat(docs_text().split("## When to use what", 1)[1].split("### Now or later?", 1)[0])
    for phrase in ("Study a client project as a book", "Study the next chapter", "Update the book"):
        assert phrase in when, phrase


def test_readme_why_is_an_image_with_a_text_version():
    text = README.read_text(encoding="utf-8")
    why = text.split("## Why", 1)[1].split("\n## ", 1)[0]
    assert 'src="docs/img/why.svg"' in why and "<details>" in why
    assert "Upgrading" not in text


def test_docs_book_wording_agrees_with_the_guide():
    readme, guide = flat(docs_text()), flat(HELP_TEXT)
    for phrase in ("6-15 chapters", "only after your yes", "updated since you studied it", "(retired)"):
        assert phrase in readme and phrase in guide, phrase
