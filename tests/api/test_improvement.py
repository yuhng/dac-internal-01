import json
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

import backend.api.improvement as improvement_api
from backend.app.core.postgre.ingest import save_scoring_session
from backend.app.main import app
from backend.app.schema.schema import JobDescription, ResumeDocument

load_dotenv()


def _db_up() -> bool:
    try:
        psycopg.connect(connect_timeout=2).close()
        return True
    except psycopg.Error:
        return False


pytestmark = pytest.mark.skipif(not _db_up(), reason="Postgres is not reachable")


def _logged_in(monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "0")  # TestClient talks plain http
    client = TestClient(app)
    response = client.post("/api/auth/register",
                           json={"email": f"improve-{uuid4().hex}@example.com", "password": "a long password"})
    return client, response.json()["id"]


def _session(user_id):
    data = json.loads((Path(__file__).parents[2] / "sample_extracted.json").read_text())
    session_id = f"SESSION_{uuid4().hex}"
    save_scoring_session(session_id, ResumeDocument.model_validate_json(json.dumps(data["cv"])),
                         JobDescription.model_validate_json(json.dumps(data["jd"])), {}, user_id)
    return session_id


def _fake_pipeline(monkeypatch, status):
    calls = []
    def run(session_id, user_id):
        calls.append(session_id)
        return {"improvements": [{"requirement_id": "CHUNK_0001", "status": status, "recommendations": []}]}
    monkeypatch.setattr(improvement_api, "run_improvement", run)
    return calls


def test_other_users_session_is_not_found(monkeypatch):
    owner, owner_id = _logged_in(monkeypatch)
    session_id = _session(owner_id)
    other, _ = _logged_in(monkeypatch)
    _fake_pipeline(monkeypatch, "generated")
    assert other.post(f"/api/improvement/{session_id}").status_code == 404


def test_result_is_cached_after_first_run(monkeypatch):
    client, user_id = _logged_in(monkeypatch)
    session_id = _session(user_id)
    calls = _fake_pipeline(monkeypatch, "generated")

    first = client.post(f"/api/improvement/{session_id}")
    second = client.post(f"/api/improvement/{session_id}")
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json() and len(calls) == 1


def test_all_failed_run_is_not_cached(monkeypatch):
    client, user_id = _logged_in(monkeypatch)
    session_id = _session(user_id)
    calls = _fake_pipeline(monkeypatch, "review_needed")

    client.post(f"/api/improvement/{session_id}")
    client.post(f"/api/improvement/{session_id}")
    assert len(calls) == 2
