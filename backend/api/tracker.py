"""Tracker API: the user's saved applications, with score and improvement read from each scoring session."""

import logging
from typing import Any, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from backend.app.core.auth import current_user
from backend.app.core.postgre import tracker

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tracker", tags=["tracker"])

UNAVAILABLE = "The tracker is unavailable. Try again in a moment."
NOT_FOUND = "That application was not found."


class NewEntry(BaseModel):
    role: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    session_id: str | None = Field(default=None, min_length=1)


class StatusUpdate(BaseModel):
    status: Literal["Saved", "Applied", "Interview", "Offer", "Rejected"]


def _unavailable(err: psycopg.Error) -> HTTPException:
    logger.exception("Tracker database call failed")
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, UNAVAILABLE)


@router.get("")
def list_entries(user: dict[str, Any] = Depends(current_user)) -> list[dict[str, Any]]:
    try:
        return tracker.list_entries(user["id"])
    except psycopg.Error as err:
        raise _unavailable(err) from err


@router.post("", status_code=status.HTTP_201_CREATED)
def add_entry(data: NewEntry, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    try:
        entry = tracker.add_entry(user["id"], data.role.strip(), data.company.strip(), data.session_id)
    except psycopg.Error as err:
        raise _unavailable(err) from err
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That score was not found. Score your CV again.")
    return entry


@router.patch("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_status(entry_id: str, data: StatusUpdate, user: dict[str, Any] = Depends(current_user)) -> Response:
    try:
        found = tracker.update_status(user["id"], entry_id, data.status)
    except psycopg.Error as err:
        raise _unavailable(err) from err
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_entry(entry_id: str, user: dict[str, Any] = Depends(current_user)) -> Response:
    try:
        found = tracker.remove_entry(user["id"], entry_id)
    except psycopg.Error as err:
        raise _unavailable(err) from err
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
