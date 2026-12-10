import argparse
import json
import os
import select
import stat
import sys
import threading
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from workbook import __version__
from workbook.book import STATE_LABELS, Book, book_json, build_book, chapter_numbers
from workbook.doctor import render as render_doctor
from workbook.doctor import run_doctor
from workbook.freshness import PieceCheck, check_piece
from workbook.guide import HELP_TEXT
from workbook.migrate import (
    MigrationError,
    NoteMigration,
    apply_migration,
    plan_migration,
)
from workbook.note import Note
from workbook.paths import workbook_home
from workbook.projects import load_roots, remember_root, resolve_project, set_project
from workbook.review import review_session
from workbook.setup import run_setup, run_update
from workbook.store import InvalidValue, Workbook, WorkbookError
from workbook.sync import (
    SyncError,
    SyncStatus,
    init_repo,
    locked_notebook,
    run_sync,
    spawn_background_sync,
    status_line,
)
from workbook.sync import is_enabled as sync_enabled
from workbook.sync import load_status as load_sync_status
from workbook.templates import KINDS
from workbook.write import append_to_note, merge_tags, new_note, set_fields


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="workbook",
        description="The notebook of what you learn, per project. Full guide: workbook help",
    )
    parser.add_argument("--version", action="version", version=f"workbook {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    project = commands.add_parser("project", help="the project of the current folder")
    project.add_argument("--set", metavar="SLUG", dest="set_slug", help="link the repo folder to a project")
    project.add_argument("--force", action="store_true", help="with --set, change a link that already exists")
    project.add_argument("--json", action="store_true")

    topics = commands.add_parser("topics", help="the topics of a project")
    topics.add_argument("--project", required=True)
    topics.add_argument("--json", action="store_true")

    tags = commands.add_parser("tags", help="the tags used in a project, with how many notes")
    tags.add_argument("--project", required=True)
    tags.add_argument("--merge", nargs=2, metavar=("OLD", "NEW"), help="replace a tag with another in every note of the project")
    tags.add_argument("--json", action="store_true")

    sync_cmd = commands.add_parser("sync", help="sync the notebook with the Pi (commit, pull, push)")
    sync_cmd.add_argument("--init", metavar="ADDRESS", help="link the notebook to the repo on the Pi, the first time")
    sync_cmd.add_argument("--status", action="store_true", help="the state of the last sync, without syncing")
    sync_cmd.add_argument("--background", action="store_true", help=argparse.SUPPRESS)
    sync_cmd.add_argument("--json", action="store_true")

    serve = commands.add_parser("serve", help="read-only MCP server on the notebook (for the Pi)")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--token-file", help="file with the Bearer token (or WORKBOOK_TOKEN_FILE)")
    serve.add_argument("--allowed-host", action="append", default=[], help="accepted Host, e.g. rpi.tailnet.ts.net:* (also WORKBOOK_ALLOWED_HOSTS)")

    review = commands.add_parser("review", help="the questions to review today (review them in the TUI with r)")
    review.add_argument("--project")
    review.add_argument("--json", action="store_true")

    doctor = commands.add_parser("doctor", help="how the notebook is doing: broken notes, lonely tags, dangling links, pieces to recheck, book problems, notes still using Italian headings")  # COMPAT(0.6): remove the last item
    doctor.add_argument("--project")
    doctor.add_argument("--json", action="store_true")

    search = commands.add_parser("search", help="search the notes")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--project")
    search.add_argument("--kind", choices=KINDS)
    search.add_argument("--json", action="store_true")

    book = commands.add_parser("book", help="the book of a project: its chapters in reading order, and the next one to study")
    book.add_argument("--project", required=True)
    book.add_argument("--json", action="store_true")

    show = commands.add_parser("show", help="show a note")
    show.add_argument("id")
    show.add_argument("--json", action="store_true")

    new = commands.add_parser("new", help="create a note from the template (text from stdin)")
    new.add_argument("kind", choices=KINDS)
    new.add_argument("--project", required=True)
    new.add_argument("--title", required=True)
    new.add_argument("--topic")
    new.add_argument("--slug")
    new.add_argument("--meta", action="append", default=[], metavar="K=V")
    new.add_argument("--json", action="store_true")

    append = commands.add_parser("append", help="add text from stdin without touching the existing text")
    append.add_argument("id")
    where = append.add_mutually_exclusive_group(required=True)
    where.add_argument("--section", help="at the end of this section (e.g. Decisions)")
    where.add_argument("--heading", help="as a new dated section at the end")
    append.add_argument("--json", action="store_true")

    set_command = commands.add_parser("set", help="change fields of the header")
    set_command.add_argument("id")
    set_command.add_argument("assignments", nargs="+", metavar="K=V")
    set_command.add_argument("--json", action="store_true")

    check = commands.add_parser("check", help="compare a piece note with the code of the main branch")
    check.add_argument("id")
    check.add_argument("--json", action="store_true")

    migrate = commands.add_parser("migrate", help="move every note from the Italian structure to the English one, once")
    migrate.add_argument("--dry-run", action="store_true", help="list the lines that would change, write nothing")
    migrate.add_argument("--yes", action="store_true", help="without sync, migrate without asking")
    migrate.add_argument("--json", action="store_true")

    setup = commands.add_parser(
        "setup", help="set up Claude Code: the /learn and /workbook-close skills, the permission, the CLAUDE.md section"
    )
    setup.add_argument("--yes", action="store_true", help="apply without asking")
    setup.add_argument("--check", action="store_true", help="only show what would change (exit code 1 if something would)")

    update = commands.add_parser("update", help="update workbook to the latest version, then run setup")
    update.add_argument("--yes", action="store_true", help="run setup without asking")

    commands.add_parser("help", help="the full guide")
    return parser


STDIN_WAIT_SECONDS = 0.5


def _stdin_has_input(stdin) -> bool:
    """True when reading stdin will not block forever: a file, or a pipe/socket with data or EOF ready."""
    try:
        fd = stdin.fileno()
    except (AttributeError, OSError, ValueError):
        return True
    try:
        mode = os.fstat(fd).st_mode
    except OSError:
        return False
    if stat.S_ISREG(mode):
        return True
    if stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode):
        ready, _, _ = select.select([fd], [], [], STDIN_WAIT_SECONDS)
        return bool(ready)
    return False


