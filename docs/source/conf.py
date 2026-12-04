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

extensions = []

html_theme = "pydata_sphinx_theme"

html_static_path = ["_static"]

html_logo = "_static/Logo.svg"

html_css_files = ["custom.css"]

html_context = {
    "github_user": "BSC-ES",
    "github_repo": "autosubmit-api",
    "github_version": "main",
}

html_theme_options = {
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
