"""`workbook setup` and `workbook update`: what Claude Code needs to use workbook, on every OS.

Three things, all in the Claude Code folder (`$CLAUDE_CONFIG_DIR` or `~/.claude`): the two skills,
the `Bash(workbook *)` permission, and a «Workbook» section in `CLAUDE.md`. These files are
outside the notebook, so they don't go through `write.write_text`.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from workbook import __version__

SKILLS = ("learn", "workbook-close")
MARKER = ".workbook-setup"
PERMISSION = "Bash(workbook *)"
KNOWN_PERMISSIONS = {PERMISSION, "Bash(workbook:*)", "Bash(workbook*)"}
SECTION_START = "<!-- workbook:start -->"
SECTION_END = "<!-- workbook:end -->"
HAND_WRITTEN_SECTION = re.compile(r"^#{1,6}[ \t]+workbook[ \t]*\r?$", re.IGNORECASE | re.MULTILINE)
INSTALL_HINT = "see https://github.com/ontech7/workbook#install"

PACKAGE_DIR = Path(__file__).resolve().parent


def claude_dir() -> Path:
    custom = os.environ.get("CLAUDE_CONFIG_DIR")
    if custom:
        return Path(custom).expanduser()
    return Path.home() / ".claude"


@dataclass(frozen=True)
class SkillSource:
    path: Path
    checkout: bool  # True: an editable install from a git checkout, linked so edits are live


def skill_source(package_dir: Path = PACKAGE_DIR) -> SkillSource | None:
    """The packaged copy in a normal install; the checkout's `skill/` in an editable one."""
    packaged = package_dir / "_skills"
    if packaged.is_dir():
        return SkillSource(packaged, checkout=False)
    checkout = package_dir.parents[1] / "skill"
    if checkout.is_dir() and (package_dir.parents[1] / "pyproject.toml").is_file():
        return SkillSource(checkout, checkout=True)
    return None


@dataclass
class Step:
    what: str
    state: str  # "ok": in place · "change": setup will write · "manual": left to the user
    detail: str
    apply: Callable[[], None] | None = None


def plan_setup(config: Path, source: SkillSource) -> list[Step]:
    steps = [_skill_step(config / "skills" / name, source.path / name, source.checkout) for name in SKILLS]
    steps.append(_permission_step(config / "settings.json"))
    steps.append(_section_step(config / "CLAUDE.md"))
    return steps


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _same_path(first: Path, second: Path) -> bool:
    try:
        return first.resolve() == second.resolve()
    except OSError:
        return False


def _tree(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and path.name != MARKER and "__pycache__" not in path.parts
    }


def _skill_step(target: Path, src: Path, link: bool) -> Step:
    what = f"skill {target.name}"
    how = f"link {target} to {src}" if link else f"copy it into {target}"
    if _is_link(target):
        if _same_path(target, src):
            return Step(what, "ok", f"linked to {src}")
        return Step(what, "manual", f"{target} is a link to somewhere else: left as it is (remove it and run workbook setup to use this install)")
    if target.is_dir():
        if not (target / MARKER).is_file():
            return Step(what, "manual", f"{target} was not made by workbook setup: left as it is (remove it and run workbook setup to use this install)")
        if not link and _tree(target) == _tree(src):
            return Step(what, "ok", f"up to date in {target}")
        return Step(what, "change", f"replace the copy: {how}", lambda: _install_skill(target, src, link))
    if target.exists():
        return Step(what, "manual", f"{target} is a file: left as it is")
    return Step(what, "change", how, lambda: _install_skill(target, src, link))


def _install_skill(target: Path, src: Path, link: bool) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if link:
        if target.is_dir() and not _is_link(target):
            shutil.rmtree(target)
        _make_link(target, src)
        return
    # The new copy is complete before the old one goes: a failed copy leaves the old one in place.
    staging = target.with_name(f".{target.name}.workbook-setup-tmp")
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(src, staging, ignore=shutil.ignore_patterns("__pycache__"))
    with (staging / MARKER).open("w", encoding="utf-8", newline="") as handle:
        handle.write(f"copied by workbook setup {__version__}; replaced by the next workbook setup\n")
    # Swap by renames, so the skill is never half there; a leftover old copy is only cleaned up.
    old = target.with_name(f".{target.name}.workbook-setup-old")
    if old.exists():
        shutil.rmtree(old, ignore_errors=True)
    if target.is_dir() and not _is_link(target):
        target.rename(old)
    staging.rename(target)
    shutil.rmtree(old, ignore_errors=True)


