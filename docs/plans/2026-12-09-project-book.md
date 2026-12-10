# The project book: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a client project can have a book: an ordered index of `chapter` notes that `/learn` builds, studies one chapter at a time and keeps up to date, shown with each chapter's state in the CLI, the TUI and the MCP server.

**Architecture:** a chapter is an ordinary note (`kind: chapter`) in `<project>/book/`. A new core module, `src/workbook/book.py`, turns a project's chapters into a `Book`: their order, each chapter's state and the next chapter. The CLI (`workbook book`), the TUI, the MCP server and `doctor` all read that one module. `/learn` gets a reference file, `references/book.md`, for building, studying and updating, and step 1 learns to recognise the book.

**Tech Stack:** Python 3.13 · uv · Textual 8 · MCP Python SDK 2 · PyYAML · pytest + pytest-asyncio · ruff.

**Spec:** `docs/specs/2026-12-09-project-book-design.md` (approved). It was written before the English port; where its names differ from the 0.5 codebase, the codebase wins (its own «Sequencing» section says so). Its example index names a real client project: the plan, tests, skill text and README use only the made-up projects `ledger` and `atlas`.

**Version:** 0.5.1. 0.6.0 is reserved for removing the COMPAT code (`CLAUDE.md`, «Compatibility»), which is not in scope.

## Decisions the spec left to the builder (taken here)

1. **File name and ID.** A chapter's file name is the slug of its title, with no number: `ledger/book/i-ruoli.md`, ID `ledger/i-ruoli`. `order` lives only in the header, so reordering never changes an ID. The number shown everywhere is the chapter's position in the index. IDs are unique per project across folders, as today: a slug already used by a concept raises `NoteExists`, and `/learn` picks another slug, as it already does.
2. **«Updated since studied»** is the header field `changed_since_studied: true`. The book update sets it on a studied chapter that gets an `Update` section. Studying the chapter again (a `Deep dive`) sets it back to `false`. Section order and dates can't tell this reliably: an `Update` written while the chapter was still a draft looks the same, and so does a study and an update on the same day.
3. **A chapter is born a draft in code.** `workbook new chapter` always writes `origin: ai`, whatever `--meta` says. «Studied» means `origin` is absent, and only `/learn` clears it after rounds that held.
4. **Next chapter.** Index order is `order` ascending, chapters without a valid `order` last, ties by ID. The next chapter is the first non-retired AI draft whose `requires` are all satisfied. A requirement is satisfied when the chapter it names is studied, retired or missing; `doctor` reports retired and missing ones. Chapters in a dependency cycle never become next, and `doctor` reports the cycle. When no draft qualifies there is no next chapter.
5. **State precedence:** `retired` > `ai_draft` > `changed` > `solid` > `studied`.
6. **Review:** chapters are reviewed like concepts and pieces, but only through their own `Q:`/`A:` lines (no «What is …?» fallback). Retired chapters and drafts are never due. Chapter drafts appear in the overview's «Book» line, not in «To make yours», so 6–15 fresh drafts don't flood it.
7. **TUI `n` on the book folder or a chapter** doesn't open the new-note form. It says chapters are written by `/learn`.
8. **How `/learn` recognises the book.** Step 1, check 1: a chapter's ID means study it. Check 4 becomes «A task, a concept, an area or the book». A request for the project's book builds it, or updates it when it exists. A request for the next chapter studies it. A phrase that is a chapter's title studies that chapter, or asks when it could also be an area. The check reads the user's meaning in any language, never keywords.

## Global Constraints

- Notes are append-only Markdown; agents write only through `workbook new | append | set`; every write goes through `write.write_text`.
- Read paths never change a note: `book`, `search`, `show`, `review`, `doctor`, the MCP server and the TUI display only read.
- The MCP server stays read-only: no tool writes, syncs or checks code.
- `/learn` never executes; git is read-only (`log`, `show`, `diff`, `rev-parse`, `merge-base`, `status`, `cat-file`, `grep <ref>`).
- Web searches carry only generic domain terms, never the client's name.
- Structure in English, content in the user's language: section names (`Scope`, `Explanation`, `In the project`, `Questions and answers`, `Open questions`, `Questions for colleagues`, `Sources`), field names, CLI and TUI strings, skill text in English; chapter titles, explanations and Q&A in the user's language.
- The index aims at 6–15 chapters.
- Building the book never marks anything as studied.
- A chapter never re-explains a concept that has a note: it links it (`links`).
- Code, tests and docs use made-up projects (`ledger`, `atlas`); no real client names, people, paths or emails.
- `tests/test_skill_files.py` asserts skill phrases: change a rule and its assertion in the same commit.
- Windows, macOS and Linux behave the same.
- Commits: Conventional Commits, no Claude attribution.
- Before touching an area, read its dev skill: `product-skills` for `skill/`, `textual-tui` for `src/workbook/tui/`, `mcp-server` for `server.py`.

