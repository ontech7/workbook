# Development

## Working on workbook

You need [uv](https://docs.astral.sh/uv/) and git.

```bash
git clone https://github.com/ontech7/workbook && cd workbook
uv tool install --editable .
workbook setup
```

From a checkout, `workbook setup` links the skills into
`~/.claude/skills/` instead of copying them (a directory junction on Windows,
no administrator rights needed), so an edit to `skill/` is live in the next
`/learn`. `workbook update` refuses in a checkout: there, `git pull`, then
`workbook setup`.

```bash
uv sync
uv run pytest -q
uv run ruff check
```

Tests never touch the real notebook or Claude Code's folder: they use
temporary folders (`WORKBOOK_HOME`, `WORKBOOK_CONFIG_HOME`,
`CLAUDE_CONFIG_DIR`). Designs and plans are in `docs/specs/` and
`docs/plans/`.

## Screenshots

The images in the README and the guide come from a made-up notebook (project
`ledger`), never from your own. To regenerate them after a TUI change (needs
Google Chrome and ffmpeg):

```bash
uv run python docs/img/capture.py
```

## Windows

workbook works the same way on Windows, macOS and Linux. On Windows, also
install Git for Windows: Claude Code uses Git Bash, so the skills' heredocs
work.

## Manual checks on Windows

After every change that touches Windows, check by hand on the PC that:

1. `workbook --version` answers and, in a linked repo, `workbook project`
   recognises the project;
2. in Git Bash a note from a heredoc (`workbook new concept --project demo
   --topic test --title "Test" <<'EOF'` … `EOF`) containing «café, naïve ✅»
   is created with the right accents, and that the same command without a
   heredoc doesn't hang;
3. the TUI works from the keyboard: `Enter`, `j`/`k`, `i`, type, `Esc`, `:wq`,
   `Esc`; then `e` opens the editor, `r` the review, and `a` puts the command
   on the clipboard;
4. `workbook doctor` prints the report and a short `/learn` writes its notes;
5. `workbook sync --init …` brings in the other computers' notes, and that after
   a `workbook set` the push starts on its own, with no black windows flashing;
6. with no network `workbook sync --status` says «offline» and, once the network
   is back, the TUI pushes within a minute;
7. `workbook book --project <p>` prints the ✎ of the AI drafts correctly, and
   the TUI's book entry shows its chapters' ✎, ✓ and ↻ marks;
8. for a Windows user without workbook (or with a temporary
   `CLAUDE_CONFIG_DIR`), `install.ps1` installs uv if missing, then workbook;
   `workbook setup` asks once and copies the skills, adds the permission and
   the «Workbook» section; running the install again changes nothing in Claude
   Code and the PowerShell window stays open;
9. `workbook update` upgrades and reruns setup, or, if Windows keeps
   `workbook.exe` locked, says to run the install command again;
10. in a checkout, `workbook setup` makes the skills directory junctions
    (`dir %USERPROFILE%\.claude\skills` shows `<JUNCTION>`), and leaves the
    junctions already there alone.
