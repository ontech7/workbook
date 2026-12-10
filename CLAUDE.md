# workbook

A per-project notebook of what the user learns while working with Claude Code:
Markdown notes in `~/workbook/`, a CLI, a Textual TUI, git sync between
computers, a read-only MCP server, and two Claude Code skills (`/learn`,
`/workbook-close`) that write the notes. Read `README.md` for what it does and
why, `docs/guide.md` for how it is used; designs and plans are in
`docs/specs/` and `docs/plans/`.

The user writes in Italian: reply in Italian. Code, comments, docstrings,
commits, PR descriptions and new docs are in English. User-facing strings
(CLI messages, TUI labels, `workbook help`, note templates, skill text) are in
English too; the content of a note is in the language the user writes in, and
is never translated. Don't mix languages inside one string. The one place
Italian survives is the read-compatibility for notes not yet migrated by
`workbook migrate`: every line or block that exists only for that is marked
`# COMPAT(0.6): remove` and goes away in 0.6.0, so mark new ones the same way.
Markers inside old note text, which `migrate` never converts, are read for
good and marked `# LEGACY-TEXT: keep` instead (see «Compatibility»).

**Stack**: Python 3.13 · uv · Textual 8 · MCP Python SDK 2 (`mcp`) · PyYAML ·
git (subprocess) · hatchling · pytest + pytest-asyncio (auto mode) · ruff.

## Commands

```bash
uv sync                      # install deps, dev group included
uv run pytest -q             # all tests (must pass)
uv run ruff check            # lint (must pass)
uv run workbook …            # run the CLI from the checkout
uv tool install --editable . # install the `workbook` command for real use
workbook setup               # link the skills, permission, CLAUDE.md section
```

Never run the TUI, `sync` or `serve` against the real notebook while
developing: set `WORKBOOK_HOME` and `WORKBOOK_CONFIG_HOME` to temporary
folders (the TUI syncs on open and close). Never run `setup` against the
real Claude Code folder except with `--check`: use a temporary
`CLAUDE_CONFIG_DIR`.

## Layout

| Path | Role |
|---|---|
| `src/workbook/cli.py` | argparse entry point; every read command has `--json` |
| `src/workbook/store.py` | `Workbook`: projects, topics, notes, search |
| `src/workbook/note.py`, `templates.py`, `write.py` | note parsing, kinds and sections, the only writers (`new`, `append`, `set`) |
| `src/workbook/book.py` | a project's book: chapters in index order, their states, the next chapter to study; read by the CLI (`workbook book`), the TUI and the MCP server, so a number or a state is the same everywhere |
| `src/workbook/review.py` | spaced review (1, 3, 7, 14, 30 days) |
| `src/workbook/doctor.py` | `workbook doctor`: broken notes, lonely tags, dangling links, stale pieces, book problems, notes not migrated yet; read-only |
| `src/workbook/migrate.py` | `workbook migrate`: the one-time move of Italian headings and Q&A prefixes to English (0.5) |
| `src/workbook/freshness.py` | `workbook check`: is a piece still the same as the code |
| `src/workbook/sync.py` | git sync with a bare repo; background push after writes |
| `src/workbook/server.py` | `workbook serve`: read-only MCP server, Bearer token |
| `src/workbook/tui/` | the Textual app (`app.py`), modal screens, vim editor, view model |
| `src/workbook/guide.py` | `workbook help` text |
| `src/workbook/setup.py`, `claude_section.md` | `workbook setup` (skills, permission, the «Workbook» `CLAUDE.md` section between markers) and `workbook update`; writes only in the Claude Code folder, never over something it didn't write |
| `install.sh`, `install.ps1` | one-command install or update: uv, `uv tool install` from GitHub, `workbook setup` |
| `skill/learn/`, `skill/workbook-close/` | **product** skills, shipped to users inside the wheel (`force-include` as `workbook/_skills`) and installed by `workbook setup` (linked from a checkout, copied otherwise); `/learn`'s book work is in `skill/learn/references/book.md` |
| `.claude/skills/`, `.claude/agents/` | **development** tooling for this repo (below) |
| `deploy/pi/` | MCP server image, Coolify compose, remote setup scripts |
| `docs/guide.md`, `docs/sync.md`, `docs/development.md` | the manual the README links to; the Windows manual checklist is in `development.md` |
| `docs/img/capture.py` | regenerates the README and guide screenshots from a made-up notebook |

## Invariants (a change that breaks one is a bug)

- **Notes are append-only.** Agents and skills change notes only through the
  CLI: `new`, `append` (end of note or of a section), `set` (header fields).
  Existing body text is never rewritten (the one exception is
  `workbook migrate`, limited to the heading and Q&A prefix mapping of the
  0.5 port); `set` leaves the body byte-identical.
- **Every write inside the notebook** (notes, `projects.toml`) goes through
  `write.write_text` (UTF-8, `newline=""`, waits for a sync rebase to finish).
  The only exceptions are `sync.py`'s own files (`.gitignore`,
  `.gitattributes`, and its status and lock files in `config_dir()`).
- **Read paths never change a note**: `search`, `show`, `review`, `doctor`,
  `check`, `book`, `project` and the TUI's display only read notes (`project` may save
  the per-machine `roots.toml`; the TUI starts a background sync). The MCP
  server has no tool that writes, syncs or checks code.