def _make_link(target: Path, src: Path) -> None:
    if os.name != "nt":
        target.symlink_to(src, target_is_directory=True)
        return
    # A directory junction: unlike a symlink, it needs no administrator rights or developer mode.
    # CPython's own helper (what its tests use), so no `cmd /c mklink` and no shell quoting of the paths.
    import _winapi

    _winapi.CreateJunction(str(src), str(target))


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def _read(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as handle:
        return handle.read()


def _permission_step(path: Path) -> Step:
    what = "permission"
    if not path.exists():
        data = {"permissions": {"allow": [PERMISSION]}}
        return Step(what, "change", f'create {path} allowing "{PERMISSION}"', lambda: _write(path, _json(data)))
    manual = Step(what, "manual", f'{path} is not plain JSON with a permissions.allow list: add "{PERMISSION}" to permissions.allow by hand')
    try:
        data = json.loads(_read(path))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return manual
    if not isinstance(data, dict):
        return manual
    permissions = data.setdefault("permissions", {})
    if not isinstance(permissions, dict):
        return manual
    allow = permissions.setdefault("allow", [])
    if not isinstance(allow, list):
        return manual
    if KNOWN_PERMISSIONS & {rule for rule in allow if isinstance(rule, str)}:
        return Step(what, "ok", f"workbook commands allowed in {path}")
    allow.append(PERMISSION)
    return Step(what, "change", f'allow "{PERMISSION}" in {path}', lambda: _write(path, _json(data)))


def _json(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _eol(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def section_text() -> str:
    # A Windows checkout may hold the file with CRLF: compare and write it with LF only.
    return _read(PACKAGE_DIR / "claude_section.md").replace("\r\n", "\n").strip()


def _section_block() -> str:
    return f"{SECTION_START}\n{section_text()}\n{SECTION_END}"


def _section_step(path: Path) -> Step:
    what = "CLAUDE.md"
    block = _section_block()
    if not path.exists():
        return Step(what, "change", f"create {path} with the «Workbook» section", lambda: _write(path, block + "\n"))
    try:
        text = _read(path)
    except (OSError, UnicodeDecodeError):
        source = PACKAGE_DIR / "claude_section.md"
        return Step(what, "manual", f"{path} can't be read as UTF-8: add the section by hand, from {source}")
    eol = _eol(text)
    written = block.replace("\n", eol)
    start, end = text.find(SECTION_START), text.find(SECTION_END)
    if start != -1 and end > start:
        current = text[start : end + len(SECTION_END)]
        if current.replace("\r\n", "\n") == block:
            return Step(what, "ok", f"the «Workbook» section in {path} is up to date")
        updated = text[:start] + written + text[end + len(SECTION_END) :]
        return Step(what, "change", f"update the «Workbook» section in {path}", lambda: _write(path, updated))
    if HAND_WRITTEN_SECTION.search(text.lstrip("\ufeff")):
        return Step(what, "manual", f"{path} has its own «Workbook» section: left as it is (to let setup keep it up to date, delete it and run workbook setup)")
    appended = text.rstrip("\r\n") + (eol * 2 if text.strip("\ufeff \t\r\n") else "") + written + eol
    return Step(what, "change", f"add the «Workbook» section to {path}", lambda: _write(path, appended))


MARKS = {"ok": "✓", "change": "+", "manual": "!"}


def render_plan(config: Path, steps: list[Step]) -> str:
    lines = [f"Claude Code folder: {config}"]
    lines += [f"  {MARKS[step.state]} {step.what}: {step.detail}" for step in steps]
    return "\n".join(lines)


def run_setup(*, yes: bool, check: bool, ask: Callable[[str], str] = input) -> int:
    source = skill_source()
    if source is None:
        print(f"workbook: this install has no skills to set up; install workbook again ({INSTALL_HINT})", file=sys.stderr)
        return 1
    config = claude_dir()
    steps = plan_setup(config, source)
    print(render_plan(config, steps))
    changes = [step for step in steps if step.state == "change"]
    if check:
        return 1 if changes else 0
    if not changes:
        print("Nothing to change.")
        return 0
    if not yes:
        if not sys.stdin.isatty():
            print("Nothing changed: run `workbook setup` in a terminal to apply, or `workbook setup --yes`.")
            return 0
        try:
            answer = ask("Apply? [Y/n] ").strip().lower()
        except EOFError:
            answer = "n"
        if answer not in ("", "y", "yes"):
            print("Nothing changed.")
            return 0
        # The files may have changed while the question waited: apply a fresh plan, only if it is the one shown.
        fresh = plan_setup(config, source)
        if [(s.what, s.state, s.detail) for s in fresh] != [(s.what, s.state, s.detail) for s in steps]:
            print("workbook: something changed in the Claude Code folder meanwhile; nothing written, run workbook setup again", file=sys.stderr)
            return 1
        changes = [step for step in fresh if step.state == "change"]
    for step in changes:
        assert step.apply is not None
        try:
            step.apply()
        except OSError as error:
            print(f"workbook: {step.what}: {error}; run workbook setup again", file=sys.stderr)
            return 1
    print("Done. Restart Claude Code to load the skills: /learn and /workbook-close.")
    return 0


def run_update(*, yes: bool) -> int:
    source = skill_source()
    if source is not None and source.checkout:
        print(f"workbook: this is a development checkout ({source.path.parent}): there, git pull, then workbook setup", file=sys.stderr)
        return 1
    uv = shutil.which("uv")
    if uv is None:
        print(f"workbook: uv not found; run the install command again ({INSTALL_HINT})", file=sys.stderr)
        return 1
    upgraded = subprocess.run([uv, "tool", "upgrade", "workbook"], check=False)
    if upgraded.returncode != 0:
        print(f"workbook: the update failed; run the install command again, it is safe to repeat ({INSTALL_HINT})", file=sys.stderr)
        return upgraded.returncode
    # A new process of this same install (not the first `workbook` on PATH), so the new code and skills are set up.
    command = [sys.executable, "-m", "workbook.cli", "setup", *(["--yes"] if yes else [])]
    return subprocess.run(command, check=False).returncode
