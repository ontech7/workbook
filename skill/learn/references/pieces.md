# Pieces

A **piece** (`kind: piece`) is a thing in this project's code that another
task can **reuse** or must **respect**. `/learn` and `/workbook-close` both
read this file.

## What a piece is, and what it is not

A piece is:

- a component, a hook, a helper, an endpoint, a schema or a table, a job, a
  recurring way of doing something («how a filter is added to the invoice
  search»);
- an architecture choice: «one Qdrant collection for all the
  organizations», «the API is a modular monolith».

**Not a piece**: a function used in one place only with no choice behind it,
a configuration file, a test, a migration. Writing those would fill the
workbook with noise until the user stops reading it.

**Concept or piece.** A concept is an idea (of the domain or of a technology)
explained for the project: a credit note, Sequelize's `defaultScope`. A piece
is a thing in this project's code, with files. The v1 notes that look like
pieces (for example `ledger/synonym-search`, `ledger/export-panel`,
`ledger/line-item-catalog`) **stay concepts**: never migrate them. If the
piece is needed, write a new note with another slug and `links` to the
concept.

## Where it lives

Like a concept: `<project>/<topic>/<slug>.md`, in the same topic folders.
The ID is `<project>/<slug>`, unique in the project across concepts, pieces
and tasks. `new` says the ID already exists → read that note: if it is a
piece, use it; if it is a concept (`kind: concept`), it stays a concept —
choose another slug and link it with `--meta "links=<concept id>"`.

## The header

| Field | How to write it |
|---|---|
| `files` | paths from the project's **main root**: the `root` of `workbook project --json` (in a monorepo with submodules, the monorepo, so `services/<repo>/…`). Write them like that even when the session works in a worktree (`.worktrees/LDG-n/<svc>` or outside the monorepo). |
| `commits` | one `<repo>@<short hash>` per git repo that holds the files; `<repo>` is the repo's path from the root, `.` for the root itself. In a monorepo with submodules it is the **submodule's** commit, not the monorepo's. One `--meta "commits+=<repo>@<hash>"` per repo. |
| `checked` | today, the day the note was compared with the code. `new piece` sets it. |
| `tickets` | where the piece was born or changed, when a source says so. |
| `aliases` | the symbol names too (components, functions, tables), so `workbook search YearRangeSelect --kind piece` finds the piece. |
| `used_in` | the task notes that touch it. |
| `understanding` | `base` when written; `solid` only on the user's yes at the close. |

`/learn` records the commit of the repo's **main branch**: the first of
`staging`, `develop`, `main`, `master` that exists locally. Read it without
changing anything:

```bash
git -C <root>/<repo> rev-parse --verify --quiet --short refs/heads/<branch>
```

Everything that moves when the code moves (`files`, `commits`, `checked`) is
in the header, which `set` can change. The body is append-only and would pile
up stale paths.

## The body

`## What it does` · `## Where it lives` (files, symbols, where it is used
today) · `## Why it is built this way` (choices, discarded alternatives,
constraints, each with its source) · `## Where it comes from` (ticket, who,
when) · `## Limits` · `## Where it could be reused` ·
`## Questions and answers` · `## Sources`.

- **Why it is built this way**: every reason has a source. A reason no source
  states is never guessed: it becomes a question for colleagues
  (`Questions for colleagues` of the task, or the piece's
  `Questions and answers` in a session without a task).
- **Where it comes from** says who made the piece only when a source says so:
  the commit (author and date), the PR, the spec. Git does not tell the user's
  work from the AI's that writes their commits: «written in an AI session»
  only when a source says so. Otherwise: «unknown».
- **Where it could be reused** is **left out of the body** when the note is
  born, also when `/workbook-close` writes it: the user's yes to a write is
  not their answer about reuse. It is written only after the user answered a
  reuse question in `/learn`: first their answer, then, if any, the AI's view
  marked «(AI proposal)». Execution agents read pieces before building, and
  must never mistake an AI idea for an accepted path.

## Is a piece still true? `workbook check`

Before using a piece already in the workbook, compare it with the code. Run
it from the project folder (a worktree is fine): it exits with 1 for a piece
of another project, so search with `--project <p>`.

```bash
workbook check <piece id> --json
```

It compares the recorded commit with each repo's local main branch, never
with what is checked out, and answers `status` for the piece (the worst of its
repos) and, per repo, `branch`, `commit`, `head` (the main branch's short
hash), `files`, `detail`.

| `status` | Meaning | What to do |
|---|---|---|
| `unchanged` | same content on the main branch (also after a squash merge) | use the note as it is; do not research its reasons again |
| `not_merged` | the recorded commit is work not yet on the main branch: new files, or edits the main branch has not received since the work forked from it | use the note, and say so in one line; do not refresh it |
| `changed` | the files differ on the main branch, or are gone | re-read it (the «Choices» sub-agent, `sources.md`), then refresh it (below) |
| `maybe_changed` | the recorded commit no longer exists and the main branch has commits on the files since `checked` | as `changed` |
| `unknown` | it cannot tell (no main branch, no commit recorded, not a repo, a file that sits in a submodule recorded under the outer repo) | as `maybe_changed`, report the `detail` in one line, and repair `commits` as the `detail` says (below) |

**Refresh after a re-read.** Add a dated section only if what the note says
changed (what it does, where it is, why, limits), with the source:

```bash
workbook append <piece id> --heading "Update" --json <<'EOF'
<what changed, with the source>
EOF
```

Always, also on a false alarm, move the header to the main branch: `files`
as they are now, `commits` with every repo's `head` (a `=` that lists every
repo, never `+=`: the old hash must go), `checked` today.

```bash
workbook set <piece id> "files=<file 1>,<file 2>" "commits=<repo>@<head>,<other repo>@<head>" "checked=<today, YYYY-MM-DD>" --json
```

A false alarm (a squash merge, a commit that touched the file for something
else) thus leaves no noise in the body.

**After `unknown`, never copy `head`**: it is null when no commit was recorded,
and for a file inside a submodule it is the outer repo's hash, so the piece
would read `unknown` forever. Repair `commits` as the `detail` says: the right
`<repo>` (for a file in `services/a/…` of a monorepo with submodules,
`services/a`, the submodule) and that repo's main-branch hash from the
`rev-parse` command above, then run `workbook check` again.
