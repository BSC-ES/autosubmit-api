# Configuration file for the Sphinx documentation builder.

import re
from pathlib import Path

# -- Project information

project = "Autosubmit API"
copyright = "2026, Barcelona Supercomputing Center, BSC"
author = "Barcelona Supercomputing Center"

# Read the version without importing the package: the docs build does not install it.
_init_py = (Path(__file__).resolve().parents[2] / "autosubmit_api" / "__init__.py").read_text(
    encoding="utf-8"
)
release = re.search(r'^__version__ = "([^"]+)"', _init_py, re.MULTILINE).group(1)
version = ".".join(release.split(".")[:2])

# -- General configuration

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "_ext"))

extensions = [
    "openapi_resources",
    "sphinxcontrib.openapi",
    "sphinx_design",
    "sphinx_copybutton",
    "sphinx.ext.extlinks",
    "llm_markdown_fixes",
    "sphinx_llm.txt",
]

rst_prolog = """
.. |api_host| replace:: ``$AS_API_HOST``
"""

copybutton_prompt_text = r"\$ |>>> "
copybutton_prompt_is_regexp = True

html_theme = "pydata_sphinx_theme"

html_static_path = ["_static"]

html_logo = "_static/Logo.svg"

html_css_files = ["custom.css"]
html_js_files = ["page-actions.js"]
templates_path = ["_templates"]

html_context = {
    "github_user": "BSC-ES",
    "github_repo": "autosubmit-api",
    "github_version": "main",
}

html_theme_options = {
    "article_header_end": ["page-actions"],
    "header_links_before_dropdown": 6,
    "show_nav_level": 2,
    "icon_links": [
        {
            "name": "GitHub",
            "url": "https://github.com/BSC-ES/autosubmit-api",
            "icon": "fa-brands fa-square-github",
            "type": "fontawesome",
        },
    ],
}

# Add meta tags
html_meta = {
    "description": "Autosubmit API documentation",
    "keywords": "autosubmit, API, documentation, BSC-ES",
    "author": "BSC-ES",
}


# -- API reference: one entry per resource page
openapi_spec = "api/openapi.json"
openapi_resources = [
    {
        "slug": "general",
        "title": "General",
        "intro": "Service-level routes. The service root and the index of the v4 router.",
        "include": [r"^/$", r"^/v4$"],
    },
    {
        "slug": "auth",
        "title": "Authentication",
        "intro": "Login with CAS, GitHub OAuth2 or OpenID Connect, and token verification. See :ref:`apiAuthentication` for the full flow.",
        "include": [r"^/v4/auth/"],
    },
    {
        "slug": "experiments",
        "title": "Experiments",
        "intro": "Search and inspect experiments, their runs, wrappers and ETA. Job-level routes are under :doc:`jobs`.",
        "include": [r"^/v4/experiments$", r"^/v4/experiments/\{expid\}$", r"^/v4/experiments/\{expid\}/(?!jobs)"],
    },
    {
        "slug": "jobs",
        "title": "Jobs",
        "intro": "Job details of an experiment, with their parents and children.",
        "include": [r"^/v4/experiments/\{expid\}/jobs"],
    },
    {
        "slug": "runners",
        "title": "Runners",
        "intro": "Configure and drive Autosubmit runners (run, stop, create, set job status). Concepts and profile setup are in :ref:`runnersGuide`.",
        "include": [r"^/v4/runners/"],
    },
    {
        "slug": "user-settings",
        "title": "User settings",
        "intro": "Settings stored per authenticated user.",
        "include": [r"^/v4/user-settings/"],
    },
    {
        "slug": "v3",
        "title": "v3 routes",
        "intro": "First-generation routes, kept for existing clients. New integrations should use ``/v4``.",
        "include": [r"^/v3/"],
    },
    {
        "slug": "v4alpha",
        "title": "v4alpha routes",
        "intro": "Experimental routes. They may change without notice.",
        "include": [r"^/v4alpha/"],
    },
]
