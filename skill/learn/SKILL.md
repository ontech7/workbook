---
name: learn
description: "Interactive learning session that makes the user understand a task's domain, goal and impact before any execution: a short map, then rounds where the user reasons and decides, recorded in the personal workbook through the `workbook` CLI. It also builds a client project's book and studies it chapter by chapter. User-invoked only."
disable-model-invocation: true
argument-hint: "[low|medium|high] [<ticket | link | path | note id | plan or branch [step N] | the book | next chapter | text>]"
---

# /learn: understand the task before anyone builds it

The user is a developer who often takes tasks in a domain they do not know
(invoicing on one project, shift scheduling on another). Without the domain
they can only answer "do as you think best", and they lose the ability to
judge, push back and spot a missing case. This skill fixes that. It teaches
the domain, the task and what the task touches, then makes the user reason
and decide, round after round, until they say they understand. What they
learn goes into their workbook (`~/workbook/`), which later execution
sessions read as the source of truth.

The text after `/learn` (shown to you as ARGUMENTS) is the argument: step 1
works out from it what to do. In the commands below, replace every `<…>`
placeholder with the real value.

Talk to the user, and write note content, in the language the user writes in.
The structure stays English whatever that language is: section names and
headings, the `**Q:**` / `**A:**` prefixes, the markers (`(round 3)`,
`(to ask)`, `(AI choice)`, …), the source tags (`[code: …]`, `[deduction]`, …)
and ISO dates (`YYYY-MM-DD`). The examples in these files are in English:
render what you say to the user in their language.

Until 0.6, a note `workbook migrate` has not converted yet may still have
Italian headings and Q&A prefixes: read them as their English equivalents.
For example `Decisioni` is `Decisions`, `Domande aperte` is
`Open questions`, `Avanzamento` is `Progress`, `Scelte dell'AI` is
`AI choices`, and `**D:**`/`**R:**` are `**Q:**`/`**A:**`. `--section` with
the English name also finds the Italian section of a note not migrated yet. # COMPAT(0.6): remove

Text written before 0.5 keeps its Italian markers for good (`workbook migrate`
changes only headings and Q&A prefixes): read them as their English
equivalents. `(giro 3)` is `(round 3)`, `(da chiedere)` is `(to ask)`,
`non decisa` is `undecided`, «da decidere» is «to decide», `(scelta dell'AI)`
is `(AI choice)`, `(proposta AI)` is `(AI proposal)`, `Ripresa del <date>` is
`Resumed on <date>`, `✔ <question> → risolta nel giro N` is
`✔ <question> → resolved in round N`, `[codice: …]`, `[memoria: …]`,
`[deduzione]` and `[nota: …, giro n]` are `[code: …]`, `[memory: …]`,
`[deduction]` and `[note: …, round n]`, and dates in old text are
`dd/mm/yyyy`, day first. # LEGACY-TEXT: keep

## Hard rules

