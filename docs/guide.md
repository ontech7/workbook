# The workbook guide

How workbook works and how to use it, beyond the [README](../README.md). The same, in the terminal: `workbook help`.

- [Plain files](#plain-files)
- [How it works](#how-it-works)
- [A typical task](#a-typical-task)
- [When to use what](#when-to-use-what)
- [The notebook](#the-notebook)
- [CLI](#cli)
- [TUI](#tui)

## Plain files

- Notes are plain Markdown files in `~/workbook/` (or `WORKBOOK_HOME`): you can
  read and edit them by hand.
- Agents read and write only through the `workbook` CLI and never rewrite
  existing text: they add sections or change header fields.
- The full guide is in the terminal: `workbook help`.
- The interface and the note structure are in English. The agent talks to you,
  and writes the note content, in the language you write in.

## How it works

```mermaid
flowchart LR
    learn["<b>/learn</b> ticket<br/>map, rounds of questions,<br/>your decisions"]
    run["<b>Claude Code</b> executes<br/>reading the task note<br/>and existing pieces"]
    close["<b>/workbook-close</b><br/>work vs. your decisions,<br/>new pieces of code"]
    review["<b>Find it again</b><br/>search · TUI · MCP<br/>(optional review)"]
    deepen["<b>/learn &lt;note id&gt;</b><br/>go deeper on a note"]
    wb[("~/workbook<br/>Markdown notes")]

    learn --> run --> close --> review --> deepen
    run -.->|"long task: /learn"| wb
    learn --> wb
    close --> wb
    deepen --> wb
    wb --> review
```

Four kinds of notes come out of it:

| Kind | What it is | State |
|---|---|---|
| `concept` | an idea from the domain, with an analogy, an example, questions and answers | `understanding`: `base` → `solid` |
| `task` | a ticket: goal, impact, **your Decisions** | `status`: `learning` → `ready` → `done` |
| `piece` | a piece of code that exists: files, commit, how to use it | `checked`: the last check against the code |
| `chapter` | a chapter of a project's book, written by `/learn` (see [The book](#the-book)) | `origin: ai` until you study it; `checked`: the last time it was compared with its sources |

## A typical task

You are assigned a ticket in a domain you don't know: say, a late fee on
overdue invoices.

1. **Understand before executing.** In Claude Code, from the project folder:
   `/learn LDG-142`, or the ticket's link, or a description. You get a short map
   of the domain, then rounds of questions in which *you* reason and decide.
   The task note and the concept notes are created, with your decisions
   recorded as yours. The task goes from `learning` to `ready`.

   ![The task note in the TUI, with its goal, cases to cover and decisions](img/03-task.png)

2. **Execute.** Before planning, agents read the task note
   (`workbook search LDG-142 --kind task`) and look for existing pieces to
   reuse (`workbook search <term> --kind piece`).

   On a long task you can also learn while it runs: `/learn` with no argument
   at the end of a step (see [When to use what](#when-to-use-what)).
3. **Close.** When the work is done, `/workbook-close` compares it with your
   decisions, lists the choices the AI made on its own and proposes the new
   pieces of code, linked from the book's chapters they belong to when the
   task has some. It writes to the notebook only after your yes.
4. **Review.** In the following days, open `workbook` and press `r`: one
   question for each note due today. A note you know comes back after 1, 3, 7,
   14 and 30 days; at the last interval you are asked whether to mark it
   `solid`.

   ![A review question with its answer revealed](img/06-review-answer.png)

5. **Go deeper.** On a note, press `a`: `/learn <note id>` is copied to your
   clipboard. Paste it into Claude Code and the note grows a «Deep dive»
   section.
6. **Find it again.** Weeks later: `/` in the TUI or `workbook search fee`.
   Select the project in the tree to see its overview: tasks in progress,
   notes to review, pieces to re-check. From another device, an agent queries
   it through the MCP server.

   ```console
   $ workbook search fee --project ledger
   ledger/2026-12-09-late-fee-on-overdue-invoices  Late fee on overdue invoices
       Invoices still unpaid 15 days after their due date get a late fee, shown on the
   ledger/dunning  Dunning
       Dunning is the sequence of reminders a business sends to collect an overdue
   ledger/idempotency-keys  Idempotency keys
       An idempotency key lets the nightly job run twice without charging the late fee
   ledger/grace-period  Grace period
       The grace period is how many days after the due date an invoice can stay
   ```

7. **Keep it tidy.** Every now and then, `workbook doctor`: scattered tags to
   merge, broken links, pieces the code has changed.

## When to use what

`/learn` is one command: it works out what to do from what you give it (a note
ID, a ticket, a plan, an idea, nothing) and, when two readings fit, it asks.
You can put a level word in front (`low`, `medium`, `high`) to force how deep
it goes.

| The situation | What you use | What you get |
|---|---|---|
| A new task in a domain you don't know | `/learn <ticket or link>` | a map, rounds of questions, the task note with your Decisions; then it gets executed |
| An idea to understand, with no task ("what is dunning") | `/learn <the idea>` | concept notes, comprehension questions only |
| A part of the project to understand ("how does the export work") | `/learn high <the area>` | piece notes, with their *why*, and critique questions |
| Work done in this session, and you want to learn what it just did | `/learn`, or `/learn <what about>` to narrow it | a map and questions about the work, notes that are yours; it asks whether to study now or save a draft for later |
| Work an agent already did on its own, which you didn't follow | `/learn <plan or branch> step 1` | the work rebuilt from the commits, one step at a time; a task note with «Progress» and «AI choices» |
| A ✎ note to make yours, or one of your notes to expand | `a` in the TUI → `/learn <note id>` | a first study of the note, or a «Deep dive» section and, if needed, new linked notes; once the rounds hold, the ✎ goes away |
| A task left half done, to pick up again | `/learn <task id>` | the task note read back, its open questions asked again |
| Study a client project as a book: build it | `/learn the book` (the project has none yet) | an index of 6-15 chapters, from the business to the code, written as AI drafts (✎) only after your yes |
| Study the next chapter of the book | `/learn next chapter` (or `/learn <chapter id or title>`) | an explanation, then rounds; when they hold, the chapter is yours |
| Update the book, because the project moved on | `/learn the book` (the project has one) | what changed since each chapter was checked: new chapters, updates, chapters to retire, written only after your yes |
| A task's work is done | `/workbook-close` (the agent starts it too) | a case-by-case check against the Decisions, the AI's choices, new pieces (✎) |
| Consolidate what you learned | `r` in the TUI | one question per note due today; never on ✎ notes |
| Find something, even from your phone | `/` in the TUI, `workbook search`, an agent over MCP | the right notes, with a summary; ✎ notes flagged as not yours yet |

### The book

For a client project, and only when you ask, `/learn the book` builds the
project's book: an ordered index of 6-15 chapters, from why the project exists
to how it works (the business first, then the domain, then the technical
side). It looks at the repos under the project's folder, the docs and the
calls, proposes the index, you edit it, and it writes the chapters after your
yes. They are AI drafts (✎) with their scope and sources: a chapter's
explanation is researched when you study it, so it is fresh and costs nothing
for a chapter you never open. Building the book never marks anything as
studied.

You study it with `/learn next chapter` (or a chapter's id or title): an
explanation, then rounds like any other. When the rounds hold, the chapter is
yours (the ✎ goes away). A chapter says which chapters it builds on, and the
next one is the first draft whose requirements you have studied. Studying a
chapter again is a deep dive.

With a book, `/learn the book` updates it: it compares each chapter with what
changed since it was checked (commits on every repo of the project, pieces
that changed, new docs and calls) and proposes new chapters, updates and
chapters to retire. A studied chapter that gets an update shows «updated since
you studied it» (↻) until you study it again. On a task, the map names the
chapters the task touches and offers to study one first (you can say no).

Chapters are never written by hand. See `workbook book --project <p>` below.
A project's `book/` folder is its book, so `book` (like `tasks`) can't be the
name of a topic.

### Now or later?

After work done in this session or by an agent, `/learn` asks once: study it
now, or save a draft for later? You answer in your own words (unless you
already said it).

- **Now** when the work touched something you need to decide the next steps
  (a data model, the way permissions flow): you learn it while it is fresh, and
  critique questions arrive while you can still change course.
- **Later** when the work has to keep going and you just don't want to lose
  anything: the draft (at most 8 notes) is written after your yes, marked ✎,
  and waits in «To make yours» in the overview. You make the notes yours with
  `a` when you have time. They don't enter review until you have studied them,
  so review stays short.

### Recovering work done autonomously

An agent worked for days on a 10-step plan (a frontend rework, no ticket) and
you followed none of it. From the project folder, even in a new session:

1. `/learn docs/plans/rework.md step 1`. The first time, it asks who decided
   the plan and what your underlying decision is, in your own words: only that
   goes into «Decisions». The plan, if the AI wrote it, goes into «AI choices».
2. The task note is created with a `branch` field instead of a ticket: agents
   on the following steps and `/workbook-close` find it from there.
3. For each step, choose now or later. Pieces describe the code as it is
   today, not as it was at the end of the step.
4. Run it again without a step, `/learn docs/plans/rework.md`, and it resumes
   from the first step not yet recovered. «Progress» in the task note tells you
   where you are.
5. From the current step on, at the end of each step: `/learn`.

### What stays yours and what doesn't

- **Decisions** (in the task note): only what you said in a round. Agents
  follow them as rules.
- **AI choices** (in the task note): what the plan or the execution decided on
  their own. Context, never rules; they become Decisions only if you confirm
  them in a round.
- **✎ `origin: ai`** (on concepts, pieces and chapters): written by the AI,
  not studied yet. It becomes yours when you study it with `/learn <note id>`
  (a chapter with `/learn <chapter id>` or `/learn next chapter`).

## The notebook

```text
~/workbook/
├── projects.toml              # which code folder belongs to which project
├── ledger/                    # a project
│   ├── book/                  # the project's book: its chapters
│   │   ├── why-ledger-exists.md
│   │   └── how-invoicing-works.md
│   ├── billing/               # a topic
│   │   ├── dunning.md         # concept
│   │   └── money-rounding.md  # piece of code
│   └── tasks/
│       └── 2026-12-09-late-fee-on-overdue-invoices.md   # task
└── general/                   # things that hold for every project
```

Per-machine settings (each project's code folder, the sync state) live outside
the notebook: in `~/.config/workbook/` (or `$XDG_CONFIG_HOME/workbook/`), and
in `%APPDATA%\workbook\` on Windows.

Every note has a YAML header (`title`, `kind`, `tags`, `links`, …) and an ID
`<project>/<file-name>`, for example `ledger/dunning`.

![A concept note in the TUI, with its tags, links and sections](img/02-concept.png)

A chapter lives in the project's `book/` folder (`~/workbook/ledger/book/`), which is not a topic. The
header says its place in the index (`order`), the chapters it builds on
(`requires`) and what you can do by the end (`goal`).

A concept, piece or chapter with `origin: ai` was written by the AI and you haven't
studied it yet in a round of `/learn`: in the TUI it has ✎ and it doesn't enter
review until it becomes yours. A draft concept or piece sits in «To make yours»
in the overview; draft chapters are counted in the overview's «Book» line
instead, so a fresh book doesn't flood that list. A chapter whose header is
missing or broken counts as a draft too. A task
without a ticket has the `branch` field and is found by it.

## CLI

Every command accepts `--json`, which agents always use. The text of `new` and
`append` comes from stdin, usually with an `<<'EOF'` heredoc.

| Command | What it does |
|---|---|
| `workbook` | opens the TUI |
| `workbook help` | the full guide, with examples |
| `workbook setup [--check] [--yes]` | sets up Claude Code: the skills, the permission, the «Workbook» section of `CLAUDE.md`; shows what would change and asks first; a skill folder or a «Workbook» section it didn't write stays as it is, and so does a `settings.json` it can't read |
| `workbook update [--yes]` | installs the latest version, then runs `setup` again |
| `workbook project [--set <slug>]` | the project of the folder you are in; `--set` links the folder to a project |
| `workbook search <text> [--project p] [--kind k]` | searches words (similar forms too), tags, files and topic; each result has a summary. `--kind` is `concept`, `task`, `piece` or `chapter` (`--kind chapter` searches the book); a chapter found carries its number in the book |
| `workbook book --project <p> [--json]` | the project's book: its chapters in reading order with their state, and the next one to study; a project with no book prints one line |
| `workbook show <id>` | prints a note |
| `workbook topics --project p` | a project's topics |
| `workbook tags --project p` | a project's tags, with how many notes each |
| `workbook tags --project p --merge <old> <new>` | replaces a tag in every note (header only) |
| `workbook new <kind> --project p --title "…" [--topic t] [--meta k=v]` | creates a note; the body comes from stdin |
| `workbook append <id> [--heading "…" \| --section "…"]` | appends text at the end of the note or of one of its sections |
| `workbook set <id> field=value …` | changes header fields; the body stays identical |
| `workbook check <id>` | is a piece still the same as the code? Compares files and commit with the main branch |
| `workbook review [--project p]` | the questions to review today (you review in the TUI with `r`) |
| `workbook doctor [--project p]` | the notebook's health: broken headers, tags used once, broken links, changed pieces, book problems (a chapter with no header, no valid order or the same order as another, a `requires` that points at a retired chapter, at a note that is not a chapter or at another project's chapter, chapters that require each other), sync, notes not migrated yet |
| `workbook migrate [--dry-run] [--yes]` | moves notes written by workbook 0.4 (Italian structure) to the English one, once |
| `workbook sync [--init <repo> \| --status]` | syncs with the remote repo (see [Sync](sync.md#sync-across-computers)) |
| `workbook serve --token-file f [--allowed-host h]` | read-only MCP server over the notebook |

```console
$ workbook review --project ledger
1. Which field decides the next dunning step?  (ledger/dunning)
2. What is «Invoice status badge»?  (ledger/invoice-status-badge)
3. Why half to even and not half up?  (ledger/money-rounding)
Review in the TUI: workbook, then r.

$ workbook check ledger/money-rounding
ledger/money-rounding: unchanged
  . (main): unchanged — same in 59564c0 and main

$ workbook book --project ledger
ledger · book: 2 of 3 studied
  1. Why Ledger exists  studied · checked 2026-12-02
  2. How invoicing works today  updated since you studied it · checked 2026-12-09
  3. Dunning and late fees  AI draft ✎ · checked 2026-12-02
next: 3. Dunning and late fees (ledger/dunning-and-late-fees)
```

## TUI

Run `workbook`. Select a project in the tree to see its overview:
tasks in progress and ready, notes to review, notes to make yours, and whether
each piece still matches the code. When the project has a book, the overview
starts with «Book: x of y studied», the next chapter and the chapters updated
since you studied them.

![The project overview: tasks, notes to review, AI notes to make yours, pieces checked against the code](img/01-overview.png)

The bottom line always tells you where you are (`TREE`, `READING`, `NORMAL`,
`INSERT`) and, on the right, the sync state. Bookmarked notes are also listed
under «★ Bookmarks» at the top of the tree.

| Key | What it does |
|---|---|
| `Enter` | opens the note (or the overview, on a project) |
| `j` `k` · `Space` `b` · `g` `G` | scrolls the note · by a page · to the start and the end |
| `Esc` | back to the tree |
| `i` | edits the note inside workbook with vim keys: `:w`, `:q`, `:wq`, `:q!` |
| `e` | opens it in your editor (`$VISUAL` / `$EDITOR`) |
| `/` | search |
| `t` | filters the tree by tag |
| `o` | opens a linked note, including the ones that cite this one |
| `r` | review |
| `a` | copies `/learn <note id>` to the clipboard |
| `b` · `n` | bookmark · new note (on the book or a chapter it tells you chapters are written by `/learn`) |
| `?` · `q` | guide · quit |

Colours: pieces in blue, tasks in progress in yellow and ready ones in green,
concepts still `base` dimmed; ✎ on AI-written notes to make yours.

The book is the first entry under its project, `book (studied/total)`, with
the chapters in reading order: `1. Title`, ✎ while it is an AI draft, ✓ once
you studied it, ↻ when it was updated since you studied it. A retired chapter
shows `Title (retired)`, dimmed. `a` on a chapter copies `/learn <chapter id>`.

![A chapter in the TUI, updated since it was studied](img/07-chapter.png)

![Searching the notebook from the TUI](img/04-search.png)
