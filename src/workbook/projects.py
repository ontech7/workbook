import os
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path

from workbook.paths import config_dir
from workbook.store import InvalidValue, WorkbookError
from workbook.write import PROJECT_PATTERN, slugify, write_text

MAPPING_FILE = "projects.toml"
ROOTS_FILE = "roots.toml"
GENERAL = "general"
FOLDER_SUFFIXES = ("-local-dev", "-dev", "-mono")


@dataclass
class ProjectResolution:
    project: str | None
    folder: str
    suggestion: str
    in_repo: bool
    root: Path | None


def _mapping_path(root: Path) -> Path:
    return root / MAPPING_FILE


def _read_mapping(root: Path) -> dict[str, str] | None:
    """The [folders] table, {} when the file is missing, None when it is not valid TOML."""
    path = _mapping_path(root)
    if not path.is_file():
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        return None
    folders = data.get("folders", {})
    if not isinstance(folders, dict):
        return None
    return {str(key): str(value) for key, value in folders.items()}


def load_mapping(root: Path) -> dict[str, str]:
    return _read_mapping(root) or {}


def _quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def save_mapping(root: Path, mapping: dict[str, str]) -> None:
    if _read_mapping(root) is None:
        raise WorkbookError(f"{_mapping_path(root)} is not valid: fix it by hand")
    lines = ["[folders]"] + [f"{_quote(key)} = {_quote(mapping[key])}" for key in sorted(mapping)]
    write_text(_mapping_path(root), "\n".join(lines) + "\n")


def _git(cwd: Path, *args: str) -> str | None:
    result = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def repo_root(cwd: Path) -> Path | None:
    """The main checkout this folder belongs to.

    A submodule resolves to its superproject; a linked worktree (anywhere on disk)
    to its main repository, and a linked worktree of a submodule to the superproject.
    """
    top = _git(cwd, "rev-parse", "--show-toplevel")
    if not top:
        return None
    superproject = _git(cwd, "rev-parse", "--show-superproject-working-tree")
    if superproject:
        return repo_root(Path(superproject)) or Path(superproject)
    common = _git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common:
        marker = f"{os.sep}.git{os.sep}modules{os.sep}"
        if marker in common:
            outer = Path(common.split(marker, 1)[0])
            return repo_root(outer) or outer
        if Path(common).name == ".git":
            return Path(common).parent
    return Path(top)


def suggest_slug(folder: str) -> str:
    for suffix in FOLDER_SUFFIXES:
        if folder.endswith(suffix) and len(folder) > len(suffix):
            folder = folder[: -len(suffix)]
            break
    return slugify(folder)


def resolve_project(cwd: Path, root: Path) -> ProjectResolution:
    cwd = cwd.resolve()
    mapping = load_mapping(root)
    repo = repo_root(cwd)
    folder = repo.name if repo else cwd.name
    if repo is not None and repo.name in mapping:
        return ProjectResolution(mapping[repo.name], repo.name, mapping[repo.name], True, repo)
    for candidate in (cwd, *cwd.parents):
        if candidate.name in mapping:
            slug = mapping[candidate.name]
            return ProjectResolution(slug, candidate.name, slug, repo is not None, candidate)
    suggestion = suggest_slug(folder) if repo else GENERAL
    return ProjectResolution(None, folder, suggestion or GENERAL, repo is not None, repo)


def set_project(cwd: Path, root: Path, slug: str, force: bool = False) -> ProjectResolution:
    if not PROJECT_PATTERN.fullmatch(slug):
        raise InvalidValue(f"invalid project: {slug!r} (lowercase letters, digits and hyphens only)")
    cwd = cwd.resolve()
    repo = repo_root(cwd)
    folder = repo.name if repo else cwd.name
    mapping = load_mapping(root)
    current = mapping.get(folder)
    if current and current != slug and not force:
        raise WorkbookError(
            f"the folder {folder} is already linked to project {current}; to change it use --force"
        )
    mapping[folder] = slug
    save_mapping(root, mapping)
    (root / slug).mkdir(parents=True, exist_ok=True)
    return ProjectResolution(slug, folder, slug, repo is not None, repo or cwd)


def load_roots() -> dict[str, Path]:
    """The main root last resolved for each project on this machine (roots.toml in config_dir())."""
    path = config_dir() / ROOTS_FILE
    if not path.is_file():
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        return {}
    roots = data.get("roots", {})
    if not isinstance(roots, dict):
        return {}
    return {str(key): Path(str(value)) for key, value in roots.items()}


def remember_root(project: str, root: Path) -> None:
    roots = load_roots()
    if roots.get(project) == root:
        return
    roots[project] = root
    lines = ["[roots]"] + [f"{_quote(key)} = {_quote(str(roots[key]))}" for key in sorted(roots)]
    write_text(config_dir() / ROOTS_FILE, "\n".join(lines) + "\n")
