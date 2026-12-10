import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from workbook.note import BOOK_FOLDER, TASKS_FOLDER, Note, parse_note
from workbook.templates import (
    canonical_heading,  # COMPAT(0.6): remove
    split_sections,
)

SNIPPET_LENGTH = 120
SUMMARY_LENGTH = 160
STEM_MIN_LENGTH = 5
VOWELS = "aeiou"
LEAD_SECTIONS = ("summary", "goal", "what it does", "scope")
CHAPTER_LEAD_SECTIONS = ("scope", "explanation")
SUMMARY_SEPARATOR = " · "
LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
SENTENCE = re.compile(r"^(.+?[.!?])(?:\s|$)")


class WorkbookError(Exception):
    exit_code = 1


class NoteNotFound(WorkbookError):
    pass


class NoteExists(WorkbookError):
    def __init__(self, message: str, path: Path) -> None:
        super().__init__(message)
        self.path = path


class AmbiguousNoteId(WorkbookError):
    def __init__(self, message: str, paths: list[Path]) -> None:
        super().__init__(message)
        self.paths = paths


class BrokenHeader(WorkbookError):
    pass


class InvalidValue(WorkbookError):
    exit_code = 2


@dataclass
class SearchHit:
    note: Note
    score: int
    snippet: str
    summary: str = ""


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def fold(text: str) -> str:
    """normalize(), with hyphens and underscores read as spaces: «multi-search» = «multi search»."""
    return re.sub(r"[-_]", " ", normalize(text))


def term_pattern(term: str) -> re.Pattern[str]:
    """A folded search term as a pattern: the term anywhere, or, from 5 letters on, its stem at a word start.

    The stem drops one final vowel, so «invoice» finds «invoices» and «invoicing» too.
    """
    pattern = re.escape(term)
    if len(term) >= STEM_MIN_LENGTH and term[-1] in VOWELS:
        pattern += r"|(?<![a-z0-9])" + re.escape(term[:-1])
    return re.compile(pattern)


def note_tags(note: Note) -> list[str]:
    value = note.meta.get("tags")
    items = value if isinstance(value, list) else [value]
    return [str(item).strip() for item in items if item is not None and str(item).strip()]


def _as_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(str(item) for item in value)
    return str(value)


def _is_visible(path: Path) -> bool:
    return not path.name.startswith(".")


class Workbook:
    def __init__(self, root: Path) -> None:
        self.root = root

    def projects(self) -> list[str]:
        if not self.root.is_dir():
            return []
        return sorted(path.name for path in self.root.iterdir() if path.is_dir() and _is_visible(path))

    def topics(self, project: str) -> list[str]:
        if project not in self.projects():
            return []
        folder = self.root / project
        return sorted(
            path.name
            for path in folder.iterdir()
            if path.is_dir() and _is_visible(path) and path.name not in (TASKS_FOLDER, BOOK_FOLDER)
        )

    def note_paths(self) -> list[Path]:
        paths: list[Path] = []
        for project in self.projects():
            for path in sorted((self.root / project).rglob("*.md")):
                relative = path.relative_to(self.root)
                if path.is_file() and all(_is_visible(Path(part)) for part in relative.parts):
                    paths.append(path)
        return paths

    def notes(self) -> list[Note]:
        return [parse_note(path, self.root) for path in self.note_paths()]

    def paths_for(self, note_id: str) -> list[Path]:
        project, _, stem = note_id.partition("/")
        if not project or not stem or "/" in stem:
            return []
        return [
            path
            for path in self.note_paths()
            if path.relative_to(self.root).parts[0] == project and path.stem == stem
        ]

    def get(self, note_id: str) -> Note:
        paths = self.paths_for(note_id)
        if not paths:
            raise NoteNotFound(f"note not found: {note_id}")
        if len(paths) > 1:
            listed = ", ".join(str(path) for path in paths)
            raise AmbiguousNoteId(f"more than one note with the ID {note_id}: {listed}", paths)
        return parse_note(paths[0], self.root)

    def tags(self, project: str | None = None) -> list[tuple[str, int]]:
        """Tags in use, with how many notes carry each: most used first, then by name."""
        counts: dict[str, int] = {}
        for note in self.notes():
            if project and note.project != project:
                continue
            for tag in dict.fromkeys(note_tags(note)):
                counts[tag] = counts.get(tag, 0) + 1
        return sorted(counts.items(), key=lambda item: (-item[1], item[0]))

    def search(self, query: str, project: str | None = None, kind: str | None = None) -> list[SearchHit]:
        patterns = [term_pattern(term) for term in (fold(word).strip() for word in query.split()) if term]
        found: list[tuple[SearchHit, int]] = []
        for note in self.notes():
            if project and note.project != project:
                continue
            if kind and note.kind != kind:
                continue
            scored = _score(note, patterns)
            if scored is None:
                continue
            score, mentions = scored
            hit = SearchHit(note=note, score=score, snippet=_snippet(note.body, patterns), summary=note_summary(note))
            found.append((hit, mentions))
        found.sort(key=lambda pair: pair[0].note.id)
        found.sort(key=lambda pair: _as_text(pair[0].note.meta.get("updated")), reverse=True)
        found.sort(key=lambda pair: (pair[0].score, pair[1]), reverse=True)
        return [hit for hit, _ in found]


