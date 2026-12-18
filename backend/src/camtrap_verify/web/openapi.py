"""The OpenAPI of the web API as a file the frontend generates its types from: ``frontend/openapi.json``, kept in step
with the routes by a test, and ``frontend/src/api.generated.ts``, made from it by ``npm run api:types``.

    uv run python -m camtrap_verify.web.openapi      # from backend/src
"""
import json
from pathlib import Path

FILE = Path(__file__).resolve().parents[4] / "frontend" / "openapi.json"


def schema_text() -> str:
    """The OpenAPI of the app as JSON text, the same every time it is made."""
    from camtrap_verify.web.main import app
    return json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write() -> Path:
    FILE.write_text(schema_text(), encoding="utf-8")
    return FILE


if __name__ == "__main__":
    print(write())
