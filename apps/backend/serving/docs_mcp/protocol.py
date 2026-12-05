"""JSON-RPC handling for the docs MCP server's streamable HTTP transport.

Stateless and JSON-only: every request gets one JSON response and no session or
SSE stream, which the transport allows (https://modelcontextprotocol.io/specification/2025-06-18/basic/transports).
"""

from __future__ import annotations

from typing import Any

from serving.docs_mcp.corpus import DocPage, search

PROTOCOL_VERSION = "2025-06-18"
SUPPORTED_PROTOCOL_VERSIONS = frozenset({"2025-06-18", "2025-03-26", "2024-11-05"})
SERVER_INFO = {"name": "hybridinference-docs", "version": "1.0.0"}
DEFAULT_SEARCH_LIMIT = 5
MAX_SEARCH_LIMIT = 20

INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602

INSTRUCTIONS = (
    "HybridInference developer documentation. Call search_docs with keywords, "
    "then read_doc with a page name from the results; list_docs lists every page."
)

TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_docs",
        "description": "List every documentation page by name and title.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "search_docs",
        "description": "Search the documentation by keyword; returns page names, titles and snippets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keywords to look for."},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_SEARCH_LIMIT,
                    "default": DEFAULT_SEARCH_LIMIT,
                },
            },
            "required": ["query"],
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "read_doc",
        "description": "Return one documentation page as Markdown.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Page name, e.g. routing."},
            },
            "required": ["name"],
        },
        "annotations": {"readOnlyHint": True},
    },
]


class RpcError(Exception):
    """A JSON-RPC error to return to the caller."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def handle(message: Any, pages: dict[str, DocPage]) -> dict[str, Any] | None:
    """Answer one JSON-RPC message; ``None`` for a notification or a response."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _error(None, RpcError(INVALID_REQUEST, "Expected one JSON-RPC 2.0 message."))
    if "method" not in message or "id" not in message:
        return None
    request_id = message["id"]
    try:
        return {"jsonrpc": "2.0", "id": request_id, "result": _dispatch(message, pages)}
    except RpcError as exc:
        return _error(request_id, exc)


def _dispatch(message: dict[str, Any], pages: dict[str, DocPage]) -> dict[str, Any]:
    params = _object(message.get("params"), "params")
    method = message["method"]
    if method == "initialize":
        return _initialize(params)
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        return _call_tool(params, pages)
    raise RpcError(METHOD_NOT_FOUND, f"Method not found: {method}")


def _initialize(params: dict[str, Any]) -> dict[str, Any]:
    requested = params.get("protocolVersion")
    version = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else PROTOCOL_VERSION
    return {
        "protocolVersion": version,
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": SERVER_INFO,
        "instructions": INSTRUCTIONS,
    }


def _call_tool(params: dict[str, Any], pages: dict[str, DocPage]) -> dict[str, Any]:
    arguments = _object(params.get("arguments"), "arguments")
    name = params.get("name")
    if name == "list_docs":
        return _text("\n".join(f"{page.name}: {page.title}" for page in pages.values()))
    if name == "search_docs":
        return _search(arguments, pages)
    if name == "read_doc":
        return _read(arguments, pages)
    raise RpcError(INVALID_PARAMS, f"Unknown tool: {name}")


def _search(arguments: dict[str, Any], pages: dict[str, DocPage]) -> dict[str, Any]:
    query = arguments.get("query")
    limit = arguments.get("limit", DEFAULT_SEARCH_LIMIT)
    if not isinstance(query, str) or not query.strip():
        return _text("query must be a non-empty string.", is_error=True)
    if not isinstance(limit, int) or not 1 <= limit <= MAX_SEARCH_LIMIT:
        return _text(f"limit must be an integer from 1 to {MAX_SEARCH_LIMIT}.", is_error=True)
    hits = search(pages, query, limit)
    if not hits:
        return _text(f"No page matches {query!r}.")
    return _text("\n\n".join(f"{hit.name}: {hit.title}\n{hit.snippet}" for hit in hits))


def _read(arguments: dict[str, Any], pages: dict[str, DocPage]) -> dict[str, Any]:
    page = pages.get(str(arguments.get("name", "")).removesuffix(".md"))
    if page is None:
        return _text("No such page. Call list_docs for the page names.", is_error=True)
    return _text(page.text)


def _object(value: Any, label: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise RpcError(INVALID_PARAMS, f"{label} must be an object.")
    return value


def _text(text: str, *, is_error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _error(request_id: Any, exc: RpcError) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": exc.code, "message": exc.message}}
