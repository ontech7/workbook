# Learning while doing: this session's work, and recover

`/learn` normally runs **before** a task. These two modes run **during** or
**after** the work, for the user who learns by doing: a long task (a frontend
rework in ten steps) is the excuse to learn the platform, one part at a time,
while it is touched. Step 1 of `SKILL.md` chooses them from the argument:

- **This session's work**: `/learn` with no argument after the session did
  work, or with an argument that names part of it (its ticket or branch, a
  component it touched, an analysis it produced).
- **Recover**: `/learn <plan or branch> [step N | steps N-M]`, for work
  already done, maybe days ago and in autonomy, rebuilt from the plan and the
  commits. It works in a new session too.

Every hard rule of `SKILL.md` still holds: never execute (the work resumes
only after this skill ends), git read-only, write only with the CLI, never a
decision for the user, no credentials. In this file «step» also means
«phase», and the user may say it in their own language (`passo N`, `fase N`).

## Two moments

Once you know what work to study (the session's work, or the step being
recovered), ask the user in one line, in their language: «study it now, or
save a draft for later?», unless their words already say it («save the
caching analysis for later»). They answer in their own words; never ask them
for a keyword. Their answer picks one of the two moments below.

**Now**: the user learns now.

1. Choose the level (`references/levels.md`) on what the step touched, not on
   the whole task.
2. The map (`references/explaining.md`, same order), only of what was touched.
3. Rounds (`references/rounds.md`): comprehension, and critique of the choices
   the work made («step 3 chose X for these reasons: do they hold?»).
   Decision questions only about work still to come.
4. Write as `SKILL.md` step 5 does, right away, **without** `origin`: the user
   went through the rounds. Pieces follow the commit rule below.
5. Each note with `origin: ai` the rounds went through, where the user's
   answers held, is now theirs (never a chapter: only the rounds of «Study a
   chapter» in `book.md` make it the user's):

   ```bash
   workbook set <id> "origin=" --json
   ```

6. End by telling the user, in their language, that the work can resume, and
   stop. No code is touched.

**Later**: the work does not stop; the notes wait for the user.

1. No rounds. Show a **draft**: at most **8** notes, the most central ones,
   one line each (kind, title, what it says). If more are worth it, name them
   in one line; they go in the task's «Progress», not in notes.
2. Write **only on the user's yes**, also partial («not number 3»). This is
   one of the exceptions to `SKILL.md` step 5's «write right away» (the other is
   the chapters of a book, `book.md`): the user never saw the content in a round.
3. Every note gets `--meta "origin=ai"`:

   ```bash
   workbook new piece --project atlas --topic frontend --title "Page router" --slug page-router --meta "origin=ai" --meta "files=src/router.tsx" --meta "commits=frontend@<hash of HEAD>" --meta "used_in=<task id>" --json <<'EOF'
   ## What it does
   …
   ## Where it lives
   …
   ## Why it is built this way
   … (AI choice)
   ## Where it comes from
   Frontend rework, step 3 [commit: frontend@<hash>].
   ## Limits
   …
   ## Sources
   - AI session of 2026-12-04
   - …
   EOF
   ```

   - Only sections with real content; never a placeholder.
   - «Sources» starts with `AI session of <YYYY-MM-DD>`.
   - Anything not verified against code or docs is marked `[deduction]`.
   - A reason the AI chose alone is marked «(AI choice)».
   - Never «Questions and answers»: those are the user's.
4. A concept saved from a discussion (an analysis born in the session) is the
   same: `workbook new concept … --meta "origin=ai"`, with «Summary», «In the
   project» and «Sources».

The user makes these notes theirs later with `/learn <note id>` (the TUI's
`a` key copies it; see «Deepening a note» in `SKILL.md`).

**Commits of a piece, in both moments and both modes**: the code may exist only
on the work branch, so a piece records
`commits=<repo>@<HEAD of the work branch>`, not the main branch's commit of
`references/pieces.md`: `git -C <repo> rev-parse --short HEAD` for this
session's work; when recovering a branch, `git -C <repo> rev-parse --short <branch>`
(the branch given, which may not be checked out). `workbook check` reads
it `not_merged` until the merge, then `unchanged`.

## This session's work

- **Source**: what this session did, plus the diff from a starting point, for
  every repo with changes:
  - the most recent commit among the lines of the task's «Progress» (of
    either mode), if the task note has them;
  - otherwise `git -C <repo> merge-base HEAD <main branch>`, the main branch
    being the first of `staging`, `develop`, `main`, `master` that exists
    locally (as in `workbook-close`);
  - plus what is not committed yet (`git -C <repo> status --short`).
- It covers **only the current step**: never older steps. Those are
  recovered (`/learn <plan or branch> step N`).
- An argument that names part of the work narrows it («the analysis of the
  caching options», «the router»): only that part. The work's ticket or
  branch narrows it to the work on that task.
- With a task note: every new note gets `used_in=<task id>`, the task gets
  `concepts+=`/`pieces+=`, and a line goes to «Progress» (below). When the
  project has a book, read it too (`workbook book --project <p> --json`, as
  `SKILL.md` step 2 does) and link the chapters the work touches as
  `SKILL.md` step 5 does (`chapters+=` on the task, `used_in+=` on each
  chapter).
- Without a task note: for a single analysis that is fine; for a step of a
  long task, propose in one line to create it (see «The task note»).

## Recover: work already done

