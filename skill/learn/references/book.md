# The book

A project's **book** is an ordered index of the project, from *why it exists*
to *how it works*, that the user studies one chapter at a time. Each chapter
is a note (`kind: chapter`) in `<project>/book/`, with its place in the index
(`order`), the chapters it builds on (`requires`), one line «by the end you
can …» (`goal`), and the date its content was last compared with its sources
(`checked`). Its sections: `Scope` (what it covers and what it leaves to the
other chapters), `Explanation`, `In the project`, `Questions and answers`,
`Open questions`, `Questions for colleagues`, `Sources`.

A book is for a client project, and only when the user asks for it: `/learn`
never builds one on its own initiative.

Read the index first, every time:

```bash
workbook book --project <p> --json
```

It returns `chapters` in reading order, each with `id`, `title`, `number`,
`state`, `goal`, `requires`, `waiting_on` (the required chapters not studied
yet), `superseded_by`, `checked`, `in_cycle`, and `next`, the ID of the next
chapter to study (or null). Never recompute them. The states:

| `state` | Meaning |
|---|---|
| `ai_draft` | written by the AI (`origin: ai`), not studied yet |
| `studied` | the user's rounds on it held (`origin` cleared) |
| `solid` | studied, and the user said it is solid |
| `changed` | studied, then updated since (`changed_since_studied: true`) |
| `retired` | no longer applies (`retired`); out of the counts, never next |

A chapter is born a draft, and **building or updating the book never marks a
chapter studied**: only the rounds of «Study a chapter» do.

The title and the content of a chapter are in the user's language; the
structure (section names, fields) stays English. The examples below are in
English.

## Build

When the user asks for the project's book and `chapters` is empty. A build
has no rounds: it writes drafts, after the user's yes on the index.

A book needs a project folder: for the `general` project, or when
`workbook project --json` gives no `root`, say so in one line and stop.

1. **Gather facts** about the whole project with the fact-finders of
   `SKILL.md` step 2, briefed as `sources.md` says, launched in one message:
   **read-only**, never credential files, git only to read, on every repo
   under the project's root (the `root` of `workbook project --json`, which
   may hold several repos), not just the current one; web searches carry only
   the sector's generic terms, never the client's name («invoice approval
   software for small businesses», never the client or the product). They return
   conclusions with sources, at most about 40 lines each:
   - **Code** (`Explore`): the main areas, roles, data, flows, devices,
     integrations and architecture choices, with `path:line`.
   - **Project** (`general-purpose`): the docs, Notion, Colloqua: why the
     project exists, the problem, how the work is done today, the decisions
     taken.
   - **Domain** (`general-purpose`): the sector and its market, generic terms
     only.

   Meanwhile, search the workbook for the concepts and pieces the project
   already has (`workbook search "<term>" --project <p> --json`): a chapter
   links them, it never explains them again.
2. **Propose the index** in the terminal, and aim at 6–15 chapters: more is
   a wiki, not a book, so merge, and let the detail live inside the chapters
   and in linked concept and piece notes. Order them: business chapters first
   (why it exists, the problem, how it is done today, the market), then the
   domain (roles, entities, flows), then the technical side (devices,
   integrations, architecture). For each chapter: its number, title, goal, the chapters it
   requires and its main sources.

   ```text
   The book of ledger: 8 chapters

   1. Why Ledger exists — by the end you can say which problem it solves and for whom
      [doc: README.md] [call: 2026-11-03]
   2. How invoicing is done today — by the end you can describe the work before Ledger · requires 1
      [call: 2026-11-03]
   3. The market — by the end you can name the alternatives and what sets Ledger apart · requires 1
      [web: …]
   4. Roles — by the end you can say what each role sees and why · requires 2
      [code: …/roles.ts] [doc: docs/permissions.md]
   …
   ```

3. **The user edits it**: add, drop, merge, reorder, rename, change a goal,
   until they say yes, in their own words. Nothing is written before the
   user's yes.
4. **Write** one chapter per line of the index, in the index's order, so the
   chapters a chapter requires already exist and `requires` names the IDs
   `new` printed (never build an ID by hand). Each chapter gets only `Scope`,
   `Sources` and the header fields: `order` (its number), `requires`, `goal`,
   one `"sources+=<url>"` per URL, and `links` to the concept and piece notes
   inside its scope. `Explanation` is never written when building: it is
   researched when the chapter is studied, so it is fresh, and costs nothing
   for a chapter never opened. `Scope` and `Sources` are real content, never
   placeholders. In `Scope`, name other chapters by title, never by number:
   numbers are positions, and they shift when an update inserts, reorders or
   retires a chapter, while `Scope` is never rewritten. The slug comes from
   the title, with no number (`order` lives only in the header).

   ```bash
   workbook new chapter --project ledger --title "Roles" --slug roles --meta "order=4" --meta "requires=<id of «How invoicing is done today»>" --meta "goal=say what each role sees and why, and spot a screen that shows too much" --meta "links=<concept id>,<piece id>" --meta "sources+=<url>" --meta "origin=ai" --json <<'EOF'
   ## Scope
   Who uses Ledger and what each role may see and do. The data each role
   handles is in «Customers and invoices»; how permissions are enforced in
   the code, in «Architecture».
   ## Sources
   - [code: …/roles.ts] [doc: docs/permissions.md]
   EOF
   ```

   `new` says the ID already exists → if it is a chapter of this book (a build
   that stopped halfway), use it; if it is another note (a concept with the
   same name), choose another slug and link that note with `links`.