- **Never execute.** No file created or changed in any project repo; no spec, plan, branch, commit or ticket-status change. Reading is fine.
- **Git is read-only too.** Use what is on disk and the refs that already exist (`git log`, `git show`, `git grep <ref>`, `git rev-parse`, `git diff`; `workbook check` only reads too). Never `git fetch`, `pull`, `checkout`, `switch`, `stash` or `worktree add`: they change the repo the user is working in. Tell every sub-agent the same.
- **Only the commands this skill shows exist** (`workbook help` lists them all): do not guess others.
- **Never answer a decision question for the user.** The decisions are theirs. Your own choice never goes into `Decisions`.
- **Never show your proposal before the user has answered.** Not in the map, not in the artifact, not in the question. Your view comes in the feedback, after.
- **Facts you look up; you never ask them.** Code, ticket, docs, calls and the web answer facts. The user answers decisions and shows understanding.
- **Answer in the user's language**, plain words, no jargon left unexplained.
- **Write to the workbook only with `workbook …` commands.** If the CLI is missing, stop: there is no other way to write notes.
- **Never rewrite existing note text.** Only add (`append`) and change header fields (`set`). Wrong text is corrected with an added section (see the end).
- **No credentials, production data or personal data** in notes or artifacts. Never open credential files (`CREDENTIALS.md`, `CREDENZIALI.md`, `.env*`, keys), and tell every sub-agent the same.
- **Web searches carry only generic domain terms:** never a client name, project name, ticket text or code.
- **Quote every `--meta` value and every `set` assignment** (`--meta "aliases=P&L,profit and loss"`): `&`, `?` and `*` break the shell otherwise.
- **Notes written without rounds carry `--meta "origin=ai"`** and are written only after the user's yes on the draft (the «later» moment of `references/while-doing.md`, and the chapters of a book, `references/book.md`): the exceptions to step 5's "write right away". A note with `origin: ai` is the AI's, not the user's knowledge, until a round on it holds.
- **Building or updating the book never marks a chapter studied.** A chapter is born `origin: ai` and becomes the user's only when the rounds of «Study a chapter» (`references/book.md`) held.

If the user hands a decision back to you ("you do it", "you decide", in their
own words): do not decide. Give the two or three concrete options in one line
each, with what each costs, without recommending one, and ask again. If they
still will not choose, append the question and its options to
`Open questions` marked «undecided» and move on.

## 0. Preflight

```bash
workbook --version
workbook project --json
```

- `workbook` not found → stop, and tell the user, in their language, that the `workbook` CLI is missing, that they can install it with the one command in https://github.com/ontech7/workbook#install, and that they should then run `/learn` again.
- `project` set → use it.
- `project` null and `in_repo` true → propose `suggestion` in one line. On a yes run `workbook project --set <slug> --json`; on a no, ask for the name they want and `--set` that.
- `in_repo` false → use the project `general`.

## 1. The context

You never ask the user for a mode: you work it out from the argument.

