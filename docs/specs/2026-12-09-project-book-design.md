# The project book: studying a client project chapter by chapter

Date: 2026-12-09 · Status: approved by the user on 2026-12-09; plan to be written after the English port

## Intent

workbook exists so that the engineer, not the AI, takes the technical and
architectural decisions on client projects whose domain they don't know yet.
Today there is one way to learn: `/learn <context>` before a
task, which teaches just enough of the domain to do that task well. It works
and stays.

What is missing is the second way: studying an **existing client project as a
whole**, the way you would read a book, one chapter at a time, at your own
pace. The user learns progressively and alongside the work (building a
new frontend now, a full domain study afterwards). Without a map they
cannot tell which parts of the project they know and which they don't, and
`/learn high <area>` only ever covers the one area they thought of.

The book gives them:

- an ordered index of the project, from *why it exists* to *how it works*,
  that they can study chapter by chapter;
- for each chapter, the same help `/learn` gives today: an explanation, then
  questions they answer, with feedback (✅ understood, ⚠️ partly, ❌ wrong);
- a view of what they know: which chapters they studied, which are still
  the AI's draft, which changed since they studied them;
- a map that is updated as the project changes.

This is for **client projects**. Projects the user deliberately vibe-codes
never get a book unless the user asks for one.

## Example: an invoicing product's index (made up)

1. What Ledger is, why it was born, which problem it solves
2. Today's situation, business side and technical side
3. The market: how it is positioned, what to aim for, so the user can advise
   the client
4. Roles, from admin to read-only accountant: what each is for and what it sees
5. Customers, invoices and credit notes: how they are made up and how they
   move through their states
6. Payments and how they arrive (bank feeds, card processor); how people log in

The order is pedagogical: business before technical, and each chapter can
rely on the ones before it (to understand what an accountant sees you need to
know what an invoice is made of).

## Goals

1. A new note kind, `chapter`, one note per chapter, in a `book/` folder of
   the project.
2. `/learn` can **build** the book of the current project, **study** a
   chapter, and **update** the book.
3. A chapter follows the same ownership cycle as concepts and pieces: written
   by the AI (`origin: ai`, ✎) until the user's rounds on it hold, then theirs,
   from then on found by search like any note.
4. The TUI, the CLI and the MCP server show the book as a numbered index with
   each chapter's state and the next chapter to study.
5. Task learning and the book feed each other: `/learn` on a task says which
   chapters the task touches and whether they are studied.

## Non-goals

- No gate that stops work until something is learned. Learning stays the
  user's choice.
- No book for a project unless the user asks to build one.
- No writes from the MCP server (it stays read-only).
- No full content for every chapter written up front (see «Building the
  book»).

## Anti-goals (it would be a failure even if it worked)

- **The AI's knowledge passed off as the user's.** A chapter is the user's
  only after rounds that held. Building the book never marks anything as
  studied.
- **A book too big to ever finish.** An index of 40 chapters is a wiki, not a
  book. The index aims at 6–15 chapters; detail lives inside chapters and in
  linked concept and piece notes.
- **Duplicates.** A chapter does not re-explain a concept that already has a
  note: it links it.
- **A map that silently rots.** Each chapter records when it was last checked
  against its sources; updating says what changed.

## Constraints (inherited, unchanged)

- Notes are append-only Markdown; agents write only through the `workbook`
  CLI (`new`, `append`, `set`), never by editing files.
- `/learn` never executes, git is read-only, no credentials or personal data
  in notes.
