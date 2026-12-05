"""The docs build publishes llms.txt, llms-full.txt and per-page Markdown."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("myst_parser")
from sphinx.application import Sphinx

EXT_DIR = Path(__file__).resolve().parents[3] / "docs" / "developer" / "_ext"

CONF = f"""
import sys
sys.path.insert(0, {str(EXT_DIR)!r})
project = "Demo"
extensions = ["myst_parser", "llms_txt"]
llms_txt_language = "en"
llms_txt_summary = "Demo gateway docs."
"""

INDEX = """Demo
====

.. toctree::
   :caption: Start

   first

.. toctree::
   :caption: Reference

   second
   notes
"""

PAGES = {
    "first.md": "# First page\n\nFirst sentence here. Second sentence.\n\nSee [Second](second.md).\n",
    "second.md": "# Second page\n\nOnly paragraph\n",
    "notes.rst": "Notes\n=====\n\nAn rst page.\n",
}


def _build(tmp_path: Path, language: str) -> Path:
    src = tmp_path / "src"
    src.mkdir()
    (src / "conf.py").write_text(CONF)
    (src / "index.rst").write_text(INDEX)
    for name, body in PAGES.items():
        (src / name).write_text(body)
    out = tmp_path / "out"
    app = Sphinx(
        str(src),
        str(src),
        str(out),
        str(tmp_path / "doctrees"),
        "html",
        confoverrides={"language": language},
        status=None,
        warningiserror=True,
    )
    app.build()
    return out


def test_root_language_build_writes_index_full_text_and_sources(tmp_path: Path) -> None:
    out = _build(tmp_path, "en")

    assert (out / "llms.txt").read_text() == (
        "# Demo\n\n> Demo gateway docs.\n\n"
        "## Start\n\n- [First page](first.md): First sentence here.\n\n"
        "## Reference\n\n- [Second page](second.md): Only paragraph\n"
    )
    assert (out / "first.md").read_text() == PAGES["first.md"]
    assert (out / "llms-full.txt").read_text() == (
        PAGES["first.md"].strip() + "\n\n" + PAGES["second.md"].strip() + "\n"
    )
    assert not (out / "notes.md").exists()


def test_translated_build_writes_nothing(tmp_path: Path) -> None:
    out = _build(tmp_path, "zh_CN")

    assert not (out / "llms.txt").exists()
    assert not (out / "first.md").exists()
