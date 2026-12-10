"""Is a piece note still true of the code? Compares the recorded commit with each repo's local main branch.

Read-only git only: rev-parse, cat-file, diff, log. Nothing here fetches, checks out or writes.
"""

import re
import subprocess
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from workbook.note import Note

MAIN_BRANCHES = ("staging", "develop", "main", "master")
WORST_FIRST = ("changed", "maybe_changed", "unknown", "not_merged", "unchanged")
HASH_PATTERN = re.compile(r"[0-9a-fA-F]{4,64}")


@dataclass
class RepoCheck:
    repo: str
    branch: str | None
    commit: str | None
    head: str | None
    status: str
    files: list[str] = field(default_factory=list)
    detail: str = ""


@dataclass
class PieceCheck:
    note_id: str
    root: Path
    status: str
    repos: list[RepoCheck]


def worst(statuses: list[str]) -> str:
    return min(statuses, key=WORST_FIRST.index) if statuses else "unknown"


def _as_list(value: object) -> list[str]:
    if value is None:
        return []
    items = value if isinstance(value, list) else [value]
    return [str(item).strip() for item in items if item is not None and str(item).strip()]


def _git(repo_dir: Path, *args: str) -> subprocess.CompletedProcess:
    command = ["git", "--literal-pathspecs", "-C", str(repo_dir), *args]
    return subprocess.run(command, capture_output=True, text=True, check=False)


def _clean_repo(repo: str) -> str:
    repo = repo.strip().strip("/")
    return repo if repo and repo != "." else "."


def _owner(path: str, repos: list[str]) -> str | None:
    """The recorded repo with the longest prefix of path; "." owns whatever no other repo does."""
    best: str | None = None
    for repo in repos:
        if repo == ".":
            if best is None:
                best = repo
        elif path.startswith(repo + "/") and (best in (None, ".") or len(repo) > len(best)):
            best = repo
    return best


def _relative(path: str, repo: str) -> str:
    return path if repo == "." else path[len(repo) + 1 :]


def _git_failure(result: subprocess.CompletedProcess) -> str:
    message = (result.stderr or result.stdout).strip().splitlines()
    return message[0] if message else f"git exited with {result.returncode}"


