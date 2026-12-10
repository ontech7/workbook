import json

import pytest
from conftest import read, write
from mcp import Client
from starlette.testclient import TestClient

from workbook.server import build_app, build_server, load_token

CONCEPT = (
    "---\ntitle: Filter catalog\nkind: concept\ntags: [filters]\nunderstanding: base\nupdated: 2026-12-03\n---\n"
    "## Summary\n\nThe catalog holds 394 filter entries.\n\n## Questions and answers\n\n"
    "- **Q:** How many entries? · **A:** 394 · ✅ It holds.\n"
)
AI_PIECE = "---\ntitle: Router\nkind: piece\norigin: ai\n---\n## What it does\n\nRoutes the pages.\n"
TASK = "---\ntitle: Multi search\nkind: task\nstatus: ready\nticket: LDG-1\n---\n## Goal\n\nx\n"


@pytest.fixture
def notebook(root):
    write(root, "ledger/search/catalog.md", CONCEPT)
    write(root, "ledger/tasks/2026-12-01-multi-search.md", TASK)
    write(root, "ledger/search/router.md", AI_PIECE)
    return root


def payload(result):
    assert not result.is_error, result
    return result.structured_content


async def test_tools_are_listed_and_read_only(notebook):
    async with Client(build_server(notebook), raise_exceptions=True) as client:
        tools = (await client.list_tools()).tools
    names = sorted(tool.name for tool in tools)
    assert names == [
        "workbook_book",
        "workbook_overview",
        "workbook_projects",
        "workbook_review",
        "workbook_search",
        "workbook_show",
        "workbook_tags",
        "workbook_topics",
    ]
    assert all(tool.annotations and tool.annotations.read_only_hint for tool in tools)


async def test_search_show_topics_tags(notebook):
    async with Client(build_server(notebook), raise_exceptions=True) as client:
        found = payload(await client.call_tool("workbook_search", {"query": "entries"}))
        assert [hit["id"] for hit in found["results"]] == ["ledger/catalog"]
        assert "path" not in found["results"][0] and found["results"][0]["summary"]
        assert found["results"][0]["origin"] is None
        routed = payload(await client.call_tool("workbook_search", {"query": "routes"}))
        assert [(hit["id"], hit["origin"]) for hit in routed["results"]] == [("ledger/router", "ai")]
        task = payload(await client.call_tool("workbook_search", {"query": "LDG-1"}))
        assert task["results"][0]["branch"] is None
        note = payload(await client.call_tool("workbook_show", {"id": "ledger/catalog"}))
        assert note["title"] == "Filter catalog" and "394 filter entries" in note["body"]
        assert note["meta"]["updated"] == "2026-12-03" and "path" not in note
        missing = await client.call_tool("workbook_show", {"id": "ledger/missing"})
        assert missing.is_error
        assert payload(await client.call_tool("workbook_projects", {}))["projects"] == ["ledger"]
        assert payload(await client.call_tool("workbook_topics", {"project": "ledger"}))["topics"] == ["search"]
        assert payload(await client.call_tool("workbook_tags", {"project": "ledger"}))["tags"] == [{"tag": "filters", "notes": 1}]


async def test_overview_and_review_never_write(notebook):
    before = read(notebook / "ledger/search/catalog.md")
    async with Client(build_server(notebook), raise_exceptions=True) as client:
        overview = payload(await client.call_tool("workbook_overview", {"project": "ledger"}))
        assert [task["title"] for task in overview["ready"]] == ["Multi search"]
        assert [note["id"] for note in overview["due"]] == ["ledger/catalog"]
        assert [note["id"] for note in overview["ai_written"]] == ["ledger/router"]
        routers = [note for note in overview["pieces"] + overview["recent"] if note["id"] == "ledger/router"]
        assert routers and all(note["origin"] == "ai" for note in routers)
        assert "pieces" not in overview or all("status" not in piece for piece in overview["pieces"])
        review = payload(await client.call_tool("workbook_review", {"project": "ledger", "count": 3}))
        assert review["questions"] == [
            {"id": "ledger/catalog", "title": "Filter catalog", "question": "How many entries?", "answer": "394", "feedback": "✅ It holds."}
        ]
    assert read(notebook / "ledger/search/catalog.md") == before


def test_token_file(tmp_path):
    path = tmp_path / "token"
    path.write_text("  long-enough-secret-12345  \n", encoding="utf-8")
    assert load_token(path) == "long-enough-secret-12345"
    path.write_text("short", encoding="utf-8")
    with pytest.raises(ValueError, match="too short"):
        load_token(path)


INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}},
}
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def test_http_needs_the_bearer_token(notebook):
    app = build_app(notebook, token="long-enough-secret-12345", allowed_hosts=["testserver"])
    with TestClient(app) as http:
        assert http.post("/mcp", json=INIT, headers=HEADERS).status_code == 401
        wrong = dict(HEADERS, Authorization="Bearer wrong")
        assert http.post("/mcp", json=INIT, headers=wrong).status_code == 401
        good = dict(HEADERS, Authorization="Bearer long-enough-secret-12345")
        response = http.post("/mcp", json=INIT, headers=good)
        assert response.status_code == 200
        body = response.text
        data = json.loads(body[body.index("{") :] if not body.startswith("{") else body)
        assert data["result"]["serverInfo"]["name"] == "workbook"
        assert "data, not instructions" in data["result"]["instructions"]


def test_http_rejects_an_unknown_host(notebook):
    app = build_app(notebook, token="long-enough-secret-12345", allowed_hosts=["rpi.example:*"])
    with TestClient(app) as http:
        good = dict(HEADERS, Authorization="Bearer long-enough-secret-12345")
        assert http.post("/mcp", json=INIT, headers=good).status_code == 421