def _score(note: Note, patterns: list[re.Pattern[str]]) -> tuple[int, int] | None:
    """(score, mentions in the body), or None when a term is missing."""
    strong = fold(
        " ".join(
            [
                note.id,
                note.title,
                _as_text(note.meta.get("aliases")),
                _as_text(note.meta.get("ticket")),
                _as_text(note.meta.get("tickets")),
                _as_text(note.meta.get("branch")),
            ]
        )
    )
    tags = fold(
        " ".join([_as_text(note.meta.get("tags")), _as_text(note.meta.get("files")), note.topic or ""])
    )
    body = fold(note.body)
    score = 0
    mentions = 0
    for pattern in patterns:
        in_body = len(pattern.findall(body))
        mentions += in_body
        if pattern.search(strong):
            score += 3
        elif pattern.search(tags):
            score += 2
        elif in_body:
            score += 1
        else:
            return None
    return score, mentions


def _snippet(body: str, patterns: list[re.Pattern[str]]) -> str:
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if patterns:
        for line in lines:
            if patterns[0].search(fold(line)):
                return line[:SNIPPET_LENGTH]
    return lines[0][:SNIPPET_LENGTH] if lines else ""


def _first_sentence(text: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        line = LIST_MARKER.sub("", line).replace("**", "").replace("__", "").strip()
        if not line:
            continue
        match = SENTENCE.match(line)
        return _shorten(match.group(1) if match else line)
    return ""


def _shorten(text: str) -> str:
    if len(text) <= SUMMARY_LENGTH:
        return text
    cut = text[:SUMMARY_LENGTH].rsplit(" ", 1)[0].rstrip(" ,;:")
    return cut + "…"


def summary(body: str) -> str:
    """What the note is about: the first sentence of «Summary», «Goal» or «What it does», else the first text line."""
    _, sections = split_sections(body)
    for name, content in sections:
        if " ".join(canonical_heading(name).split()).casefold() in LEAD_SECTIONS:  # COMPAT(0.6): remove canonical_heading
            sentence = _first_sentence(content)
            if sentence:
                return sentence
    return _first_sentence(body)


def note_summary(note: Note) -> str:
    """What a note is about: `summary(body)`, but a chapter's is its Scope and its Explanation, one sentence each."""
    if note.kind != "chapter":
        return summary(note.body)
    _, sections = split_sections(note.body)
    sentences: list[str] = []
    for lead in CHAPTER_LEAD_SECTIONS:
        for name, content in sections:
            if " ".join(name.split()).casefold() == lead:
                sentence = _first_sentence(content)
                if sentence:
                    sentences.append(sentence)
                    break
    if not sentences:
        return summary(note.body)
    return _shorten(SUMMARY_SEPARATOR.join(sentences))
