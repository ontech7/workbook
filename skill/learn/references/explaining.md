# Explaining

## The technique

1. **The big picture first, then the details.** The user must know where a
   detail sits before reading it.
2. **As to a colleague from another department.** No technical term left
   unexplained; plain words over jargon; no chain of metaphors.
3. **Every abstract idea next to a concrete example** ("you would use it when…").
4. **Short sentences, one idea each.**
5. **Never more than the task needs.** The rest goes into the concept note,
   not into the terminal.

At most one analogy per concept, and only when it really helps.

## The map, in this fixed order

1. **The big picture**: the concepts the task needs, each explained by its
   form (below).
2. **The task**: who asks for it, for which user, which problem it solves.
3. **What it touches**: screens, APIs, data, roles, and, when the project has
   a book, the chapters the task touches, each with its state (`SKILL.md`,
   step 4); then the **cases to cover** as a checklist. This list is the
   user's tool to check the AI's work later, so aim for completeness: empty
   data, errors, permissions, mobile, languages, old records, very large
   values. A case gets an expected behavior only when
   a source states it (with the source); otherwise write «to decide»: it
   becomes a decision question in the rounds, and you do not hint at an
   answer here.
4. **What is already there**: the pieces of the project next to the task
   (`pieces.md`), as **facts**: what each does, where it lives, why it is made
   this way, its limits, who made it or «unknown». Never «it can be reused»,
   never a hint of reuse: whether to reuse is the user's decision, asked in
   the rounds. A piece whose `workbook check` said `not_merged` gets «not
   merged yet» in one line.
5. **What is unknown**: what no source answers, with the questions for
   colleagues.

```text
**What is already there**
- **Year selector in the favorites** (`favorites/…/export-manager.tsx`):
  the years apply only to the Excel file. Born in LDG-… [pr: ledger-web#…];
  put inside the panel because … [doc: …]. Limit: it reads only the
  favorites' lists.
- **Synonym search** (`utils/synonym-search.ts`): … only for the 77
  columns of the table [code: …]. Who wrote it: unknown.
```

## The three forms of a concept

**New** (no note in the workbook): definition, analogy, real example, when
you would use it.

> **Credit note**: a document that cancels an invoice, in full or in part,
> after it was issued [web: …].
> Like a refund receipt: the original receipt stays, and a second one takes
> money back from it.
> Real example: a wholesaler invoices 100 chairs, 10 arrive broken, and it
> issues a credit note for those 10 instead of changing the invoice.
> In Ledger you would use it when a user must correct an invoice already sent
> to the customer [code: …].

**To deepen** (`understanding: base`): start from what they already know.

> You already know what a credit note is and why the invoice is never edited
> (note `ledger/credit-note`). Here you need one more piece: the *partial*
> credit note, which cancels only some lines. It is what the user issues when
> only part of an order comes back.

**Reminder** (`understanding: solid`): one line.

> Credit note: the document that cancels an invoice, in full or in part (note
> `ledger/credit-note`).

## Sources

Every domain claim carries its source in square brackets: `[ticket]`,
`[code: path]`, `[web: url]`, `[call: date]`, `[doc: file]`. For the
technical side also `[pr: <repo>#<n>]` (a pull request), `[commit:
<repo>@<hash>]` (a commit message) and `[memory: <file>]` (a Serena or
Claude Code memory). What you infer and no source states is marked
`[deduction]`: never present a deduction as a fact.

A «why» (why a piece is made this way, why the team chose X) that no source
states is never written in the map, not even as `[deduction]`: it goes to
*What is unknown* as a question for colleagues. A reason taken from a task
note cites it as `[note: <task id>, round <n>]`.

Colleagues' names may appear in notes (who made a piece, whom to ask) when a
source names them; never in a web search.

## What is unknown

When no source answers something, do not guess. For each gap write:

- the precise question;
- why it matters (what changes in the task depending on the answer);
- whom to ask, when you know it (ticket assignee or author, participants of
  the call in Colloqua).

> - [ ] **Should customers with no invoice issued yet appear in the search?**
>   If yes, empty columns must be handled; if not, the result count changes.
>   Ask whoever opened the ticket.

These questions also go into the task note under `Questions for colleagues`.
