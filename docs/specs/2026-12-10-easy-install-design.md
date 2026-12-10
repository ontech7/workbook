# Easy install and a short README

## Why

The repo is public now, and the README (531 lines) reads like the full manual.
A first-time user has to get through six manual steps to install workbook
(clone, editable install, two symlinks that are different on Windows, a
permission in `settings.json`, a `CLAUDE.md` section written by hand), and
nothing tells them how to update. workbook looks more complex than it is.

Success: someone who lands on the repo understands what workbook is in a
minute, installs it with one command, updates it with one command, and finds
the rest of the manual one click away.

## Goals

- A README of about 120-150 lines: what it is, why, install, update, a short
  first task, links to the rest.
- Install in one command per OS, with nothing to clone and Python handled by
  uv.
- Update in one command: `workbook update`.
- `workbook setup`: everything Claude Code needs (skills, permission,
  `CLAUDE.md` section), the same on macOS, Linux and Windows, safe to run
  again.

## Non-goals

- A Claude Code plugin. Its skills would become `/workbook:learn` and
  `/workbook:workbook-close`, so every skill text, test and `CLAUDE.md` would
  change and the user would lose `/learn`. The CLI would still need its own
  install, and the two could drift apart. (The user left this to Claude.)
- Publishing to PyPI, release tags, an uninstall command.
- Changing how the existing machines (the Mac, the PC) are set up: they stay
  on an editable checkout with links, and `setup` must leave them working.
- Losing any documentation: what leaves the README moves to `docs/`.

## Anti-goals

- `setup` overwriting something the user wrote: their own `CLAUDE.md`
  «Workbook» section, a `settings.json` it can't parse, a skill folder it
  didn't create.
- An install path that only works on macOS.

## Approaches

1. **`workbook setup` + `workbook update`, skills packaged in the wheel, thin
   install scripts** (chosen). One Python code path for every OS, names
   unchanged, the scripts only get uv and run the CLI.
2. **Claude Code plugin** for the skills, uv for the CLI. Claude Code handles
   skill updates, but the commands get namespaced and the versions can
   drift (see Non-goals).
3. **Install scripts only** (`install.sh`, `install.ps1` doing the links and
   the settings). Two scripts that repeat the same logic in two shells, and no
   answer for updating.

The user picked 1, and asked for the install scripts on top of it.

## Design

### Packaging the skills

`skill/` stays where it is (the dev skills, tests, `CLAUDE.md` and the
existing symlinks point at it). The wheel carries it as package data:

```toml
[tool.hatch.build.targets.wheel.force-include]
"skill" = "workbook/_skills"
```

Checked in a sandbox (2026-12-10): a wheel built this way has
`workbook/_skills/<name>/…`; an editable install also gets a copy in
site-packages, but `workbook.__file__` resolves to `src/workbook/`, where
there is no `_skills`.

So `setup` finds its source like this:

- `Path(workbook.__file__).parent / "_skills"` exists → **packaged install**:
  copy from there.
- otherwise, `Path(workbook.__file__).parents[2] / "skill"` exists →
  **checkout (editable) install**: link to the checkout, so edits are live,
  as today.
- neither → error.

`src/workbook/_skills/` is added to `.gitignore`, in case a build drops it
there.

