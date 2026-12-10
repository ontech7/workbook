---
name: product-skills
description: How to change workbook's product skills, /learn and /workbook-close (skill/learn/, skill/workbook-close/), which hold much of the product's logic. Use before editing any file under skill/, or tests/test_skill_files.py.
---

# The product skills

`skill/learn/` and `skill/workbook-close/` are shipped to the user
(installed into `~/.claude/skills/` by `workbook setup`: linked from a checkout, copied from a packaged install). Their text **is** the logic of
learning: who decides, what gets written, when. Treat a change to them like a
change to code.

## Rules the text must keep

- **The user decides.** `/learn` never answers a decision question for the
  user, never shows its proposal before the answer, and never writes its own
  choice into `Decisions`.
- **Facts are looked up, never asked**; decisions and understanding are asked.
- **Writes only through the CLI** (`workbook new | append | set`), never by
  editing files; never rewrite existing note text (corrections are an added
  section).
- **`/learn` never executes**: no file in a project repo changes. Git is
  read-only for both skills, and for every sub-agent they brief.
- **Nothing written without a yes** where the skill says so
  (`/workbook-close`, the drafts `/learn` saves for later).
- **`origin: ai`** on every note written without rounds; cleared only when
  the user's rounds on it held.
- **No credentials, production data or personal data** in notes; web
  searches carry generic domain terms only, never a client name or code.
- **Only commands that exist**: every `workbook …` command and flag the text
  shows must exist in `cli.py` (check with `uv run workbook help`).
- `--meta` values and `set` assignments are always quoted.

## Consistency checks before you finish

- The same rule stated in two files (`SKILL.md` and a reference, or the two
  skills) says the same thing.
- Section names in commands (`--section "Decisions"`) match
  `templates.py`: English (`Decisions`, `AI choices`, `Progress`), Q&A lines
  as `**Q:**` / `**A:**`, dated headings as `Update (YYYY-MM-DD)`.
- `/learn` is one command with no mode keywords: it infers the mode from the
  argument (note ID, this session's work, recover, task / concept / area, the
  book: build or update, the next chapter, a chapter's id or title) and
  asks when two readings fit; now-or-later is asked only after work, in the
  user's own words. The old Italian forms survive only on marked lines:
  `# COMPAT(0.6): remove` for the heading and prefix names `workbook migrate`
  converts (they go in 0.6), `# LEGACY-TEXT: keep` for markers inside old
  note text that migrate never touches (`(giro N)`, `recupera`, `dd/mm/yyyy`
  dates, …: they stay readable after 0.6). See «Compatibility» in
  `CLAUDE.md`.
- The skill text and the notes' structure are English whatever language the
  user writes in; the agent talks to the user, and writes note content, in the
  user's language.
- A new step doesn't contradict a hard rule at the top of the file.
- `README.md`, `docs/guide.md` and `guide.py` (`workbook help`) describe the skills the same
  way as the skill text.

## Tests

`tests/test_skill_files.py` asserts phrases in the skill files (and some in
the README and `docs/`). When you change a rule, change its assertion in the same commit;
when you add a rule that must not regress, add an assertion. Never weaken an
assertion just to make a test pass: if the phrase moved, follow it.

## Trying a change

Skills are read at invocation: after editing, a new `/learn` in a Claude Code
session uses the new text (the symlink points at this checkout). Try it on a
made-up project, never on a client's real notebook entries.
