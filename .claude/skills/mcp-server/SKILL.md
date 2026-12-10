---
name: mcp-server
description: How workbook's read-only MCP server is built with the MCP Python SDK v2 and deployed on the Pi. Use before changing src/workbook/server.py, tests/test_server.py or deploy/pi/, adding an MCP tool, or using an MCP SDK API the repo doesn't use yet.
---

# The MCP server

`workbook serve --token-file f [--allowed-host h]` serves the notebook to
agents over streamable HTTP. It runs on the Pi, in Docker behind Tailscale
(`deploy/pi/`), on a copy of the notebook that a git hook keeps up to date.

The SDK is **version 2** (`mcp>=2.3,<3`). Its server class is `MCPServer`
from `mcp.server`. Most examples online and in model memory are v1
(`FastMCP`, `mcp.server.fastmcp`): don't use them. For any API not already
used in `server.py`, query Context7 `/websites/py_sdk_modelcontextprotocol_io`
first.

## Rules of this server

- **Read-only, always.** No tool writes a note, starts a sync, runs git or
  checks code. A write over MCP would bypass the user's yes, which every
  write in workbook requires. A tool that needs to write is a design change,
  not an implementation detail: stop and ask.
- Every tool has `annotations=READ_ONLY` (`read_only_hint=True`,
  `destructive_hint=False`, `idempotent_hint=True`, `open_world_hint=False`).
- Tools return plain JSON-safe dicts: pass dates and YAML values through
  `_plain()`.
- Every note in a result carries its `origin`, so a client never presents an
  AI-written note (`origin: ai`) as the owner's knowledge. `INSTRUCTIONS`
  says so too.
- An expected failure (an unknown note, a bad query) raises
  `ToolError(message)`: the client gets `is_error=True` with the message.
  Any other exception is a crash, and the client only sees a generic error.
- A new tool reuses the same data functions as the CLI and the TUI
  (`Workbook.search`, `project_overview`, `review_session`), never a parallel
  implementation.

## Security

- `BearerAuth` is pure ASGI middleware in front of the whole app: every HTTP
  request needs `Authorization: Bearer <token>`, compared with
  `hmac.compare_digest`; only `GET /healthz` is open. The token file must hold
  at least `MIN_TOKEN_LENGTH` characters.
- `TransportSecuritySettings(enable_dns_rebinding_protection=True,
  allowed_hosts=[…])`: the entries are exact strings. List both `host` and
  `host:*` forms. `allowed_origins` stays empty (no browser clients).
- The app is `streamable_http_app(stateless_http=True, json_response=True,
  transport_security=…)`: no sessions to keep on a 128 MB container.
- Never log tokens, note bodies or request headers.

## Tests

```python
async def test_tool(notebook):
    async with Client(build_server(notebook), raise_exceptions=True) as client:
        result = await client.call_tool("workbook_search", {"query": "x"})
    assert not result.is_error
    data = result.structured_content
```

- `Client(server)` runs the real protocol in memory: tools are listed,
  validated and called as over HTTP.
- HTTP-level behavior (token, Host, `/healthz`) is tested with Starlette's
  `TestClient` on `build_app(...)`.
- `test_tools_are_listed_and_read_only` lists every tool by name: a new tool
  updates that list and must keep the read-only annotations.

## Deploy

`deploy/pi/install-mcp.sh` builds the image and creates the token;
`compose.yaml` runs it next to a Tailscale container, mounting the notebook
copy read-only. A change to the server's command line, port or environment
must update `Dockerfile`, `compose.yaml` and the MCP section of `docs/sync.md`
together.
