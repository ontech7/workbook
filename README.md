# <img src="docs/img/logo.svg" width="36" height="36" alt=""> workbook

**Learn the domain before Claude builds it.** A per-project notebook for
software engineers who work with Claude Code on tasks they don't fully
understand yet.

When a ticket lands in a domain you don't know, `/learn` makes you understand it
*before* the agent writes any code, and records what you learned and decided.
When the work is done, `/workbook-close` checks it against your decisions.
Afterwards you look things up, deepen and review from a terminal UI, the CLI,
another computer or your phone.

![A tour of the workbook TUI: project overview, the project's book, a concept, a task with its decisions, search and review](docs/img/tour.gif)

## Why

Handed a ticket in a domain you don't know, the easy path is to let Claude do
it and accept what comes back. The code may even work, but nobody on your side
can judge whether the data model will hold, which cases it misses, or whether a
simpler design existed. workbook makes you learn the domain first, so the
technical and architectural decisions stay yours.

<p align="center"><img src="docs/img/why.svg" width="100%" alt="Why workbook: learn before you build; ask the people who know; find it again; go deeper over time; check the result; study a whole project. Claude does the research and the typing; you keep the judgment."></p>

<details>
<summary>The same, in words</summary>

- **Learn before you build.** `/learn` explains the domain, the task and the
  code it touches, then asks you questions. You reason and decide; Claude never
  shows its proposal before you have answered. Your decisions become the rules
  the executing agent follows.
- **Ask the people who know.** What neither the internet nor the codebase can
  tell you (why the team chose X, what the client really means, the case that
  went wrong last year) becomes a list of questions for your colleagues, in the
  task note.
- **Find it again.** What you learned properly you rarely forget; the details
  you don't remember, search finds again, from the terminal, the TUI or an
  agent over MCP. Spaced review is there too, if you want it.
- **Go deeper over time.** Any note can be deepened later. Notes the AI wrote
  on its own are marked ✎ until you have studied them, so the notebook never
  passes off the AI's knowledge as yours.
- **Check the result.** `/workbook-close` checks the work against your
  decisions and lists the choices the AI made on its own.
- **Study a whole project.** For a client project, `/learn the book` builds an
  ordered index of chapters, from why the project exists to how it works, and
  you study it one chapter at a time.

Claude does the research and the typing; you keep the judgment.

</details>

## Install

You need [Claude Code](https://code.claude.com) and git.

macOS and Linux:

```bash
curl -LsSf https://raw.githubusercontent.com/ontech7/workbook/main/install.sh | sh
```

Windows, in PowerShell (with [Git for Windows](https://git-scm.com/download/win)):

```powershell
irm https://raw.githubusercontent.com/ontech7/workbook/main/install.ps1 | iex
```

The script installs [uv](https://docs.astral.sh/uv/) if you don't have it, then
workbook with its own Python, then runs `workbook setup`. Setup shows what it
will change in Claude Code and asks before writing:

- the `/learn` and `/workbook-close` skills, in `~/.claude/skills/`;
- the permission to run `workbook` commands, in `~/.claude/settings.json`;
- a short «Workbook» section in `~/.claude/CLAUDE.md`, telling agents to read
  the task's note before planning and to follow your decisions.

Restart Claude Code and `/learn` is there. The same by hand:

```bash
uv tool install --python 3.13 git+https://github.com/ontech7/workbook
workbook setup
```

## Update

```bash
workbook update
```

It installs the latest version and runs `workbook setup` again, so the skills
and the «Workbook» section stay current. Running the install command again
does the same.

## Your first task

1. **Understand.** In Claude Code, from the project folder: `/learn LDG-142`
   (a ticket, its link, or a description). You get a short map of the domain,
   then rounds of questions in which *you* reason and decide. Your decisions
   are recorded in the task note.
2. **Execute.** Ask Claude to do the task as usual: it reads the task note
   first and follows your decisions.
3. **Close.** When the work is done, `/workbook-close` checks it against your
   decisions and lists the choices the AI made on its own.
4. **Find it again.** `workbook` opens the notebook in the terminal: `/`
   searches, `r` reviews. Or `workbook search <words>` from any shell.

![The task note in the TUI, with its goal, cases to cover and decisions](docs/img/03-task.png)

Notes are plain Markdown files in `~/workbook/`. The interface is in English;
the agent talks to you, and writes your notes, in the language you write in.

## More

- `workbook help`: the full guide, in the terminal.
- [The guide](docs/guide.md): what to use when, the project's book, the
  notebook, the CLI and the TUI.
- [Sync and the MCP server](docs/sync.md): the same notebook on several
  computers, and read-only access for agents elsewhere.
- [Development](docs/development.md): working on workbook, tests,
  screenshots, the Windows checklist.
