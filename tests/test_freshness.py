from pathlib import Path

from conftest import write
from helpers import commit_all, git, git_repo

from workbook.freshness import MAIN_BRANCHES, check_piece
from workbook.note import parse_note


def piece(root: Path, files: list[str], commits: list[str], checked: str | None = "2026-12-01"):
    lines = ["title: P", "kind: piece", "project: ledger", "topic: billing"]
    lines.append(f"files: [{', '.join(files)}]")
    lines.append(f"commits: [{', '.join(commits)}]")
    if checked:
        lines.append(f"checked: {checked}")
    path = write(root, "ledger/billing/p.md", "---\n" + "\n".join(lines) + "\n---\n## What it does\n")
    return parse_note(path, root)


def staging_repo(path: Path, files: dict[str, str] | None = None) -> tuple[Path, str]:
    repo = git_repo(path)
    for name, text in (files or {"src/a.ts": "a\n"}).items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    head = commit_all(repo)
    git(repo, "branch", "-m", "staging")
    return repo, head


def test_unchanged_when_main_has_same_content(tmp_path, root):
    repo, head = staging_repo(tmp_path / "mono")
    result = check_piece(piece(root, ["src/a.ts"], [f".@{head}"]), repo)
    assert result.status == "unchanged"
    assert result.repos[0].branch == "staging"
    assert result.repos[0].head == head
    assert result.repos[0].files == ["src/a.ts"]


def test_changed_when_file_differs_on_main(tmp_path, root):
    repo, head = staging_repo(tmp_path / "mono")
    (repo / "src/a.ts").write_text("b\n")
    new_head = commit_all(repo, "change")
    result = check_piece(piece(root, ["src/a.ts"], [f".@{head}"]), repo)
    assert result.status == "changed"
    assert result.repos[0].commit == head
    assert result.repos[0].detail == f"changed between {head} and staging: src/a.ts"
    assert result.repos[0].head == new_head


def test_squash_merge_is_unchanged(tmp_path, root):
    repo, _ = staging_repo(tmp_path / "mono")
    git(repo, "checkout", "-q", "-b", "feat/x")
    (repo / "src/a.ts").write_text("feature\n")
    feature = commit_all(repo, "feature")
    git(repo, "checkout", "-q", "staging")
    (repo / "src/a.ts").write_text("feature\n")
    commit_all(repo, "squash")
    assert check_piece(piece(root, ["src/a.ts"], [f".@{feature}"]), repo).status == "unchanged"


def test_not_merged_when_file_only_in_recorded_commit(tmp_path, root):
    repo, _ = staging_repo(tmp_path / "mono")
    git(repo, "checkout", "-q", "-b", "feat/x")
    (repo / "src/b.ts").write_text("new\n")
    feature = commit_all(repo, "feature")
    git(repo, "checkout", "-q", "staging")
    assert check_piece(piece(root, ["src/b.ts"], [f".@{feature}"]), repo).status == "not_merged"


def test_file_missing_everywhere_is_changed(tmp_path, root):
    repo, head = staging_repo(tmp_path / "mono")
    assert check_piece(piece(root, ["src/gone.ts"], [f".@{head}"]), repo).status == "changed"


def test_missing_commit_falls_back_to_log_since(tmp_path, root):
    repo, _ = staging_repo(tmp_path / "mono")
    result = check_piece(piece(root, ["src/a.ts"], [".@deadbeef"], checked="2026-12-01"), repo)
    assert result.status == "maybe_changed"
    assert "deadbeef" in result.repos[0].detail
    assert check_piece(piece(root, ["src/a.ts"], [".@deadbeef"], checked="2099-01-01"), repo).status == "unchanged"
    assert check_piece(piece(root, ["src/a.ts"], [".@deadbeef"], checked=None), repo).status == "maybe_changed"


def test_no_main_branch_is_unknown(tmp_path, root):
    repo = git_repo(tmp_path / "mono")
    (repo / "a.ts").write_text("a\n")
    head = commit_all(repo)
    git(repo, "branch", "-m", "trunk")
    result = check_piece(piece(root, ["a.ts"], [f".@{head}"]), repo)
    assert result.status == "unknown"
    assert all(branch in result.repos[0].detail for branch in MAIN_BRANCHES)


def test_malformed_commit_entry_is_unknown(tmp_path, root):
    repo, _ = staging_repo(tmp_path / "mono")
    result = check_piece(piece(root, ["src/a.ts"], ["senza-chiocciola"]), repo)
    assert result.status == "unknown"
    assert any("senza-chiocciola" in check.detail for check in result.repos)


def test_hash_that_looks_like_an_option_is_unknown(tmp_path, root):
    repo, _ = staging_repo(tmp_path / "mono")
    result = check_piece(piece(root, ["src/a.ts"], [".@--output=x"]), repo)
    assert result.status == "unknown"
    assert not (repo / "x").exists()


def test_repo_that_is_not_a_git_repo_is_unknown(tmp_path, root):
    repo, head = staging_repo(tmp_path / "mono")
    result = check_piece(piece(root, ["src/a.ts"], [f"src@{head}"]), repo)
    assert result.status == "unknown"
    assert "src" in result.repos[0].detail


def test_file_without_repo_entry_is_unknown(tmp_path, root):
    repo, _head = staging_repo(tmp_path / "mono")
    _nested, nested_head = staging_repo(repo / "services" / "b", {"x.ts": "x\n"})
    result = check_piece(piece(root, ["src/a.ts"], [f"services/b@{nested_head}"]), repo)
    assert result.status == "unknown"
    assert result.repos[0].files == ["src/a.ts"]
    assert "no commit recorded" in result.repos[0].detail


