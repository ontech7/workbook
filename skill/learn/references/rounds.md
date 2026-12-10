# Rounds

## The rules of a round

- A round holds only questions that **do not depend on each other**. A
  question whose answer hinges on another open question waits for a later
  round.
- **3 to 5 questions at most.** If more are ready, split them over rounds.
- Mix four kinds:
  - **comprehension**: shows whether the user understood ("why would the
    accountant check the credit notes before the invoices?");
  - **decision**: a choice the task needs ("if the customer has no invoices
    yet, what do we show on the statement?");
  - **reuse** (a decision): a piece of «What is already there» could serve the
    task;
  - **critique** (a judgment): a choice the team made, with its reasons,
    put to the test of this task.
- Facts are never asked: look them up (code, ticket, docs, calls, web).
- Ask about the cases a careless implementation would miss: empty data,
  errors, permissions, roles, mobile, very old or very large records.

## Question format

```text
❓ 1 — No invoices yet
A customer created this year has no invoices yet. What does the user see on the statement?

❓ 2 — Who sees it
…
```

**No proposal, no hint of the answer, no options list** in the question,
unless the question is a choice between named options. The user answers by
number («1 …, 2 I don't know»).

## Reuse and critique

The question carries the facts (the team's reasons too, with their sources),
never your view: that comes in the feedback, after the answer.

```text
❓ 3 — The year selector already exists
The favorites already have a year selector, inside the export panel:
it applies only to the Excel file and reads only the favorites' lists [code: …].
For this task, do you reuse it as it is, generalise it, or do something else? Why?

❓ 4 — One collection for everyone
The team chose a single Qdrant collection for all the organizations,
instead of one per organization, so as not to multiply indexes and costs [doc: …].
For this task, do those reasons still hold?
```

- **Reuse** is a decision: the answer goes into the task's `Decisions`. Then
  the piece's «Where it could be reused» receives the user's answer, and, if
  you have one, your view marked «(AI proposal)», on its own line, after.
- **Critique** is a judgment: the answer goes into the piece's
  `Questions and answers`. If the user concludes the reasons no longer hold,
  it becomes a decision of the task (next round) or a question for colleagues.

## Feedback format

One or two lines per answer, and only now your view:

```text
1 ✅ It holds. … My proposal was the same. [code: …]
2 ⚠️ Halfway: … the case … is missing [ticket]
3 ❌ It does not hold, because … My proposal: … [web: …]
```

- ✅ when the reasoning holds; ⚠️ when it holds but misses a case or a
  constraint; ❌ when it contradicts a fact or would break something.
- After ⚠️ or ❌ on a decision, the user decides again: record a decision only
  once the user has stated it.

## «I don't know» and «explain»

When the user says they don't know, or asks you to explain (in their own
words): explain that piece briefly (the forms in `explaining.md`), then the
same question comes back in the next round. Do not answer it for them.

## When an answer changes the picture

If an answer shows that an earlier question rested on a wrong assumption, say
so and reopen that branch in the next round. Each new round is built from
scratch on what is now settled: it asks what could not be asked before.

## Write after every round

Use the task ID, concept IDs and piece IDs printed in step 5 (on a resume:
the task note, its `meta.concepts` and `meta.pieces`). Bodies go in a
heredoc. The text is in the user's language; the prefixes and markers
(`**Q:**`, `**A:**`, `(round 3)`) stay as shown.

```bash
workbook append <task id> --section "Decisions" --json <<'EOF'
- With no invoices the statement shows «no data available», not zeros — because: <the user's reason> (round 2)
EOF
workbook append <task id> --section "Questions for colleagues" --json <<'EOF'
- [ ] <question> — why it matters: … — whom to ask: …
EOF
workbook append <concept id> --section "Questions and answers" --json <<'EOF'
- **Q:** <question> · **A:** <the user's answer> · ✅ <feedback in one line>
EOF
workbook append <task id> --section "Open questions" --json <<'EOF'
- <question left without an answer> (round 3)
EOF
```

After a **reuse** question, the decision as above, then the piece:

```bash
workbook append <piece id> --section "Where it could be reused" --json <<'EOF'
- <the user's answer, with the why> (round 3, <task id>)
- (AI proposal) <your view, if different or additional>
EOF
```

After a **critique** question:

```bash
workbook append <piece id> --section "Questions and answers" --json <<'EOF'
- **Q:** <question, with the team's reasons> · **A:** <the user's answer> · ✅ <feedback in one line>
EOF
```

In a session without a task there is no task note: see «Sessions without a
task» in `SKILL.md`.

- A decision records **the user's decision and reason**, in their words,
  shortened. Never your own choice: a decision the user will not take goes to
  `Open questions` marked «undecided», with its options.
- An open question answered later: add `- ✔ <question> → resolved in round N`
  to `Open questions`. Never delete the old line.
- A new decision that contradicts an old one: point it out, ask which holds,
  and record the outcome as a new line that names the old one. Never edit the
  old line.

## Resuming

When the session resumes a note with `status: ready` or `status: done`, the first line written
in `Decisions` is the resume marker, with today's date:

```bash
workbook append <task id> --section "Decisions" --json <<'EOF'
- Resumed on <today, YYYY-MM-DD>
EOF
```

## The end

When the frontier is empty, go to step 7 of `SKILL.md`. The session ends when
the user says they understand, not when you run out of questions. If they stop
first («that's enough»), write the pending questions of the current round to
`Open questions` before handing over: a question you asked and got no answer
to keeps its round number; a question you prepared but never asked is marked
`(to ask)`. «undecided» is only for a decision the user declined to take.
