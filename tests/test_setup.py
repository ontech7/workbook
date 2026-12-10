import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from conftest import read, write

import workbook.setup as claude_setup  # not `setup_module`: pytest would run it as a module setup hook
from workbook.cli import main
from workbook.setup import (
    MARKER,
    PERMISSION,
    SECTION_END,
    SECTION_START,
    SkillSource,
    plan_setup,
    run_setup,
    section_text,
    skill_source,
)

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def config() -> Path:
    return Path(os.environ["CLAUDE_CONFIG_DIR"])


@pytest.fixture
def packaged(tmp_path: Path) -> SkillSource:
    """A packaged install: the skills copied next to the code."""
    for name in ("learn", "workbook-close"):
        write(tmp_path / "_skills", f"{name}/SKILL.md", f"---\nname: {name}\n---\nv1\n")
    write(tmp_path / "_skills", "learn/references/book.md", "the book\n")
    return SkillSource(tmp_path / "_skills", checkout=False)


def apply(config: Path, source: SkillSource) -> list:
    steps = plan_setup(config, source)
    for step in steps:
        if step.state == "change":
            step.apply()
    return steps


def states(config: Path, source: SkillSource) -> dict[str, str]:
    return {step.what: step.state for step in plan_setup(config, source)}


def test_fresh_setup_installs_everything_and_a_second_run_changes_nothing(config, packaged):
    apply(config, packaged)

    skill = config / "skills" / "learn"
    assert not skill.is_symlink()
    assert read(skill / "references" / "book.md") == "the book\n"
    assert (skill / MARKER).is_file()
    settings = json.loads(read(config / "settings.json"))
    assert settings["permissions"]["allow"] == [PERMISSION]
    claude = read(config / "CLAUDE.md")
    assert claude.startswith(SECTION_START) and SECTION_END in claude
    assert section_text() in claude

    assert set(states(config, packaged).values()) == {"ok"}


def test_a_copy_made_by_setup_is_replaced_by_the_new_version(config, packaged):
    apply(config, packaged)
    write(packaged.path, "learn/SKILL.md", "v2\n")
    write(config / "skills", "learn/stale.md", "left over\n")

    assert states(config, packaged)["skill learn"] == "change"
    apply(config, packaged)

    assert read(config / "skills" / "learn" / "SKILL.md") == "v2\n"
    assert not (config / "skills" / "learn" / "stale.md").exists()


def test_a_skill_folder_setup_did_not_make_is_left_alone(config, packaged):
    write(config / "skills", "learn/SKILL.md", "my own skill\n")

    apply(config, packaged)

    assert states(config, packaged)["skill learn"] == "manual"
    assert read(config / "skills" / "learn" / "SKILL.md") == "my own skill\n"


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need developer mode on Windows")
def test_a_checkout_install_links_the_skills_and_keeps_an_existing_link(config, tmp_path):
    for name in ("learn", "workbook-close"):
        write(tmp_path / "skill", f"{name}/SKILL.md", "live\n")
    checkout = SkillSource(tmp_path / "skill", checkout=True)
    (config / "skills").mkdir()
    (config / "skills" / "learn").symlink_to(checkout.path / "learn", target_is_directory=True)

    apply(config, checkout)

    close = config / "skills" / "workbook-close"
    assert close.is_symlink() and close.resolve() == (checkout.path / "workbook-close").resolve()
    assert states(config, checkout)["skill learn"] == "ok"


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need developer mode on Windows")
def test_a_link_to_another_folder_is_left_alone(config, packaged, tmp_path):
    other = tmp_path / "other"
    write(other, "SKILL.md", "elsewhere\n")
    (config / "skills").mkdir()
    (config / "skills" / "learn").symlink_to(other, target_is_directory=True)

    apply(config, packaged)

    assert states(config, packaged)["skill learn"] == "manual"
    assert (config / "skills" / "learn").resolve() == other.resolve()


def test_permission_is_added_keeping_the_other_settings(config, packaged):
    write(config, "settings.json", json.dumps({"model": "x", "permissions": {"allow": ["Bash(ls *)"], "deny": []}}))

    apply(config, packaged)

    settings = json.loads(read(config / "settings.json"))
    assert list(settings) == ["model", "permissions"]
    assert settings["permissions"] == {"allow": ["Bash(ls *)", PERMISSION], "deny": []}