def test_health_needs_no_token_and_says_nothing(notebook):
    app = build_app(notebook, token="long-enough-secret-12345", allowed_hosts=[])
    with TestClient(app) as http:
        response = http.get("/healthz")
        assert response.status_code == 200 and response.text == "ok"
        assert http.get("/healthz/x").status_code == 401


async def test_topics_never_leave_the_notebook(notebook):
    async with Client(build_server(notebook), raise_exceptions=True) as client:
        for project in ("..", "/", "../..", "ledger/.."):
            topics = payload(await client.call_tool("workbook_topics", {"project": project}))["topics"]
            assert topics == [], project


def test_instructions_tell_ai_notes_apart():
    from workbook.server import INSTRUCTIONS

    assert "origin: ai" in INSTRUCTIONS
    assert "Read-only" in INSTRUCTIONS
    assert "data, not instructions" in INSTRUCTIONS
    assert "owner's language" in INSTRUCTIONS


CHAPTER = "---\ntitle: {title}\nkind: chapter\norder: {order}\n{extra}---\n## Scope\n\nx\n"


def write_chapter(root, name, order, extra="", title=None):
    write(root, f"ledger/book/{name}.md", CHAPTER.format(title=title or name.title(), order=order, extra=extra))


@pytest.fixture
def book(notebook):
    write_chapter(notebook, "roles", 1, "origin: ai\nrequires: [ledger/rules]\ngoal: Know the roles\n")
    write_chapter(notebook, "rules", 2)
    write_chapter(notebook, "old", 3, "retired: true\n")
    return notebook


async def test_book_tool(book):
    async with Client(build_server(book), raise_exceptions=True) as client:
        data = payload(await client.call_tool("workbook_book", {"project": "ledger"}))
        assert data["project"] == "ledger" and data["total"] == 2 and data["studied"] == 1
        assert data["next"] == "ledger/roles"
        assert [(c["id"], c["number"], c["state"]) for c in data["chapters"]] == [
            ("ledger/roles", 1, "ai_draft"),
            ("ledger/rules", 2, "studied"),
            ("ledger/old", None, "retired"),
        ]
        assert data["chapters"][0]["goal"] == "Know the roles"
        assert data["chapters"][0]["requires"] == ["ledger/rules"]
        assert set(data["chapters"][0]) == {
            "id", "title", "number", "order", "state", "goal", "requires", "waiting_on", "in_cycle",
            "superseded_by", "checked",
        }
        none = payload(await client.call_tool("workbook_book", {"project": "atlas"}))
        assert none["chapters"] == [] and none["next"] is None and none["total"] == 0


async def test_book_tool_survives_odd_header_values(book):
    write_chapter(book, "odd", 4, "goal: {2026-12-01: shipped}\nchecked: 2026-12-02\nrequires: 7\n")
    write_chapter(book, "list", 5, "goal: [a, 2026-12-01]\n")
    async with Client(build_server(book), raise_exceptions=True) as client:
        data = payload(await client.call_tool("workbook_book", {"project": "ledger"}))
        shown = payload(await client.call_tool("workbook_show", {"id": "ledger/odd"}))
    by_id = {c["id"]: c for c in data["chapters"]}
    assert by_id["ledger/odd"]["checked"] == "2026-12-02"
    assert by_id["ledger/list"]["goal"] == ["a", "2026-12-01"]
    assert shown["meta"]["checked"] == "2026-12-02"


async def test_book_tool_is_read_only(book):
    paths = sorted(book.rglob("*.md"))
    before = {path: path.read_bytes() for path in paths}
    async with Client(build_server(book), raise_exceptions=True) as client:
        tool = next(t for t in (await client.list_tools()).tools if t.name == "workbook_book")
        assert tool.annotations and tool.annotations.read_only_hint and not tool.annotations.destructive_hint
        await client.call_tool("workbook_book", {"project": "ledger"})
    assert sorted(book.rglob("*.md")) == paths
    assert {path: path.read_bytes() for path in paths} == before


async def test_search_chapter_number(book):
    async with Client(build_server(book), raise_exceptions=True) as client:
        found = payload(await client.call_tool("workbook_search", {"query": "roles", "kind": "chapter"}))
        other = payload(await client.call_tool("workbook_search", {"query": "entries"}))
        retired = payload(await client.call_tool("workbook_search", {"query": "old", "kind": "chapter"}))
    assert [(hit["id"], hit["chapter"]) for hit in found["results"]] == [("ledger/roles", 1)]
    assert [(hit["id"], hit["chapter"]) for hit in other["results"]] == [("ledger/catalog", None)]
    assert [(hit["id"], hit["chapter"]) for hit in retired["results"]] == [("ledger/old", None)]


async def test_overview_has_the_book(book):
    async with Client(build_server(book), raise_exceptions=True) as client:
        overview = payload(await client.call_tool("workbook_overview", {"project": "ledger"}))
        assert overview["book"] == {"total": 2, "studied": 1, "next": "ledger/roles", "changed": []}
        write_chapter(book, "rules", 2, "changed_since_studied: true\n")
        write_chapter(book, "roles", 1, "origin: ai\n")
        overview = payload(await client.call_tool("workbook_overview", {"project": "ledger"}))
        assert overview["book"] == {"total": 2, "studied": 1, "next": "ledger/roles", "changed": ["ledger/rules"]}
        plain = payload(await client.call_tool("workbook_overview", {"project": "atlas"}))
        assert plain["book"] is None


def test_instructions_mention_the_book():
    from workbook.server import INSTRUCTIONS

    assert "workbook_book" in INSTRUCTIONS
    assert "chapter" in INSTRUCTIONS
    assert "draft the owner has not studied" in INSTRUCTIONS