- **Web searches carry only generic domain terms, never the client's name**
  (agreed for the market chapter: search the sector, e.g. "invoicing software
  for small businesses", not the client's product name).
- Sync, the TUI's live reload and the MCP server read notes from disk: a
  chapter must be an ordinary note file to work everywhere.
- **Language.** The project itself is English: code, commands, field names,
  section names, the skill's text. The user is Italian and uses workbook in
  Italian: what `/learn` says, the explanations, the questions and answers and
  the chapter titles are in the user's language. So a chapter's structure is
  English (`Scope`, `Explanation`, …) and its content Italian, and its file
  name comes from its Italian title (`04-ruoli.md`).

## Sequencing

Agreed order of the larger work:

1. Development tooling (library skills, a review agent, `open-pr`).
2. Port the whole project to English, commands and templates included, with a
   one-off migration of the existing notebook, and fold the `/learn` modes
   into a single command that infers what to do from its argument.
3. **This design.**

So this document uses the English names the port will introduce (`book/`,
section names in English). If the port's naming differs, the port wins.

**The implementation plan for this design is written after the port has
landed**, against the English codebase and the single `/learn` command, not
against today's Italian code. Nothing here is built on the current names.

## Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | One map note per project (`ledger/map.md`), chapters as sections | One readable index, but append-only notes make per-chapter state and updates awkward (header fields are per note), and a chapter has no Q&A of its own to review | rejected |
| **B** | **Each chapter is a note** (`kind: chapter`) in `book/`, with order and dependencies in its header | Reuses everything that exists: ✎ ownership, rounds, deepening, review, search, sync, MCP. Costs more files, and the book-level view has to be assembled by the TUI/CLI | **chosen by the user**: coherent with the rest of workbook |
| C | Chapters are the existing topic folders, ordered by a config file | Least new machinery, but topics today mix technical and domain folders born task by task, and a chapter's own content (the why, the overview) has no home | rejected |

## Design

### The chapter note

```text
ledger/
├── book/
│   ├── 01-cos-e-ledger.md
│   ├── 02-la-situazione-oggi.md
│   ├── 03-il-mercato.md
│   ├── 04-ruoli.md
│   ├── 05-clienti-e-fatture.md
│   └── 06-pagamenti-e-accessi.md
├── billing/ …         concepts and pieces, linked from chapters
└── tasks/ …
```

- `kind: chapter`, ID `<project>/<file-name>` like every note
  (`ledger/04-ruoli`).
- Header fields, besides the common ones (`title`, `project`, `tags`,
  `links`, `sources`, `origin`, `understanding`, review fields, `created`,
  `updated`):
  - `order`: its position in the index (integer);
  - `requires`: the chapters it builds on (chapter IDs);
  - `goal`: one line, «by the end you can …» (e.g. «say what each role sees
    and why, and spot a screen that shows too much»);
  - `checked`: the date its content was last compared with its sources;
  - `used_in`: tasks that touched it.
- Sections: `Scope` (what the chapter covers and what it leaves to other
  chapters), `Explanation`, `In the project`, `Questions and answers`,
  `Open questions`, `Questions for colleagues`, `Sources`. Only sections with
  real content are written (no placeholders, as today).

### Building the book

Run from the project folder, on a project that has no book yet.

1. **Gather facts** with the same read-only fact-finders `/learn` uses today
   (code, project docs, Notion, Colloqua calls, web with generic terms only).
2. **Propose the index** in the terminal: for each chapter its number, title,
   goal, the chapters it requires, and its main sources. Business chapters
   first (why, problem, today, market), then the domain (roles, entities,
   flows), then the technical side (devices, integrations, architecture).
3. **The user edits it** (add, drop, merge, reorder, rename) until they say
   yes. Nothing is written before the yes.
4. **Write** one chapter note per chapter, `origin: ai`, with `Scope`, the
   header fields and `Sources`. **The chapter's explanation is not written
   now** (designer's call): it is researched when the chapter is studied, so
   it is fresh and costs nothing for chapters never opened. The `Scope` and
   `Sources` written now are real content, not placeholders.

### Studying a chapter

`/learn <chapter id>`, or «the next chapter» (the lowest `order` whose
`requires` are all studied).

1. If a required chapter is not studied yet, say so in one line and offer to
   study that one first. The user may go on anyway.
2. Gather facts for this chapter only, then explain it the way `/learn`
   explains today (map in the terminal, an artifact for big chapters),
   starting from what linked notes already say and skipping what the user
   already knows.
3. **Rounds** as in `rounds.md`: comprehension, critique, and for business
   chapters judgment questions («what would you propose to the client to
   improve X, and why?»). Feedback ✅ / ⚠️ / ❌ after each answer, never the
   answer before.
4. **Write after every round**: the explanation as `Explanation` (once, on the
   first round), Q&A in `Questions and answers`, gaps in `Open questions` and
   `Questions for colleagues`; new ideas become concept or piece notes linked
   with `links`.
5. **When the rounds hold**: clear `origin` (the chapter is now the user's)
   and set `checked`. At the close `/learn` asks whether to mark it `solid`, as
   it does today for concepts and pieces.
6. Studying a chapter again later is a deepening, as today: a dated
   `Deep dive` section.

### When a chapter (and any note) counts as known

- **Studied** = the user's rounds on it held (`origin` cleared).
- **Solid** = the user says so at the end of a session where the rounds
  held, as today. Nothing about `solid` changes.

**Learning is the core; review is secondary** (the user's words: what you
learned properly you rarely forget, and what you don't remember you find
again with search). So the book is built around studying chapters well and
finding them again, not around review:

- chapters must be **easy to find**: `workbook search` and the MCP server
  return them, with a summary taken from `Scope` (and from the first lines of
  `Explanation` once studied), and a search can be scoped to the book;
- review keeps working as it does, and chapters can come up in it like any
  note with `Questions and answers`, but nothing in the book depends on it.

### Updating the book

`/learn` on a project that already has a book offers to update it.

1. Re-gather facts, focused on what changed since the chapters' `checked`
   dates: new docs, new calls, code areas changed in `git log` since then.
2. Propose, for the user's yes: new chapters (with their place in the order),
   and for existing chapters what changed.
3. Write: new chapters as when building; on a changed chapter an `Update`
   section with the source, then `checked=<today>`. Existing text is never
   rewritten. Reordering changes `order` fields only.
4. A studied chapter that received an `Update` shows it in the index («updated
   since you studied it») until the user deepens it.
5. **Retiring a chapter** (designer's call). A chapter that no longer applies,
   or that was merged into or split into others, is never deleted: the update
   proposes it and, on the user's yes, sets `retired=<date>` and, when it
   applies, `superseded_by=<chapter ids>`. A retired chapter stays readable
   but leaves the index counts, is never «the next chapter», leaves review,
   and `doctor` flags any `requires` pointing at it.

**What code a chapter covers** (designer's call). A chapter has no `files` or
`commits` of its own: code anchors belong to the piece notes it links. A
project's code is everything under its root (the folder linked with
`workbook project --set`, which may hold several repos, as pieces already
record with `<repo>@<hash>`). Finding what changed since a chapter's
`checked` uses two signals: `workbook check` on the pieces the chapter links,
and `git log --since=<checked>` on the repos under the root. Fact-finders are
briefed to look at every repo under the root, not just the current one.

### Tasks and the book

- `/learn <task>` on a project with a book names, in its map, the chapters the
  task touches and whether each is studied, and offers to study an unstudied
  one first. Declining is fine.
- The task note gets `chapters`, each chapter gets the task in `used_in`.
- Concept and piece notes created while studying a chapter, or by a task that
  touches it, are linked from the chapter (`links`).

### Where the book is shown

- **TUI**: the `book/` folder appears first under its project, sorted by
  `order`, with the number and the state of each chapter (✎ AI draft ·
  studied · solid · updated since studied · retired). The project
  overview gets a «Book» line: chapters studied out of total, the next one to
  study, chapters updated since studied.
- **CLI**: `workbook book --project <p> [--json]` prints the index with the
  same states and the next chapter.
- **MCP**: a read-only `workbook_book` tool with the same data, so «what do I
  know about Ledger?» can be answered chapter by chapter.
- **Search**: chapters are search results like any note (`--kind chapter`),
  with their chapter number in the result.
- **Doctor**: flags `requires` pointing at missing chapters, duplicate
  `order`, and dependency cycles.

## Left to the builder

- The exact CLI shape of `workbook book` and how `new chapter` takes `order`
  and `requires`.
- How the TUI draws chapter states (colors, markers), within the existing
  style.
- How `/learn` recognises «build», «study», «next» and «update» from its
  argument once the modes are folded into one command (part of step 2 of the
  sequencing).
- Whether `order` is also a filename prefix or only a header field.
- Tests: the same style as today (temporary `WORKBOOK_HOME`, skill-file
  assertions for the new rules).
