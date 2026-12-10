import re
from datetime import date
from typing import Any

CONCEPT_SECTIONS = ("Summary", "Analogy", "Real example", "In the project", "Questions and answers", "Sources")
TASK_SECTIONS = (
    "Goal",
    "Who it's for",
    "What it touches",
    "Cases to cover",
    "Decisions",
    "Questions for colleagues",
    "Open questions",
    "Sources",
)
PIECE_SECTIONS = (
    "What it does",
    "Where it lives",
    "Why it is built this way",
    "Where it comes from",
    "Limits",
    "Where it could be reused",
    "Questions and answers",
    "Sources",
)

CHAPTER_SECTIONS = (
    "Scope",
    "Explanation",
    "In the project",
    "Questions and answers",
    "Open questions",
    "Questions for colleagues",
    "Sources",
)

# Headings the skills add to notes: dated ones (`append --heading`) and plain sections.
DATED_HEADINGS = ("Update", "Deep dive", "Correction", "Verification")
SYSTEM_HEADINGS = (*DATED_HEADINGS, "Progress", "AI choices")

# COMPAT(0.6): remove — Italian structural names, read for one version; `workbook migrate` keeps using the table.
ITALIAN_HEADINGS = {
    "In breve": "Summary",
    "Analogia": "Analogy",
    "Esempio reale": "Real example",
    "Nel progetto": "In the project",
    "Domande e risposte": "Questions and answers",
    "Fonti": "Sources",
    "Obiettivo": "Goal",
    "Per chi": "Who it's for",
    "Cosa tocca": "What it touches",
    "Casi da coprire": "Cases to cover",
    "Decisioni": "Decisions",
    "Domande per i colleghi": "Questions for colleagues",
    "Domande aperte": "Open questions",
    "Cosa fa": "What it does",
    "Dove sta": "Where it lives",
    "Perché è fatto così": "Why it is built this way",
    "Da dove viene": "Where it comes from",
    "Limiti": "Limits",
    "Dove si potrebbe riusare": "Where it could be reused",
    "Aggiornamento": "Update",
    "Approfondimento": "Deep dive",
    "Correzione": "Correction",
    "Verifica": "Verification",
    "Avanzamento": "Progress",
    "Scelte dell'AI": "AI choices",
}

CONCEPT_KEYS = (
    "title", "kind", "project", "topic", "aliases", "tags", "understanding", "bookmark",
    "links", "used_in", "sources", "created", "updated",
)
TASK_KEYS = (
    "title", "kind", "project", "ticket", "branch", "source", "level", "status", "concepts", "pieces",
    "chapters", "artifact", "bookmark", "created", "updated",
)
PIECE_KEYS = (
    "title", "kind", "project", "topic", "aliases", "tags", "files", "commits", "checked", "tickets",
    "understanding", "bookmark", "links", "used_in", "sources", "created", "updated",
)

CHAPTER_KEYS = (
    "title", "kind", "project", "order", "requires", "goal", "aliases", "tags", "understanding", "bookmark",
    "links", "used_in", "sources", "checked", "created", "updated",
)

LIST_FIELDS = frozenset(
    {
        "aliases", "tags", "links", "used_in", "sources", "concepts", "files", "commits", "tickets", "pieces",
        "requires", "chapters", "superseded_by",
    }
)
BOOL_FIELDS = frozenset({"bookmark", "changed_since_studied"})
DATE_FIELDS = frozenset({"created", "checked", "reviewed", "next_review", "retired"})
INT_FIELDS = frozenset({"review_step", "order"})
ENUM_FIELDS = {
    "understanding": frozenset({"base", "solid"}),
    "status": frozenset({"learning", "ready", "done"}),
    "level": frozenset({"low", "medium-low", "medium-high", "high"}),
    "origin": frozenset({"ai"}),
}
CLEARABLE_FIELDS = frozenset({"origin", "retired"})
PROTECTED_FIELDS = frozenset({"kind", "project", "updated"})

KINDS = ("concept", "task", "piece", "chapter")
TOPIC_KINDS = frozenset({"concept", "piece"})

