"""Contract for the opt-in docs MCP endpoint and its site-config flag."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from serving.config.distribution import get_distribution_config
from serving.config.settings import get_settings
from serving.docs_mcp import corpus
from serving.servers.routers import docs_mcp, site_config
from tests.fixtures.application_documents import seed_site

MANIFEST = """\
schema_version: 1
distribution:
  id: example-site
  display_name: Example Site
  release: 2026.12.1
features:
  routers: [fixed]
{extra}"""

INITIALIZE = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "routing.md").write_text("# Routing\n\nThe router picks an endpoint.\n")
    monkeypatch.setenv(corpus.DOCS_DIR_SETTING, str(docs))
    get_settings.cache_clear()
    get_distribution_config.cache_clear()
    corpus.load_pages.cache_clear()
    yield
    get_settings.cache_clear()
    get_distribution_config.cache_clear()
    corpus.load_pages.cache_clear()


def _activate(monkeypatch, tmp_path, extra: str = "  docs_mcp: true\n") -> None:
    manifest = tmp_path / "distribution.yaml"
    manifest.write_text(MANIFEST.format(extra=extra))
    seed_site(monkeypatch, manifest)
    get_settings.cache_clear()
    get_distribution_config.cache_clear()


async def _request(method: str, path: str = docs_mcp.DOCS_MCP_PATH, **kwargs):
    app = FastAPI()
    app.include_router(docs_mcp.router)
    app.include_router(site_config.router)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.request(method, path, **kwargs)


@pytest.mark.asyncio
async def test_hidden_without_a_manifest():
    assert (await _request("POST", json=INITIALIZE)).status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("extra", ["", "  docs_mcp: false\n"])
async def test_hidden_unless_the_distribution_opts_in(monkeypatch, tmp_path, extra):
    _activate(monkeypatch, tmp_path, extra)
    assert (await _request("POST", json=INITIALIZE)).status_code == 404
    assert (await _request("GET")).status_code == 404


@pytest.mark.asyncio
async def test_answers_initialize_when_enabled(monkeypatch, tmp_path):
    _activate(monkeypatch, tmp_path)
    resp = await _request("POST", json=INITIALIZE)
    assert resp.status_code == 200
    assert resp.json()["result"]["serverInfo"]["name"] == "hybridinference-docs"


@pytest.mark.asyncio
async def test_reads_a_page_from_the_configured_dir(monkeypatch, tmp_path):
    _activate(monkeypatch, tmp_path)
    call = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "read_doc", "arguments": {"name": "routing"}},
    }
    resp = await _request("POST", json=call)
    assert resp.json()["result"]["content"][0]["text"].startswith("# Routing")


@pytest.mark.asyncio
async def test_accepts_a_notification_with_202(monkeypatch, tmp_path):
    _activate(monkeypatch, tmp_path)
    notification = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    resp = await _request("POST", json=notification)
    assert resp.status_code == 202
    assert resp.content == b""


@pytest.mark.asyncio
async def test_refuses_unparseable_json(monkeypatch, tmp_path):
    _activate(monkeypatch, tmp_path)
    resp = await _request("POST", content=b"{not json")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == docs_mcp.PARSE_ERROR


@pytest.mark.asyncio
async def test_offers_no_server_stream(monkeypatch, tmp_path):
    _activate(monkeypatch, tmp_path)
    resp = await _request("GET")
    assert resp.status_code == 405
    assert resp.headers["allow"] == "POST"


@pytest.mark.asyncio
async def test_unavailable_when_the_docs_dir_is_missing(monkeypatch, tmp_path):
    _activate(monkeypatch, tmp_path)
    monkeypatch.setenv(corpus.DOCS_DIR_SETTING, str(tmp_path / "missing"))
    assert (await _request("POST", json=INITIALIZE)).status_code == 503


@pytest.mark.asyncio
@pytest.mark.parametrize(("extra", "published"), [("", False), ("  docs_mcp: true\n", True)])
async def test_site_config_sends_the_flag_only_when_on(monkeypatch, tmp_path, extra, published):
    _activate(monkeypatch, tmp_path, extra)
    features = (await _request("GET", "/site-config")).json()["features"]
    assert ("docs_mcp" in features) is published
