"""Render installation data derived from the repository.

The system package list comes from ``docker/Dockerfile`` and the Python pin
from ``pyproject.toml`` (through the ``python_max`` config value), so the
installation guide cannot drift from the project metadata.
"""

from __future__ import annotations

import re
from pathlib import Path

from docutils import nodes
from docutils.parsers.rst import Directive
from docutils.statemachine import StringList
from sphinx.util import logging

logger = logging.getLogger(__name__)

DOCKERFILE = Path(__file__).resolve().parents[3] / "docker" / "Dockerfile"

# Purpose of each package in the reference image. Packages without an entry are
# still listed, with a generic description.
PURPOSES = {
    "graphviz": "Generate the experiment graph layouts. Required at runtime.",
    "git": "Install the API from a Git ref instead of PyPI.",
    "gcc": "Compile Python dependencies that ship no wheel for your platform.",
    "lsof": "Run the test suite, which inspects the files held open by a process.",
}

FALLBACK_PURPOSE = "Installed by the reference container image."


def _installed_packages() -> list[str]:
    """Return the packages installed with ``apt-get install`` in the Dockerfile."""
    if not DOCKERFILE.exists():
        logger.warning("System dependencies: %s not found.", DOCKERFILE)
        return []

    content = DOCKERFILE.read_text(encoding="utf-8").replace("\\\n", " ")
    match = re.search(r"apt-get install\s+(.+?)(?=&&|\n|$)", content)
    if not match:
        logger.warning("System dependencies: no apt-get install in %s.", DOCKERFILE)
        return []

    return [token for token in match.group(1).split() if not token.startswith("-")]


class _RenderedDirective(Directive):
    """Base class that parses the rST lines produced by ``_lines``."""

    has_content = False

    def _lines(self) -> list[str]:
        raise NotImplementedError

    def run(self) -> list[nodes.Node]:
        lines = self._lines()
        if not lines:
            return []
        container = nodes.container()
        self.state.nested_parse(StringList(lines), self.content_offset, container)
        return [container]


class SystemDependencies(_RenderedDirective):
    """Render the system packages and the command that installs them."""

    def _lines(self) -> list[str]:
        packages = _installed_packages()
        if not packages:
            return []

        lines = [".. list-table::", "   :header-rows: 1", "   :widths: 15 85", ""]
        lines += ["   * - Package", "     - Needed for"]
        for package in packages:
            purpose = PURPOSES.get(package, FALLBACK_PURPOSE)
            lines += [f"   * - ``{package}``", f"     - {purpose}"]

        lines += [
            "",
            "Install them on Debian or Ubuntu with:",
            "",
            ".. code-block:: bash",
            "",
            f"   sudo apt install -y {' '.join(packages)}",
        ]
        return lines


class CondaInstall(_RenderedDirective):
    """Render the conda commands that install the API into a new environment."""

    def _lines(self) -> list[str]:
        python_pin = self.state.document.settings.env.config.python_max
        return [
            ".. code-block:: bash",
            "",
            f"   conda create -n autosubmit-api python={python_pin} -c conda-forge",
            "   conda activate autosubmit-api",
            "   python -m pip install autosubmit-api",
        ]


def setup(app):
    app.add_directive("system-dependencies", SystemDependencies)
    app.add_directive("conda-install", CondaInstall)
    app.add_config_value("python_max", "", "env")
    return {"version": "1.0", "parallel_read_safe": True}
