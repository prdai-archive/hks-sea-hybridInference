"""JSON-RPC handling of the docs MCP server."""

from __future__ import annotations

import pytest

from serving.docs_mcp import protocol
from serving.docs_mcp.corpus import DocPage

PAGES = {
    "routing": DocPage("routing", "Routing", "# Routing\n\nThe router picks an endpoint.\n"),
    "glossary": DocPage("glossary", "Glossary", "# Glossary\n\nAn endpoint is an API.\n"),
}


def _call(method: str, params: dict | None = None) -> dict:
    message = {"jsonrpc": "2.0", "id": 7, "method": method}
    if params is not None:
        message["params"] = params
    reply = protocol.handle(message, PAGES)
    assert reply is not None
    assert reply["id"] == 7
    return reply


def _tool(name: str, arguments: dict | None = None) -> dict:
    return _call("tools/call", {"name": name, "arguments": arguments or {}})["result"]


@pytest.mark.parametrize(
    ("requested", "answered"),
    [
        ("2025-06-18", "2025-06-18"),
        ("2024-11-05", "2024-11-05"),
        ("1999-01-01", protocol.PROTOCOL_VERSION),
        (None, protocol.PROTOCOL_VERSION),
    ],
)
def test_initialize_negotiates_the_protocol_version(requested, answered):
    result = _call("initialize", {"protocolVersion": requested})["result"]
    assert result["protocolVersion"] == answered
    assert result["capabilities"] == {"tools": {"listChanged": False}}
    assert result["serverInfo"] == protocol.SERVER_INFO


def test_ping_answers_empty():
    assert _call("ping")["result"] == {}


def test_tools_list_names_every_tool():
    names = [tool["name"] for tool in _call("tools/list")["result"]["tools"]]
    assert names == ["list_docs", "search_docs", "read_doc"]


def test_list_docs_lists_name_and_title():
    assert _tool("list_docs")["content"][0]["text"] == "routing: Routing\nglossary: Glossary"


def test_search_docs_returns_matching_pages():
    result = _tool("search_docs", {"query": "router"})
    assert result["isError"] is False
    assert result["content"][0]["text"].startswith("routing: Routing\n")


@pytest.mark.parametrize("name", ["routing", "routing.md"])
def test_read_doc_returns_the_page(name):
    assert _tool("read_doc", {"name": name})["content"][0]["text"] == PAGES["routing"].text


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("search_docs", {}),
        ("search_docs", {"query": " "}),
        ("search_docs", {"query": "x", "limit": 0}),
        ("search_docs", {"query": "x", "limit": protocol.MAX_SEARCH_LIMIT + 1}),
        ("search_docs", {"query": "x", "limit": "5"}),
        ("read_doc", {"name": "missing"}),
        ("read_doc", {}),
    ],
)
def test_bad_tool_arguments_are_tool_errors(tool, arguments):
    assert _tool(tool, arguments)["isError"] is True


@pytest.mark.parametrize(
    ("method", "params", "code"),
    [
        ("resources/list", None, protocol.METHOD_NOT_FOUND),
        ("tools/call", {"name": "delete_docs"}, protocol.INVALID_PARAMS),
        ("tools/call", {"name": "read_doc", "arguments": []}, protocol.INVALID_PARAMS),
        ("tools/list", [], protocol.INVALID_PARAMS),
    ],
)
def test_protocol_errors(method, params, code):
    message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    assert protocol.handle(message, PAGES)["error"]["code"] == code


@pytest.mark.parametrize(
    "message",
    [
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 3, "result": {}},
    ],
)
def test_notifications_and_responses_get_no_reply(message):
    assert protocol.handle(message, PAGES) is None


@pytest.mark.parametrize("message", [[], "ping", {"id": 1, "method": "ping"}])
def test_malformed_messages_are_invalid_requests(message):
    assert protocol.handle(message, PAGES)["error"]["code"] == protocol.INVALID_REQUEST
