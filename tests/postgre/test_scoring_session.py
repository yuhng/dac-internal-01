import json
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from dotenv import load_dotenv

from backend.app.core.auth import create_user
from backend.app.core.postgre.ingest import load_scoring_session, save_scoring_session
from backend.app.schema.schema import JobDescription, ResumeDocument

load_dotenv()


def _db_up() -> bool:
    try:
        psycopg.connect(connect_timeout=2).close()
        return True
    except psycopg.Error:
        return False


@pytest.mark.skipif(not _db_up(), reason="Postgres is not reachable")
def test_session_round_trip_is_owner_only():
    data = json.loads((Path(__file__).parents[2] / "sample_extracted.json").read_text())
    cv = ResumeDocument.model_validate_json(json.dumps(data["cv"]))
    jd = JobDescription.model_validate_json(json.dumps(data["jd"]))
    owner = create_user(f"owner-{uuid4().hex}@example.com", "a long password")
    other = create_user(f"other-{uuid4().hex}@example.com", "a long password")
    session_id = f"SESSION_{uuid4().hex}"

    save_scoring_session(session_id, cv, jd, {"overall_score": 1}, owner["id"])

    assert load_scoring_session(session_id, owner["id"]) == (cv, jd)
    assert load_scoring_session(session_id, other["id"]) is None