The Pi image builds the wheel too, and a missing `force-include` source is a
build error: `deploy/pi/Dockerfile` must `COPY skill ./skill` (`.dockerignore`
doesn't exclude it).

### `workbook setup`

```text
workbook setup [--yes] [--check]
```

Where: the Claude Code config dir, `$CLAUDE_CONFIG_DIR` or `~/.claude`.
Three steps; `setup` first works out what each one would change, prints the
plan, asks once (`Apply? [Y/n]`), then writes. `--yes` skips the question.
With no TTY and no `--yes`, it prints the plan and changes nothing.
`--check` prints the plan and exits 1 if anything would change, 0 if
everything is in place. Running it twice changes nothing the second time.

1. **Skills** (`learn`, `workbook-close`) into `<config>/skills/<name>`:
   - missing → copy (packaged) or link (checkout: a symlink on macOS/Linux, a
     directory junction on Windows, which needs no admin rights);
   - a link to this source → in place;
   - a folder `setup` copied before (it holds a `.workbook-setup` marker with
     the version) → replaced with a fresh copy;
   - a link elsewhere, or a folder without the marker → left alone, reported
     with what to do.
2. **Permission** in `<config>/settings.json`: `Bash(workbook *)` in
   `permissions.allow` (the current rule syntax). Already there, or the old
   `Bash(workbook:*)` → in place. A missing file is created. A file that
   doesn't parse as JSON is never rewritten: `setup` prints the line to add.
   Other keys and their order are kept.
3. **`CLAUDE.md` section** in `<config>/CLAUDE.md`, between
   `<!-- workbook:start -->` and `<!-- workbook:end -->`:
   - markers present → the text between them is replaced if it differs from
     this version's (so `update` keeps it current);
   - a `## Workbook` heading without markers → the user's own: left alone,
     reported;
   - otherwise → appended (the file is created if missing).

   The text lives once, in the package (`src/workbook/claude_section.md`),
   and says what the README's Install says today: find and read the task's
   note before planning (by ticket; with no ticket, by branch, with
   `--project`), Decisions are the user's and win, AI choices are context,
   look for existing pieces, use `/workbook-close` when the work is done.

These files are outside the notebook, so they don't go through
`write.write_text`, but they are written the same way (UTF-8, `newline=""`).
Tests use a temporary `CLAUDE_CONFIG_DIR`.

### `workbook update`

- Checkout install → no upgrade: prints «this is a development checkout:
  `git pull`, then `workbook setup`», exit 1.
- Otherwise → runs `uv tool upgrade workbook` (checked in a sandbox: it
  installs the new commit even when the version number didn't change), then
  runs `workbook setup` in a **new process**, so the new code and the new
  skills are used. Missing `uv` → says how to install it.
- Windows risk: `uv` may not be able to replace `workbook.exe` while it runs.
  Not testable on the Mac. If the upgrade fails on Windows, `update` says to
  run the install command again, which is safe to repeat. Added to the
  Windows manual checklist.

### The install scripts

At the repo root, served from GitHub's raw URL:

```bash
curl -LsSf https://raw.githubusercontent.com/ontech7/workbook/main/install.sh | sh
```

```powershell
irm https://raw.githubusercontent.com/ontech7/workbook/main/install.ps1 | iex
```

Both do the same, each step printed:

1. git missing → stop, say how to get it (Git for Windows on Windows, which
   Claude Code needs anyway for Git Bash).
2. uv missing → install it with Astral's official installer.
3. workbook already installed from a checkout → stop: «development checkout,
   use `git pull` and `workbook setup`».
4. `uv tool install --python 3.13 --force git+https://github.com/ontech7/workbook`
   (uv downloads Python 3.13 if needed, so Python is no longer a
   prerequisite).
5. Run `setup` through the full path of the executable (`uv tool dir --bin`),
   because the bin dir may not be on `PATH` in this shell yet. In `install.sh`
   stdin is the script, so `setup`'s question reads from `/dev/tty`; with no
   `/dev/tty` the script prints «now run `workbook setup`» instead.
6. bin dir not on `PATH` → say so and suggest `uv tool update-shell`.

Running a script again reinstalls the latest version and reruns `setup`.

### The skills' «workbook not found» message

`skill/learn/SKILL.md` (Preflight) tells the user to install with
`uv tool install --editable <path to the workbook repo>`. It points to the
README's install command instead. `tests/test_skill_files.py:470` changes in
the same commit (`product-skills` skill first).

### The README

```text
# workbook                         tagline, two lines, tour.gif
## Why                             one short paragraph, why.svg, <details> text
## Install                         the two one-liners; what they do (4 bullets);
                                   by hand: uv tool install git+… then workbook setup
## Update                          workbook update
## Your first task                 4 steps: /learn <ticket>, Claude executes,
                                   /workbook-close, find it again (TUI, search);
                                   one screenshot
## More                            workbook help · docs/guide.md · docs/sync.md ·
                                   docs/development.md
```

Moves, with their text unchanged except image paths (`docs/img/…` →
`img/…`) and links between sections:

- `docs/guide.md`: How it works (diagram, kinds of notes), A typical task
  (the full version), When to use what, The book, Now or later?, Recovering
  work done autonomously, What stays yours, The notebook, CLI, TUI.
- `docs/sync.md`: Sync across computers, MCP server.
- `docs/development.md`: Development, Screenshots, Windows (the cross-platform
  note), Manual checks on Windows (with the new install and update checks).

Tests that read `README.md` (`test_skill_files.py`: keywords, branch searches
with `--project`, the book wording, «When to use what» rows) read the page
the text moved to. `test_readme_why_is_an_image_with_a_text_version` stays
on the README; its `"Upgrading" not in text` was about the old migration
notes, and the new section is called «Update».

Pointers to update: the repo `CLAUDE.md` (Commands, Layout with `setup.py`,
`install.sh`, `install.ps1`; the Gotchas «Windows manual checklist in the
README» and the symlink gotcha, which now says `setup` keeps the links), and
the dev skills that send to a README section (`mcp-server`, `git-subprocess`,
`textual-tui`, `open-pr`, `pr-reviewer`).

## Left to the builder

- Module layout (`src/workbook/setup.py` or similar), how the plan is printed.
- How the Windows junction is made (`mklink /J` through `cmd`, or
  `_winapi.CreateJunction`), and how a link's target is compared on each OS.
- Test shape for the install scripts (`shellcheck` if available, a dry-run
  flag, or none beyond the Windows/macOS manual checks).
- Exact README wording, within the outline above.