def _is_windows() -> bool:
    return os.name == "nt"


def _read_with_timeout(stream, timeout: float) -> str | None:
    """Read stream to the end if its first character arrives within timeout, else None.

    For Windows, where select() works only on sockets: a helper thread waits for the first
    character (or EOF), so an idle open pipe never blocks the command.
    """
    first: list[str] = []
    reader = threading.Thread(target=lambda: first.append(stream.read(1)), daemon=True)
    reader.start()
    reader.join(timeout)
    if reader.is_alive() or not first or not first[0]:
        return None
    return first[0] + stream.read()


def read_stdin() -> str | None:
    """The body passed on stdin (heredoc, pipe, file), or None. Never waits on an idle stdin."""
    stdin = sys.stdin
    if stdin is None or stdin.isatty():
        return None
    if _is_windows():
        data = _read_with_timeout(stdin, STDIN_WAIT_SECONDS)
    elif _stdin_has_input(stdin):
        data = stdin.read()
    else:
        return None
    return data if data and data.strip() else None


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def _written(note: Note) -> dict[str, Any]:
    return {"id": note.id, "path": str(note.path), "warning": note.warning}


def _hit_json(hit, chapter: int | None = None) -> dict[str, Any]:
    note = hit.note
    meta = note.meta
    return {
        "id": note.id,
        "title": note.title,
        "kind": note.kind,
        "project": note.project,
        "topic": note.topic,
        "path": str(note.path),
        "ticket": meta.get("ticket"),
        "status": meta.get("status"),
        "understanding": meta.get("understanding"),
        "bookmark": bool(meta.get("bookmark")),
        "branch": meta.get("branch"),
        "origin": meta.get("origin"),
        "chapter": chapter,
        "snippet": hit.snippet,
        "summary": hit.summary,
        "warning": note.warning,
    }