def test_piece_without_files_is_unknown(tmp_path, root):
    repo, head = staging_repo(tmp_path / "mono")
    assert check_piece(piece(root, [], [f".@{head}"]), repo).status == "unknown"


def test_submodule_paths_are_relative_to_their_repo(tmp_path, root):
    inner, _ = staging_repo(tmp_path / "inner", {"x.ts": "x\n"})
    mono, _ = staging_repo(tmp_path / "mono", {"readme.md": "m\n"})
    git(mono, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(inner), "services/a")
    commit_all(mono, "add submodule")
    sub_head = git(mono / "services" / "a", "rev-parse", "--short", "HEAD")
    result = check_piece(piece(root, ["services/a/x.ts"], [f"services/a@{sub_head}"]), mono)
    assert result.status == "unchanged"
    assert result.repos[0].repo == "services/a"
    assert result.repos[0].files == ["services/a/x.ts"]


def test_longest_repo_prefix_wins(tmp_path, root):
    mono, mono_head = staging_repo(tmp_path / "mono", {"src/a.ts": "a\n"})
    _nested, nested_head = staging_repo(mono / "services" / "b", {"x.ts": "x\n"})
    note = piece(root, ["src/a.ts", "services/b/x.ts"], [f".@{mono_head}", f"services/b@{nested_head}"])
    result = check_piece(note, mono)
    assert {check.repo: check.files for check in result.repos} == {".": ["src/a.ts"], "services/b": ["services/b/x.ts"]}
    assert result.status == "unchanged"


def test_worst_status_wins(tmp_path, root):
    mono, mono_head = staging_repo(tmp_path / "mono", {"src/a.ts": "a\n"})
    nested, nested_head = staging_repo(mono / "services" / "b", {"x.ts": "x\n"})
    (nested / "x.ts").write_text("y\n")
    commit_all(nested, "change")
    note = piece(root, ["src/a.ts", "services/b/x.ts"], [f".@{mono_head}", f"services/b@{nested_head}"])
    result = check_piece(note, mono)
    assert {check.repo: check.status for check in result.repos} == {".": "unchanged", "services/b": "changed"}
    assert result.status == "changed"


def test_last_entry_for_a_repo_wins(tmp_path, root):
    repo, old = staging_repo(tmp_path / "mono")
    (repo / "src/a.ts").write_text("b\n")
    new = commit_all(repo, "change")
    result = check_piece(piece(root, ["src/a.ts"], [f".@{old}", f".@{new}"]), repo)
    assert result.status == "unchanged"
    assert result.repos[0].commit == new


def test_missing_commit_and_file_gone_from_main_is_changed(tmp_path, root):
    repo, _ = staging_repo(tmp_path / "mono")
    result = check_piece(piece(root, ["src/never.ts"], [".@deadbeef"], checked="2099-01-01"), repo)
    assert result.status == "changed"
    assert "src/never.ts" in result.repos[0].detail


def test_paths_are_literal_not_globs(tmp_path, root):
    repo, head = staging_repo(tmp_path / "mono", {"app/[id]/page.tsx": "p\n", "app/i/page.tsx": "i\n"})
    (repo / "app/i/page.tsx").write_text("changed\n")
    commit_all(repo, "change the other route")
    assert check_piece(piece(root, ["'app/[id]/page.tsx'"], [f".@{head}"]), repo).status == "unchanged"
    result = check_piece(piece(root, ["'app/[id]/page.tsx'"], [".@deadbeef"], checked="2026-12-01"), repo)
    assert result.status == "maybe_changed"


def test_edited_file_on_unmerged_branch_is_not_merged(tmp_path, root):
    repo, _ = staging_repo(tmp_path / "mono")
    git(repo, "checkout", "-q", "-b", "feat/x")
    (repo / "src/a.ts").write_text("feature\n")
    feature = commit_all(repo, "feature")
    git(repo, "checkout", "-q", "staging")
    note = piece(root, ["src/a.ts"], [f".@{feature}"])
    assert check_piece(note, repo).status == "not_merged"
    (repo / "src/a.ts").write_text("feature\n")
    commit_all(repo, "squash")
    assert check_piece(note, repo).status == "unchanged"
    (repo / "src/a.ts").write_text("later\n")
    commit_all(repo, "later")
    assert check_piece(note, repo).status == "changed"


def test_main_moved_after_the_fork_is_changed(tmp_path, root):
    repo, _ = staging_repo(tmp_path / "mono")
    git(repo, "checkout", "-q", "-b", "feat/x")
    (repo / "src/a.ts").write_text("feature\n")
    feature = commit_all(repo, "feature")
    git(repo, "checkout", "-q", "staging")
    (repo / "src/a.ts").write_text("someone else\n")
    commit_all(repo, "other")
    assert check_piece(piece(root, ["src/a.ts"], [f".@{feature}"]), repo).status == "changed"


def test_submodule_file_under_the_mono_commit_is_unknown(tmp_path, root):
    inner, _ = staging_repo(tmp_path / "inner", {"x.ts": "x\n"})
    mono, _ = staging_repo(tmp_path / "mono", {"readme.md": "m\n"})
    git(mono, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(inner), "services/a")
    mono_head = commit_all(mono, "add submodule")
    result = check_piece(piece(root, ["services/a/x.ts"], [f".@{mono_head}"]), mono)
    assert result.status == "unknown"
    assert "services/a@" in result.repos[0].detail


def test_piece_without_commits_key_is_unknown(tmp_path, root):
    repo, _ = staging_repo(tmp_path / "mono")
    path = write(root, "ledger/billing/p.md", "---\ntitle: P\nkind: piece\nfiles: [src/a.ts]\n---\n")
    result = check_piece(parse_note(path, root), repo)
    assert result.status == "unknown"
    assert "no commit recorded" in result.repos[0].detail
