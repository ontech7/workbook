# Sources

## Reading the context

| The context is | Read it with | The ticket is |
|---|---|---|
| a `notion.so` or `notion.site` link | the Notion MCP `notion-fetch` | the page's `Task ID` property (e.g. `LDG-3670`) |
| a `github.com/<owner>/<repo>/issues/<n>` link | `gh issue view <n> -R <owner>/<repo> --json title,body,comments,labels,assignees,author,url` | `<repo>#<n>` |
| an `atlassian.net` link or a link with `/browse/` | nothing: there is no JIRA connector. Ask the user to paste the text | the key in the link (e.g. `ABC-12`) |
| a path to an existing file | Read (PDF with `pages`) | none, unless the text names one |
| anything else | the text itself | the first match of `[A-Z]+-\d+`, if any |

- **A spec or a plan** (a path under `docs/`, `specs/`, `plans/`): explain
  also *why* it chose what it chose and which assumptions it makes. Those
  assumptions are good comprehension questions.
- **Only a topic, no task** ("what dunning is", "how Kafka works"):
  a session without a task, no task note. A part of this project ("how the
  invoice search export works") makes it an **area** session
  (see `SKILL.md`).
- A Notion page or issue that links to other pages: follow the links that
  explain the task (parent task, linked spec), not every link.

## The fact-finders

Brief each one with the goal and with what to return: conclusions with
sources in the notation of `explaining.md`, at most about 40 lines. Every
brief also says, in these words: **read-only, change no file; never open
credential files (`CREDENTIALS.md`, `CREDENZIALI.md`, `.env*`, keys,
certificates); git only to read what exists (`log`, `show`, `grep` on existing
refs), never `fetch`, `pull`, `checkout`, `switch` or `stash`.**

- **Code** (`Explore`): what the task touches today. Screens and routes, API
  endpoints, data and tables, roles and permissions, the main files with
  `path:line`, the current behavior, similar features that already exist.
  Plus the **pieces next to the task** (`references/pieces.md` says what is
  and what is not a piece): what each one does, where it lives
  (`path:line`), where it is used today. At most 10. When recovering a
  branch that is not checked out, the brief says so and names the branch:
  its code is read with `git -C <repo> show <branch>:<path>` and
  `git -C <repo> grep <pattern> <branch>`, never from the files on disk.
- **Domain** (`general-purpose`): the concepts, as a domain expert would
  explain them to a newcomer, with one real example each and the usual
  pitfalls. Concept names and industry only. For a library, framework, SDK or
  cloud service use Context7 (`resolve-library-id`, then `query-docs`) rather
  than the web.
- **Project** (`general-purpose`): the project's `CLAUDE.md`, `AGENTS.md`,
  `README.md`, `docs/` and PDF documents (requirements, technical reports:
  e.g. an SRS); then Colloqua. Plus the **technical decisions written about
  the area**: the «Approaches» (or «Approcci») sections of specs, ADRs,
  architecture documents, technical debt.

**How every fact-finder navigates the code.** If the project's `CLAUDE.md`
names LSP or Serena, use those (symbols, references) and read only the
ranges they point to; otherwise grep. Never read whole files to look around:
it costs tokens and returns file dumps instead of conclusions.

## Choices (step 3b)

A `general-purpose` sub-agent, launched after the level is chosen, with the
list of pieces to research (name, files, `path:line`, what the Code
fact-finder said) and the cap of the level. The brief says, in these words,
the same read-only rule as above, and:

- For each piece: **why it is made this way**, the **alternatives
  discarded**, **where it comes from** (ticket, who, when), its **limits**.
- Look in this order, and stop for a piece once the reason is sourced:
  1. specs, ADRs, the project's documents (`docs/`, `specs/`, `plans/`,
     architecture, technical debt);
  2. PR descriptions (`gh pr view <n>`, `gh pr list --search "<term>"`)
     and commit messages (`git log --format='%h %an %ad %s' -- <file>`);
  3. the calls (Colloqua, as below);
  4. the memories: Serena's (`.serena/memories/`) and Claude Code's for the
     project (`~/.claude/projects/<folder>/memory/`).
- **A reason no source states is not guessed**: return it as a question for
  colleagues, with whom to ask when a source names them. **Who made it**
  without a source is «unknown». Git does not tell the user's work from the
  AI's: «written in an AI session» only when a spec, a plan or a note says so.
- Return, per piece, at most about 10 lines, every claim with its source in
  the notation of `explaining.md` (`[pr: repo#n]`, `[commit: repo@hash]`,
  `[memory: file]` included). No reuse ideas: whether to reuse a piece is the
  user's decision, asked in the rounds.

## Colloqua (decisions taken in calls)

1. `colloqua_list_projects` → find the project by name.
2. `colloqua_project_brief` → what was decided, required, asked and promised.
3. `colloqua_search` with the task's terms → the calls that discuss it.

Cite a call as `[call: <date>]`. Read a transcript only when the summary is
not enough. The sub-agent lists a call's attachments without opening them;
you ask the user before anyone reads one.

## Privacy

- Web searches and Context7 queries contain **only generic domain terms**.
  Never a client name, project name, ticket text, code or a person's name.
- No credentials, production data or personal data in what you write to the
  workbook or publish in an artifact.
