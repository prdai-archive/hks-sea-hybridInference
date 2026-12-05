"""Loading and searching the docs the docs MCP server answers from."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from serving.docs_mcp import corpus

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def pages(tmp_path: Path) -> dict[str, corpus.DocPage]:
    (tmp_path / "routing.md").write_text("# Routing\n\nThe router picks an endpoint.\n")
    (tmp_path / "glossary.md").write_text("# Glossary\n\nAn endpoint is one upstream API.\n")
    (tmp_path / "untitled.md").write_text("No heading here.\n")
    (tmp_path / "notes.txt").write_text("# Ignored\n")
    corpus.load_pages.cache_clear()
    yield corpus.load_pages(tmp_path)
    corpus.load_pages.cache_clear()


def test_loads_markdown_pages_titled_by_their_first_heading(pages):
    assert {name: page.title for name, page in pages.items()} == {
        "glossary": "Glossary",
        "routing": "Routing",
        "untitled": "untitled",
    }


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("routing", ["routing"]),
        ("endpoint", ["glossary", "routing"]),
        ("upstream router", ["glossary", "routing"]),
        ("ROUTING", ["routing"]),
        ("nothing-matches-this", []),
        ("   ", []),
    ],
)
def test_search_ranks_pages_by_matches(pages, query, expected):
    assert [hit.name for hit in corpus.search(pages, query, limit=5)] == expected


def test_search_returns_a_snippet_around_the_first_match(pages):
    [hit] = corpus.search(pages, "picks", limit=5)
    assert "The router picks an endpoint." in hit.snippet


def test_search_honours_the_limit(pages):
    assert len(corpus.search(pages, "endpoint", limit=1)) == 1


def test_default_dir_is_the_checkout_developer_docs():
    directory = corpus.default_docs_dir()
    assert directory is not None
    assert (directory / "index.rst").is_file()


def test_setting_overrides_the_default_dir(monkeypatch, tmp_path):
    monkeypatch.setenv(corpus.DOCS_DIR_SETTING, str(tmp_path))
    assert corpus.docs_dir() == tmp_path