def _book_text(book: Book) -> str:
    if not book.chapters:
        return f"{book.project} has no book yet: ask /learn to build one"
    lines = [f"{book.project} · book: {book.studied} of {book.total} studied"]
    for item in book.chapters:
        label = STATE_LABELS[item.state]
        checked = item.note.meta.get("checked")
        if checked not in (None, ""):
            label += f" · checked {checked}"
        lines.append(f"  {item.number}. {item.note.title}  {label}" if item.number else f"  {item.note.title}  {label}")
    if book.next:
        lines.append(f"next: {book.next.number}. {book.next.note.title} ({book.next.note.id})")
    elif any(item.in_cycle and item.state == "ai_draft" for item in book.chapters):
        lines.append("next: none, some chapters require each other: run workbook doctor")
    elif book.total == 0:
        lines.append("next: none, every chapter is retired")
    elif book.studied == book.total:
        lines.append("next: none, every chapter is studied")
    else:
        lines.append("next: none, the remaining chapters wait on others")
    return "\n".join(lines)


def _chapter_numbers_of(wb: Workbook, hits) -> dict[str, int]:
    """The numbers of the chapters among the hits: one read of the book per project."""
    numbers: dict[str, int] = {}
    for project in sorted({hit.note.project for hit in hits if hit.note.kind == "chapter"}):
        numbers.update(chapter_numbers(wb, project))
    return numbers


def _check(wb: Workbook, home: Path, note_id: str) -> PieceCheck:
    resolution = resolve_project(Path.cwd(), home)
    if resolution.root is None:
        raise WorkbookError("you are not in a project folder: run it from the project folder")
    note = wb.get(note_id)
    if note.kind != "piece":
        raise WorkbookError(f"{note.id} is not a piece (kind {note.kind}): check works only on piece notes")
    if resolution.project != note.project:
        here = resolution.project or "no project"
        raise WorkbookError(
            f"{note.id} belongs to project {note.project}, but this folder is {here}: "
            "run it from the project folder"
        )
    remember_root(note.project, resolution.root)
    return check_piece(note, resolution.root)


def _check_json(result: PieceCheck) -> dict[str, Any]:
    return {
        "id": result.note_id,
        "root": str(result.root),
        "status": result.status,
        "repos": [
            {
                "repo": repo.repo,
                "branch": repo.branch,
                "commit": repo.commit,
                "head": repo.head,
                "status": repo.status,
                "files": repo.files,
                "detail": repo.detail,
            }
            for repo in result.repos
        ],
    }


SYNC_HELP = (
    "to resolve it by hand: cd into the notebook, git pull --rebase, fix the files listed "
    "(keep the right text and remove the markers <<<<<<< ======= >>>>>>>), git add <file>, "
    "git -c core.editor=true rebase --continue, then workbook sync"
)


def sync_problem(status: SyncStatus) -> str | None:
    """A line for doctor when the sync needs attention."""
    if status.state == "conflict":
        return f"notebook: {status_line(status)[2:]}\n  {SYNC_HELP}"
    if status.state in ("failed", "offline") or status.pending:
        return f"notebook: {status_line(status)[2:]}"
    return None


def _sync(args: argparse.Namespace, home: Path) -> int:
    if args.init:
        status = init_repo(home, args.init)
    elif args.status:
        status = load_sync_status() if sync_enabled(home) else SyncStatus(state="off")
    elif not sync_enabled(home):
        if args.background:
            return 0
        raise InvalidValue("the notebook is not linked to the Pi: workbook sync --init <repo address>")
    else:
        status = run_sync(home, background=args.background)
    if args.background:
        return 0
    if args.json:
        _print_json(asdict(status))
    else:
        print(status_line(status) or "the notebook is not linked to the Pi")
        if status.state == "conflict":
            print(SYNC_HELP)
    return 0 if status.state in ("ok", "off") or args.status else 1


MIGRATE_MESSAGE = "migrate notes to English structure"


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _counts(migrations: list[NoteMigration]) -> str:
    lines = sum(len(item.changes) for item in migrations)
    return f"{_plural(len(migrations), 'note')} ({_plural(lines, 'line')})"


def _migration_json(
    migrations: list[NoteMigration],
    dry_run: bool,
    status: SyncStatus | None,
    skipped: list[NoteMigration] | None = None,
) -> dict[str, Any]:
    return {
        "dry_run": dry_run,
        "notes": [
            {"id": item.id, "path": str(item.path), "changes": [asdict(change) for change in item.changes]}
            for item in migrations
        ],
        "changed_notes": len(migrations),
        "changed_lines": sum(len(item.changes) for item in migrations),
        "skipped": [{"id": item.id, "path": str(item.path)} for item in skipped or []],
        "sync": asdict(status) if status else None,
    }


