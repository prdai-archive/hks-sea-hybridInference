"""``/v1/docs/mcp``: a read-only MCP server over the developer documentation.

Public and unauthenticated, like the docs site it mirrors, so a distribution
opts in with ``features.docs_mcp: true``; otherwise the path answers 404.
"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from serving.config.distribution import DistributionConfigError, get_active_distribution_config
from serving.docs_mcp.corpus import docs_dir, load_pages
from serving.docs_mcp.protocol import handle

router = APIRouter()

DOCS_MCP_PATH = "/v1/docs/mcp"
PARSE_ERROR = -32700


def docs_mcp_enabled() -> bool:
    """Return True only when the active distribution opts in to the docs MCP server."""
    try:
        distribution = get_active_distribution_config()
    except DistributionConfigError:
        return False
    return distribution is not None and distribution.features.docs_mcp is True


@router.post(DOCS_MCP_PATH, include_in_schema=False)
async def docs_mcp(request: Request) -> Response:
    """Answer one MCP JSON-RPC message."""
    if not docs_mcp_enabled():
        raise HTTPException(status_code=404, detail="Not Found")
    directory = docs_dir()
    if directory is None or not directory.is_dir():
        raise HTTPException(status_code=503, detail="The documentation is not available.")
    try:
        message = json.loads(await request.body())
    except ValueError:
        error = {"code": PARSE_ERROR, "message": "Parse error."}
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": error}, status_code=400)
    pages = await asyncio.to_thread(load_pages, directory)
    reply = handle(message, pages)
    if reply is None:
        return Response(status_code=202)
    return JSONResponse(reply)


@router.get(DOCS_MCP_PATH, include_in_schema=False)
async def docs_mcp_stream() -> Response:
    """Refuse the optional server-to-client stream; this server never sends one."""
    if not docs_mcp_enabled():
        raise HTTPException(status_code=404, detail="Not Found")
    return Response(status_code=405, headers={"Allow": "POST"})
