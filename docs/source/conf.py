# Configuration file for the Sphinx documentation builder.

import re
from pathlib import Path

from packaging.specifiers import SpecifierSet

# -- Project information

project = "Autosubmit API"
copyright = "2026, Barcelona Supercomputing Center, BSC"
author = "Barcelona Supercomputing Center"

# Read the version from the source file; importing the app here has side effects.
_init_py = (Path(__file__).resolve().parents[2] / "autosubmit_api" / "__init__.py").read_text(
    encoding="utf-8"
)
_version_match = re.search(r'^__version__ = "([^"]+)"', _init_py, re.MULTILINE)
assert _version_match, "Cannot read __version__ from autosubmit_api/__init__.py"
release = _version_match.group(1)
version = ".".join(release.split(".")[:2])

# -- General configuration

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "_ext"))

extensions = [
    "openapi_resources",
    "installation",
    "sphinxcontrib.openapi",
    "sphinx_design",
    "sphinx_copybutton",
]

def _format_python_versions(versions: list[str]) -> str:
    """Join versions for prose: ``3.10, 3.11 or 3.12``."""
    if len(versions) < 2:
        return "".join(versions)
    return ", ".join(versions[:-1]) + " or " + versions[-1]


def _supported_python_versions() -> list[str]:
    """List the supported Python minor releases declared in ``requires-python``."""
    pyproject = (Path(__file__).resolve().parents[2] / "pyproject.toml").read_text(
        encoding="utf-8"
    )
    requires_python = re.search(
        r'^requires-python\s*=\s*"([^"]+)"', pyproject, re.MULTILINE
    )
    assert requires_python, "Cannot read requires-python from pyproject.toml"
    specifiers = SpecifierSet(requires_python.group(1))

    versions: list[str] = []
    for minor in range(0, 100):
        version = f"3.{minor}"
        if specifiers.contains(version):
            versions.append(version)
        elif versions:
            # Stop at the first release outside the supported range.
            break
    return versions


python_versions = _format_python_versions(_supported_python_versions())
python_max = _supported_python_versions()[-1]

rst_prolog = f"""
.. |api_host| replace:: ``$AS_API_HOST``
.. |python_versions| replace:: {python_versions}
"""

copybutton_prompt_text = r"\$ |>>> "
copybutton_prompt_is_regexp = True

html_theme = "pydata_sphinx_theme"

html_static_path = ["_static"]

html_logo = "_static/img/Logo.svg"

html_css_files = ["css/custom.css"]
html_js_files = ["js/page-actions.js"]
templates_path = ["_templates"]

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
