"""The developer docs the docs MCP server answers from, and a keyword search over them."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from serving.config.app_config import config_value

DOCS_DIR_SETTING = "DOCS_MCP_DIR"
DOCS_SUBPATH = Path("docs") / "developer"
MARKDOWN_GLOB = "*.md"
TITLE_PREFIX = "# "
TITLE_WEIGHT = 5
SNIPPET_CHARS = 240
_WORD = re.compile(r"\w+")


@dataclass(frozen=True)
class DocPage:
    """One Markdown page, named by its file stem as the site names it."""

    name: str
    title: str
    text: str


@dataclass(frozen=True)
class SearchHit:
    """A page that matched a query, with the passage around its first match."""

    name: str
    title: str
    snippet: str
    score: int


def default_docs_dir() -> Path | None:
    """Return ``docs/developer`` beside the code, in a checkout or the image."""
    here = Path(__file__).resolve()
    return next(
        (parent / DOCS_SUBPATH for parent in here.parents if (parent / DOCS_SUBPATH).is_dir()),
        None,
    )


def docs_dir() -> Path | None:
    """Return the configured docs directory, falling back to the bundled one."""
    configured = (config_value(DOCS_DIR_SETTING) or "").strip()
    return Path(configured) if configured else default_docs_dir()


@lru_cache(maxsize=1)
def load_pages(directory: Path) -> dict[str, DocPage]:
    """Read every Markdown page once; the docs change only with a new release."""
    pages = {}
    for path in sorted(directory.glob(MARKDOWN_GLOB)):
        text = path.read_text(encoding="utf-8")
        pages[path.stem] = DocPage(path.stem, _title(text) or path.stem, text)
    return pages


def search(pages: dict[str, DocPage], query: str, limit: int) -> list[SearchHit]:
    """Rank pages by how often the query's words appear, titles counting extra."""
    terms = {term.lower() for term in _WORD.findall(query)}
    if not terms:
        return []
    hits = [hit for page in pages.values() if (hit := _match(page, terms)) is not None]
    hits.sort(key=lambda hit: (-hit.score, hit.name))
    return hits[:limit]


def _match(page: DocPage, terms: set[str]) -> SearchHit | None:
    body = page.text.lower()
    title = page.title.lower()
    score = sum(body.count(term) + TITLE_WEIGHT * title.count(term) for term in terms)
    if score == 0:
        return None
    first = min((index for term in terms if (index := body.find(term)) >= 0), default=0)
    return SearchHit(page.name, page.title, _snippet(page.text, first), score)


def _snippet(text: str, around: int) -> str:
    start = max(0, around - SNIPPET_CHARS // 2)
    return " ".join(text[start : start + SNIPPET_CHARS].split())


def _title(text: str) -> str | None:
    return next(
        (
            line[len(TITLE_PREFIX) :].strip()
            for line in text.splitlines()
            if line.startswith(TITLE_PREFIX)
        ),
        None,
    )