_SECTIONS = {
    "concept": CONCEPT_SECTIONS,
    "task": TASK_SECTIONS,
    "piece": PIECE_SECTIONS,
    "chapter": CHAPTER_SECTIONS,
}
_KEYS = {"concept": CONCEPT_KEYS, "task": TASK_KEYS, "piece": PIECE_KEYS, "chapter": CHAPTER_KEYS}


def sections_for(kind: str) -> tuple[str, ...]:
    return _SECTIONS[kind]


def default_meta(kind: str, project: str, title: str, topic: str | None, today: date) -> dict[str, Any]:
    keys = _KEYS[kind]
    values: dict[str, Any] = {
        "title": title,
        "kind": kind,
        "project": project,
        "topic": topic,
        "understanding": "base",
        "status": "learning",
        "bookmark": False,
        "checked": today,
        "created": today,
        "updated": today,
    }
    return {key: [] if key in LIST_FIELDS else values.get(key) for key in keys}


FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def _fence_open(line: str) -> str | None:
    """The fence (e.g. ``` or ~~~~) a line opens, per CommonMark, or None."""
    match = FENCE_OPEN.match(line.rstrip("\r\n"))
    if not match:
        return None
    fence, info = match.groups()
    if fence[0] == "`" and "`" in info:
        return None
    return fence


def _fence_closes(line: str, fence: str) -> bool:
    stripped = line.rstrip("\r\n")
    indent = len(stripped) - len(stripped.lstrip(" "))
    body = stripped.strip()
    return indent <= 3 and len(body) >= len(fence) and set(body) == {fence[0]}


def heading_indexes(lines: list[str]) -> list[int]:
    """Indexes of level-2 heading lines, ignoring lines inside fenced code blocks."""
    indexes: list[int] = []
    fence: str | None = None
    for index, line in enumerate(lines):
        if fence:
            if _fence_closes(line, fence):
                fence = None
            continue
        opened = _fence_open(line)
        if opened:
            fence = opened
            continue
        if line.startswith("## "):
            indexes.append(index)
    return indexes


def heading_name(line: str) -> str:
    return line[3:].strip()


def _normalized(name: str) -> str:
    return " ".join(name.split()).casefold()


# COMPAT(0.6): remove
_ITALIAN_BY_KEY = {_normalized(italian): english for italian, english in ITALIAN_HEADINGS.items()}


def canonical_heading(name: str) -> str:
    """The English name of an Italian structural heading (case and spaces ignored), else `name` unchanged."""
    return _ITALIAN_BY_KEY.get(_normalized(name), name)  # COMPAT(0.6): remove the lookup, return name


def same_heading(left: str, right: str) -> bool:
    return _normalized(canonical_heading(left)) == _normalized(canonical_heading(right))


def split_sections(body: str) -> tuple[str, list[tuple[str, str]]]:
    lines = body.splitlines(keepends=True)
    indexes = heading_indexes(lines)
    if not indexes:
        return body, []
    preamble = "".join(lines[: indexes[0]])
    sections: list[tuple[str, str]] = []
    for position, start in enumerate(indexes):
        end = indexes[position + 1] if position + 1 < len(indexes) else len(lines)
        sections.append((heading_name(lines[start]), "".join(lines[start + 1 : end])))
    return preamble, sections


def _render_section(name: str, content: str) -> str:
    content = content.strip("\n")
    return f"## {name}\n" + (f"\n{content}\n" if content else "")


def render_body(kind: str, given: str | None) -> str:
    preamble, given_sections = split_sections(given or "")
    remaining = list(given_sections)
    parts: list[str] = []
    for name in sections_for(kind):
        content = ""
        for index, (given_name, given_content) in enumerate(remaining):
            if same_heading(given_name, name):
                content = given_content
                del remaining[index]
                break
        parts.append(_render_section(name, content))
    parts += [_render_section(name, content) for name, content in remaining]
    text = "\n".join(parts)
    preamble = preamble.strip("\n")
    return f"{preamble}\n\n{text}" if preamble else text
