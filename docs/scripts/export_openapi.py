"""Export the FastAPI OpenAPI spec to docs/source/api/openapi.json.

Run with the project's runtime dependencies installed (``pip install -e .`` or
``pip install -e .[docs]``)
- ``python docs/scripts/export_openapi.py``          # write the file
- ``python docs/scripts/export_openapi.py --check``  # exit 1 if the committed file is stale
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "source" / "api" / "openapi.json"


def build_spec() -> dict:
    with tempfile.TemporaryDirectory() as home:
        for sub in ("graph", "data", "test"):
            Path(home, "debug", "autosubmit", "metadata", sub).mkdir(parents=True)
        os.environ["HOME"] = home
        os.environ.setdefault("PROTECTION_LEVEL", "NONE")
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from autosubmit_api.app import app

        return app.openapi()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true", help="fail if the file is out of date"
    )
    args = parser.parse_args()

    text = json.dumps(build_spec(), indent=2, sort_keys=False) + "\n"
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != text:
            print(
                f"{OUTPUT} is out of date. Run: python docs/scripts/export_openapi.py"
            )
            return 1
        return 0
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"Wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
