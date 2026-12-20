"""The OpenAPI of the web API as a file the frontend makes its types from: ``frontend/openapi.json``, kept in step with the routes by a
test, and ``frontend/src/api.generated.ts``, made from it by ``npm run api:types`` (or ``uv run cli frontend types``).

    uv run python -m camtrap_verify.web.openapi      # from src
"""
from __future__ import annotations

import json
from pathlib import Path

FILE = Path(__file__).resolve().parents[3] / "frontend" / "openapi.json"


def schema_text() -> str:
    """The OpenAPI of the app as JSON text, the same every time it is made: keys sorted, two spaces of indentation.

    Returns:
        The text, ending in a newline.

    Examples:
        >>> '"openapi"' in schema_text()
        True
    """
    from camtrap_verify.web.main import app
    return json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write() -> Path:
    """Writes the OpenAPI where the frontend reads it.

    Returns:
        The file.
    """
    FILE.write_text(schema_text(), encoding="utf-8", newline="\n")       # the same bytes on every system: no CRLF on Windows
    return FILE


if __name__ == "__main__":
    print(write())