def _check_repo(root: Path, repo: str, commit: str, files: list[str], checked: object) -> RepoCheck:
    check = RepoCheck(repo=repo, branch=None, commit=commit, head=None, status="unknown", files=files)
    if not HASH_PATTERN.fullmatch(commit):
        check.detail = f"invalid hash in commits: {commit!r}"
        return check
    repo_dir = root if repo == "." else root / repo
    top = _git(repo_dir, "rev-parse", "--show-toplevel") if repo_dir.is_dir() else None
    if top is None or top.returncode != 0 or Path(top.stdout.strip()).resolve() != repo_dir.resolve():
        check.detail = f"{repo} is not a git repo (folder {repo_dir})"
        return check

    branch = next(
        (name for name in MAIN_BRANCHES if _git(repo_dir, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}").returncode == 0),
        None,
    )
    if branch is None:
        check.detail = f"no local main branch among {', '.join(MAIN_BRANCHES)}"
        return check
    check.branch = branch
    head = _git(repo_dir, "rev-parse", "--short", branch)
    check.head = head.stdout.strip() if head.returncode == 0 else None
    paths = [_relative(path, repo) for path in files]

    if _git(repo_dir, "cat-file", "-e", f"{commit}^{{commit}}").returncode == 0:
        return _compare_commits(repo_dir, check, commit, branch, paths)
    return _compare_since(repo_dir, check, commit, branch, paths, checked)


def _submodule(repo_dir: Path, refs: list[str], path: str) -> str | None:
    """The submodule folder (relative to the repo) that holds path in one of refs, if any."""
    parts = path.split("/")
    for depth in range(1, len(parts)):
        prefix = "/".join(parts[:depth])
        for ref in refs:
            listed = _git(repo_dir, "ls-tree", ref, "--", prefix)
            if listed.returncode == 0 and listed.stdout.startswith("160000 "):
                return prefix
    return None


def _in_submodule(check: RepoCheck, repo_dir: Path, refs: list[str], paths: list[str]) -> list[str]:
    """Details for the paths that sit inside a submodule: their commit belongs to the submodule."""
    details: list[str] = []
    for path in paths:
        folder = _submodule(repo_dir, refs, path)
        if folder is not None:
            from_root = folder if check.repo == "." else f"{check.repo}/{folder}"
            details.append(f"the file {path} is in the submodule {from_root}: record {from_root}@<hash>")
    return details


def _compare_commits(repo_dir: Path, check: RepoCheck, commit: str, branch: str, paths: list[str]) -> RepoCheck:
    not_merged: list[str] = []
    gone: list[str] = []
    present: list[str] = []
    for path in paths:
        on_branch = _git(repo_dir, "cat-file", "-e", f"{branch}:{path}").returncode == 0
        in_commit = _git(repo_dir, "cat-file", "-e", f"{commit}:{path}").returncode == 0
        if on_branch:
            present.append(path)
        elif in_commit:
            not_merged.append(path)
        else:
            gone.append(path)

    statuses: list[str] = []
    details: list[str] = []
    submodule_details = _in_submodule(check, repo_dir, [branch, commit], gone)
    if submodule_details:
        check.status = "unknown"
        check.detail = "; ".join(submodule_details)
        return check
    if gone:
        statuses.append("changed")
        details.append(f"no longer on {branch}: {', '.join(gone)}")
    if not_merged:
        statuses.append("not_merged")
        details.append(f"not on {branch} yet: {', '.join(not_merged)}")
    if present:
        diff = _git(repo_dir, "diff", "--quiet", commit, branch, "--", *present)
        if diff.returncode == 0:
            statuses.append("unchanged")
        elif diff.returncode == 1 and _main_unmoved_since_fork(repo_dir, commit, branch, present):
            statuses.append("not_merged")
            details.append(f"the work of {commit} is not on {branch} yet: {', '.join(present)}")
        elif diff.returncode == 1:
            statuses.append("changed")
            details.append(f"changed between {commit} and {branch}: {', '.join(present)}")
        else:
            statuses.append("unknown")
            details.append(_git_failure(diff))
    check.status = worst(statuses)
    check.detail = "; ".join(details) or f"same in {commit} and {branch}"
    return check


def _main_unmoved_since_fork(repo_dir: Path, commit: str, branch: str, paths: list[str]) -> bool:
    """True when the main branch has not touched paths since commit forked from it: the work is just not merged."""
    fork = _git(repo_dir, "merge-base", commit, branch)
    if fork.returncode != 0 or not fork.stdout.strip():
        return False
    base = fork.stdout.strip()
    if _git(repo_dir, "rev-parse", f"{commit}^{{commit}}").stdout.strip() == base:
        return False
    return _git(repo_dir, "diff", "--quiet", base, branch, "--", *paths).returncode == 0


def _compare_since(
    repo_dir: Path, check: RepoCheck, commit: str, branch: str, paths: list[str], checked: object
) -> RepoCheck:
    if isinstance(checked, date):
        since = checked.isoformat()
    elif isinstance(checked, str) and checked.strip():
        since = checked.strip()
    else:
        check.status = "maybe_changed"
        check.detail = f"commit {commit} is gone and the note has no checked"
        return check
    gone = [path for path in paths if _git(repo_dir, "cat-file", "-e", f"{branch}:{path}").returncode != 0]
    submodule_details = _in_submodule(check, repo_dir, [branch], gone)
    if submodule_details:
        check.detail = "; ".join(submodule_details)
        return check
    if gone:
        check.status = "changed"
        check.detail = f"commit {commit} is gone and {branch} lacks: {', '.join(gone)}"
        return check
    log = _git(repo_dir, "log", f"--since={since} 00:00:00", "--oneline", branch, "--", *paths)
    if log.returncode != 0:
        check.detail = _git_failure(log)
        return check
    commits = [line for line in log.stdout.splitlines() if line.strip()]
    if commits:
        check.status = "maybe_changed"
        check.detail = f"commit {commit} is gone; {len(commits)} commits on {branch} since {since}"
    else:
        check.status = "unchanged"
        check.detail = f"commit {commit} is gone; no commits on {branch} since {since}"
    return check


def check_piece(note: Note, root: Path) -> PieceCheck:
    files = _as_list(note.meta.get("files"))
    if not files:
        missing = RepoCheck(".", None, None, None, "unknown", [], "the note has no files")
        return PieceCheck(note.id, root, "unknown", [missing])

    recorded: dict[str, str] = {}
    checks: list[RepoCheck] = []
    for entry in _as_list(note.meta.get("commits")):
        repo, at, commit = entry.rpartition("@")
        if not at or not commit.strip():
            checks.append(RepoCheck(entry, None, None, None, "unknown", [], f"commits entry without <repo>@<hash>: {entry!r}"))
            continue
        recorded[_clean_repo(repo)] = commit.strip()

    grouped: dict[str, list[str]] = {}
    orphans: list[str] = []
    for path in files:
        owner = _owner(path, list(recorded))
        if owner is None:
            orphans.append(path)
        else:
            grouped.setdefault(owner, []).append(path)

    if orphans:
        checks.append(RepoCheck(".", None, None, None, "unknown", orphans, "no commit recorded for these files"))
    checked = note.meta.get("checked")
    for repo, repo_files in grouped.items():
        checks.append(_check_repo(root, repo, recorded[repo], repo_files, checked))
    return PieceCheck(note.id, root, worst([check.status for check in checks]), checks)
