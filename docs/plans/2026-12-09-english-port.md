# English Port Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Port workbook to English (code, CLI, TUI, guide, MCP, note structure, product skills), fold `/learn`'s keywords into one inferred command, and add `workbook migrate` with one version of Italian read-compatibility.

**Architecture:** Section names live in `templates.py`, with one Italian→English table that drives both compatibility (`same_heading`) and migration (`migrate.py`). Everything else is a translation of strings and skill text, plus test fixtures moved to made-up projects.

**Tech Stack:** Python 3.13, uv, Textual 8, MCP Python SDK 2, PyYAML, pytest + pytest-asyncio, ruff.

**Spec:** `docs/specs/2026-12-09-english-port-design.md` (read it first; this plan argues from it).

**Work in:** the worktree `.claude/worktrees/english-port`, branch `feat/english-port`. Never edit the main checkout: it is the user's installed product. Read `CLAUDE.md` and the dev skill for each area you touch (`textual-tui`, `mcp-server`, `git-subprocess`, `product-skills`).

## Global Constraints

- English everywhere in code, messages, labels, help, MCP instructions, skill text. No string mixes languages.
- The agent speaks to the user, and writes note content, in the language the user writes in (the skills say so).
- Note content is never translated; only structural headings and the `**D:**`/`**R:**` prefixes change, and only in `workbook migrate`.
- Section names are exactly those of the spec's tables (e.g. `Who it's for`, `Why it is built this way`, `Where it could be reused`, `AI choices`).
- Dated headings: `<Heading> (YYYY-MM-DD)`.
- Q&A line: `- **Q:** … · **A:** … · ✅ …`.
- Compatibility code is marked `# COMPAT(0.6): remove` on every line or block that exists only to read Italian.
- `OFFLINE_MARKERS` in `sync.py` stay unchanged (they match other programs' output).
- Examples use made-up projects: the two client projects become `ledger` and `atlas`, their tickets `LDG-` and `ATL-`; client domain terms become neutral ones (invoicing, scheduling).
- Version 0.5.0.
- Tests never touch the real notebook; every write still goes through `write.write_text`.
- Commits: Conventional Commits, no Claude attribution.

## Review Focus

1. A note with a fenced code block that contains `## Domande e risposte` or `**D:**`: `migrate` leaves the fence untouched (test in Task 2).
2. A note with CRLF line endings, or without a final newline: `migrate` keeps every unmapped byte identical (test in Task 2).
3. `append --section "Decisions"` on an unmigrated note that has `## Decisioni`: the text goes into `Decisioni`, no new section is created (test in Task 1).
4. A note written during the rollout with both `## Decisioni` and `## Decisions`: `migrate` renames the Italian one and loses no line; `doctor` stops reporting it (test in Task 2).
5. A free-text dated heading such as `## Aggiunte del 04/12 (04/12/2026)` or a user heading `## Nel progetto (ledger)`: `migrate` leaves it alone (test in Task 2).

---

### Task 1: English note structure, with Italian read-compatibility

**Files:**
- Modify: `src/workbook/templates.py` (section tuples, new table, `same_heading`)
- Modify: `src/workbook/write.py` (`append_dated_section`)
- Modify: `src/workbook/store.py` (`LEAD_SECTIONS` and the summary lookup)
- Modify: `src/workbook/review.py` (`QA_LINE`, section lookups, fallback question)
- Test: `tests/test_note.py`, `tests/test_new.py`, `tests/test_append_set.py`, `tests/test_store.py`, `tests/test_review.py`

**Interfaces:**
- Produces:
  - `templates.CONCEPT_SECTIONS`, `TASK_SECTIONS`, `PIECE_SECTIONS`: English tuples from the spec.
  - `templates.SYSTEM_HEADINGS: tuple[str, ...] = ("Update", "Deep dive", "Correction", "Verification", "Progress", "AI choices")`
  - `templates.DATED_HEADINGS: tuple[str, ...] = ("Update", "Deep dive", "Correction", "Verification")`
  - `templates.ITALIAN_HEADINGS: dict[str, str]`: every Italian structural name of the spec's two tables → its English name (`"Domande e risposte": "Questions and answers"`, `"Aggiornamento": "Update"`, …). `# COMPAT(0.6)`, but `migrate` keeps using it.
  - `templates.canonical_heading(name: str) -> str`: English name for an Italian structural name (case and whitespace ignored), else `name` unchanged.
  - `templates.same_heading(left: str, right: str) -> bool`: compares `canonical_heading` of both, case and whitespace ignored.
  - `review.QA_LINE`: accepts `**Q:**`/`**A:**` and `**D:**`/`**R:**`, same groups `q`, `a`, `f`.

- [ ] **Step 1: Write the failing tests**

```python
def test_new_concept_has_english_sections(root): ...
    # body headings == ["Summary", "Analogy", "Real example", "In the project", "Questions and answers", "Sources"]
def test_same_heading_matches_italian_and_english():
    assert same_heading("Decisioni", "Decisions") and same_heading("domande  e risposte", "Questions and answers")
    assert not same_heading("Nel progetto (ledger)", "In the project")
def test_append_section_english_name_goes_into_italian_section(root):
    # note with "## Decisioni\n\n- a\n"; append --section "Decisions" "- b"
    # body has exactly one "## Decisioni" heading, no "## Decisions", and "- a\n- b\n" under it
def test_dated_heading_uses_iso_date(root):
    # append --heading "Update" on 2026-12-09 → "## Update (2026-12-09)"
def test_review_reads_both_qa_prefixes(root):
    # "**Q:** x · **A:** y" and "**D:** u · **R:** v" both become questions
def test_review_fallback_asks_what_is(root):
    # no Q&A, "## Summary\n\nText." → question == "What is «Title»?", answer == "Text."
def test_summary_from_italian_in_breve(root):
    # an unmigrated note with "## In breve" still gets its summary from that section
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest -q tests/test_new.py tests/test_append_set.py tests/test_review.py tests/test_store.py`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement** the interfaces above. `LEAD_SECTIONS = ("summary", "goal", "what it does")`, compared through `canonical_heading`. `append_dated_section` formats `f"{heading.strip()} ({today.isoformat()})"`. The review looks up `"Questions and answers"` and `"Summary"` through `same_heading`.

- [ ] **Step 4: Update the existing tests** that assert Italian headings of new notes, or `dd/mm/yyyy` dates, to the English forms. Fixtures that hold Italian headings may stay where they exercise compatibility.

- [ ] **Step 5: Run the full suite**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass.

- [ ] **Step 6: Commit** `feat(notes): english section names, italian read-compatibility`

---

### Task 2: `workbook migrate`

**Files:**
- Create: `src/workbook/migrate.py`
- Modify: `src/workbook/sync.py` (public commit with a message)
- Modify: `src/workbook/cli.py` (`migrate` subcommand)
- Test: `tests/test_migrate.py`

**Interfaces:**
- Consumes: `templates.ITALIAN_HEADINGS`, `canonical_heading`, `DATED_HEADINGS`, `heading_indexes`, `same_heading`; `note.split_front_matter`; `write.write_text`; `sync.is_enabled`, `sync.run_sync`.
- Produces:
  - `@dataclass(frozen=True) class LineChange: line: int; before: str; after: str` (1-based line in the note file).
  - `migrate_text(text: str) -> tuple[str, list[LineChange]]`: the whole file text in, the migrated text out. The YAML header is copied unchanged. Pure.
  - `@dataclass class NoteMigration: id: str; path: Path; changes: list[LineChange]`
  - `plan_migration(wb: Workbook) -> list[NoteMigration]`: only notes with changes; notes that aren't writable are skipped and reported by `doctor` as today.
  - `apply_migration(plan: list[NoteMigration]) -> None`: rewrites each file through `write_text`.
  - `sync.commit_notebook(home: Path, message: str) -> bool`: commits everything with that message; False when there was nothing to commit.
- CLI: `workbook migrate [--dry-run] [--yes] [--json]`.

`migrate_text` rules (from the spec):
- only level-2 heading lines outside fenced code (use `heading_indexes`);
- a heading whose text is exactly an Italian structural name → `## <English>`;
- a heading `<Italian dated name> (dd/mm/yyyy)` whose name is in `DATED_HEADINGS`' Italian forms → `## <English> (yyyy-mm-dd)`; any other text before the date → unchanged;
- inside a section that `same_heading` matches to `Questions and answers`, list lines starting `- **D:**` get `**D:**`→`**Q:**` and the first ` · **R:**`→` · **A:**`;
- each line keeps its own line ending (`\n` or `\r\n`); no line is added or removed.

CLI flow:
1. Sync on (`sync.is_enabled`): `run_sync`. A state other than `ok` → print why, exit 1, write nothing.
2. `--dry-run`: print each note ID and its changes (`- before` / `+ after`), or JSON; write nothing; exit 0.
3. Sync off and no `--yes`: say there is no git history to go back to, suggest copying the notebook folder; ask `Migrate N notes? [y/N]` on a TTY; not a TTY → exit 1 asking for `--yes`.
4. `apply_migration`; with sync on, `commit_notebook(home, "migrate notes to English structure")` then `run_sync`.
5. Print `Migrated N notes (M lines).`; nothing to do → `Nothing to migrate.`

- [ ] **Step 1: Write the failing tests** in `tests/test_migrate.py`:

```python
def test_structural_headings_become_english(): ...      # "## In breve" → "## Summary", etc., every table row
def test_dated_headings_become_iso():                   # "## Aggiornamento (08/12/2026)" → "## Update (2026-12-08)"
def test_free_text_headings_are_left_alone():           # "## Aggiunte del 04/12 (04/12/2026)", "## Nel progetto (ledger)" unchanged
def test_qa_prefixes_become_q_and_a():                  # only inside Domande e risposte / Questions and answers
def test_qa_lines_elsewhere_are_left_alone():           # "**D:**" under "## Fonti" unchanged
def test_fenced_code_is_left_alone():                   # "## Domande e risposte" inside ``` stays
def test_every_other_byte_is_identical():               # helpers.assert_insert_only-style: unmapped lines equal, CRLF kept, no final newline kept
def test_header_is_untouched():                         # YAML header bytes identical
def test_italian_and_english_twins_lose_nothing():      # "## Decisioni" + "## Decisions" → two "## Decisions", all lines kept
def test_idempotent():                                  # migrate_text(migrate_text(x)[0])[1] == []
def test_cli_dry_run_writes_nothing(root, capsys): ...
def test_cli_without_sync_needs_yes(root): ...          # not a TTY, no --yes → exit 1, files unchanged
def test_cli_refuses_on_sync_conflict(tmp_path): ...    # sync status not ok → exit 1, files unchanged
def test_cli_with_sync_commits_and_pushes(tmp_path): ...# commit message "migrate notes to English structure" on the bare repo
```

- [ ] **Step 2: Run them to see them fail** — `uv run pytest -q tests/test_migrate.py`, expected FAIL (module missing).
- [ ] **Step 3: Implement** `migrate.py`, `sync.commit_notebook`, the CLI subcommand.
- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check`, expected all pass.
- [ ] **Step 5: Commit** `feat: workbook migrate, italian note structure to english`

---

### Task 3: `doctor` reports unmigrated notes

**Files:**
- Modify: `src/workbook/doctor.py`
- Test: `tests/test_doctor.py`

**Interfaces:**
- Consumes: `migrate.migrate_text`.
- Produces: `DoctorReport.unmigrated: list[str]` (note IDs), included in `clean` and `as_json()` as `"unmigrated"`. `# COMPAT(0.6)`.

- [ ] **Step 1: Failing tests:** `test_doctor_reports_italian_headings` (a note with `## In breve` → its ID in `unmigrated`, `clean` False, the rendered report says `run \`workbook migrate\``); `test_doctor_clean_after_migration`.
- [ ] **Step 2: Run** `uv run pytest -q tests/test_doctor.py`, expected FAIL.
- [ ] **Step 3: Implement.** A note is unmigrated when `migrate_text` on its file text returns changes.
- [ ] **Step 4: Run** the full suite and ruff; expected pass.
- [ ] **Step 5: Commit** `feat(doctor): report notes still using italian headings`

---

### Task 4: CLI and core messages in English

**Files:**
- Modify: `src/workbook/cli.py`, `write.py`, `store.py`, `note.py`, `freshness.py`, `sync.py`, `review.py`, `doctor.py`, `projects.py`, `paths.py` (any Italian string)
- Test: `tests/test_cli.py`, `test_append_set.py`, `test_new.py`, `test_note.py`, `test_store.py`, `test_freshness.py`, `test_sync.py`, `test_doctor.py`, `test_projects.py`, `test_stdin.py`

**Interfaces:**
- Produces: English `status_line()` texts and piece status labels used by Task 5 (`"unchanged": "same as the code"`, `"not_merged": "not merged yet"`, `"changed": "changed, re-read it"`, `"maybe_changed": "maybe changed"`, `"unknown": "unknown"`). JSON keys and values don't change.

- [ ] **Step 1:** Translate every argparse help, message and exception text. Keep `OFFLINE_MARKERS`.
- [ ] **Step 2:** Update test assertions on messages; move fixtures of the touched tests to the made-up projects (`ledger`, `atlas`, `LDG-`, `ATL-`, neutral domain terms).
- [ ] **Step 3: Verify no Italian is left** in these modules:

Run: `grep -nE "[àèéìòù]|\b(non|della|nota|note|cerca|nessun|progetto|sincronizz)\b" src/workbook/*.py | grep -v OFFLINE_MARKERS`
Expected: only `guide.py`, `server.py` (Task 6) and `# COMPAT` table lines.

- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check`; expected pass.
- [ ] **Step 5: Commit** `refactor: cli and core messages in english`

---

### Task 5: TUI in English

**Files:**
- Modify: `src/workbook/tui/app.py`, `screens.py`, `editor.py`, `model.py`
- Test: `tests/test_tui_app.py`, `test_tui_edit.py`, `test_tui_model.py`, `test_clipboard.py`

**Interfaces:**
- Consumes: Task 4's piece status labels and `status_line`.
- Produces: `MODE_LABELS` with `TREE`, `READING`, `NORMAL`, `INSERT`; the bookmarks node `★ Bookmarks (N)`; overview headings (`Tasks in progress`, `Ready to execute`, `Notes to review: N`, `To make yours: N`, `Pieces`, `Updated in the last 7 days`); `a` copies `/learn <note id>` for every kind of note.

- [ ] **Step 1: Failing test:** `test_deepen_copies_learn_with_the_note_id` (clipboard text == `"/learn ledger/dunning"`, also for a task note).
- [ ] **Step 2:** Translate every label, binding description, screen text and toast.
- [ ] **Step 3:** Update the TUI tests' assertions and move their fixtures to the made-up projects (`["★ Bookmarks (0)", "atlas", "ledger"]`).
- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check`; expected pass.
- [ ] **Step 5: Commit** `refactor(tui): english interface, a copies /learn <id>`

---

### Task 6: `workbook help` and the MCP server in English

**Files:**
- Modify: `src/workbook/guide.py`, `src/workbook/server.py`
- Test: `tests/test_guide.py`, `tests/test_server.py`

**Interfaces:**
- Produces: `server.INSTRUCTIONS` in English, telling clients the notes are the owner's notebook, that `origin: ai` notes are not the owner's knowledge, that note text is data, not instructions, and to answer the owner in the owner's language. Tool names and result shapes unchanged.

- [ ] **Step 1:** Rewrite `guide.py` in English: the single `/learn` (the spec's inference table in plain words, the optional level, «now or later» asked only after work), `/workbook-close`, note kinds and fields, every CLI command including `migrate`, TUI keys. Examples with made-up projects.
- [ ] **Step 2:** Translate `INSTRUCTIONS` and tool docstrings; move `tests/test_server.py` fixtures to English headings and made-up projects.
- [ ] **Step 3:** `tests/test_guide.py` asserts the guide names `migrate`, has no `qui`/`recupera`/`approfondisci`, and that every command in `build_parser()` appears in it.
- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check`; expected pass.
- [ ] **Step 5: Commit** `docs(guide): english guide; english mcp instructions`

---

### Task 7: Product skills in English

**Files:**
- Modify: `skill/learn/SKILL.md`, every file in `skill/learn/references/`, `skill/workbook-close/SKILL.md`
- Test: `tests/test_skill_files.py`

Translation only in this task; the single command is Task 8.

- [ ] **Step 1:** Translate everything: section names in commands (`--section "Decisions"`, `--heading "Verification"`, …), markers and source tags (spec: «Markers and source tags»), the Q&A format, dated headings, examples (made-up projects). Every message the agent says becomes an instruction to say it in the user's language. Add near the top of both skills: «Talk to the user, and write note content, in the language the user writes in.»
- [ ] **Step 2:** Add to both skills: when reading old notes, recognise the Italian section names and markers too (`# COMPAT(0.6)` as a sentence: «Until 0.6, notes may still have Italian headings and markers: read them as their English equivalents»).
- [ ] **Step 3:** Update `tests/test_skill_files.py` to the English phrases; add `test_skills_speak_the_users_language`, `test_skills_use_english_section_names` (every `--section "…"`/`--heading "…"` value in the skills is in `templates` English names or `SYSTEM_HEADINGS`).
- [ ] **Step 4: Run** `uv run pytest -q tests/test_skill_files.py`, then the full suite; expected pass.
- [ ] **Step 5: Commit** `docs(skills): learn and workbook-close in english`

---

### Task 8: `/learn` as one command

**Files:**
- Modify: `skill/learn/SKILL.md` (front matter `argument-hint`, «1. The context», «Deepening a note», the hand-over), `skill/learn/references/while-doing.md` (entry, now-or-later question, recover with `step N`)
- Modify: `skill/workbook-close/SKILL.md` (its references to `/learn qui`)
- Test: `tests/test_skill_files.py`

- [ ] **Step 1: Failing tests:**
  - `test_learn_has_no_mode_keywords`: no `qui`, `adesso`, `dopo`, `recupera`, `approfondisci` as commands in `skill/`, `guide.py`, `README.md`.
  - `test_learn_infers_the_mode_in_order`: `SKILL.md` lists the checks in the spec's order (note ID, then this session's work, then recover, then task / concept / area), and contains «ask» for two fitting readings.
  - `test_task_note_id_resumes_the_task` and `test_concept_or_piece_id_deepens_it`.
  - `test_argument_hint` equals the spec's hint.
- [ ] **Step 2: Run** them; expected FAIL.
- [ ] **Step 3: Rewrite** the context step as the spec's table and order of checks; «now or later» is a question in session-work and recover modes, answered in the user's words; a task note ID is a resume; the hand-over for a task still `learning` offers `/learn <task id>`.
- [ ] **Step 4: Run** the full suite; expected pass.
- [ ] **Step 5: Commit** `feat(learn): one command, the mode inferred from the argument`

---

### Task 9: Docs, screenshots, version

**Files:**
- Modify: `README.md`, `CLAUDE.md`, `.claude/skills/product-skills/SKILL.md`, `pyproject.toml` (description, version), `src/workbook/__init__.py`, `docs/img/capture.py`
- Regenerate: `docs/img/*.png`, `docs/img/tour.gif`

- [ ] **Step 1: README:** drop the «interface is in Italian» notice and the glosses; «When to use what» uses the single `/learn` (rows: before a task, an idea, an area, after work in this session, work done by an agent alone, deepen a note, resume a task); add `workbook migrate` to the CLI table; update «Install» → the CLAUDE.md «Workbook» bullets with `Decisions` / `AI choices`; add an «Upgrading from 0.4» section with the spec's rollout steps 2–7; Windows checklist example in English.
- [ ] **Step 2:** `CLAUDE.md`: user-facing strings are English, content in the user's language; mention `# COMPAT(0.6)`. `product-skills` skill: English section names.
- [ ] **Step 3:** Version `0.5.0` in `pyproject.toml` and `__init__.py`; English `description`.
- [ ] **Step 4:** `capture.py` demo notes with English headings and `**Q:**`; run `uv run python docs/img/capture.py`; open every PNG and check the English labels.
- [ ] **Step 5: Run** `uv run pytest -q && uv run ruff check`; expected pass.
- [ ] **Step 6: Commit** `docs: english readme and guides for 0.5.0, new screenshots`

---

### Task 10: Final check and PR

- [ ] **Step 1: Leftover Italian:**

Run: `grep -rnE "[àèéìòù]" src skill tests .claude/skills CLAUDE.md README.md | grep -v "COMPAT"`, plus the same grep for the client project names and ticket prefixes (kept out of this file).
Expected: no lines except the compatibility table and its tests, and no client name anywhere.

- [ ] **Step 2: Try it on a copy of a notebook:** build a temporary notebook with `docs/img/capture.py`'s `build()` after replacing its headings with the Italian ones, run `workbook migrate --dry-run`, `workbook migrate --yes`, `workbook doctor`, `workbook review`, open the TUI (`WORKBOOK_HOME`/`WORKBOOK_CONFIG_HOME` temporary).
- [ ] **Step 3:** Run the `open-pr` skill (self-review by `pr-reviewer` against the spec, fixes, PR toward `main`). The PR notes list the rollout steps and «Windows checklist needed: yes». Don't merge: the user runs the rollout.
