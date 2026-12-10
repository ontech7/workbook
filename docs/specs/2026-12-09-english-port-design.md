# The English port, and `/learn` as one command

Date: 2026-12-09 · Status: approved by the user on 2026-12-09

## Intent

workbook is becoming an English project: code, commands, the TUI, the CLI's
messages, `workbook help`, the note structure, the MCP server and the product
skills. The user is Italian and keeps *using* it in Italian: what `/learn`
says to them, and what goes inside notes (explanations, answers, decisions,
titles), stays in their language. The structure around that content is
English.

The port is also the moment to fold `/learn`'s keywords (`qui`, `adesso`,
`dopo`, `recupera`, `approfondisci`) into one command that understands what
to do from its argument. The user, who designed them, never uses them
because it isn't clear when each applies; they only ever run
`/learn <context>`.

Only the user uses workbook today, so breaking changes are fine. Their notes
are not: 51 notes on three machines (Mac, Windows PC, the Pi's MCP copy) must
come through intact.

## Goals

1. Every user-facing string in the code is English (see «What gets
   translated»).
2. The note structure is English: template sections, the headings the skills
   add, the Q&A line format, the date in dated headings.
3. The product skills are English, and tell the agent to speak to the user in
   the user's language.
4. `/learn` is one command; the mode is inferred from the argument.
5. `workbook migrate` moves the existing notebook to the English structure
   once, safely, and for one version the code still reads Italian headings.
6. Examples everywhere (tests, `workbook help`, skills) use made-up projects,
   not the user's clients.
7. Version 0.5.0.

## Non-goals

- Translating note **content**. Only headings and the Q&A prefix change.
- Translating the old designs and plans in `docs/specs/` and `docs/plans/`:
  they are history.
- A multi-language UI or an i18n layer. English is the only interface
  language.
- New features, other than the single `/learn` entry point. Known unrelated
  bugs (missing `encoding="utf-8"` in `freshness.py` and `projects.py`, the
  home path in `deploy/pi/compose.yaml`) are separate fixes.
- The project book (`2026-12-09-project-book-design.md`): it is built after
  this port, on top of it.

## Anti-goals

- **Any note content lost or changed by the migration.** Outside the mapped
  headings and the `**D:**`/`**R:**` prefixes, every byte of every note stays
  the same.
- **A machine with the old CLI writing Italian headings into migrated
  notes**, or a machine with the new CLI misreading unmigrated ones. The
  compatibility period and the rollout order exist for this.
- **The user's live `/learn` breaking mid-port.** The repo checkout is the
  installed product (editable install, symlinked skills): the port is built
  in a git worktree and reaches the user only when merged.

## Constraints

- Notes are append-only for agents. `workbook migrate` is the one command
  that rewrites existing text, limited to the mapping below. It runs only
  on a notebook whose sync is in order, and with sync set up it commits the
  notebook before and after, so the change can be reverted with git (see
  `workbook migrate` for a notebook without sync).
- Writes still go through `write.write_text`.
- Tests never touch the real notebook.

## Approaches considered (migration and compatibility)

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | Hard switch: `migrate` once, then English only | Simplest code, but a machine updated later (PC, Pi) misreads or writes Italian headings in the window between updates | rejected |
| B | Read both languages forever, write English, no migration | No migration risk, but mixed-language notes for good and a translation table the code carries forever | rejected |
| **C** | **`migrate` once, plus Italian read-compatibility for one version; `doctor` reports unmigrated notes; compatibility removed in the next version** | A little temporary code; survives machines updating at different times | **chosen** (the user handed over the how) |

## Design

### The note structure

Template sections (`templates.py`), in Italian → English:

| Kind | Italian | English |
|---|---|---|
| concept | In breve · Analogia · Esempio reale · Nel progetto · Domande e risposte · Fonti | Summary · Analogy · Real example · In the project · Questions and answers · Sources |
| task | Obiettivo · Per chi · Cosa tocca · Casi da coprire · Decisioni · Domande per i colleghi · Domande aperte · Fonti | Goal · Who it's for · What it touches · Cases to cover · Decisions · Questions for colleagues · Open questions · Sources |
| piece | Cosa fa · Dove sta · Perché è fatto così · Da dove viene · Limiti · Dove si potrebbe riusare · Domande e risposte · Fonti | What it does · Where it lives · Why it is built this way · Where it comes from · Limits · Where it could be reused · Questions and answers · Sources |

Headings the skills add:

| Italian | English | Kind |
|---|---|---|
| Aggiornamento | Update | dated |
| Approfondimento | Deep dive | dated |
| Correzione | Correction | dated |
| Verifica | Verification | dated |
| Avanzamento | Progress | section |
| Scelte dell'AI | AI choices | section |

- **Dated headings** (`append --heading`) end with an ISO date:
  `Update (2026-12-09)` instead of `Aggiornamento (09/12/2026)`.
- **Q&A lines**: `- **Q:** … · **A:** … · ✅ …` instead of
  `- **D:** … · **R:** …`. The ✅ ⚠️ ❌ markers stay.
- **The review fallback** for a note without Q&A asks «What is «<title>»?»
  and answers with `Summary`.
- **Search summaries** come from `Summary`, `Goal` or `What it does`
  (`store.LEAD_SECTIONS`).
- **Markers and source tags inside note text** written by the skills become
  English: `(round 3)`, `(to ask)`, `undecided`, `to decide`, `(AI choice)`,
  `(AI proposal)`, `Resumed on <date>`, `✔ <question> → resolved in round N`,
  `AI session of <date>`, and the source tags (`[code: …]`, `[call: …]`,
  `[deduction]`, `[note: <id>, round <n>]`, …). Old notes keep their Italian
  markers: they are text, and the migration doesn't touch them. The skills
  still recognise the Italian forms when they read old notes (resuming a task
  reads its rounds and open questions).
- **Language of content**: the agent talks to the user, and writes note
  content, in the language the user writes in.

### Compatibility for one version (0.5.x)

- Wherever the code looks up a section by name (review, summaries, `append
  --section`, the skills' `--section` arguments), it also accepts the Italian
  name from the table. An `append --section "Decisions"` on an unmigrated
  note appends to its `Decisioni`.
- The Q&A parser accepts both `**Q:**/**A:**` and `**D:**/**R:**`.
- New notes and new headings are always English.
- `workbook doctor` reports notes that still have Italian structural headings,
  with «run `workbook migrate`».
- The compatibility code is marked for removal in 0.6.0.

### `workbook migrate [--dry-run] [--json]`

1. With sync set up, it first syncs (commit, pull, push) so every machine's
   changes are in, and refuses unless that sync ends `ok` (no conflict, no
   rebase in progress, not offline).
2. `--dry-run` lists, per note, the headings and Q&A lines it would change,
   and writes nothing.
3. Otherwise, for every note, rewrites only:
   - a heading line whose text is exactly an Italian structural name from the
     tables (case and spaces ignored, as `same_heading` does);
   - a dated system heading `<Italian> (dd/mm/yyyy)` →
     `<English> (yyyy-mm-dd)`; a dated heading with free text before the
     date is left alone;
   - the `**D:**` and `**R:**` prefixes of Q&A lines inside a `Domande e
     risposte` section.
4. Every other line stays byte-identical, and the YAML header is untouched.
5. Idempotent: a second run changes nothing.
6. With sync set up, it commits («migrate notes to English structure») and
   syncs. Without sync there is no git history to go back to: it says so,
   suggests copying the notebook folder first, and writes only after an
   explicit confirmation (`--yes` for scripts).
7. Prints how many notes and lines changed.

### What gets translated

- **CLI** (`cli.py`, `write.py`, `store.py`, `doctor.py`, `freshness.py`,
  `review.py`, `sync.py`): help texts, messages and errors. Exception: the
  matching strings for other programs' output (`OFFLINE_MARKERS`) stay as
  they are, since they match what those programs print.
- **TUI** (`tui/`): mode labels (`TREE`, `READING`, `NORMAL`, `INSERT`),
  binding descriptions, screen texts, the «★ Bookmarks» node, overview
  headings, piece status labels, toasts.
- **`workbook help`** (`guide.py`): rewritten in English for the single
  `/learn`.
- **MCP server**: `INSTRUCTIONS` and tool docstrings in English, telling
  clients to answer the owner in the owner's language. Tool names and
  results don't change.
- **Product skills** (`skill/`): English throughout, including the messages
  the agent says. Those become instructions («tell the user, in their
  language, that the `workbook` CLI is missing and how to install it»).
- **README, `CLAUDE.md`, the repo's dev skills**: the README loses the
  «interface is in Italian» notice and the glosses. `CLAUDE.md` loses «being
  ported».
- **Examples**: the two client projects, their tickets and their domain
  terms in tests, `guide.py` and the skills become made-up projects (as the
  README's `ledger` / `LDG-142`).

### `/learn`: one command

`/learn [low|medium|high] <argument>`, with the mode inferred:

| The argument | Mode (what it was) |
|---|---|
| nothing, in a session that has done work | **this session's work** (`qui`) |
| something that names part of the work this session did (its ticket or branch, a component it touched, an analysis it produced) | **this session's work, narrowed to that** (`qui <di cosa>`) |
| nothing, in a session that has done nothing | ask, in one line, what to learn |
| the ID of an existing task note | **resume that task** (as when found by ticket or branch) |
| the ID of an existing concept or piece note | **deepen** (`approfondisci`); for an `origin: ai` note, its first study |
| a plan file or a branch whose work is already (partly) done: commits on the branch beyond the main branch, or plan steps marked done, optionally followed by `step N` / `steps N-M` | **recover** (`recupera`) |
| a ticket ID or link, a Notion or GitHub link, a spec path, or a task described in words | **task** (as today) |
| a general idea («what dunning is») | **concepts** (as today) |
| a part of this project («how the export works») | **area** (as today) |

- **Order of the checks** (designer's call): first a note ID, then, if this
  session has done work, whether the argument names part of it; then
  recover; then task, concept or area. So after implementing a ticket,
  `/learn <that ticket>` studies what the session did on it, instead of
  re-running the pre-task study.
- When two readings fit (a plan that might be new work, a phrase that might
  be an idea or an area, something the session touched that is also a new
  task), ask one line with both readings, never guess.
- *Now or later* (`adesso` / `dopo`) is no longer a keyword. In the
  session-work and recover modes the skill asks «study it now, or save a
  draft for later?», and the user answers in their own words.
- The optional level word stays.
- The skill's `argument-hint` becomes
  `[low|medium|high] [<ticket | link | path | note id | plan or branch [step N] | text>]`.
- The `workbook-close` skill and `/learn` keep finding the task note by
  ticket or by branch, as today.
- The `a` key in the TUI copies `/learn <note id>` for any note: on a task it
  resumes the task, on a concept or piece it deepens it. The hand-over of a
  task left in `learning` can say `/learn <task id>`.
- The project book will add «a chapter ID → study the chapter» to the same
  table.

### Rollout (three machines)

1. Build on a branch in a git worktree; open the PR with `open-pr`.
2. Before merging: `workbook sync` on the Mac and the PC, so nothing is
   pending anywhere.
3. Merge. On the Mac (editable install, symlinked skills) the new CLI and
   skills are live at once. Run `workbook migrate --dry-run`, check, then
   `workbook migrate`.
4. On the PC: pull the repo and reinstall; its sync brings the migrated notes.
   Until then, don't write from the PC (the compatibility period covers
   reading, and an old CLI would still write Italian headings).
5. On the Pi: rebuild and restart the MCP image (`install-mcp.sh`).
6. Run the Windows manual checklist on the PC.
7. Update the «Workbook» section of `~/.claude/CLAUDE.md` on both machines
   (`Decisioni` → `Decisions`, `Scelte dell'AI` → `AI choices`). The port's
   README gives the new text; the user applies it.

### Tests

- Every test that asserts Italian strings or headings moves to English, with
  made-up projects.
- `migrate`:
  - only mapped lines change, and every other line is byte-identical (as
    `assert_insert_only` does for appends);
  - the YAML header is untouched;
  - it is idempotent;
  - `--dry-run` writes nothing;
  - it refuses during a sync conflict;
  - dated headings convert, and free-text dated headings don't.
- Compatibility: review, summaries and `append --section` work on an
  unmigrated note; `doctor` reports it.
- `tests/test_skill_files.py` asserts the English rules and the inference
  table (including «ask when two readings fit»).

## Left to the builder

- The exact English wording of messages, labels and the guide, in the style
  of the existing text (short, plain, no jargon).
- How the compatibility table is implemented (one mapping in
  `templates.py` is the obvious place).
- The order of the work inside the branch (structure and migration first is
  sensible: everything else depends on the section names).
