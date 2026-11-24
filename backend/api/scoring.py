"""Scoring API: scores a structured CV against a job description with scoring v2."""

import logging
from typing import Any
from uuid import uuid4

import psycopg
from fastapi import APIRouter, Depends, HTTPException, status
from openai import OpenAIError
from pydantic import BaseModel, Field
from typesafe_sdk import TypeSafeError

from backend.app.core.auth import current_user
from backend.app.core.postgre.ingest import load_scoring_result, save_scoring_session
from backend.app.module.scoring_v2.extract_jd import extract_jd
from backend.app.module.scoring_v2.overall_score import score_application
from backend.app.schema.schema import ResumeDocument

MAX_TEXT_CHARS = 50_000
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/scoring", tags=["scoring"])


class ScoreInput(BaseModel):
    title: str = Field(default="", max_length=200)
    company: str = Field(default="", max_length=200)
    jd: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    # The structured CV returned by /api/documents/extract; FastAPI validates it against schema.py.
    document: ResumeDocument

@router.post("/analyze")
def analyze_match(data: ScoreInput, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    try:
        jd = extract_jd(data.jd, job_id=f"JD_{uuid4().hex}")
        result = score_application(data.document, jd)
    except ValueError as err:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(err)) from err
    except (OpenAIError, TypeSafeError, RuntimeError) as err:
        logger.exception("Scoring v2 failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "The scoring service is unavailable. Try again in a moment.") from err

    session_id = f"SESSION_{uuid4().hex}"
    try:
        save_scoring_session(session_id, data.document, jd, result, user["id"], title=data.title, company=data.company)
    except psycopg.Error as err:
        logger.exception("Saving the scoring session failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "The score could not be saved. Try again in a moment.") from err
    return {"session_id": session_id, "title": data.title, "company": data.company, **result}


@router.get("/sessions/{session_id}")
def load_session(session_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    """Reopens a saved score: the same shape /analyze returned, plus the JD text and CV document it scored."""
    try:
        session = load_scoring_result(session_id, user["id"])
    except psycopg.Error as err:
        logger.exception("Loading the scoring session failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "The score could not be loaded. Try again in a moment.") from err
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That score was not found.")
    return session
