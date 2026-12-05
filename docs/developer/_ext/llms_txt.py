"""Publish ``llms.txt``, ``llms-full.txt`` and per-page Markdown for the docs site.

Follows https://llmstxt.org: ``llms.txt`` is a Markdown index of the site,
grouped by the captions of the root toctree, and each entry links to the page's
Markdown source served next to its HTML (``routing.html`` -> ``routing.md``).
``llms-full.txt`` concatenates those sources in the same order.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from docutils import nodes
from sphinx import addnodes

if TYPE_CHECKING:
    from sphinx.application import Sphinx
    from sphinx.environment import BuildEnvironment

INDEX_FILE = "llms.txt"
FULL_FILE = "llms-full.txt"
MARKDOWN_SUFFIX = ".md"
UNCAPTIONED_SECTION = "Docs"


def _sections(env: BuildEnvironment) -> list[tuple[str, list[str]]]:
    """Return ``(caption, docnames)`` for each toctree on the root page."""
    root = env.get_doctree(env.config.root_doc)
    return [
        (
            toctree.get("caption") or UNCAPTIONED_SECTION,
            [docname for _, docname in toctree["entries"] if docname in env.found_docs],
        )
        for toctree in root.findall(addnodes.toctree)
    ]


def _summary(env: BuildEnvironment, docname: str) -> str:
    """Return the first sentence of a page's first paragraph."""
    paragraph = next(env.get_doctree(docname).findall(nodes.paragraph), None)
    if paragraph is None:
        return ""
    text = " ".join(paragraph.astext().split())
    first, dot, _ = text.partition(". ")
    return first + (dot.strip() if dot else "")


def _markdown_source(env: BuildEnvironment, docname: str) -> Path | None:
    source = Path(env.doc2path(docname))
    return source if source.suffix == MARKDOWN_SUFFIX else None


def _link(base_url: str, docname: str) -> str:
    return (
        f"{base_url.rstrip('/')}/{docname}{MARKDOWN_SUFFIX}"
        if base_url
        else docname + MARKDOWN_SUFFIX
    )


def _write(app: Sphinx, exception: Exception | None) -> None:
    if exception is not None or app.builder.format != "html":
        return
    if app.config.language != app.config.llms_txt_language:
        return

    env = app.env
    outdir = Path(app.outdir)
    lines = [f"# {app.config.project}", "", f"> {app.config.llms_txt_summary}"]
    full: list[str] = []
    for caption, docnames in _sections(env):
        entries = []
        for docname in docnames:
            source = _markdown_source(env, docname)
            if source is None:
                continue
            target = outdir / f"{docname}{MARKDOWN_SUFFIX}"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            full.append(source.read_text(encoding="utf-8").strip())
            title = env.titles[docname].astext()
            summary = _summary(env, docname)
            link = _link(app.config.html_baseurl, docname)
            entries.append(f"- [{title}]({link})" + (f": {summary}" if summary else ""))
        if entries:
            lines += ["", f"## {caption}", "", *entries]

    (outdir / INDEX_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    (outdir / FULL_FILE).write_text("\n\n".join(full) + "\n", encoding="utf-8")


def setup(app: Sphinx) -> dict[str, bool]:
    """Register the config values and the build-finished writer."""
    app.add_config_value("llms_txt_language", "en", "html")
    app.add_config_value("llms_txt_summary", "", "html")
    app.connect("build-finished", _write)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
