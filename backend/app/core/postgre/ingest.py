"""Stores parsed documents in Postgres. Connection settings come from the PG* environment variables."""

from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from backend.app.core.auth import CREATE_AUTH
from backend.app.schema.schema import JobDescription, ResumeDocument

## Schema
# One row per ResumeDocument; `row` holds the full validated document as JSON.
CREATE_DOCUMENTS = """
CREATE TABLE IF NOT EXISTS documents (
    id text PRIMARY KEY,
    row jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
-- shortcut: rows saved before login existed keep user_id NULL and belong to no one; delete them or assign an owner before making the column NOT NULL.
ALTER TABLE documents ADD COLUMN IF NOT EXISTS user_id bigint REFERENCES users(id) ON DELETE CASCADE;
"""

# Ingestion
UPSERT_DOCUMENT = """
INSERT INTO documents (id, row, user_id) VALUES (%s, %s, %s)
ON CONFLICT (id) DO UPDATE SET row = EXCLUDED.row, created_at = now()
WHERE documents.user_id = EXCLUDED.user_id
"""


def save_document(record: dict[str, Any], user_id: int) -> None:
    """Store a v2 ResumeDocument owned by user_id; anything that does not match schema.py is rejected before writing.
    Any read of documents must filter by user_id too."""
    ResumeDocument.model_validate(record)
    with psycopg.connect() as connection:
        connection.execute(CREATE_AUTH)  # documents.user_id references users
        connection.execute(CREATE_DOCUMENTS)
        connection.execute(UPSERT_DOCUMENT, (record["document_id"], Jsonb(record), user_id))


# One row per scoring run: one CV scored against one JD. Improvement reloads both from here.
CREATE_SCORING_SESSIONS = """
CREATE TABLE IF NOT EXISTS scoring_sessions (
    id text PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    document_id text NOT NULL,
    job_id text NOT NULL,
    cv jsonb NOT NULL,
    jd jsonb NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
-- Improvement results for the session, filled on the first /api/improvement run.
ALTER TABLE scoring_sessions ADD COLUMN IF NOT EXISTS improvement jsonb;
-- The job title and company typed on the score page, so a session can be reopened as it was scored.
ALTER TABLE scoring_sessions ADD COLUMN IF NOT EXISTS title text NOT NULL DEFAULT '';
ALTER TABLE scoring_sessions ADD COLUMN IF NOT EXISTS company text NOT NULL DEFAULT '';
"""


def save_scoring_session(session_id: str, cv: ResumeDocument, jd: JobDescription,
                         result: dict[str, Any], user_id: int, *, title: str = "", company: str = "") -> None:
    """Store the exact CV and JD that were scored, so improvement runs on the same inputs."""
    with psycopg.connect() as connection:
        connection.execute(CREATE_AUTH)
        connection.execute(CREATE_SCORING_SESSIONS)
        connection.execute(
            "INSERT INTO scoring_sessions (id, user_id, document_id, job_id, cv, jd, result, title, company)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (session_id, user_id, cv.document_id, jd.job_id,
             Jsonb(cv.model_dump()), Jsonb(jd.model_dump()), Jsonb(result), title, company),
        )

# 
def load_scoring_session(session_id: str, user_id: int) -> tuple[ResumeDocument, JobDescription] | None:
    """The session's CV and JD, revalidated; None if it does not exist or belongs to another user."""
    with psycopg.connect() as connection:
        connection.execute(CREATE_AUTH)
        connection.execute(CREATE_SCORING_SESSIONS)
        row = connection.execute(
            "SELECT cv, jd FROM scoring_sessions WHERE id = %s AND user_id = %s", (session_id, user_id)
        ).fetchone()
    if row is None:
        return None
    return ResumeDocument.model_validate(row[0]), JobDescription.model_validate(row[1])


def load_scoring_result(session_id: str, user_id: int) -> dict[str, Any] | None:
    """The session as /api/scoring/analyze returned it, plus its inputs; None if missing or another user's."""
    with psycopg.connect() as connection:
        connection.execute(CREATE_AUTH)
        connection.execute(CREATE_SCORING_SESSIONS)
        row = connection.execute(
            "SELECT title, company, jd ->> 'source_text', cv, result FROM scoring_sessions WHERE id = %s AND user_id = %s",
            (session_id, user_id),
        ).fetchone()
    if row is None:
        return None
    title, company, jd_text, cv, result = row
    return {"session_id": session_id, "title": title, "company": company, "jd": jd_text or "", "document": cv, **result}


def load_improvement(session_id: str, user_id: int) -> tuple[Any] | None:
    """None if the session does not exist or belongs to another user, else (improvement,); improvement is None until saved."""
    with psycopg.connect() as connection:
        connection.execute(CREATE_AUTH)
        connection.execute(CREATE_SCORING_SESSIONS)
        return connection.execute(
            "SELECT improvement FROM scoring_sessions WHERE id = %s AND user_id = %s", (session_id, user_id)
        ).fetchone()


def save_improvement(session_id: str, user_id: int, improvement: list[dict[str, Any]]) -> None:
    with psycopg.connect() as connection:
        connection.execute(
            "UPDATE scoring_sessions SET improvement = %s WHERE id = %s AND user_id = %s",
            (Jsonb(improvement), session_id, user_id),
        )