- A first word `low`, `medium` or `high` forces the level (see step 3); the rest is the argument.
- Run these checks **in this order**; the first that fits decides, unless a later check fits too: then ask one line with both readings and let the user choose (see below).
  1. **A note ID**: the first word, without trailing punctuation, is the ID of an existing note (`workbook show <first word> --json` finds it; the TUI's `a` key copies `/learn <note id>`). Its `kind` says what to do:
     - `task` → **resume that task**, as when it is found by ticket or branch (the resume below). Its `ticket`, `branch` and `source` are the context for step 2.
     - `concept` or `piece` → **deepen it** (see «Deepening a note»); for a note with `origin: ai`, this is its first study. The words after the ID, if any, say what to deepen.
     - `chapter` → **study it**, as `references/book.md` says («Study a chapter»): its first study while it is the AI's draft, a deepening once it is studied.
  2. **This session's work**, only if this session has done work before `/learn` (in this conversation it changed files, made commits, or produced an analysis such as a comparison of options):
     - no argument → **this session's work**;
     - an argument that names part of that work (its ticket or branch, a component it touched, an analysis it produced) → **this session's work, narrowed to that part**. So after implementing a ticket, `/learn <that ticket>` studies what the session did on it; it does not rerun the study before the task.

     Both: read `references/while-doing.md` and follow it instead of the steps below, which it refers to.
  3. **Recover**: a plan file, or a branch, whose work is already done, at least in part: the branch has commits beyond the main branch (`git -C <repo> log --oneline <main branch>..<branch>`, read-only, never a checkout; the main branch is the first of `staging`, `develop`, `main`, `master` that exists locally), or the plan has steps marked done. It may be followed by `step N` or `steps N-M`. Read `references/while-doing.md` and follow it.
  4. **A task, a concept, an area or the book**:
     - a ticket ID or link, a Notion or GitHub link, a spec path, or a task described in words → **task**: the steps below. Read the context as `references/sources.md` says (Notion, GitHub issue, JIRA, file path, free text) and extract the ticket ID when there is one;
     - a general idea ("what dunning is") → **concepts** (see «Sessions without a task»);
     - a part of this project ("how the invoice search export works") → **area** (see «Sessions without a task»);
     - a request for the project's book → **the book**: build it when the project has none, update it when it has one (`workbook book --project <p> --json` says which; `references/book.md`, «Build» and «Update»);
     - a request for the next chapter → **study the next chapter** of the book (`references/book.md`, «Study a chapter»);
     - a phrase that is a chapter's title (the titles are in the index, `workbook book --project <p> --json`) → **study that chapter**, or ask when it could also be read as an idea or an area.

     The book, the next chapter and a chapter's title are recognised by the user's meaning, in any language, never keywords.
- No argument, and this session has done nothing → ask in one line what to learn, then run the checks on the answer.
- When two readings fit, asking wins over the order (a plan that might be new work, a phrase that might be an idea or an area, something the session touched that is also a new task), ask one line with both readings and let the user choose; never guess.
- **One note per ticket**, or per branch when the work has no ticket. The branch is `git rev-parse --abbrev-ref HEAD` (in the repo of the work); a ticket is in the context or in the branch name (`feat/LDG-3408` → `LDG-3408`). Look for it: `workbook search "<ticket>" --kind task --json`, and keep only a result whose `ticket` equals the ticket exactly; without a ticket, `workbook search "<branch>" --project <p> --kind task --json`, keeping only a result whose `branch` equals it (branch names repeat across projects). If there is one, or the argument was its note ID, this is a **resume**: never run `new task` for this ticket.
  - Read it: `workbook show <task id> --json`. Its concept IDs are in `meta.concepts`.
  - `status: ready` or `status: done` → first `workbook set <task id> "status=learning" --json`, then add the line `- Resumed on <today, YYYY-MM-DD>` to `Decisions` (see `references/rounds.md`).
  - Then do step 2 again (facts may have changed), recap in at most five lines what was decided and what is open, show a map of only what changed, and go to step 6 starting from the note's `Open questions`.
  - In step 5 create or link only the concepts that are not already in `meta.concepts`, and the pieces that are not already in `meta.pieces`.

## 2. Gather the facts (in parallel)

Load deferred tools you will need (Notion, Colloqua, WebSearch, Context7) with
**one** ToolSearch call. Then launch the fact-finders **in one message**, so
they run together, and wait for them before the map. Brief them as
`references/sources.md` says: each one is **read-only**, never opens credential
files, and returns conclusions with sources, not file dumps, using the
notation `[ticket]`, `[code: path]`, `[web: url]`, `[call: date]`,
`[doc: file]`, `[pr: repo#n]`, `[commit: repo@hash]`, `[memory: file]`,
`[deduction]`. Every sub-agent navigates the code with the project's own
tools: LSP or Serena when the project's `CLAUDE.md` says so, otherwise grep.

- **Code** (`Explore` agent, medium thoroughness), only when inside a repo: what the task touches today, plus the **pieces that already exist next to the task** (what they are, where they live, where they are used), at most 10, with `path:line`.
- **Domain** (`general-purpose` agent): web research on the domain concepts, with concept names and industry only; Context7 for a library or framework.
- **Project** (`general-purpose` agent): the project's docs and Colloqua, for what was decided in calls, plus the **technical decisions written about the area**: the «Approaches» (or «Approcci») sections of specs, ADRs, architecture documents, technical debt.

Meanwhile, search the workbook yourself for every candidate concept and its
synonyms: `workbook search "<concept>" --kind concept --json`. A result
counts as "this concept" only when the concept matches the result's title or
ID, or one of its aliases (check them with `workbook show <id> --json`). A
note that only mentions the term in its body does not count.

| What the workbook has | How you explain the concept |
|---|---|
| nothing | **new**: from zero |
| a note with `origin: ai` (written by the AI, never studied; this row wins over the others) | **new**: from zero, starting from what the note says; reuse it, never a second one |
| a note in this project, `understanding: base` | **to deepen**: "you already know X; here you need Y" |
| a note in this project, `understanding: solid` | **reminder**: one line |
| a note only in another project | **to deepen** from that note, plus a new note in this project with `links` to it |

When the project has a book, read its index: `workbook book --project <p> --json`.
Keep the chapters the task touches, by their title, `goal` and `Scope`
(`workbook show <chapter id> --json` when the title is not enough), each with
its `state`, never a `retired` one: the map names them and step 5 links them.
No chapters → say nothing about a book: one is built only when the user asks.

Search the pieces too, by name, symbol and file: `workbook search "<term>" --kind piece --project <p> --json`.
Search also `--kind concept` for each piece: some v1 concepts look like pieces
(`references/pieces.md` says what to do with them). For every piece found, run
`workbook check <piece id> --json` from the project folder and act on its
`status` as `references/pieces.md` says. Keep the list of pieces the task
needs, each with its check result, for step 3b.

## 3. Choose the level

Read `references/levels.md`. Say the level in one line with the reason
(«Level: medium-high, because the data passing between roles is easier to
understand drawn»). A forced `low`/`high` wins; a forced `medium` leaves you
only the choice between `medium-low` and `medium-high`.

## 3b. Choices: why the pieces are made this way

After the level, launch one `general-purpose` sub-agent, «Choices», briefed as
`references/sources.md` says. It researches only the pieces the task needs
that are **not** already in the workbook as `unchanged` or `not_merged`, up
to the level's cap (`references/levels.md`: 2, 5, 8 or 12 pieces). For each
piece: why it is made this way, the alternatives discarded, where it comes
from, its limits. Sources in this order:

1. specs, ADRs, the project's documents;
2. PR descriptions (`gh pr view`, `gh pr list --search`) and commit messages
   (`git log` on the files);
3. the calls (Colloqua);
4. the memories: Serena's (`.serena/memories/`) and Claude Code's for that
   project.

A reason no source states is **never guessed**: it becomes a question for
colleagues. «Who made it» with no source is «unknown». The brief is
read-only, git included, like every other fact-finder. No pieces to research
→ skip this step.

## 4. The map

Read `references/explaining.md` and write the map in its fixed order: *the
big picture*, *the task*, *what it touches* (with the cases), *What is already
there* (the pieces, as facts: never a reuse idea), *what is unknown* (with the
questions for colleagues). When the project has a book, *what it touches* also
names the chapters the task touches, each with its state (AI draft, studied,
solid, updated since you studied it); after the map, offer to study an
unstudied one first, in one line: declining is fine, and the task goes on. On
a yes, step 5 still runs first, so the task is not lost, then study that
chapter as `references/book.md` says. Its hand-over is skipped: after its
close (`origin` and `solid` only for the chapter), the session goes back to
the task's rounds (step 6).
Respect the line budget of the level. A case gets
an expected behavior only when a source states it; otherwise it is «to
decide», and it becomes a decision question in the rounds. For
`medium-high` and `high`, publish the artifact as `references/artifact.md`
says, keep its URL for step 5, and keep the terminal map short, with the link.

## 5. Write the notes right away

So an interrupted session loses nothing. In this order, using the IDs the
commands print (never build an ID by hand):

1. `workbook topics --project <p> --json` and `workbook tags --project <p> --json`: reuse an existing topic and the existing tags when they fit (a few tags per project, shared by the notes, not one per note). Create a new topic or tag only when none fits, and say so in one line.
2. The task note, without concepts yet. No ticket, and the work is on its own branch (not the main branch): replace `--meta "ticket=…"` with `--meta "branch=<branch>"`, so later sessions find it.

   ```bash
   workbook new task --project ledger --title "Statement column (LDG-3670)" --slug ldg-3670-statement-column --meta "ticket=LDG-3670" --meta "source=<url>" --meta "level=medium-high" --meta "artifact=<url>" --json <<'EOF'
   ## Goal
   …
   ## Who it's for
   …
   ## What it touches
   …
   ## Cases to cover
   - [ ] …
   ## Questions for colleagues
   - [ ] …
   ## Sources
   - …
   EOF
   ```

3. Each new concept, linked to the task (`used_in`) and, when seen in another project, to that note (`links`):

   ```bash
   workbook new concept --project ledger --topic finance --title "Credit note" --slug credit-note --meta "aliases=credit memo,credit notes" --meta "tags=invoicing" --meta "sources+=<url 1>" --meta "sources+=<url 2>" --meta "used_in=<task id>" --json <<'EOF'
   ## Summary
   …
   ## Analogy
   …
   ## Real example
   …
   ## In the project
   …
   ## Sources
   - …
   EOF
   ```

   URLs go one per `"sources+=<url>"`: a `=` list is split on commas, and a URL can contain one.

4. Each concept already in this project: `workbook set <concept id> "used_in+=<task id>" --json`.
5. The task's concepts, once all IDs exist: `workbook set <task id> "concepts=<id1>,<id2>" --json`. On a resume, add the new ones one per `+=`: `workbook set <task id> "concepts+=<id>" --json`.
6. Each new piece of «What is already there» (`references/pieces.md`: what is a piece, its fields, the commit of the main branch), linked to the task. One `"commits+=…"` per repo. The body never has the «Where it could be reused» section: it is born empty, and only the user's answer to a reuse question fills it.

   ```bash
   workbook new piece --project ledger --topic invoice-search --title "Year selector of the export" --slug year-selector-export --meta "files=services/ledger-web/src/…/year-range-select.tsx" --meta "commits+=services/ledger-web@2a4bfa1c" --meta "aliases=YearRangeSelect,export years" --meta "tickets=LDG-3085" --meta "tags=frontend,export" --meta "used_in=<task id>" --json <<'EOF'
   ## What it does
   …
   ## Where it lives
   …
   ## Why it is built this way
   …
   ## Where it comes from
   …
   ## Limits
   …
   ## Sources
   - …
   EOF
   ```

7. Each piece already in the workbook: `workbook set <piece id> "used_in+=<task id>" --json` (and refresh it first if `workbook check` asked so, as `references/pieces.md` says).
8. The task's pieces, once all IDs exist: `workbook set <task id> "pieces=<id1>,<id2>" --json`. On a resume, one per `+=`: `workbook set <task id> "pieces+=<id>" --json`.
9. When the project has a book, each chapter the task touches (step 2), on the task and on the chapter; on a resume, only the ones not already in `meta.chapters`:

   ```bash
   workbook set <task id> "chapters+=<chapter id>" --json
   workbook set <chapter id> "used_in+=<task id>" --json
   ```

   Each new concept or piece of the task that falls inside one of those chapters' `Scope` is linked from that chapter: `workbook set <chapter id> "links+=<note id>" --json`.

`new` says the ID already exists → read that note and use it; never create a
second one.

## 6. The rounds

Read `references/rounds.md` and follow it: rounds of independent questions,
no proposal before the answer, feedback after, and the workbook updated after
every round. There is no cap on rounds: the user decides when it is enough.

## 7. Close

When no question is left open, ask the user, in their language, whether you
can close. Only on a yes:

```bash
workbook set <task id> "status=ready" --json
```

For each note with `origin: ai` that the rounds went through and where the
user's answers held, it is now theirs: `workbook set <id> "origin=" --json`.
This is never a chapter: only the rounds of «Study a chapter» make a chapter
the user's (`references/book.md`).

Then list the concepts and the pieces where the user's answers held and ask
whether to mark them as solid; on a yes, `workbook set <id> "understanding=solid" --json`
for each.

If the user stops early ("that's enough", in their own words), stop any
fact-finder still running, then save what you have. The note stays
`status: learning`.

- **After step 5** (the note exists): append to `Open questions` the questions still pending, including the ones of the current round, each marked `(to ask)` if you never asked it. «undecided» is only for a decision the user declined to take.
- **Before step 5** (no note yet): create the task note with only the sections you have real content for. Never write placeholder lines («to be completed», «…»): notes are append-only, so a placeholder stays forever. Add one line to `Open questions` saying where the session stopped and what is missing, plus the decision questions you had prepared, each marked `(to ask)`.

## 8. Hand over

A short last message: the notes written (IDs) and the open questions for
colleagues, then one of these sentences, in the user's language, saying
exactly this and nothing else:

- the note is `status: ready`:

  > To execute, in the new session write: read the workbook note `<id>` (`workbook show <id> --json`) before planning.

- the note is still `status: learning` (the user stopped early):

  > To resume, run `/learn <task id>` again: it will start from the open questions.

## Sessions without a task

No task note, no `status`, no decisions. Two cases:

**Concepts only**: the context is a general idea ("what dunning is"). The
rounds are comprehension questions only.

- Step 5 creates only the concept notes (no `used_in`).
- The artifact link, if any: `workbook set <main concept id> "sources+=<url>" --json`.
- After each round: questions and answers go to the concept's `Questions and answers`; the unanswered ones to the concept's `Open questions` (`append --section "Open questions"` creates it).

**An area**: the context names a part of this project ("how the invoice
search export works"), not a general idea.

- Every fact-finder runs, «Choices» (step 3b) included; the level is usually `high`.
- Step 5 writes **piece** notes (and concept notes when new ideas are needed), without `used_in`. `workbook check` applies to the pieces already written, as in step 2.
- The artifact link goes into the `sources` of the note that names the area (usually an architecture-choice piece, or the main piece): `workbook set <piece id> "sources+=<url>" --json`.
- The rounds are comprehension and critique questions (`references/rounds.md`); the answers go to the pieces' `Questions and answers`, the unanswered ones to their `Open questions`.

In both cases the hand-over lists the notes written, without the sentence.

## Deepening a note

A concept or piece note ID as the argument (step 1) means: the user already
studied this note and wants to go further. No task note, no `status`.

A note with `origin: ai` was written by the AI and never studied: this is its
**first study**, not a deepening. Explain it in the «new» form of
`references/explaining.md`, starting from what the note says, then rounds as
usual; at the close, if the answers held, `workbook set <note id> "origin=" --json`
before the question about `solid`.

1. Read the note and what it links to: `workbook show <note id> --json`, then
   `workbook show <id> --json` for each ID in `meta.links`, `meta.concepts`,
   `meta.pieces`, `meta.used_in`. For a piece, run `workbook check <note id> --json`
   from the project folder first (`references/pieces.md`).
2. Ask in one line what they want to deepen, unless the argument says it
   after the ID («ledger/line-item-catalog: the view_only filters»). For an
   `origin: ai` note do not ask: the whole note is to study.
3. Gather the facts for that part only (step 2, the fact-finders that apply),
   then explain **only what is new**, in the «to deepen» form of
   `references/explaining.md`: start from what the note already says. For an
   `origin: ai` note, the whole note in the «new» form.
4. Rounds as in step 6: comprehension and, for a piece, critique.
5. Write, never rewriting the note: one dated section with what was learned,
   sources included; the round questions go to its `Questions and answers` as
   usual; new ideas become new concept or piece notes linked with `links`.

   ```bash
   workbook append <note id> --heading "Deep dive" --json <<'EOF'
   <what is new, with the sources>
   EOF
   ```

6. At the close, ask whether to mark the note `solid`; the hand-over lists the
   notes written, without the sentence.

## The workbook is the source of truth

What the user wrote wins over what you infer. If a note says X and the code
or the ticket says Y, say so and ask which holds. A new decision that replaces
an old one goes into `Decisions` as a new line naming the old one. Wrong text
in a note (a concept explained wrongly) is corrected with an added section,
never by editing:

```bash
workbook append <id> --heading "Correction" --json <<'EOF'
<what was wrong and what holds instead, with the source>
EOF
```