- **Git in the product skills is read-only** (`log`, `show`, `diff`,
  `rev-parse`, `merge-base`, `status`, `cat-file`); never `fetch`, `pull`,
  `checkout`, `switch`, `stash`, `worktree add` on the user's repos.
  `sync.py` is the only code that commits, pulls or pushes, and only in the
  notebook.
- **Sync never loses or corrupts notes**: a conflict aborts the rebase, local
  commits stay, no note keeps conflict markers.
- **Ownership**: `origin: ai` marks notes the AI wrote and the user hasn't
  studied; they stay out of review and are never presented as the user's
  knowledge. `Decisions` hold only what the user said.
- **Tests never touch the real notebook or config** (`conftest.py` isolates
  `WORKBOOK_CONFIG_HOME`; use the `root` fixture for `WORKBOOK_HOME`).
- **No personal data in code, tests or docs**: no real people's names, home
  paths or emails, no client data. New examples use made-up projects.
- **Windows, macOS and Linux** behave the same (see Gotchas).

## Conventions

- Match the module you are in; small pure functions, dataclasses for results,
  `pathlib.Path` everywhere, type hints on public functions.
- New behavior comes with tests in `tests/` in the existing style (plain
  functions, `async def` for the TUI and MCP, temporary folders).
- Product skill text (`skill/`) is code: `tests/test_skill_files.py` asserts
  phrases in it. Change both together.
- Commits: Conventional Commits (`feat(scope):`, `fix:`, `docs:`, `chore:`,
  `refactor:`), never on `main` directly. No Claude attribution anywhere.

## Library skills (read before touching the area)

| Area | Skill |
|---|---|
| TUI (`src/workbook/tui/`) | `textual-tui` |
| MCP server (`server.py`, `deploy/pi/`) | `mcp-server` |
| git: sync, freshness, project roots | `git-subprocess` |
| product skills (`skill/`) | `product-skills` |

For any library API not already used in the repo, check current docs with
Context7 first: Textual `/websites/textual_textualize_io`, MCP Python SDK
`/websites/py_sdk_modelcontextprotocol_io`.

## Finishing work

When a branch is ready, run the `open-pr` skill: self-review by the
`pr-reviewer` agent (code and logic), fixes, tests and lint, then the PR
toward `main`.

## Compatibility (0.5 → 0.6)

0.5.x still reads notes `workbook migrate` hasn't converted. Two markers:

- `# COMPAT(0.6): remove`: reading the Italian **names that `migrate`
  converts** (structural and dated headings, the `**D:**`/`**R:**` Q&A
  prefixes) and what exists only for them (`canonical_heading`'s lookup,
  doctor's «not migrated» check, their tests). It all goes in 0.6.0.
- `# LEGACY-TEXT: keep`: **markers inside old note text** that `migrate`
  never converts and that stay in old notes for good: «Progress» words
  (`recupera`, `qui`, `adesso`, `dopo`, `passo N`), `(giro N)`,
  `[nota: …, giro n]` and the other source tags, `Ripresa del`, «da
  decidere», `dd/mm/yyyy` dates in text. Removing them would make `/learn`
  study recovered steps again and `/workbook-close` lose round references.

When 0.6 removes the COMPAT code:

1. The LEGACY-TEXT reading in the skills stays.
2. `migrate` reads `ITALIAN_HEADINGS` through `canonical_heading` and the
   D/R alternation through `review.QA_LINE`: it needs its own copy of the
   heading table and of the D/R pattern, or it is removed together with them
   (then notes not migrated by then keep Italian headings that nothing reads
   as English).
3. `**D:**`/`**R:**` lines inside a fenced block in «Questions and answers»
   are left alone by `migrate`, but review reads them today: they drop out of
   review when the D/R alternation goes.
4. `guide.py`'s compat sentences (`--section "Decisions"` also finding
   «Decisioni», doctor's «notes still using Italian headings», also in
   `cli.py`'s doctor help) go with the compat code; so do the `migrate`
   entries in `guide.py` and `docs/guide.md` if `migrate` goes.

## Gotchas

- **Windows**: decode subprocess output as UTF-8 explicitly; background
  processes need `CREATE_NO_WINDOW` (no flashing consoles); file writes use
  `newline=""`; stdout/stderr are reconfigured to UTF-8 in `cli.py` when not a
  TTY; Claude Code on Windows runs skills in Git Bash (heredocs work).
- After a change that touches Windows behavior, the Windows manual checklist
  in `docs/development.md` must be run on the PC.
- **This checkout is the installed product**: `workbook` is an editable
  install (`uv tool install --editable .`) and `~/.claude/skills/learn` and
  `workbook-close` are symlinks into `skill/` (`workbook setup` keeps them).
  The Pi image builds the wheel, so `deploy/pi/Dockerfile` copies `skill/`
  too. Switching branches or editing
  here changes the user's live CLI and `/learn` at once. Do large or
  breaking work in a git worktree, and keep this checkout on a working
  branch.
- The MCP SDK is version 2: `MCPServer` from `mcp.server`, not the v1
  `FastMCP`. Most examples online are v1.
