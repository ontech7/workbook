import os
from pathlib import Path


def workbook_home() -> Path:
    custom = os.environ.get("WORKBOOK_HOME")
    if custom:
        return Path(custom).expanduser()
    return Path.home() / "workbook"


def _is_windows() -> bool:
    return os.name == "nt"


def config_dir() -> Path:
    """Per-machine settings, outside the synced notebook: %APPDATA%\\workbook, else $XDG_CONFIG_HOME or ~/.config."""
    custom = os.environ.get("WORKBOOK_CONFIG_HOME")
    if custom:
        return Path(custom).expanduser()
    if _is_windows() and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "workbook"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "workbook"