## Review Focus

1. **A chapter header edited by hand:** `order` missing, `"3"`, `0`, `-1`, `true`, or the same as another chapter's. The index still lists every chapter (invalid ones last), `doctor` names the problem, nothing crashes. *(Task 2, Task 3)*
2. **`requires` that is a cycle, names a missing note, a retired chapter or a non-chapter.** The next chapter is computed without looping; `doctor` reports each case once. *(Task 2, Task 3)*
3. **A chapter title whose slug is already a concept's ID in the project:** `new chapter` fails with `NoteExists` and writes nothing. *(Task 1)*
4. **A note in a `book/` folder with `kind: concept` in its header, or with no header:** the header's kind wins; with no header it is read as a chapter; `book` is never listed as a topic. *(Task 1)*
5. **A project with no book:** `workbook book` prints one friendly line and exits 0; JSON and MCP return an empty index with `next: null`; the TUI and the overview show no book entry. *(Task 2, Task 4, Task 5)*

---

### Task 1: The `chapter` note kind

**Files:**
- Modify: `src/workbook/templates.py`, `src/workbook/note.py`, `src/workbook/store.py`, `src/workbook/write.py`
- Test: `tests/test_new.py`, `tests/test_note.py`, `tests/test_store.py`, `tests/test_append_set.py`

**Interfaces:**
- Produces:
  - `templates.KINDS == ("concept", "task", "piece", "chapter")`
  - `templates.CHAPTER_SECTIONS == ("Scope", "Explanation", "In the project", "Questions and answers", "Open questions", "Questions for colleagues", "Sources")`
  - `templates.CHAPTER_KEYS == ("title", "kind", "project", "order", "requires", "goal", "aliases", "tags", "understanding", "bookmark", "links", "used_in", "sources", "checked", "created", "updated")`
  - `TASK_KEYS` gains `"chapters"` after `"pieces"`.
  - Field types:
    - `LIST_FIELDS` += `requires`, `chapters`, `superseded_by`;
    - `INT_FIELDS` += `order`;
    - `DATE_FIELDS` += `retired`;
    - `BOOL_FIELDS` += `changed_since_studied`.
  - `note.BOOK_FOLDER = "book"`.
  - `store.note_summary(note: Note) -> str`.
  - `write.next_order(wb: Workbook, project: str) -> int`.

- [ ] **Step 1: Write the failing tests**
  - `test_new_chapter_goes_to_the_book`: `new_note(wb, "chapter", "ledger", "I ruoli", today=…)` writes `ledger/book/i-ruoli.md`. ID `ledger/i-ruoli`, `topic is None`, `meta["order"] == 1`, `meta["origin"] == "ai"`, `meta["requires"] == []`, `meta["checked"] == today`. Body headings in `CHAPTER_SECTIONS` order.
  - `test_new_chapter_orders_after_the_last`: two chapters, the second created with no `order` gets `2`. One created with `--meta "order=7"` keeps `7`, and the next gets `8`.
  - `test_new_chapter_is_always_a_draft`: `assignments=["origin="]` still writes `origin: ai`.
  - `test_new_chapter_rejects_a_bad_order`: `order=0`, `order=-1` and `order=abc` raise `InvalidValue`; no file written.
  - `test_new_chapter_slug_taken_by_a_concept`: a concept `ledger/i-ruoli` exists, so `new chapter` titled «I ruoli» raises `NoteExists` and writes nothing. *(Review Focus 3)*
  - `test_book_is_not_a_topic`: with `ledger/book/x.md` and `ledger/billing/y.md`, `wb.topics("ledger") == ["billing"]`.
  - `test_book_folder_kind`: in `book/`, a note with no header has `kind == "chapter"` and `topic is None`; a note with `kind: concept` stays a concept. *(Review Focus 4)*
  - `test_chapter_summary`: Scope «Chi vede cosa. Altro.» gives `note_summary == "Chi vede cosa."`. Once `Explanation` has «Sei ruoli. …», it gives `"Chi vede cosa. · Sei ruoli."`, shortened to `SUMMARY_LENGTH`. A concept's summary is unchanged.
  - `test_set_chapter_fields`: `set` accepts `"requires=ledger/a,ledger/b"`, `"retired=2026-12-09"`, `"changed_since_studied=true"` and `"order=3"`, and coerces them to list, date, bool and int.
