---
name: workbook-close
description: "Use once per task, in the main session, when the work of a task is done and you are about to say so (for example right before opening the PR): checks the work against the task's note in the user's `workbook`, lists the choices the AI made on its own, proposes the new code pieces to record, and writes them to the workbook only after the user's yes. Never inside a sub-agent, never at each step of a plan."
argument-hint: "[note id]"
---

# /workbook-close: check the work against the note, record what now exists

`/learn` made the user understand a task and recorded their decisions in the
workbook (`~/workbook/`). Then an agent executed it. Nobody checks that the
work covers the note's «Cases to cover» and respects its «Decisions», and the
choices the AI took alone stay invisible. This skill closes the loop: it
reports, case by case, what is covered and with which proof, what the AI chose
on its own, and which pieces of code the work created or changed. It writes to
the workbook only on the user's yes.

The text after `/workbook-close` (ARGUMENTS) is an optional note ID. In the
commands below, replace every `<…>` placeholder with the real value.

Talk to the user, and write note content, in the language the user writes in.
The structure stays English whatever that language is: section names and
headings, the markers (`(AI choice)`, `(round 3)`, `to decide`, …), the source
tags (`[note: …]`, `[code: …]`, …) and ISO dates (`YYYY-MM-DD`). The example
message below is in English: render it in the user's language.

Until 0.6, a note `workbook migrate` has not converted yet may still have
Italian headings: read them as their English equivalents. For example
`Casi da coprire` is `Cases to cover`, `Decisioni` is `Decisions`,
`Scelte dell'AI` is `AI choices`, `Avanzamento` is `Progress`. # COMPAT(0.6): remove

Text written before 0.5 keeps its Italian markers for good (`workbook migrate`
changes only headings and Q&A prefixes): read them as their English
equivalents. `(giro 3)` is `(round 3)`, «da decidere» is «to decide»,
`(scelta dell'AI)` is `(AI choice)`, `[nota: …, giro n]` is
`[note: …, round n]`, and dates in old text are `dd/mm/yyyy`, day first. # LEGACY-TEXT: keep

## Hard rules

- **Nothing is written without the user's yes.** Before the yes, only reads.
- **Only the commands this skill shows** (`workbook help` lists them all), and
  for writing only the ones in «On a yes».
- **Never touch `Decisions`, never tick a checkbox.** The AI's choices go into
  the «Verification» section, each marked «(AI choice)», never among the
  user's decisions.
- **No code fixes inside this skill.** It is a report: whether to fix, and
  when, is the user's call, after the skill ends.
- **Git is read-only:** `rev-parse`, `diff`, `log`, `show`, `status`,
  `merge-base`, `cat-file`. Never `git fetch`, `pull`, `checkout`, `switch`,
  `stash`, `worktree add`, `commit` or `push`.
- **No credentials, production data or personal data** in the note. Never open
  credential files (`CREDENTIALS.md`, `CREDENZIALI.md`, `.env*`, keys).
- **Quote every `--meta` value and every `set` assignment.**
- **Only in the main session.** In a sub-agent, or in a session where nobody
  can answer (a scheduled run, no user): print the message only, write
  nothing, and do not ask.
- **Once per task**, when the task's work is done: never after each step of a
  plan.

## 1. Preflight

```bash
workbook --version
workbook project --json
```

- `workbook` not found → one line telling the user, in their language, that the `workbook` CLI is missing and so there is no check in the workbook, and stop.
- `project` null (the folder is not mapped) → one line telling the user, in their language, that this project is not in the workbook and so there is no check, and stop. Never run `--set` here.
- Keep `project` and `root` (the main root: `files` are written from there).

## 2. The note

- The ID the user gave, if any: `workbook show <id> --json`.
- Otherwise the ticket: from the branch name (`feat/LDG-3408` → `LDG-3408`) or
  from the conversation. Then `workbook search "<ticket>" --project <p> --kind task --json`
  and keep only a result whose `ticket` equals it exactly; read it with
  `workbook show <task id> --json`.
