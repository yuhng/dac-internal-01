"""Improvement API: tailored CV rewrites for one scoring session, from the improvement RAG pipeline."""

import logging
from typing import Any

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status
from openai import OpenAIError

from backend.app.core.auth import current_user
from backend.app.core.postgre.ingest import load_improvement, save_improvement
from backend.app.module.improvement.main import run_improvement

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/improvement", tags=["improvement"])

UNAVAILABLE = "The improvement service is unavailable. Try again in a moment."


# Sync def: FastAPI runs it in a worker thread, so the slow pipeline does not block other requests.
# shortcut: two requests for the same uncached session both run the pipeline; add a lock or job table if that costs too much.
@router.post("/{session_id}")
def improve(session_id: str, user: dict[str, Any] = Depends(current_user)) -> list[dict[str, Any]]:
    try:
        row = load_improvement(session_id, user["id"])
    except psycopg.Error as err:
        logger.exception("Loading the scoring session failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, UNAVAILABLE) from err
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That score was not found. Score your CV again.")
    if row[0] is not None:
        return row[0]

    try:
        improvements = run_improvement(session_id, user["id"])["improvements"]
    except LookupError as err:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That score was not found. Score your CV again.") from err
    except ValueError as err:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "This job description has no sections to compare against. Score it again.") from err
    except (OpenAIError, RuntimeError, psycopg.Error) as err:
        logger.exception("Improvement pipeline failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, UNAVAILABLE) from err

    # The pipeline turns LLM failures into review_needed results; caching an all-failed run would lock in an outage.
    if any(item["status"] != "review_needed" for item in improvements):
        try:
            save_improvement(session_id, user["id"], improvements)
        except psycopg.Error:
            logger.exception("Caching improvements failed")  # results are still valid; the next visit reruns
    return improvements
