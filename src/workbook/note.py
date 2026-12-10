from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from workbook.templates import KINDS

TASKS_FOLDER = "tasks"
BOOK_FOLDER = "book"

MISSING_HEADER = "missing header"
UNCLOSED_HEADER = "unclosed header: the closing --- line is missing"
INVALID_HEADER = "invalid header"
NOT_UTF8 = "file not in UTF-8: it can be read, but not changed from the CLI"


@dataclass
class Note:
    id: str
    path: Path
    project: str
    topic: str | None
    kind: str
    meta: dict[str, Any]
    body: str
    header_text: str
    has_header: bool
    header_broken: bool
    warning: str | None
    writable: bool = True

    @property
    def title(self) -> str:
        title = self.meta.get("title")
        if isinstance(title, str) and title.strip():
            return title
        return self.path.stem

    @property
    def ai_written(self) -> bool:
        """Written by the AI and not yet studied in a /learn round (origin: ai)."""
        return self.meta.get("origin") == "ai"


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data: Any) -> bool:
        return True


def _represent_list(dumper: yaml.SafeDumper, data: list) -> yaml.Node:
    return dumper.represent_sequence("tag:yaml.org,2002:seq", data, flow_style=True)


_Dumper.add_representer(list, _represent_list)


def _is_delimiter(line: str) -> bool:
    return line in ("---\n", "---\r\n")


def split_front_matter(text: str) -> tuple[str, str | None, str]:
    """Return (header_text, header_yaml, body); header_yaml is None when there is no closed header."""
    lines = text.splitlines(keepends=True)
    if not lines:
        return "", None, text
    first = lines[0].removeprefix("﻿")
    if not _is_delimiter(first):
        return "", None, text
    for index in range(1, len(lines)):
        if _is_delimiter(lines[index]):
            header_text = "".join(lines[: index + 1])
            header_yaml = "".join(lines[1:index])
            body = "".join(lines[index + 1 :])
            return header_text, header_yaml, body
    return "", None, text


def _starts_with_delimiter(text: str) -> bool:
    first = text.removeprefix("﻿").splitlines(keepends=True)[:1]
    return bool(first) and _is_delimiter(first[0])


def _location(path: Path, root: Path) -> tuple[str, str | None, str]:
    parts = path.relative_to(root).parts
    project = parts[0]
    folder = parts[1] if len(parts) > 2 else None
    inferred_kind = {TASKS_FOLDER: "task", BOOK_FOLDER: "chapter"}.get(folder, "concept")
    topic = None if folder in (TASKS_FOLDER, BOOK_FOLDER) else folder
    return project, topic, inferred_kind


def _read_text(path: Path) -> tuple[str, bool]:
    """The file's text and whether it is valid UTF-8 (otherwise decoded with replacements)."""
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8"), True
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace"), False


def parse_note(path: Path, root: Path) -> Note:
    text, is_utf8 = _read_text(path)
    project, topic, inferred_kind = _location(path, root)
    header_text, header_yaml, body = split_front_matter(text)
    meta: dict[str, Any] = {}
    has_header = False
    header_broken = False
    warning: str | None = None

    if header_yaml is None:
        if _starts_with_delimiter(text):
            header_broken = True
            warning = UNCLOSED_HEADER
        else:
            warning = MISSING_HEADER
    else:
        try:
            loaded = yaml.safe_load(header_yaml)
        except Exception as error:  # noqa: BLE001 - any header the user broke by hand must stay readable
            header_broken = True
            first_line = str(error).splitlines()[0] if str(error) else type(error).__name__
            warning = f"{INVALID_HEADER}: {first_line}"
        else:
            if loaded is None:
                loaded = {}
            if isinstance(loaded, dict):
                meta = {str(key): value for key, value in loaded.items()}
                has_header = True
            else:
                header_broken = True
                warning = f"{INVALID_HEADER}: not a key: value mapping"

    if not is_utf8:
        warning = NOT_UTF8 if warning is None else f"{NOT_UTF8}; {warning}"
    header_kind = meta.get("kind")
    kind = header_kind if header_kind in KINDS else inferred_kind
    return Note(
        id=f"{project}/{path.stem}",
        path=path,
        project=project,
        topic=topic,
        kind=kind,
        meta=meta,
        body=body,
        header_text=header_text,
        has_header=has_header,
        header_broken=header_broken,
        warning=warning,
        writable=is_utf8,
    )


def render_note(meta: dict[str, Any], body: str) -> str:
    header = yaml.dump(
        meta,
        Dumper=_Dumper,
        default_flow_style=False,
        sort_keys=False,
        allow_unicode=True,
    )
    return f"---\n{header}---\n{body}"