- No ticket (work tracked only by its branch): `workbook search "<branch>" --project <p> --kind task --json`
  with the current branch (`git rev-parse --abbrev-ref HEAD`), and keep only a
  result whose `branch` equals it.
- No note → skip the verification (step 4) and go to the pieces (step 5).

A note still `status: learning` can be verified too: say in the message that
the note is incomplete; cases still «to decide» without a decision end up
among the AI's choices or the uncovered ones.

## 3. The work done

In the copy where the session worked (the main checkout with its submodules,
or the ticket's worktrees), for every repo with changes:

- the diff from the branch the work started from, plus what is not committed
  yet (`git -C <repo> diff --stat <start>...HEAD`, `git -C <repo> status --short`);
- the start branch is the one the session knows; if it does not,
  `git -C <repo> merge-base HEAD <main branch>`, where the main branch is the
  first of `staging`, `develop`, `main`, `master` that exists locally
  (`git -C <repo> rev-parse --verify --quiet refs/heads/<branch>`).

Paths in a worktree are translated to the main checkout's paths before they
go into `files` (`.worktrees/LDG-n/ledger-web/src/a.tsx` →
`services/ledger-web/src/a.tsx`).

## 4. The verification (only with a note)

Re-read the note's `Cases to cover` and `Decisions`, and check each one
against **the code**, never against what the session remembers doing.

- **Read every case together with `Decisions`.** Notes are append-only: a case
  written «to decide» in round 0 may have been decided in round 3 (check it
  against that decision), or taken out of the ticket by a decision (➖, with
  the round).
- Each case gets one mark:
  - ✅ covered: **only with a proof**, a `file:line` that implements it or a
    test run in this session, named. No proof → ⚪;
  - ❌ not covered;
  - ⚪ not verified;
  - ➖ out of the ticket.
- Each decision: ✅ respected (where) or ❌ not respected (where and how).
- **The AI's choices**: every point where the execution decided something the
  note left «to decide» or did not say, and that changes what the user sees
  or how the data behaves. Choices already in the note's «AI choices»
  section (written by `/learn` on the session's work or a recovered step) are cited, not
  written again.

## 5. The pieces

Read `<base>/../learn/references/pieces.md`, where `<base>` is this skill's
base directory: it says what is a piece and what is not, its fields, and how
to read `workbook check`.

- **New pieces** the work created (only what `pieces.md` calls a piece). Their
  `commits` are the work branch's commit for each repo (`git -C <repo>
  rev-parse --short HEAD`): before the merge the code is only there. If their
  files have uncommitted changes, say so in the message: the recorded commit
  does not contain them.
- **Pieces already in the workbook** that the work changed in a way that
  matters (pieces that `/learn` wrote during the work
  are among them: update them, never a second note; leave their `origin` as
  it is): the task's `meta.pieces`, plus those found with
  `workbook search "<file or symbol>" --kind piece --project <p> --json` on the
  changed files and symbols. A piece is changed by the work when the diff of
  step 3 touches its `files` and changes what its note says (what it does,
  where it is, why, limits). Run `workbook check <piece id> --json` on each,
  too: a piece that the main branch changed meanwhile is reported as well.
- **The task's chapters**: when the task note has `chapters`, read each one's
  `Scope` with `workbook show <chapter id> --json`. Each new piece that falls
  inside a chapter's `Scope` is proposed in the message as linked from that
  chapter, and linked on the yes (step 7).
- No piece → one line in the message.

## 6. The message

Then the question. It blocks nothing: whether to fix first is the user's call.

```text
**Verification** of `ledger/2026-12-03-ldg-3408-export-feedback` (note: ready)

Cases to cover
✅ The export opens on «Parameters» — export-manager.tsx:56; test export-manager.test.tsx (run)
❌ Lists saved before this work, without years — decided «Last year» (round 8), no change found
⚪ Dark theme — not tried, no test
➖ «Late fees» as a line item — out of the ticket (round 5)

Decisions
✅ «Lists is the second tab» (round 2) — export-manager.tsx:79
❌ «Without year-dependent columns the selector is not shown» (round 6) — export-params.tsx:150 always shows it

Choices made by the AI (the note did not say)
- The year selector sits in the bar above the table (case «New position of the year selector», to decide)

Pieces
1. new — «Year scope selector» (`components/year-scope-select.tsx`): picks the years for the export only; linked from chapter `ledger/how-exports-work`
2. changed — `ledger/match-synonym`: now also searches the filters

Shall I write the verification into the note (status done) and pieces 1–2 into the workbook?
```

The user may answer in parts («the verification yes, piece 2 no»): write only
the parts they said yes to. With ❌ cases they choose: write the verification
as it is (`done`, with the ❌ listed), or write nothing, fix, and run
`/workbook-close` again. A second verification after the fixes is a second
dated section; the note stays `done`.

Without a note the message has only the pieces and the question about them.

## 7. On a yes

Only these commands; nothing else touches the task note.

The verification, then the status:

```bash
workbook append <task id> --heading "Verification" --json <<'EOF'
<cases with outcome and proof, decisions, the AI's choices marked «(AI choice)», branch and PR>
EOF
workbook set <task id> "status=done" --json
```

Each new piece, then its link from the task. A new piece carries
`--meta "origin=ai"`: it describes code the AI wrote and the user never studied
in a round; it shows as «to make yours» until `/learn <piece id>` makes it
theirs. The body never has the «Where it could be reused» section: the user's
yes to this write is not their answer about reuse, and reuse ideas stay in the
message only.

```bash
workbook new piece --project <p> --topic <topic> --title "<title>" --slug <slug> --meta "origin=ai" --meta "files=<…>" --meta "commits=<repo>@<hash>" --meta "checked=<today>" --meta "tickets=<ticket>" --meta "aliases=<symbols>" --meta "used_in=<task id>" --json <<'EOF'
## What it does
…
## Where it lives
…
## Why it is built this way
…
## Where it comes from
AI session with the user, <YYYY-MM-DD>, <ticket>.
## Limits
…
## Sources
- …
EOF
workbook set <task id> "pieces+=<piece id>" --json
```

When the task has `chapters`, each new piece just written that falls inside a
chapter's `Scope` (step 5) is linked from that chapter; a piece the user said
no to is never linked:

```bash
workbook set <chapter id> "links+=<piece id>" --json
```

`new` says the ID already exists → read that note. A piece: treat it as a
changed piece. A concept (`kind: concept`, e.g. a v1 note that looks like a
piece): it stays a concept, never `set` `files` or `commits` on it; choose
another slug and add `--meta "links=<concept id>"` to `new piece`.

«Why it is built this way» in a piece written here: a reason the task note
states cites it, `[note: <task id>, round <n>]`; a reason the AI chose alone
during the execution is marked «(AI choice)» in the piece too, so a later
`/learn` never reads it as the team's. A piece in more than one repo gets one
`commits` value per repo, comma separated
(`"commits=<repo>@<hash>,<other repo>@<hash>"`).

Each changed piece: a dated section only for what changed in what the note
says, with the source; then the header. Before the merge, `commits` gets the
work branch's commit for each repo, like a new piece: `workbook check` will
read it as `not_merged` until the merge, then `unchanged`.

```bash
workbook append <piece id> --heading "Update" --json <<'EOF'
<what changed, with the source>
EOF
workbook set <piece id> "files=<…>" "commits=<repo>@<hash of the work branch>" "checked=<today>" "used_in+=<task id>" --json
```

Use `<topic>` from `workbook topics --project <p> --json` when one fits. Reads
allowed besides: `workbook --version`, `project`, `search`, `show`, `topics`,
`check`.

End with one line, in the user's language: what was written (IDs), or that
nothing was written.
