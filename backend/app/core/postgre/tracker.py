"""Application tracker rows. A scored row points at its scoring session, so score and improvement are read live from it."""

from typing import Any
from uuid import uuid4

import psycopg

from backend.app.core.auth import CREATE_AUTH
from backend.app.core.postgre.ingest import CREATE_SCORING_SESSIONS

STATUSES = ("Saved", "Applied", "Interview", "Offer", "Rejected")

CREATE_TRACKER = f"""
CREATE TABLE IF NOT EXISTS tracker_entries (
    id text PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    -- NULL for entries added by hand; UNIQUE so saving the same score twice keeps one row.
    session_id text UNIQUE REFERENCES scoring_sessions(id) ON DELETE CASCADE,
    role text NOT NULL,
    company text NOT NULL,
    status text NOT NULL DEFAULT 'Saved' CHECK (status IN ({", ".join(f"'{s}'" for s in STATUSES)})),
    created_at timestamptz NOT NULL DEFAULT now()
);
"""

SELECT_ENTRIES = """
SELECT t.id, t.session_id, t.role, t.company, t.status, t.created_at::date::text,
       s.result -> 'overall' ->> 'overall_score_100', s.improvement
FROM tracker_entries t LEFT JOIN scoring_sessions s ON s.id = t.session_id
WHERE t.user_id = %s
"""


def _connect():
    connection = psycopg.connect()
    connection.execute(CREATE_AUTH)
    connection.execute(CREATE_SCORING_SESSIONS)
    connection.execute(CREATE_TRACKER)
    return connection


def improvement_summary(improvement: list[dict[str, Any]] | None) -> dict[str, int] | None:
    """Counts what the Improve page shows: rewrites (before/after) and clarification questions. None if not run yet."""
    if improvement is None:
        return None
    recs = [rec for item in improvement for rec in item.get("recommendations", [])]
    return {
        "rewrites": sum(1 for r in recs if r.get("original_text") and r.get("improved_text")),
        "questions": sum(1 for r in recs if not (r.get("original_text") and r.get("improved_text"))
                         and r.get("clarification_question")),
    }


def _entry(row) -> dict[str, Any]:
    entry_id, session_id, role, company, status, date, score, improvement = row
    return {"id": entry_id, "sessionId": session_id, "role": role, "company": company, "status": status, "date": date,
            "score": None if score is None else round(float(score)),
            "improvement": improvement_summary(improvement)}


def list_entries(user_id: int) -> list[dict[str, Any]]:
    with _connect() as connection:
        rows = connection.execute(SELECT_ENTRIES + " ORDER BY t.created_at DESC", (user_id,)).fetchall()
    return [_entry(row) for row in rows]


def add_entry(user_id: int, role: str, company: str, session_id: str | None = None) -> dict[str, Any] | None:
    """The new entry, or the existing one if this session is already tracked. None if the session isn't this user's."""
    with _connect() as connection:
        if session_id is not None:
            owned = connection.execute(
                "SELECT 1 FROM scoring_sessions WHERE id = %s AND user_id = %s", (session_id, user_id)
            ).fetchone()
            if owned is None:
                return None
        entry_id = f"TRACK_{uuid4().hex}"
        inserted = connection.execute(
            "INSERT INTO tracker_entries (id, user_id, session_id, role, company) VALUES (%s, %s, %s, %s, %s)"
            " ON CONFLICT (session_id) DO NOTHING RETURNING id",
            (entry_id, user_id, session_id, role, company),
        ).fetchone()
        where, value = ("t.id = %s", entry_id) if inserted else ("t.session_id = %s", session_id)
        row = connection.execute(SELECT_ENTRIES + f" AND {where}", (user_id, value)).fetchone()
    return _entry(row)


def update_status(user_id: int, entry_id: str, status: str) -> bool:
    with _connect() as connection:
        return connection.execute(
            "UPDATE tracker_entries SET status = %s WHERE id = %s AND user_id = %s", (status, entry_id, user_id)
        ).rowcount == 1


def remove_entry(user_id: int, entry_id: str) -> bool:
    with _connect() as connection:
        return connection.execute(
            "DELETE FROM tracker_entries WHERE id = %s AND user_id = %s", (entry_id, user_id)
        ).rowcount == 1