def _sync_refusal(status: SyncStatus) -> str:
    detail = status.state
    if status.files:
        detail += f" on {', '.join(status.files)}"
    if status.message:
        detail += f": {status.message}"
    return (
        f"the notebook's sync is not in order ({detail}). "
        "Fix it with workbook sync, then run migrate again; nothing was changed"
    )


def _confirm_migration(count: int) -> bool:
    """Ask on a terminal; anywhere else (a script, a pipe) --yes is needed."""
    stdin = sys.stdin
    if stdin is None or not stdin.isatty():
        raise WorkbookError("not a terminal: pass --yes to migrate without asking")
    print(f"Migrate {_plural(count, 'note')}? [y/N] ", end="", file=sys.stderr, flush=True)
    return stdin.readline().strip().lower() in ("y", "yes")


def _preview_migration(args: argparse.Namespace, wb: Workbook, synced: bool) -> int:
    """--dry-run: the notes on this machine as they are, no sync, nothing written."""
    if synced:
        print("workbook: dry run, not synced first: this previews the notes on this machine.", file=sys.stderr)
    plan = _plan(wb)
    if args.json:
        _print_json(_migration_json(plan, True, None))
    elif not plan:
        print("Nothing to migrate.")
    else:
        for item in plan:
            print(item.id)
            for change in item.changes:
                print(f"  line {change.line}")
                print(f"  - {change.before}")
                print(f"  + {change.after}")
        print(f"{_counts(plan)} to migrate.")
    return 0


@dataclass
class _Applied:
    written: list[NoteMigration]
    committed: bool = False
    commit_error: str | None = None
    failure: MigrationError | None = None


def _apply_and_commit(plan: list[NoteMigration], home: Path, synced: bool) -> _Applied:
    """Write the plan and, with sync on, commit it, both under the sync lock so no other sync commits half of it.

    A write failure stops the writing; what was written before it is still committed. A commit failure
    is recorded next to it, so the caller can report both.
    """
    try:
        with locked_notebook(home) if synced else nullcontext(None) as commit:
            try:
                result = _Applied(apply_migration(plan))
            except MigrationError as error:
                result = _Applied(error.applied, failure=error)
            if commit is not None and result.written:
                try:
                    result.committed = commit(MIGRATE_MESSAGE)
                except SyncError as error:
                    result.commit_error = str(error)
    except SyncError as error:  # the lock: nothing has been written yet
        raise WorkbookError(f"{error}; nothing was changed") from error
    return result


def _write_failure(failure: MigrationError, result: _Applied, synced: bool) -> str:
    count = len(result.written)
    if not count:
        done = "No note was migrated before it."
    elif result.committed:
        done = f"{_plural(count, 'note')} migrated before it, committed."
    else:
        done = f"{_plural(count, 'note')} migrated before it."
    if result.commit_error:
        done += f" The commit did not work: {result.commit_error}."
    check = ""
    if failure.writing:
        history = " (its previous version is in the git history)" if synced else ""
        check = f" Check {failure.path}: the failed write may have cut it short{history}."
    return (
        f"could not migrate {failure.path}: {failure.reason}. {done}{check} "
        "Running workbook migrate again is safe: it changes only what is still Italian."
    )


def _plan(wb: Workbook) -> list[NoteMigration]:
    try:
        return plan_migration(wb)
    except MigrationError as error:
        raise WorkbookError(f"could not read {error.path}: {error.reason}; nothing was changed") from error


