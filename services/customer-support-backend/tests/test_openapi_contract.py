import json
from pathlib import Path

from app.main import app


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BACKEND_OPENAPI_PATH = REPOSITORY_ROOT / "backend" / "openapi.json"
FRONTEND_OPENAPI_PATH = REPOSITORY_ROOT / "frontend" / "openapi.json"


def _canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def test_backend_openapi_snapshot_matches_live_schema() -> None:
    live_schema = app.openapi()
    snapshot_schema = json.loads(BACKEND_OPENAPI_PATH.read_text())

    assert _canonical_json(snapshot_schema) == _canonical_json(live_schema)


def test_frontend_openapi_snapshot_matches_backend_snapshot() -> None:
    backend_schema = json.loads(BACKEND_OPENAPI_PATH.read_text())
    frontend_schema = json.loads(FRONTEND_OPENAPI_PATH.read_text())

    assert _canonical_json(frontend_schema) == _canonical_json(backend_schema)
