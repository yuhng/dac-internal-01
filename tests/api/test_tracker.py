import json
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from backend.app.core.postgre.ingest import save_improvement, save_scoring_session
from backend.app.core.postgre.tracker import improvement_summary
from backend.app.main import app
from backend.app.schema.schema import JobDescription, ResumeDocument

load_dotenv()


def _db_up() -> bool:
    try:
        psycopg.connect(connect_timeout=2).close()
        return True
    except psycopg.Error:
        return False


def test_improvement_summary_counts_rewrites_and_questions():
    improvement = [
        {"recommendations": [{"original_text": "a", "improved_text": "b", "clarification_question": None},
                             {"original_text": "c", "improved_text": "d", "clarification_question": None}]},
        {"recommendations": [{"original_text": None, "improved_text": None, "clarification_question": "AWS?"}]},
        {"recommendations": []},
    ]
    assert improvement_summary(improvement) == {"rewrites": 2, "questions": 1}
    assert improvement_summary(None) is None


db = pytest.mark.skipif(not _db_up(), reason="Postgres is not reachable")


def _logged_in(monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "0")  # TestClient talks plain http
    client = TestClient(app)
    response = client.post("/api/auth/register",
                           json={"email": f"tracker-{uuid4().hex}@example.com", "password": "a long password"})
    return client, response.json()["id"]


def _session(user_id, **inputs):
    data = json.loads((Path(__file__).parents[2] / "sample_extracted.json").read_text())
    session_id = f"SESSION_{uuid4().hex}"
    save_scoring_session(session_id, ResumeDocument.model_validate_json(json.dumps(data["cv"])),
                         JobDescription.model_validate_json(json.dumps(data["jd"])),
                         {"overall": {"overall_score_100": 71.6}}, user_id, **inputs)
    return session_id


@db
def test_scored_entry_reads_score_and_improvement_from_session(monkeypatch):
    client, user_id = _logged_in(monkeypatch)
    session_id = _session(user_id)

    created = client.post("/api/tracker", json={"role": "Data Engineer", "company": "Acme", "session_id": session_id})
    assert created.status_code == 201
    assert created.json() | {"id": None, "date": None} == {
        "id": None, "date": None, "sessionId": session_id, "role": "Data Engineer", "company": "Acme", "status": "Saved",
        "score": 72, "improvement": None}

    # Improvement run after saving shows up without saving again.
    save_improvement(session_id, user_id, [{"recommendations": [
        {"original_text": "a", "improved_text": "b", "clarification_question": None}]}])
    [entry] = client.get("/api/tracker").json()
    assert entry["improvement"] == {"rewrites": 1, "questions": 0}

    again = client.post("/api/tracker", json={"role": "Data Engineer", "company": "Acme", "session_id": session_id})
    assert again.json()["id"] == entry["id"] and len(client.get("/api/tracker").json()) == 1


@db
def test_manual_entry_status_and_remove(monkeypatch):
    client, _ = _logged_in(monkeypatch)
    entry = client.post("/api/tracker", json={"role": "Analyst", "company": "Beta"}).json()
    assert entry["score"] is None and entry["improvement"] is None

    assert client.patch(f"/api/tracker/{entry['id']}", json={"status": "Interview"}).status_code == 204
    assert client.get("/api/tracker").json()[0]["status"] == "Interview"
    assert client.patch(f"/api/tracker/{entry['id']}", json={"status": "Ghosted"}).status_code == 422
    assert client.delete(f"/api/tracker/{entry['id']}").status_code == 204
    assert client.get("/api/tracker").json() == []


@db
def test_users_only_see_and_change_their_own_entries(monkeypatch):
    owner, owner_id = _logged_in(monkeypatch)
    session_id = _session(owner_id)
    entry = owner.post("/api/tracker", json={"role": "R", "company": "C", "session_id": session_id}).json()

    other, _ = _logged_in(monkeypatch)
    assert other.get("/api/tracker").json() == []
    assert other.post("/api/tracker", json={"role": "R", "company": "C", "session_id": session_id}).status_code == 404
    assert other.patch(f"/api/tracker/{entry['id']}", json={"status": "Offer"}).status_code == 404
    assert other.delete(f"/api/tracker/{entry['id']}").status_code == 404


@db
def test_saved_session_reopens_with_its_inputs_for_owner_only(monkeypatch):
    owner, owner_id = _logged_in(monkeypatch)
    session_id = _session(owner_id, title="Data Engineer", company="Acme")

    reopened = owner.get(f"/api/scoring/sessions/{session_id}")
    assert reopened.status_code == 200
    body = reopened.json()
    assert body["session_id"] == session_id and body["title"] == "Data Engineer" and body["company"] == "Acme"
    assert body["jd"].startswith("Senior Data Engineer") and body["document"]["document_id"] == "CV_001"
    assert body["overall"] == {"overall_score_100": 71.6}

    other, _ = _logged_in(monkeypatch)
    assert other.get(f"/api/scoring/sessions/{session_id}").status_code == 404