def _migrate(args: argparse.Namespace, wb: Workbook, home: Path) -> int:
    """Sync first (it must end ok), migrate, then commit and sync again; without sync, ask first."""
    synced = sync_enabled(home)
    if args.dry_run:
        return _preview_migration(args, wb, synced)
    status: SyncStatus | None = None
    if synced:
        status = run_sync(home)
        if status.state != "ok":
            raise WorkbookError(_sync_refusal(status))
    plan = _plan(wb)
    if not plan:
        if args.json:
            _print_json(_migration_json(plan, False, status))
        else:
            print("Nothing to migrate.")
        return 0
    if not synced:
        print(
            "workbook: this notebook has no sync, so there is no git history to go back to. "
            "Copy the notebook folder first if you want a backup.",
            file=sys.stderr,
        )
        if not args.yes and not _confirm_migration(len(plan)):
            print("Nothing migrated.", file=sys.stderr)
            return 1
    result = _apply_and_commit(plan, home, synced)
    if result.failure is not None:
        raise WorkbookError(_write_failure(result.failure, result, synced)) from result.failure
    if result.commit_error:
        raise WorkbookError(f"notes migrated, but the commit did not work: {result.commit_error}")
    applied = result.written
    if synced:
        status = run_sync(home)
    written = {item.path for item in applied}
    skipped = [item for item in plan if item.path not in written]
    if args.json:
        _print_json(_migration_json(applied, False, status, skipped))
    else:
        print(f"Migrated {_counts(applied)}.")
    for item in skipped:
        print(
            f"workbook: skipped {item.path}: it changed since the plan (gone, not UTF-8, or nothing left to migrate)",
            file=sys.stderr,
        )
    if synced and applied and not result.committed:
        print(
            "workbook: the migration is not in its own commit: its changes were already committed by another sync",
            file=sys.stderr,
        )
    if status is not None and status.state != "ok":
        print(
            f"workbook: notes migrated and committed here, but the sync did not finish ({status.state}): "
            "run workbook sync",
            file=sys.stderr,
        )
        return 1
    return 0


