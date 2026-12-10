import subprocess

import pytest
from conftest import read, write
from helpers import GIT, commit_all, git_repo

from workbook.projects import (
    load_mapping,
    resolve_project,
    save_mapping,
    set_project,
    suggest_slug,
)
from workbook.store import InvalidValue, WorkbookError


def test_unmapped_repo_suggests_from_folder(tmp_path, root):
    repo = git_repo(tmp_path / "ledger-local-dev")
    result = resolve_project(repo, root)
    assert result.project is None
    assert result.in_repo
    assert result.folder == "ledger-local-dev"
    assert result.suggestion == "ledger"


def test_outside_repo_suggests_general(tmp_path, root):
    folder = tmp_path / "scratch"
    folder.mkdir()
    result = resolve_project(folder, root)
    assert result.project is None
    assert not result.in_repo
    assert result.folder == "scratch"
    assert result.suggestion == "general"


def test_set_then_resolve_from_subdir(tmp_path, root):
    repo = git_repo(tmp_path / "ledger-local-dev")
    subdir = repo / "services" / "x"
    subdir.mkdir(parents=True)
    result = set_project(subdir, root, "ledger")
    assert result.project == "ledger"
    assert load_mapping(root) == {"ledger-local-dev": "ledger"}
    assert (root / "ledger").is_dir()
    assert resolve_project(subdir, root).project == "ledger"


def test_set_rejects_bad_slug(tmp_path, root):
    repo = git_repo(tmp_path / "ledger-local-dev")
    with pytest.raises(InvalidValue):
        set_project(repo, root, "Ledger!")


def test_worktree_like_path_resolves_by_ancestor(tmp_path, root):
    save_mapping(root, {"ledger-local-dev": "ledger"})
    nested = tmp_path / "ledger-local-dev" / ".worktrees" / "LDG-1" / "ledger-api"
    nested.mkdir(parents=True)
    assert resolve_project(nested, root).project == "ledger"


def test_submodule_resolves_to_superproject(tmp_path, root):
    inner = git_repo(tmp_path / "B")
    (inner / "file.txt").write_text("b\n")
    commit_all(inner)
    outer = git_repo(tmp_path / "A")
    (outer / "readme.txt").write_text("a\n")
    commit_all(outer)
    subprocess.run(
        [*GIT, "-c", "protocol.file.allow=always", "-C", str(outer), "submodule", "add", "-q", str(inner), "services/B"],
        check=True,
    )
    result = resolve_project(outer / "services" / "B", root)
    assert result.folder == "A"
    assert result.suggestion == "a"


def test_mapping_roundtrip_odd_names(root):
    mapping = {"Teltonika GH5200": "teltonika", 'a"b': "ab", "back\\slash": "bs"}
    save_mapping(root, mapping)
    assert load_mapping(root) == mapping


def test_missing_mapping_is_empty(root):
    assert load_mapping(root) == {}


def test_invalid_toml_is_tolerated_but_not_overwritten(root):
    broken = "[folders\nbroken = \n"
    path = write(root, "projects.toml", broken)
    assert load_mapping(root) == {}
    with pytest.raises(WorkbookError):
        save_mapping(root, {"x": "y"})
    assert read(path) == broken


def test_suggest_slug():
    assert suggest_slug("atlas-local-dev") == "atlas"
    assert suggest_slug("ledger-mono") == "ledger"
    assert suggest_slug("app-dev") == "app"
    assert suggest_slug("My App") == "my-app"


def test_linked_worktree_outside_repo_resolves_to_main_repo(tmp_path, root):
    repo = git_repo(tmp_path / "acme-local-dev")
    (repo / "f.txt").write_text("x\n")
    commit_all(repo)
    save_mapping(root, {"acme-local-dev": "acme"})
    worktree = tmp_path / "acme-wt-LDG-2"
    subprocess.run([*GIT, "-C", str(repo), "worktree", "add", "-q", str(worktree)], check=True)
    result = resolve_project(worktree, root)
    assert result.project == "acme"
    assert result.root == repo


def test_worktree_of_a_submodule_resolves_to_superproject(tmp_path, root):
    inner = git_repo(tmp_path / "B")
    (inner / "file.txt").write_text("b\n")
    commit_all(inner)
    outer = git_repo(tmp_path / "A-local-dev")
    (outer / "readme.txt").write_text("a\n")
    commit_all(outer)
    subprocess.run(
        [*GIT, "-c", "protocol.file.allow=always", "-C", str(outer), "submodule", "add", "-q", str(inner), "services/B"],
        check=True,
    )
    worktree = tmp_path / "elsewhere" / "B-LDG-3"
    worktree.parent.mkdir()
    subprocess.run([*GIT, "-C", str(outer / "services" / "B"), "worktree", "add", "-q", str(worktree)], check=True)
    result = resolve_project(worktree, root)
    assert result.folder == "A-local-dev"
    assert result.suggestion == "a"
    assert result.root == outer


def test_set_refuses_to_remap_without_force(tmp_path, root):
    repo = git_repo(tmp_path / "acme-local-dev")
    set_project(repo, root, "acme")
    with pytest.raises(WorkbookError):
        set_project(repo, root, "zeta")
    assert load_mapping(root) == {"acme-local-dev": "acme"}
    assert set_project(repo, root, "zeta", force=True).project == "zeta"


def test_resolution_reports_root(tmp_path, root):
    repo = git_repo(tmp_path / "ledger-local-dev")
    (repo / "services" / "a").mkdir(parents=True)
    assert set_project(repo, root, "ledger").root == repo
    assert resolve_project(repo / "services" / "a", root).root == repo
    assert resolve_project(tmp_path, root).root is None


def test_root_of_unmapped_repo_and_mapped_ancestor(tmp_path, root):
    repo = git_repo(tmp_path / "zeta")
    assert resolve_project(repo, root).root == repo
    save_mapping(root, {"ledger-local-dev": "ledger"})
    nested = tmp_path / "ledger-local-dev" / ".worktrees" / "LDG-1"
    nested.mkdir(parents=True)
    assert resolve_project(nested, root).root == tmp_path / "ledger-local-dev"


def test_roots_are_remembered_per_machine(tmp_path):
    from workbook.projects import load_roots, remember_root

    assert load_roots() == {}
    remember_root("ledger", tmp_path / "ledger local")
    remember_root("atlas", tmp_path / 'p"s')
    remember_root("ledger", tmp_path / "mono")
    assert load_roots() == {"ledger": tmp_path / "mono", "atlas": tmp_path / 'p"s'}
