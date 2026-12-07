"""Write the app's OpenAPI specification to ``docs/source/api/openapi.json``.

The docs build generates this file automatically so nothing has to be committed.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "docs" / "source" / "_ext"))

from openapi_spec import write_spec

OUTPUT = REPO_ROOT / "docs" / "source" / "api" / "openapi.json"


def main() -> int:
    changed = write_spec(OUTPUT)
    print(f"{'Wrote' if changed else 'Unchanged:'} {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