def _run(args: argparse.Namespace) -> int:
    home = workbook_home()
    wb = Workbook(home)
    today = date.today()

    if args.command == "project":
        if args.set_slug:
            result = set_project(Path.cwd(), home, args.set_slug, force=args.force)
        else:
            result = resolve_project(Path.cwd(), home)
        if result.project and result.root:
            remember_root(result.project, result.root)
        data = {
            "project": result.project,
            "folder": result.folder,
            "suggestion": result.suggestion,
            "in_repo": result.in_repo,
            "home": str(home),
            "root": str(result.root) if result.root else None,
        }
        if args.json:
            _print_json(data)
        elif result.project:
            print(f"project: {result.project} (folder {result.folder})")
        else:
            print(f"no project for {result.folder}; suggested: {result.suggestion}")
            print(f"  → workbook project --set {result.suggestion}")
        return 0

    if args.command == "topics":
        topics = wb.topics(args.project)
        if args.json:
            _print_json({"project": args.project, "topics": topics})
        else:
            print("\n".join(topics) if topics else f"no topics in {args.project}")
        return 0

    if args.command == "review":
        questions = review_session(wb, today, project=args.project)
        if args.json:
            _print_json(
                {
                    "date": today,
                    "questions": [
                        {"id": q.note_id, "title": q.title, "question": q.question, "answer": q.answer, "feedback": q.feedback}
                        for q in questions
                    ],
                }
            )
        elif not questions:
            print("nothing to review today")
        else:
            for number, question in enumerate(questions, 1):
                print(f"{number}. {question.question}  ({question.note_id})")
            print("Review in the TUI: workbook, then r.")
        return 0

    if args.command == "doctor":
        reports = run_doctor(wb, project=args.project, roots=load_roots())
        sync_state = load_sync_status() if sync_enabled(home) else None
        if args.json:
            data: dict[str, Any] = {"projects": [report.as_json() for report in reports]}
            data["sync"] = asdict(sync_state) if sync_state else None
            _print_json(data)
        else:
            print(render_doctor(reports) or "no projects in the notebook")
            problem = sync_problem(sync_state) if sync_state else None
            if problem:
                print(problem)
        return 0

    if args.command == "sync":
        return _sync(args, home)

    if args.command == "migrate":
        return _migrate(args, wb, home)

    if args.command == "serve":
        from workbook import server

        token_file = args.token_file or os.environ.get("WORKBOOK_TOKEN_FILE")
        if not token_file:
            raise InvalidValue("serve needs a token: --token-file <file> or WORKBOOK_TOKEN_FILE")
        from_env = [host.strip() for host in os.environ.get("WORKBOOK_ALLOWED_HOSTS", "").split(",") if host.strip()]
        server.serve(
            home, host=args.host, port=args.port, token_file=Path(token_file), allowed_hosts=from_env + args.allowed_host
        )
        return 0

    if args.command == "tags" and args.merge:
        old, new = args.merge
        changed, skipped = merge_tags(wb, args.project, old, new, today=today)
        if args.json:
            _print_json({"project": args.project, "from": old, "to": new, "changed": changed, "skipped": skipped})
        else:
            print(f"{old} → {new}: {_plural(len(changed), 'note')} changed" + (f" ({', '.join(changed)})" if changed else ""))
            if skipped:
                print(f"skipped, broken header: {', '.join(skipped)}")
        if changed:
            spawn_background_sync(home)
        return 0

    if args.command == "tags":
        counted = wb.tags(args.project)
        if args.json:
            _print_json({"project": args.project, "tags": [{"tag": tag, "count": count} for tag, count in counted]})
        else:
            print("\n".join(f"{tag} ({count})" for tag, count in counted) if counted else f"no tags in {args.project}")
        return 0

    if args.command == "book":
        book = build_book(wb, args.project)
        if args.json:
            _print_json(book_json(book))
        else:
            print(_book_text(book))
        return 0

    if args.command == "search":
        hits = wb.search(args.query, project=args.project, kind=args.kind)
        numbers = _chapter_numbers_of(wb, hits)
        if args.json:
            _print_json(
                {"query": args.query, "results": [_hit_json(hit, numbers.get(hit.note.id)) for hit in hits]}
            )
        elif not hits:
            print("no notes found")
        else:
            for hit in hits:
                mark = " ⚠" if hit.note.warning else ""
                number = numbers.get(hit.note.id)
                title = f"{number}. {hit.note.title}" if number else hit.note.title
                print(f"{hit.note.id}  {title}{mark}")
                if hit.summary:
                    print(f"    {hit.summary}")
        return 0

    if args.command == "show":
        note = wb.get(args.id)
        if args.json:
            _print_json(
                {
                    "id": note.id,
                    "path": str(note.path),
                    "project": note.project,
                    "topic": note.topic,
                    "kind": note.kind,
                    "title": note.title,
                    "meta": note.meta,
                    "body": note.body,
                    "warning": note.warning,
                }
            )
        else:
            with note.path.open(encoding="utf-8", newline="") as handle:
                sys.stdout.write(handle.read())
        return 0

    if args.command == "check":
        result = _check(wb, home, args.id)
        if args.json:
            _print_json(_check_json(result))
        else:
            print(f"{result.note_id}: {result.status}")
            for repo in result.repos:
                where = f"{repo.repo} ({repo.branch})" if repo.branch else repo.repo
                print(f"  {where}: {repo.status} — {repo.detail}")
        return 0

    if args.command == "new":
        note = new_note(
            wb, args.kind, args.project, args.title,
            topic=args.topic, slug=args.slug, assignments=args.meta, body=read_stdin(), today=today,
        )
    elif args.command == "append":
        text = read_stdin()
        if text is None:
            raise InvalidValue("the text to add is needed on stdin (e.g. with <<'EOF' … EOF)")
        note = append_to_note(wb, args.id, text, section=args.section, heading=args.heading, today=today)
    elif args.command == "set":
        note = set_fields(wb, args.id, args.assignments, today=today)
    else:
        raise InvalidValue(f"unknown command: {args.command}")
    spawn_background_sync(home)

    if args.json:
        _print_json(_written(note))
    else:
        print(f"{note.id}  {note.path}")
    if note.warning:
        print(f"workbook: warning, {note.warning}", file=sys.stderr)
    return 0


def _utf8_streams() -> None:
    """Piped stdin/stdout/stderr in UTF-8 (on Windows Python would use the ANSI code page)."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        isatty = getattr(stream, "isatty", None)
        if reconfigure is None or (isatty is not None and isatty()):
            continue
        try:
            reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            continue


def main(argv: list[str] | None = None) -> int:
    _utf8_streams()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        from workbook.tui.app import WorkbookApp

        WorkbookApp(Workbook(workbook_home())).run()
        return 0
    if args.command == "help":
        print(HELP_TEXT)
        return 0
    if args.command == "setup":
        return run_setup(yes=args.yes, check=args.check)
    if args.command == "update":
        return run_update(yes=args.yes)
    try:
        return _run(args)
    except WorkbookError as error:
        print(f"workbook: {error}", file=sys.stderr)
        return error.exit_code
    except SyncError as error:
        print(f"workbook: sync failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
