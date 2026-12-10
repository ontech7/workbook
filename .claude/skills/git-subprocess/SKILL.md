---
name: git-subprocess
description: How workbook runs git (notebook sync, piece freshness checks, project roots) through subprocess on macOS, Linux and Windows. Use before changing src/workbook/sync.py, freshness.py, projects.py, clipboard.py, or any code that starts a process or runs git.
---

# git and processes in workbook

workbook runs git in three places, with different rights:

| Module | Repo | May write? |
|---|---|---|
| `sync.py` | the notebook (`~/workbook`) | yes: commit, pull --rebase, push; the only writer |
| `freshness.py` (`workbook check`) | the user's code repos | **never**: `rev-parse`, `cat-file`, `ls-tree`, `diff`, `merge-base` only |
| `projects.py` | the user's code repos | **never**: `rev-parse` to find the repo root |

Never `fetch`, `pull`, `checkout`, `switch`, `stash` or `worktree add` in a
user's code repo: the user is working in it.

## Running git

Follow `sync._git`:

```python
subprocess.run(
    ["git", "-C", str(repo), *args],
    capture_output=True, text=True, encoding="utf-8", errors="replace",
    env=dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C"),
    timeout=..., check=False,
)
```

- Always an argument list, never `shell=True`, never a string command.
- `encoding="utf-8"` explicitly: on Windows the default is the ANSI code page
  and note names with accents break. (`freshness._git` and
  `projects.py` still rely on the default: fix them when you touch them.)
- `GIT_TERMINAL_PROMPT=0` so git never waits for a password; `LC_ALL=C` so
  error messages can be matched (`OFFLINE_MARKERS`).
- Network commands get a timeout and `ssh -o ConnectTimeout=8 -o
  BatchMode=yes`; a timeout is returned as exit code 124 with «connection
  timed out», so it classifies as offline.
- `check=False` and inspect `returncode`; turn failures into a status or a
  clear message, never a traceback for the user.

## Sync rules

- One sync at a time: a lock file in `config_dir()` (`sync.lock`), with a
  stale timeout. A write waits for a rebase in progress
  (`wait_for_rebase`, `rebase.lock`) before touching a note.
- A conflict **aborts the rebase**: local commits stay, unsent, no note keeps
  conflict markers, the status becomes `conflict` with the files. Never
  resolve a conflict automatically.
- The status lives in `config_dir()/sync-status.json` (per machine, outside
  the notebook); the TUI and `doctor` read it.
- After every write the CLI spawns a background sync
  (`spawn_background_sync`): a detached process with stdin/stdout/stderr to
  `DEVNULL` and, on Windows, `CREATE_NO_WINDOW` so no console flashes.
- `is_enabled` reads `.git/config` directly: no process just to know whether
  sync is on.

## Tests

- Real git in temporary folders: `tests/helpers.py` (`git_repo`,
  `commit_all`, `git`) with a fixed test identity and `init.defaultBranch=main`.
- In `tests/test_sync.py` the `pi` fixture is a bare repo in `tmp_path`, and
  `machine()` folders linked with `init_repo` play the computers.
- Never call the real `~/workbook`, a real remote or the network.
- Windows behavior that can't run on macOS (console flags, code pages) goes
  on the Windows manual checklist in `docs/development.md`.
