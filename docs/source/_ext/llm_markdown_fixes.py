"""Teach the Markdown builder (used by ``sphinx_llm.txt``) about two node types.

Without this, ``sphinx-markdown-builder`` logs "unknown node type" warnings for figure
captions and for sphinx-design card titles, which would fail ``sphinx-build -W``.
"""

from __future__ import annotations


def setup(app):
    try:
        from sphinx_markdown_builder.translator import MarkdownTranslator
    except ImportError:
        # Markdown output not installed: nothing to patch
        return {"parallel_read_safe": True}

    MarkdownTranslator.visit_caption = (
        MarkdownTranslator.visit_paragraph
    ) # figure/code captions
    MarkdownTranslator.visit_PassthroughTextElement = lambda self, node: (
        None
    ) # card titles
    MarkdownTranslator.depart_PassthroughTextElement = lambda self, node: None
    return {"parallel_read_safe": True}
