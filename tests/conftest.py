from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolated_config(tmp_path_factory, monkeypatch):
    """No test reads or writes the real per-machine config (roots.toml, sync status) or Claude Code's folder."""
    monkeypatch.setenv("WORKBOOK_CONFIG_HOME", str(tmp_path_factory.mktemp("config")))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path_factory.mktemp("claude")))


@pytest.fixture
def root(tmp_path: Path) -> Path:
    path = tmp_path / "workbook"
    path.mkdir()
    return path


def write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return path


def read(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as handle:
        return handle.read()
