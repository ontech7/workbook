---
name: textual-tui
description: How the workbook TUI is built with Textual 8 and how to change it safely. Use before adding or changing anything in src/workbook/tui/ (screens, bindings, widgets, workers, polling, the vim editor) or its tests, and before using a Textual API the repo doesn't use yet.
---

# Textual in workbook

The TUI is `workbook` with no arguments: `WorkbookApp` in
`src/workbook/tui/app.py`, modal screens in `screens.py`, the vim editor in
`editor.py`, and a **pure view model** in `model.py` (tree entries, overview,
link targets) that has no Textual import and is tested on its own.

Textual changes between majors. For any API not already used in the repo,
query Context7 `/websites/textual_textualize_io` before writing it. Never
write a Textual API from memory.

## How the app is put together

- **Layout**: `compose()` yields a tree on the left (`#left`) and the note on
  the right (`#side` with `#header` and the `Markdown` `#viewer`), the
  `VimEditor` (`#editor`, hidden until `i`), a `CommandLine` for `:w`/`:q`,
  and a status bar (`#status` mode line, `#sync` state). CSS lives in the
  class `CSS` string; theme variables (`$panel`, `$text-muted`, …), never raw
  colors.
- **Modes**: `self.mode` is `tree`, `read`, `NORMAL` or `INSERT`;
  `set_mode()` updates the bottom line from `MODE_LABELS`, which shows them as
  `TREE`, `READING`, `NORMAL` and `INSERT`; every label, binding description
  and toast is English (the «★ Bookmarks» node, the overview headings, ISO
  dates in note headers), and tests assert those exact strings. New key handling
  must respect the mode (keys typed in the editor must not trigger app
  bindings).
- **Bindings**: `BINDINGS` with `Binding(key, action, description)`;
  `key_display` for `/`, `?`, `esc`; `show=False` for bindings the footer
  shouldn't list. An action is `action_<name>`.
- **Modal screens**: subclass `ModalScreen[ResultType]`, return with
  `self.dismiss(value)`, open with `self.push_screen(screen, callback)`. The
  callback receives the result (or `None` on Esc). Follow `SearchScreen` and
  `TagPickerScreen`.
- **Messages to the user**: in the app, prefer `self.say(message, severity)`,
  which also stores `last_message` for tests to assert on; modal screens call
  `self.notify` directly.
- **Refreshing from disk**: `check_for_changes()` runs every `poll_seconds`
  (`set_interval`) and compares `snapshot()` mtimes; after the app itself
  writes, call `refresh_from_disk()`. Rebuilding the tree keeps expanded nodes
  (`_expanded_keys`).
- **Writes from the TUI** go through `workbook.write` (`set_fields`,
  `new_note`, `write_text`), exactly like the CLI. The TUI never writes files
  another way.
- **Sync**: on mount, if the notebook is linked, the app reads the sync state
  and spawns a background sync; `retry_sync` runs every 60 s. Sync runs in a
  separate process (`spawn_background_sync`), never in the TUI's thread.
- **External editor**: `run_editor` wraps `subprocess.run` in
  `with self.suspend():` and falls back when `SuspendNotSupported` is raised
  (Windows terminals, tests).

## Workers (slow work off the UI thread)

Anything that runs git or touches many files (for example `check_pieces` in
the overview) is a thread worker:

```python
@work(exclusive=True, thread=True, group="overview")
def check_pieces(self, data, root):
    lines = [...]                                   # slow work, no UI calls
    if not get_current_worker().is_cancelled:
        self.call_from_thread(self._pieces_checked, data, lines)
```

- `thread=True` is required on a plain (non-async) function, or Textual
  raises.
- **Never touch widgets or reactive attributes from the thread**: hand the
  result back with `self.call_from_thread(...)`.
- Check `get_current_worker().is_cancelled` before handing back;
  `exclusive=True` cancels the previous run in the same `group`.
- The callback re-checks that the result is still wanted (the user may have
  moved to another note): see `_pieces_checked`.

## Tests

```python
async def test_something(root):
    write(root, "demo/topic/note.md", NOTE)
    app = WorkbookApp(Workbook(root))
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        await pilot.press("slash", "q")
        assert app.last_message == "…"
```

- Build the notebook in the `root` fixture (`conftest.write`), never in the
  real `~/workbook`.
- `await pilot.pause()` after anything that changes state (mount, key press,
  tree move); `pilot.pause(0.4)` when waiting for a poll
  (`WorkbookApp(..., poll_seconds=0.1)`).
- Key names: `"slash"`, `"question_mark"`, `"escape"`, `"enter"`, `"space"`;
  `pilot.press(*"text")` types a string.
- Assert on the app's own state (`current_id`, `header_text`, `shown_body`,
  `mode`, `last_message`, `status_text`) rather than on rendered pixels.
- Use `tests/test_tui_app.py`'s `find_node` / `open_note` helpers to reach a
  note in the tree.
- After a visible change, regenerate the README and guide images:
  `uv run python docs/img/capture.py`, then look at the PNGs.

## Gotchas

- `Static(..., markup=False)` for any text that comes from a note: note text
  may contain `[`, which Rich would parse as markup.
- Use `Content.styled(text, "$variable")` for styled one-line text, as
  `_show_sync` does.
- `call_after_refresh` when moving the tree cursor to a node you just
  expanded (`select_note`).
- The theme can change at runtime: the app re-renders the tree on
  `theme_changed_signal`, so colors must come from theme variables.