def test_the_old_permission_syntax_counts_as_in_place(config, packaged):
    write(config, "settings.json", json.dumps({"permissions": {"allow": ["Bash(workbook:*)"]}}))
    assert states(config, packaged)["permission"] == "ok"


def test_settings_that_do_not_parse_are_never_rewritten(config, packaged):
    text = '{\n  // a comment\n  "permissions": {}\n}\n'
    write(config, "settings.json", text)

    apply(config, packaged)

    assert states(config, packaged)["permission"] == "manual"
    assert read(config / "settings.json") == text


def test_the_section_is_appended_to_an_existing_claude_md(config, packaged):
    write(config, "CLAUDE.md", "## Attribution\n\nNone.\n")

    apply(config, packaged)

    text = read(config / "CLAUDE.md")
    assert text.startswith("## Attribution\n\nNone.\n\n" + SECTION_START)
    assert text.endswith(SECTION_END + "\n")


def test_the_section_between_markers_is_updated_and_the_rest_kept(config, packaged):
    old = f"## Mine\n\n{SECTION_START}\n## Workbook\n\nold text\n{SECTION_END}\n\n## After\n"
    write(config, "CLAUDE.md", old)

    apply(config, packaged)

    text = read(config / "CLAUDE.md")
    assert "old text" not in text and section_text() in text
    assert text.startswith("## Mine\n\n") and text.endswith(f"{SECTION_END}\n\n## After\n")


def test_a_hand_written_workbook_section_is_left_alone(config, packaged):
    mine = "## Workbook\n\nmy own rules\n"
    write(config, "CLAUDE.md", mine)

    apply(config, packaged)

    assert states(config, packaged)["CLAUDE.md"] == "manual"
    assert read(config / "CLAUDE.md") == mine


def test_check_exits_1_until_everything_is_in_place(config, packaged, monkeypatch, capsys):
    monkeypatch.setattr(claude_setup, "skill_source", lambda: packaged)
    assert run_setup(yes=False, check=True) == 1
    assert not (config / "settings.json").exists()
    assert run_setup(yes=True, check=False) == 0
    assert run_setup(yes=False, check=True) == 0
    assert "✓ permission" in capsys.readouterr().out


def test_without_a_terminal_and_without_yes_nothing_changes(config, packaged, monkeypatch, capsys):
    monkeypatch.setattr(claude_setup, "skill_source", lambda: packaged)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert run_setup(yes=False, check=False) == 0
    assert not (config / "skills").exists()
    assert "workbook setup --yes" in capsys.readouterr().out


def test_a_no_answer_changes_nothing(config, packaged, monkeypatch):
    monkeypatch.setattr(claude_setup, "skill_source", lambda: packaged)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    assert run_setup(yes=False, check=False, ask=lambda _: "n") == 0
    assert not (config / "CLAUDE.md").exists()


def test_the_cli_runs_setup(config, packaged, monkeypatch):
    monkeypatch.setattr(claude_setup, "skill_source", lambda: packaged)
    assert main(["setup", "--yes"]) == 0
    assert (config / "skills" / "workbook-close" / "SKILL.md").is_file()


def test_this_checkout_is_found_as_the_skill_source():
    source = skill_source()
    assert source == SkillSource(REPO / "skill", checkout=True)


def test_a_packaged_install_uses_its_own_copy(tmp_path):
    (tmp_path / "workbook" / "_skills").mkdir(parents=True)
    assert skill_source(tmp_path / "workbook") == SkillSource(tmp_path / "workbook" / "_skills", checkout=False)


def test_update_from_a_checkout_does_not_upgrade(monkeypatch, capsys):
    monkeypatch.setattr(claude_setup.shutil, "which", lambda name: pytest.fail("must not look for uv"))
    assert main(["update"]) == 1
    assert "git pull" in capsys.readouterr().err


def test_the_wheel_carries_the_skills_and_the_claude_section(tmp_path):
    uv = claude_setup.shutil.which("uv")
    if uv is None:
        pytest.skip("uv not installed")
    subprocess.run([uv, "build", "--wheel", "--out-dir", str(tmp_path), str(REPO)], check=True, capture_output=True)
    names = zipfile.ZipFile(next(tmp_path.glob("*.whl"))).namelist()
    for name in (
        "workbook/_skills/learn/SKILL.md",
        "workbook/_skills/learn/references/book.md",
        "workbook/_skills/workbook-close/SKILL.md",
        "workbook/claude_section.md",
    ):
        assert name in names, name


