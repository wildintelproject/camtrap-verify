"""The API describes itself: /openapi.json, which /docs reads, is generated, and the one the frontend makes its types from is kept in step."""
from camtrap_verify.web.main import app


def test_the_openapi_is_generated():
    app.openapi_schema = None  # generated again, not what an earlier test left
    paths = app.openapi()["paths"]
    assert "/api/backup/read" in paths and "/api/setup" in paths
    assert len(paths) > 40


def test_the_openapi_is_written_where_the_frontend_reads_it_and_with_the_same_line_endings_everywhere(tmp_path, monkeypatch):
    from camtrap_verify.web import openapi
    monkeypatch.setattr(openapi, "FILE", tmp_path / "openapi.json")
    assert openapi.write() == tmp_path / "openapi.json"
    written = (tmp_path / "openapi.json").read_bytes()
    assert written == openapi.schema_text().encode("utf-8") and b"\r" not in written and written.endswith(b"}\n")


def test_the_openapi_the_frontend_makes_its_types_from_is_up_to_date():
    """``frontend/openapi.json`` is the OpenAPI of the routes. When a route changes, ``uv run cli frontend types`` makes it again — and, from
    it, ``frontend/src/api.generated.ts``, which CI checks too."""
    from camtrap_verify.web import openapi
    assert openapi.FILE.read_text(encoding="utf-8") == openapi.schema_text(), "frontend/openapi.json is out of date: run `uv run cli frontend types`"
