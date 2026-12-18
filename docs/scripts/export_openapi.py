"""Write the app's OpenAPI specification to docs/source/api/openapi.json.

The file is generated from the app and is not committed. CI, Read the Docs and
``make -C docs html`` run this script before building the docs. It needs the project
installed with its docs extra: ``pip install -e .[docs]``.
"""

import json
import os
import tempfile
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "source" / "api" / "openapi.json"

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as home:
        # Importing the app creates databases under the user's home.
        Path(home, "debug", "autosubmit", "metadata").mkdir(parents=True)
        os.environ["HOME"] = home
        from autosubmit_api.app import app

        spec = app.openapi()
    OUTPUT.write_text(json.dumps(spec, indent=2, sort_keys=False) + "\n")
    print(f"Wrote {OUTPUT}")
