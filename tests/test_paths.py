from pathlib import Path

from workbook import paths


def test_config_dir_override(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKBOOK_CONFIG_HOME", str(tmp_path / "c"))
    assert paths.config_dir() == tmp_path / "c"


def test_config_dir_per_system(monkeypatch, tmp_path):
    monkeypatch.delenv("WORKBOOK_CONFIG_HOME", raising=False)
    monkeypatch.setattr(paths, "_is_windows", lambda: True)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    assert paths.config_dir() == tmp_path / "Roaming" / "workbook"
    monkeypatch.setattr(paths, "_is_windows", lambda: False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert paths.config_dir() == tmp_path / "xdg" / "workbook"
    monkeypatch.delenv("XDG_CONFIG_HOME")
    assert paths.config_dir() == Path.home() / ".config" / "workbook"