Works from the project folder, in a new session too: it does not need the
memory of the session that did the work.

### Find the steps and their commits

1. Read the plan: the steps and what each had to do.
2. For each step find its commits, in every repo (submodules included), in
   this order:
   - the plan itself (hashes, dated checkboxes);
   - commit messages (`passo N`, `fase N`, `step N`, `phase N`):
     `git -C <repo> log --oneline <main branch>..<branch>`, where `<branch>`
     is the branch given (from a plan, the branch of the work);
   - dates (the plan's or the commits').
3. A step that cannot be tied to precise commits: say so and ask the user for
   a commit range (a fact they may know). No range → work on the whole
   branch's diff **by area** (folders) instead of by step, and say so in
   «Progress».

### One step at a time

- In order; `steps N-M` does several in a row. Without a step: start from
  the first step that has no `recover` line in «Progress» and whose commits
  are not inside a `session` line.
- For each step, ask now or later, as above; the user's answer may cover the
  next steps too («later for all of them», in their words). Later keeps the
  cap of 8 notes per step.
- Before each step, search the workbook for notes that already exist (step 2
  of `SKILL.md`, concepts and pieces): reuse them, never a second one. A note
  with `origin: ai` is explained as new. When the project has a book, read
  it too (`workbook book --project <p> --json`): the chapters the step
  touches are linked as `SKILL.md` step 5 does.
- **Pieces describe today's code**, not the code at the end of the step: the
  point is to learn the platform as it is. The step only decides *which*
  pieces to study. If a later step changed one, say so in «Where it comes
  from».
  `commits=<repo>@<HEAD of the work branch>` (`git -C <repo> rev-parse --short <branch>`):
  `workbook check` reads it `not_merged` until the merge. A branch that is not
  checked out is read with `git -C <repo> show <branch>:<path>`, never from
  the files on disk and never by checking it out. A piece whose code no
  longer exists is not written: name it in «Progress».
- After each step, its line in «Progress». The user can stop at any step
  and resume later.

## The task note

**One note per task.** The branch is `git rev-parse --abbrev-ref HEAD` in the
repo of the work (or the branch given to recover). A ticket comes from the
context or from the branch name (`feat/LDG-3408` → `LDG-3408`); a plan path is
not a ticket. Look for the note by ticket, then, without a ticket, by branch:

```bash
workbook search "<ticket>" --project <p> --kind task --json
workbook search "<branch>" --project <p> --kind task --json
```

Keep only a result whose `ticket`, or `branch`, equals it exactly. Branch
names repeat across projects: always pass `--project`. Found → use it.
Not found → create it once, but first ask, as one decision round:

```text
❓ 1 — Who decided the plan
The plan in <N> steps: did you decide it, or did the AI write it and you approved it?

❓ 2 — The underlying decision
In your own words: what did you decide to do, and why?
```

Then:

```bash
workbook new task --project atlas --title "Frontend rework" --slug frontend-rework --meta "branch=feat/frontend-rework" --meta "source=docs/plans/rework.md" --json <<'EOF'
## Goal
<from answer 2, in the user's words>
## What it touches
…
## Decisions
- <answer 2, the user's words> (<YYYY-MM-DD>)
## Sources
- <plan path>
EOF
```

- `status: learning` while the recovery goes on.
- **«Decisions»** gets only what the user said. If the plan was **not**
  decided by the user, its choices (how it is split, what it rewrites and
  what it keeps, libraries, structure) go to «AI choices», each marked
  `(AI choice, plan)`. A study document written before the work (a
  spec, notes of a session) is a source: its choices enter «Decisions» only
  when the user confirms them in a round.
- **«AI choices»**: the choices made in autonomy during the steps, each
  `(AI choice, step N)`. Never in «Decisions». When the user keeps one
  in a critique question, «Decisions» gets the line
  `- «X» (AI choice of step N), kept — round M`.
- **«Progress»**: one line per step, saying which mode wrote it (`recover`,
  or `session` for this session's work) and which moment (`now` or `later`):

  ```text
  - recover step 3 — <what it did> — <repo>@<from>..<to>, <other repo>@<from>..<to> — now — notes: <id>, <id>
  - session 2026-12-04, step 10 — <what it did> — <repo>@<from>..<to> — later — notes: <id>
  ```

  «Progress» lines written before 0.5 keep their Italian words for good (`workbook migrate` doesn't change them): `recupera` is `recover`, `qui` is `session`, `adesso` is `now`, `dopo` is `later`, `passo N` is `step N`, and their dates are `dd/mm/yyyy`, day first. # LEGACY-TEXT: keep

Both sections only with append:

```bash
workbook append <task id> --section "Progress" --json <<'EOF'
- recover step 1 — … — frontend@a1b2c3d..e4f5a6b — later — notes: atlas/page-router
EOF
workbook append <task id> --section "AI choices" --json <<'EOF'
- The plan splits the rework into 10 steps, from the layout to the pages (AI choice, plan)
EOF
workbook set <task id> "pieces+=<piece id>" --json
```

Agents executing the next steps read this note as usual: «Decisions» are the
user's and win; «AI choices» are context, never rules.

## Close

When the user says the recovery is enough, ask the user, in their language,
whether you can close. Only on a yes:

```bash
workbook set <task id> "status=ready" --json
```

Then hand over as step 8 of `SKILL.md`: the notes written (IDs), how many are
`origin: ai` («to make yours»), and the open questions.
