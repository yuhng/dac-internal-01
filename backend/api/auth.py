"""Auth API: register, log in, log out, and who am I."""

import logging
from typing import Any

import psycopg
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, field_validator

from backend.app.core.auth import (
    COOKIE_NAME, SESSION_DAYS,
    authenticate, cookie_secure, create_session, create_user, current_user, delete_session,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])
UNAVAILABLE = "Sign-in is unavailable. Try again in a moment."


class Credentials(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    # The upper bound stops very long inputs from making hashing slow.
    password: str = Field(min_length=8, max_length=128)

    # Runs before the pattern check, so " Me@X.com " is accepted and stored as "me@x.com".
    @field_validator("email", mode="before")
    @classmethod
    def normalise(cls, email: object) -> object:
        return email.strip().lower() if isinstance(email, str) else email


def _start_session(response: Response, user_id: int) -> None:
    response.set_cookie(
        COOKIE_NAME, create_session(user_id),
        max_age=SESSION_DAYS * 86400, httponly=True, secure=cookie_secure(), samesite="lax", path="/",
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(data: Credentials, response: Response) -> dict[str, Any]:
    try:
        user = create_user(data.email, data.password)
        _start_session(response, user["id"])
    except psycopg.errors.UniqueViolation as err:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with that email already exists. Log in instead.") from err
    except psycopg.Error as err:
        logger.exception("Registration failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, UNAVAILABLE) from err
    return user


@router.post("/login")
def login(data: Credentials, response: Response) -> dict[str, Any]:
    try:
        user = authenticate(data.email, data.password)
        if not user:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password.")
        _start_session(response, user["id"])
    except psycopg.Error as err:
        logger.exception("Login failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, UNAVAILABLE) from err
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response, sid: str | None = Cookie(default=None)) -> None:
    if sid:
        try:
            delete_session(sid)
        except psycopg.Error:
            logger.exception("Logout could not delete the session")
    response.delete_cookie(COOKIE_NAME, httponly=True, secure=cookie_secure(), samesite="lax", path="/")


@router.get("/me")
def me(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    return user