- [ ] **Step 2:** run `uv run pytest -q tests/test_new.py tests/test_note.py tests/test_store.py tests/test_append_set.py`. Expected: the new tests fail.
- [ ] **Step 3: Implement.**
  - `note._location`: `book/` gives topic `None` and inferred kind `"chapter"`.
  - `Workbook.topics` skips `BOOK_FOLDER` as it skips `tasks`.
  - `new_note`: a chapter goes to `<project>/book/<slug>.md`; `--topic` is ignored, as for tasks. After `apply_assignments`, force `meta["origin"] = "ai"`. A missing `order` becomes `next_order` (the max valid `order` of the project's chapters + 1, else 1). An `order` below 1 raises `InvalidValue`.
  - `note_summary`: the Scope/Explanation rule for chapters, `summary(note.body)` otherwise.
  - `SearchHit.summary` uses `note_summary`. `LEAD_SECTIONS` gains `"scope"`.
- [ ] **Step 4:** the same command and the full suite pass; `uv run ruff check` is clean.
- [ ] **Step 5:** commit `feat(notes): chapter notes in the project's book`.

### Task 2: The book index and `workbook book`

**Files:**
- Create: `src/workbook/book.py`
- Modify: `src/workbook/cli.py` (new `book` command; chapter number in `search`)
- Test: `tests/test_book.py` (new), `tests/test_cli.py`

**Interfaces:**
- Consumes: Task 1's kind, fields and `BOOK_FOLDER`.
- Produces, in `book.py`:
  - `STATES = ("ai_draft", "studied", "solid", "changed", "retired")`
  - `STATE_LABELS = {"ai_draft": "AI draft ✎", "studied": "studied", "solid": "solid", "changed": "updated since you studied it", "retired": "retired"}`
  - `chapter_state(note: Note) -> str`, with the precedence of Decision 5
  - `is_studied(state: str) -> bool`: `studied`, `solid` or `changed`
  - `chapter_order(note: Note) -> int | None`: a real `int` ≥ 1, never a `bool`
  - `@dataclass Chapter(note: Note, number: int | None, state: str, requires: list[str], waiting_on: list[str])`. `number` is the 1-based position among non-retired chapters; `None` when retired.
  - `@dataclass Book(project: str, chapters: list[Chapter], next: Chapter | None)`, with properties `total` (non-retired), `studied` (studied non-retired) and `changed` (`list[Chapter]`)
  - `build_book(wb: Workbook, project: str, notes: list[Note] | None = None) -> Book`. Pass `notes` to avoid re-reading the notebook.
  - `chapter_numbers(wb: Workbook, project: str) -> dict[str, int]`

- [ ] **Step 1: Write the failing tests** (`tests/test_book.py`, notes made with `new_note` and `set_fields` in a temporary `root`):
  - `test_states`: a fresh chapter is `ai_draft`. With `origin=` it is `studied`; adding `understanding=solid` makes it `solid`. `changed_since_studied=true` makes it `changed`, even when solid. `retired=2026-12-09` makes it `retired`, even when a draft. `origin: ai` together with `changed_since_studied: true` is `ai_draft`.
  - `test_order_and_numbers`: orders 3, 1, missing, and a retired chapter with order 2 give the index order 1, 2(retired), 3, missing. Numbers are 1, None, 2, 3.
  - `test_bad_orders_go_last`: `order` of `"3"`, `0`, `true` and absent is read as `None`. Those chapters come after the valid ones, by ID. *(Review Focus 1)*
  - `test_next_chapter`:
    - A (order 1) is studied, B (order 2) requires A, C (order 3) requires B: next is B.
    - Once B is studied, next is C.
    - Once all are studied, next is `None`.
  - `test_next_skips_unmet_requirements`: B requires C (a draft) and C has no requires, so next is C. `waiting_on` for B is `["ledger/c"]`.
  - `test_requirements_that_count_as_met`: requiring a retired chapter or a missing ID doesn't block. *(Review Focus 2)*
  - `test_cycle_never_next`: A requires B and B requires A, both drafts, so next is `None`, and `build_book` returns. *(Review Focus 2)*
  - `test_no_book`: a project without chapters gives `chapters == []`, `next is None`, `total == 0`. *(Review Focus 5)*
  - In `tests/test_cli.py`:
    - `test_book_command_text`: the output starts with `ledger · book: 1 of 3 studied`. It has one line per chapter, `  <number>. <title>  <state label>` (retired lines without a number), and ends with `next: <number>. <title> (<id>)`, or `next: none, every chapter is studied` / `next: none, the remaining chapters wait on others`.
    - `test_book_command_json`: the keys are `project`, `total`, `studied`, `next` (an ID or `null`) and `chapters`. Each chapter has `id`, `title`, `number`, `order`, `state`, `goal`, `requires`, `waiting_on`, `superseded_by`, `checked`.
    - `test_book_command_no_book`: prints `ledger has no book yet: ask /learn to build one` and exits 0; the JSON has `chapters: []` and `next: null`.
    - `test_search_shows_the_chapter_number`: `search --json` gives a chapter a `"chapter": <number>` (and `null` for other notes). The text line is `<id>  <number>. <title>`. `--kind chapter` is accepted.
- [ ] **Step 2:** run `uv run pytest -q tests/test_book.py tests/test_cli.py`. Expected: the new tests fail.
- [ ] **Step 3: Implement** `book.py` (pure, no I/O beyond `wb.notes()`) and the CLI: a `book` subparser with `--project` (required) and `--json`, and `_hit_json["chapter"]` from `chapter_numbers` (one call per project in the results).
- [ ] **Step 4:** the same command and the full suite pass; ruff is clean.
- [ ] **Step 5:** commit `feat(book): the book index and workbook book`.

### Task 3: Doctor and review know chapters

**Files:**
- Modify: `src/workbook/doctor.py`, `src/workbook/review.py`
- Test: `tests/test_doctor.py`, `tests/test_review.py`

**Interfaces:**
- Consumes: `book.build_book`, `chapter_order`, `chapter_state`.
- Produces:
  - `DoctorReport.book: list[dict[str, str]]`, with keys `id` and `problem`. It counts in `clean`, is in `as_json` as `"book"`, and renders as `  book: <id> — <problem>`.
  - `doctor.LINK_FIELDS` gains `requires`, `chapters` and `superseded_by`.

- [ ] **Step 1: Write the failing tests**
  - `test_doctor_book_problems`, one chapter per case. The exact problem strings:
    - `no valid order`
    - `same order as <other id>`, on the later ID only
    - `requires a retired chapter: <id>`
    - `requires <id>, which is not a chapter`
    - `dependency cycle: <a> → <b> → <a>`, reported once per cycle, starting from the smallest ID
  - A `requires` naming a missing ID appears in `dangling` with field `requires`. *(Review Focus 1, 2)*
  - `test_doctor_clean_book`: a well-formed book adds nothing and keeps `clean`.
  - `test_review_chapters`:
    - A studied chapter with `**Q:** … · **A:** …` lines is due and asked like a concept.
    - A studied chapter without Q&A lines gives no question (no fallback).
    - A draft chapter and a retired one are never due.
- [ ] **Step 2:** run `uv run pytest -q tests/test_doctor.py tests/test_review.py`. Expected: the new tests fail.
- [ ] **Step 3: Implement.**
  - `due_for_review` accepts `chapter` and excludes `retired`.
  - `questions_of` skips the fallback for chapters.
  - The doctor checks run per project over its chapters; cycle detection is a DFS over `requires` among chapters.
- [ ] **Step 4:** the same command and the full suite pass; ruff is clean.
- [ ] **Step 5:** commit `feat(doctor): book checks; chapters in review`.

### Task 4: The book in the TUI

**Files:**
- Modify: `src/workbook/tui/model.py`, `src/workbook/tui/app.py`
- Test: `tests/test_tui_model.py`, `tests/test_tui_app.py`

**Interfaces:**
- Consumes: `book.build_book`, `Book`, `Chapter`, `STATE_LABELS`, `is_studied`.
- Produces:
  - `TreeEntry.is_book: bool = False`; the book entry's key is `book:<project>`.
  - `model.chapter_entry(chapter: Chapter) -> TreeEntry`.
  - `ProjectOverview.book: Book | None` (`None` when the project has no chapters).
  - `header_lines(note: Note, chapter: Chapter | None = None) -> list[str]`.

- [ ] **Step 1: Write the failing tests**
  - `test_tree_book_first`: a project with chapters has, as its first child, `book (1/3)` (studied/total). Its children are in index order, labeled `<number>. <title>` plus a mark:
    - ` ✎` for a draft;
    - ` ✓` for studied or solid;
    - ` ↻` for changed;
    - retired is labeled `<title> (retired)` with no number.
  - `test_tree_no_book`: a project without chapters has no book entry. *(Review Focus 5)*
  - `test_tree_tag_filter_book`: with a tag filter, the book entry shows only matching chapters, and is absent when none match.
  - `test_chapter_header`: a chapter's lines include `chapter 2 · studied` in the details line and `goal: <goal>` when set.
  - `test_overview_book`: `overview_markdown` starts with `## Book: 1 of 3 studied`. It has `- next: 2. <title>` (or `- every chapter is studied`, or `- the remaining chapters wait on others`) and, when there are any, `- updated since you studied it: <titles>`. There is no «Book» section without chapters.
  - `test_link_targets_chapter_fields`: `requires` gives targets labeled `(requires)`, `chapters` `(chapter)`, and `superseded_by` `(superseded by)`.
  - `test_new_note_on_book` (app, pilot): with the book entry or a chapter selected, `n` shows `Chapters are written by /learn: ask it to build or update the book`, and no form opens.
  - `test_deepen_chapter` (app, pilot): `a` on a chapter copies `/learn <chapter id>`.
- [ ] **Step 2:** run `uv run pytest -q tests/test_tui_model.py tests/test_tui_app.py`. Expected: the new tests fail.
- [ ] **Step 3: Implement.**
  - Chapter styles, within the theme variables: draft `$text-muted`, studied `""`, solid `bold`, changed `$text-warning`, retired `dim $text-muted`.
  - `BACKLINK_FIELDS` gains `requires` and `chapters`; `NOTE_FIELDS` gains the three link fields.
  - `show_note` passes the chapter (from `build_book` on the note's project) to `header_lines`.
  - `project_overview` fills `book`.
  - Follow the `textual-tui` skill for the tree's expanded state (the new `book:` key must survive `rebuild`).
- [ ] **Step 4:** the same command and the full suite pass; ruff is clean.
- [ ] **Step 5:** commit `feat(tui): the book in the tree and the overview`.

### Task 5: The book over MCP

**Files:**
- Modify: `src/workbook/server.py`
- Test: `tests/test_server.py`

**Interfaces:**
- Consumes: `book.build_book`, `chapter_numbers`, `STATE_LABELS`.
- Produces: the read-only tool `workbook_book(project: str) -> dict`, with the same keys as `workbook book --json`.

- [ ] **Step 1: Write the failing tests**
  - `test_book_tool`: `workbook_book` returns the index with states and `next`. A project without a book gets `chapters: []` and `next: null`. *(Review Focus 5)*
  - `test_book_tool_is_read_only`: the tool carries the `READ_ONLY` annotations, and calling it leaves every note's bytes unchanged.
  - `test_search_chapter_number`: chapter results carry `"chapter": <number>`.
  - `test_overview_has_the_book`: `workbook_overview` returns `"book": {"total", "studied", "next", "changed"}`, or `"book": null`.
  - `test_instructions_mention_the_book`: `INSTRUCTIONS` contains `workbook_book` and says that a chapter with `origin: ai` is a draft the owner has not studied.
- [ ] **Step 2:** run `uv run pytest -q tests/test_server.py`. Expected: the new tests fail.
- [ ] **Step 3: Implement.** Share the JSON shape with the CLI through one helper in `book.py` (`book_json(book: Book) -> dict`); move the CLI to it in this task too. The `workbook_search` docstring lists `chapter` among the kinds. Follow the `mcp-server` skill.
- [ ] **Step 4:** the same command and the full suite pass; ruff is clean.
- [ ] **Step 5:** commit `feat(mcp): workbook_book and chapters in search and overview`.

### Task 6: `/learn` builds, studies and updates the book

**Files:**
- Create: `skill/learn/references/book.md`
- Modify: `skill/learn/SKILL.md`, `skill/learn/references/explaining.md` (only if the map for a task must name chapters), `src/workbook/guide.py`
- Test: `tests/test_skill_files.py`, `tests/test_guide.py`

**Interfaces:**
- Consumes: the CLI as it now exists:
  - `workbook book --project <p> --json`
  - `workbook new chapter --project <p> --title … --slug … --meta "order=N" --meta "requires=<ids>" --meta "goal=…" --meta "sources+=<url>" --meta "origin=ai"`
  - `append --section "Explanation"` / `"Questions and answers"` / `"Open questions"` / `"Questions for colleagues"`
  - `append --heading "Update"` / `"Deep dive"`
  - `set "origin=" "checked=<today>"`, `set "changed_since_studied=true|false"`, `set "retired=<today>" "superseded_by=<ids>"`, `set "order=N"`, `set "links+=<id>"`, `set <task id> "chapters+=<id>"`, `set <chapter id> "used_in+=<task id>"`
- Produces:
  - The `argument-hint` becomes `[low|medium|high] [<ticket | link | path | note id | plan or branch [step N] | the book | next chapter | text>]`, equal to `guide.py`'s `Usage:` line. `test_guide_usage_matches_the_argument_hint` already pins this.

- [ ] **Step 1: Write the failing tests** (`tests/test_skill_files.py`; read `product-skills` first):
  - `test_learn_infers_the_mode_in_order`: check 4 is now titled `4. **A task, a concept, an area or the book**`; the order of checks 1–4 is unchanged.
  - `test_chapter_id_is_studied`: check 1 maps `chapter` to «study it» and points to `references/book.md`.
  - `test_book_reference_builds_with_a_yes`:
    - `book.md` proposes the index before writing, and writes nothing before the user's yes.
    - It aims at 6–15 chapters, ordered business, then domain, then technical.
    - It writes `Scope`, `Sources` and the header fields at build time, never `Explanation`.
    - Every `new chapter` carries `--meta "origin=ai"`.
  - `test_book_reference_studies_a_chapter`:
    - It offers an unstudied required chapter first, and the user may go on anyway.
    - It runs rounds as in `rounds.md`, with judgment questions for business chapters.
    - It writes `Explanation` once, on the first round.
    - It clears `origin` and sets `checked` only when the rounds held, then asks about `solid`.
    - New ideas become concept or piece notes, linked from the chapter with `links`, never re-explained inside it.
    - Studying again adds a `Deep dive` and sets `changed_since_studied=false`.
  - `test_book_reference_updates`:
    - It looks at what changed since `checked` (`git log --since`, read-only, on every repo under the project root, plus `workbook check` on linked pieces).
    - It proposes changes for a yes.
    - On a changed chapter it adds an `Update` section and sets `checked`, plus `changed_since_studied=true` only when the chapter is studied.
    - It retires with `retired` and `superseded_by`, never deleting.
    - It never rewrites text.
  - `test_book_web_searches_are_generic`: `book.md` repeats that web searches carry the sector's generic terms, never the client's name.
  - `test_task_names_its_chapters`: `SKILL.md` asks for `workbook book --project <p> --json` in step 2. The map names the chapters the task touches with their state and offers to study an unstudied one first (declining is fine). Step 5 sets `chapters` on the task and `used_in` on each chapter.
  - `test_learn_has_no_mode_keywords` still passes; extend `skill_files()` coverage to the new reference if it lists files by name.
  - In `tests/test_guide.py`, `test_guide_describes_the_book`: `workbook help` documents `workbook book --project <p> [--json]`, `search --kind chapter`, and `/learn` building, studying the next chapter and updating the book.
- [ ] **Step 2:** run `uv run pytest -q tests/test_skill_files.py tests/test_guide.py`. Expected: the new tests fail.
- [ ] **Step 3: Write the skill text.**
  - `book.md` has three sections, «Build», «Study a chapter» and «Update», plus «Retire» inside «Update». It follows the spec's «Building the book», «Studying a chapter» and «Updating the book», with the commands above. Fact-finders are briefed as in `sources.md`: read-only, every repo under the project root, generic web terms.
  - `SKILL.md`:
    - Check 1: `chapter` → study it (`references/book.md`).
    - Check 4: the book bullets of Decision 8.
    - Steps 2, 4 and 5: the task ↔ chapters links.
    - A hard-rule line: building the book never marks a chapter studied.
  - `guide.py`: the `book` command, the `/learn` lines, `--kind chapter`. Keep the `Usage:` line equal to the hint.
  - Change each assertion in the same commit as its rule.
- [ ] **Step 4:** the same command and the full suite pass; ruff is clean.
- [ ] **Step 5:** commit `feat(learn): build, study and update the project's book`.

### Task 7: Docs, version, screenshots

**Files:**
- Modify:
  - `README.md`: «When to use what», the CLI table, a «The book» part in «The notebook», MCP tools, and an «Upgrading to 0.5.1» note.
  - `CLAUDE.md`: Layout row for `book.py`.
  - `.claude/skills/product-skills/SKILL.md`: `/learn` checks now include the book.
  - `.claude/skills/textual-tui/SKILL.md`: the book entry key, if it documents keys.
  - `.claude/skills/mcp-server/SKILL.md`: the tool list, if it has one.
  - `pyproject.toml`, `src/workbook/__init__.py`, `uv.lock`: version 0.5.1.
  - `tests/test_cli.py`: `test_version`.
  - `docs/img/capture.py`, `docs/img/*.png`, `docs/img/tour.gif`.
- Test: `tests/test_skill_files.py` (README phrases), `tests/test_cli.py`

- [ ] **Step 1: Write the failing tests**
  - `test_version` expects `workbook 0.5.1`.
  - `test_readme_describes_the_book`: the README documents `workbook book --project`, `/learn` with the book (build, next chapter, update), `--kind chapter`, `workbook_book`, and the upgrade note.
- [ ] **Step 2:** run them. Expected: FAIL.
- [ ] **Step 3: Write the docs.**
  - The README's «When to use what» gains rows: study a client project as a book, the next chapter, update the book. They must agree with `guide.py` and the skill.
  - The upgrade note: update every machine and the Pi before building a book. 0.5.0 reads a chapter as a concept in a topic called `book`.
  - `capture.py`: give `ledger` a three-chapter book (one studied, one AI draft, one updated since studied), so the tree and overview screenshots show it. Regenerate with `uv run python docs/img/capture.py`, open every PNG with Read, and check the English labels and that only made-up data shows.
- [ ] **Step 4:** the full suite passes; ruff is clean.
- [ ] **Step 5:** commit `docs: the project book, 0.5.1, new screenshots`.

### Task 8: Final check and PR

- [ ] **Step 1:** in a scratch `WORKBOOK_HOME` / `WORKBOOK_CONFIG_HOME`, play the book end to end with the CLI as `/learn` would:
  - Create six chapters for `ledger`, with `requires`.
  - `workbook book` shows the next chapter.
  - Study one: `append` Explanation and Q&A, `set "origin="`; it becomes studied, and `next` moves.
  - Update it: `append --heading "Update"`, `set "changed_since_studied=true"`; it shows as changed.
  - Retire one with `superseded_by`.
  - `workbook doctor` flags a `requires` pointing at the retired chapter.
  - `search --kind chapter` shows numbers. `review` asks the studied chapter's Q&A.
  - A TUI pilot opens the tree, the book, a chapter and the overview without exceptions.
- [ ] **Step 2:** run the `open-pr` skill: `pr-reviewer` against the spec, fixes, the PR toward `main`. Windows checklist needed: yes (TUI, CLI output). Do not merge.
