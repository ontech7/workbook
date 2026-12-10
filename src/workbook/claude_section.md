## Workbook

`workbook` is my notebook of what I learn on each project: `/learn` and I
write it; you write to it only through the `workbook-close` skill, after my
yes. If the `workbook` command is missing, skip this.

- Before planning or executing a task, look for its note:
  `workbook search <ticket id> --kind task --json`; with no ticket, by branch:
  `workbook search <branch> --project <project> --kind task --json`, keeping
  only the note whose `branch` matches. Read it and its linked notes with
  `workbook show <id> --json`.
- Its «Decisions» are mine and win over your assumptions; its «AI choices»
  are context, never rules. If the code contradicts the note, say so and ask.
- Before building something new, look for an existing piece:
  `workbook search <term> --kind piece --json`.
- Never run `workbook setup` or `workbook update`: I do.
- When a task's work is done, before you say so, use the `workbook-close`
  skill: once per task, in the main session, never in a sub-agent.