def test_the_readme_installs_and_updates_with_one_command():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    for script in ("install.sh", "install.ps1"):
        assert (REPO / script).is_file()
        assert f"https://raw.githubusercontent.com/ontech7/workbook/main/{script}" in readme
    assert "workbook update" in readme
    assert len(readme.splitlines()) < 150


def test_a_hand_written_section_with_crlf_is_left_alone(config, packaged):
    mine = "## Attribution\r\n\r\nnone\r\n\r\n## Workbook\r\n\r\nmy own rules\r\n"
    write(config, "CLAUDE.md", mine)

    apply(config, packaged)

    assert states(config, packaged)["CLAUDE.md"] == "manual"
    assert read(config / "CLAUDE.md") == mine


def test_a_crlf_section_file_is_still_up_to_date_on_the_second_run(config, packaged, monkeypatch, tmp_path):
    package = tmp_path / "package"
    lf = (claude_setup.PACKAGE_DIR / "claude_section.md").read_text(encoding="utf-8")
    write(package, "claude_section.md", lf.replace("\n", "\r\n"))
    monkeypatch.setattr(claude_setup, "PACKAGE_DIR", package)

    apply(config, packaged)

    assert "\r" not in read(config / "CLAUDE.md")
    assert states(config, packaged)["CLAUDE.md"] == "ok"


def test_update_runs_setup_with_this_same_install(monkeypatch, packaged):
    calls = []
    monkeypatch.setattr(claude_setup, "skill_source", lambda: packaged)
    monkeypatch.setattr(claude_setup.shutil, "which", lambda name: "/bin/uv" if name == "uv" else "/elsewhere/workbook")
    monkeypatch.setattr(claude_setup.subprocess, "run", lambda command, check: calls.append(command) or subprocess.CompletedProcess(command, 0))

    assert main(["update", "--yes"]) == 0

    assert calls == [["/bin/uv", "tool", "upgrade", "workbook"], [sys.executable, "-m", "workbook.cli", "setup", "--yes"]]


def test_a_hand_written_section_after_a_bom_is_left_alone(config, packaged):
    mine = "\ufeff## Workbook\n\nmy own rules\n"
    write(config, "CLAUDE.md", mine)

    apply(config, packaged)

    assert states(config, packaged)["CLAUDE.md"] == "manual"
    assert read(config / "CLAUDE.md") == mine


def test_a_crlf_claude_md_keeps_crlf(config, packaged):
    write(config, "CLAUDE.md", "## Attribution\r\n\r\nnone\r\n")
    apply(config, packaged)
    text = read(config / "CLAUDE.md")
    assert "\n" not in text.replace("\r\n", "")
    assert states(config, packaged)["CLAUDE.md"] == "ok"

    old = text.replace(section_text().splitlines()[-1], "changed")
    write(config, "CLAUDE.md", old)
    apply(config, packaged)
    assert read(config / "CLAUDE.md") == text


def test_a_claude_md_that_is_not_utf8_is_reported_not_read(config, packaged):
    (config / "CLAUDE.md").write_bytes("## Mine\n".encode("utf-16"))
    assert states(config, packaged)["CLAUDE.md"] == "manual"


def test_a_failed_copy_keeps_the_old_one(config, packaged, monkeypatch):
    apply(config, packaged)
    write(packaged.path, "learn/SKILL.md", "v2\n")

    def broken(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(claude_setup.shutil, "copytree", broken)
    monkeypatch.setattr(claude_setup, "skill_source", lambda: packaged)
    assert run_setup(yes=True, check=False) == 1
    assert "v1" in read(config / "skills" / "learn" / "SKILL.md")


def test_a_change_while_the_question_waits_writes_nothing(config, packaged, monkeypatch):
    monkeypatch.setattr(claude_setup, "skill_source", lambda: packaged)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)

    def answer_after_an_edit(_):
        write(config, "settings.json", json.dumps({"permissions": {"allow": ["Bash(git *)"]}}))
        return "y"

    assert run_setup(yes=False, check=False, ask=answer_after_an_edit) == 1
    assert json.loads(read(config / "settings.json")) == {"permissions": {"allow": ["Bash(git *)"]}}
    assert not (config / "skills").exists()


def test_update_without_uv_says_how_to_install(monkeypatch, packaged, capsys):
    monkeypatch.setattr(claude_setup, "skill_source", lambda: packaged)
    monkeypatch.setattr(claude_setup.shutil, "which", lambda name: None)
    assert main(["update"]) == 1
    assert "#install" in capsys.readouterr().err