5. Show the result (`workbook book --project <p>`) and offer to study the
   next chapter now. The hand-over lists the chapters written and says, in the
   user's language, that `/learn <chapter id>`, or asking for the next
   chapter, studies one.

## Study a chapter

For a chapter's ID, the next chapter (`next` of the index), or a chapter
named by its title.

- No book yet → say so in one line and offer to build it («Build»).
- `next` is null → say why in one line, as the last line of
  `workbook book --project <p>` does (every chapter studied, the rest waits on
  other chapters, or chapters require each other: then `workbook doctor`
  names them), and ask which chapter to study.
- A `retired` chapter → say so, name its `superseded_by`, and offer those
  instead.

The chapter's `state` decides the path: `ai_draft` → steps 1–6 below, its
first study; `studied`, `solid` or `changed` → «Studying it again», at the end
of this section.

A study is a session without a task (see `SKILL.md`): no task note, no
`Decisions`, no `status`.

1. **What it builds on.** If a chapter in its `waiting_on` is not studied
   yet, say so in one line and offer to study that one first. The user may go
   on anyway.
2. **Read and gather.** `workbook show <chapter id> --json`, and every note in
   its `links`. If the chapter is still `origin: ai` and its `Explanation`
   already has text (a study that stopped before the rounds held), this is a
   resume: recap it in a few lines and start from its `Open questions`. Otherwise gather the facts for this
   chapter only, from its `Scope`, `goal` and `sources`: the fact-finders of
   `SKILL.md` step 2 that apply, briefed as in «Build» (read-only, every repo
   under the project's root, generic web terms). Search the workbook for the
   concepts and pieces it needs, as step 2 does.
3. **Explain it** as `explaining.md` says: the level (`levels.md`), a map in
   the terminal, an artifact for a big chapter (`artifact.md`, titled
   `<project> · <chapter title> — learn`). Start from what the linked notes
   already say and skip what the user already knows: a concept with a note is
   a reminder or a deepening, never a new explanation.
4. **Rounds as in `rounds.md`**: comprehension, critique of the team's
   choices, and, for a business chapter, judgment questions («what would you
   propose to the client to improve the way invoices are approved, and
   why?»). Feedback ✅ / ⚠️ / ❌ after each answer, never the answer before.
   A judgment question has no single right answer: the answer goes to the
   chapter's `Questions and answers`, and the feedback says whether the
   reasoning holds up against the facts (✅), misses a fact or a constraint
   (⚠️), or contradicts one (❌).
5. **Write after every round.** `Explanation` is written once, on the first
   round: what you explained, with its sources, in the user's language, and
   `In the project` when there is real content for it. It is never appended
   to again; what is explained later goes into the linked notes or, on a
   later study, a `Deep dive`.

   ```bash
   workbook append <chapter id> --section "Explanation" --json <<'EOF'
   <the explanation, with the sources>
   EOF
   workbook append <chapter id> --section "In the project" --json <<'EOF'
   <where it shows in the project, with the sources>
   EOF
   workbook append <chapter id> --section "Questions and answers" --json <<'EOF'
   - **Q:** <question> · **A:** <the user's answer> · ✅ <feedback in one line>
   EOF
   workbook append <chapter id> --section "Open questions" --json <<'EOF'
   - <question left without an answer> (round 2)
   EOF
   workbook append <chapter id> --section "Questions for colleagues" --json <<'EOF'
   - [ ] <question> — why it matters: … — whom to ask: …
   EOF
   ```

   A new idea becomes a concept or piece note, written as `SKILL.md` step 5
   writes them (without `used_in`), and the chapter links it; it is never
   re-explained inside the chapter. An existing note the chapter needs is
   linked the same way.

   ```bash
   workbook set <chapter id> "links+=<note id>" --json
   ```

6. **Close.** When no question is left open, ask whether you can close. On a
   yes, and only when the rounds held (the user says they understand and their
   answers held), the chapter is theirs: clear `origin` and set `checked`.

   ```bash
   workbook set <chapter id> "origin=" "checked=<today, YYYY-MM-DD>" --json
   ```

   Clear `origin` the same way on every linked `origin: ai` note the rounds
   went through and where the answers held. Then ask whether to mark the
   chapter, and those notes, solid; on a yes,
   `workbook set <id> "understanding=solid" --json` for each. If the user
   stops first, the pending questions go to `Open questions` as `rounds.md`
   says, and the chapter keeps `origin: ai`: `/learn <chapter id>` resumes it.

   The hand-over lists the notes written and names the next chapter
   (`workbook book --project <p> --json`, `next`), without the task sentence.

   When the study runs nested inside a task (the user said yes to a chapter
   the map offered), see `SKILL.md` step 4: the hand-over is skipped, `origin`
   and `solid` change only for the chapter, and the session goes back to the
   task's rounds.

**Studying it again** (a chapter `studied`, `solid` or `changed`) is a
deepening, as «Deepening a note» in `SKILL.md`: explain only what is new,
starting from what the chapter says, and, for a `changed` chapter, from its
`Update` sections. Rounds, then one dated section, never a rewrite:

```bash
workbook append <chapter id> --heading "Deep dive" --json <<'EOF'
<what is new, with the sources>
EOF
```

When the rounds held, the chapter is no longer «updated since you studied
it»:

```bash
workbook set <chapter id> "changed_since_studied=false" --json
```

## Update

When the user asks for the book and the project already has one. The update
proposes, the user decides, and only then it writes.

1. **What changed since `checked`.** A chapter has no `files` or `commits`
   of its own: the code it covers is anchored by the piece notes it links,
   and the project's code is everything under its root, which may hold
   several repos. So two signals, both read-only:
   - `workbook check <piece id> --json`, from the project folder, on every
     piece the chapters link (`pieces.md` says what each `status` means);
   - the commits since each chapter's `checked`, on every repo under the
     project's root, on its local main branch (the first of `staging`,
     `develop`, `main`, `master` that exists), never on what is checked out:
     `git -C <root>/<repo> log --since="<checked> 00:00" --format='%h %ad %s' --date=short <main branch>`
     (a bare date would start from the current time of day and miss that
     day's commits).

   Then the fact-finders, briefed as in «Build» (read-only, every repo under
   the project's root, generic web terms), on what moved: the areas those
   commits touch, new docs, calls since the oldest `checked`.
2. **Propose**, for the user's yes, in the terminal:
   - new chapters, each with its place in the order, title, goal, `requires`
     and sources, keeping the book at 6–15 chapters. They include the
     chapters of an index the user agreed to but that were never written (a
     build that stopped halfway in an earlier session: the user says so, or
     the `order` numbers have holes), since a new request for the book comes
     here once any chapter exists;
   - for each existing chapter that changed, what changed, with the source;
   - the chapters compared and found unchanged, whose `checked` moves to
     today;
   - a new order, if any;
   - the chapters to retire (below).

   The user may answer in parts. Nothing is written before the yes.
3. **Write** what the user accepted. Existing text is never rewritten:
   - a new chapter as in «Build», with `--meta "origin=ai"`, then `order` moved on the chapters after it, so no two share one:
     `workbook set <chapter id> "order=<N>" --json`. Reordering changes
     `order` fields only;
   - a chapter that changed gets an `Update` section with the source, then
     `checked`, and `"changed_since_studied=true"` only when the chapter is
     studied (`state` `studied`, `solid` or already `changed`): a draft has
     nothing to flag. A studied chapter then shows «updated since you studied
     it» until the user studies it again;

     ```bash
     workbook append <chapter id> --heading "Update" --json <<'EOF'
     <what changed, with the source>
     EOF
     workbook set <chapter id> "checked=<today, YYYY-MM-DD>" --json
     workbook set <chapter id> "changed_since_studied=true" --json
     ```

   - a chapter compared and unchanged: only
     `workbook set <chapter id> "checked=<today, YYYY-MM-DD>" --json`.

### Retire

A chapter that no longer applies, or that was merged into or split into
others, is never deleted, and its text is never changed. The update proposes
retiring it; on the user's yes it gets the date and, when it applies, the
chapters that replace it (write those first, so their IDs exist):

```bash
workbook set <chapter id> "retired=<today, YYYY-MM-DD>" "superseded_by=<chapter id>,<chapter id>" --json
```

A retire is undone only on the user's word: `workbook set <chapter id> "retired=" "superseded_by=" --json`.

A retired chapter stays readable, leaves the counts and review, and is never
the next chapter. A chapter that requires it would then point at a retired
chapter (`workbook doctor` flags it): the same proposal moves that
requirement to the chapters that replace it, or drops it.

```bash
workbook set <chapter id> "requires-=<retired chapter id>" "requires+=<chapter id>" --json
```
