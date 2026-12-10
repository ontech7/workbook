---
name: open-pr
description: Open a PR for a workbook feature/fix branch toward main. Runs tests and lint, dispatches the pr-reviewer agent (code review and logic review against the spec and workbook's invariants), fixes blocking findings, writes the PR description and opens the PR with gh. Use when a branch is ready, or when the user says "open pr", "apri la pr", "pronta la pr", "self-review".
---

# Open PR (workbook)

Playbook for turning a finished branch into a PR toward `main`. The user
merges; you never merge.

## 1. Pre-checks

- The current branch is not `main`. If it is, stop and propose a branch name.
- Uncommitted work: show `git status --short` and ask whether to commit it
  (Conventional Commits) or leave it out.
- Commit messages follow Conventional Commits and contain no Claude
  attribution (no «Generated with Claude Code», no `Co-Authored-By: Claude`).
  If one does, say so and propose a reword before pushing.
- The branch is based on the current `main` (`git fetch origin main`, then
  `git merge-base --is-ancestor origin/main HEAD`). If not, rebase on
  `origin/main` and resolve conflicts with the user. Never force-push a branch
  that already has a PR without asking.

## 2. Quality gates

```bash
uv run pytest -q
uv run ruff check
```

Both must pass before the review: fix failures first, they are findings
already.

## 3. Self-review

Dispatch the `pr-reviewer` agent. In its prompt give:

- the base (`git merge-base HEAD main`) and the branch name;
- the spec or plan the work implements, if you know it (`docs/specs/…`,
  `docs/plans/…`);
- what the branch is for, in two lines.

Then triage its report:

- **Critical and high**: fix them, then add or adjust a test that would have
  caught each one.
- **Debatable**, or a fix that changes behavior the spec doesn't settle: ask
  the user before changing anything.
- **Medium and low**: fix the ones that are small and inside the branch's
  scope; list the rest for the PR notes.
- **Logic findings against the spec** («missing», «different»): never fix
  them silently. Tell the user what differs and ask whether the code or the
  spec is right.

After fixes, run the gates again. If the fixes were more than a few lines,
dispatch the reviewer again on the new diff (once).

## 4. Windows

If the diff touches any of these, the Windows manual checklist in `docs/development.md` must
be run on the PC before merging: subprocess or git calls, paths, file writes
or encodings, stdout/stderr handling in `cli.py`, the clipboard, the external
editor, sync, the TUI's keys, `setup.py` or the install scripts. Say so in the PR notes.

## 5. The user's workbook

If the user's own `workbook-close` skill is available, run it once now, in
this session (it does nothing when this repo isn't a mapped project).

## 6. Description

In English: short, plain, no filler.

```markdown
## Summary
<one or two sentences: what changes for the user and why>

## Changes
- <bullet per meaningful change>

## How to test
1. <numbered steps a reviewer can follow, including the commands>

## Notes
- Spec: docs/specs/<file> (if any)
- Windows checklist needed: yes/no
- Non-blocking review findings left for later: <list, if any>
```

Omit `Notes` when there is nothing to say.

## 7. Open it

```bash
git push -u origin <branch>
gh pr create --base main --head <branch> --title "<conventional title>" --body "$(cat <<'EOF'
<description>
EOF
)"
```

Reply in Italian with the PR URL, the findings you fixed, and the ones you
left (with why). Don't merge, and don't enable auto-merge.
