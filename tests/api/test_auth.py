from uuid import uuid4

import psycopg
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from backend.app.core.auth import hash_password, verify_password
from backend.app.main import app

load_dotenv()


def test_password_hash_round_trip():
    stored = hash_password("correct horse")
    assert verify_password("correct horse", stored)
    assert not verify_password("wrong horse", stored)
    assert hash_password("correct horse") != stored  # salted


@pytest.mark.parametrize("path", ["/api/scoring/analyze", "/api/documents/extract", "/api/improvement/SESSION_x", "/api/tracker", "/api/auth/me"])
def test_protected_routes_reject_anonymous(path):
    client = TestClient(app)
    response = client.get(path) if path.endswith(("/me", "/tracker")) else client.post(path, json={})
    assert response.status_code == 401


def test_rejects_bad_credentials_shape():
    response = TestClient(app).post("/api/auth/register", json={"email": "not-an-email", "password": "short"})
    assert response.status_code == 422


def _db_up() -> bool:
    try:
        psycopg.connect(connect_timeout=2).close()
        return True
    except psycopg.Error:
        return False


@pytest.mark.skipif(not _db_up(), reason="Postgres is not reachable")
def test_register_login_logout_flow(monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "0")  # TestClient talks plain http
    client = TestClient(app)
    email = f"  User-{uuid4().hex}@Example.com "
    creds = {"email": email, "password": "a long password"}

    registered = client.post("/api/auth/register", json=creds)
    assert registered.status_code == 201
    assert registered.json()["email"] == email.strip().lower()
    assert "httponly" in registered.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").status_code == 200

    assert client.post("/api/auth/register", json=creds).status_code == 409

    client.post("/api/auth/logout")
    client.cookies.clear()
    assert client.get("/api/auth/me").status_code == 401

    wrong = client.post("/api/auth/login", json={**creds, "password": "not the password"})
    assert wrong.status_code == 401 and wrong.json()["detail"] == "Invalid email or password."
    unknown = client.post("/api/auth/login", json={"email": f"nobody-{uuid4().hex}@x.com", "password": "whatever123"})
    assert unknown.json()["detail"] == wrong.json()["detail"]

    assert client.post("/api/auth/login", json=creds).status_code == 200
    assert client.get("/api/auth/me").status_code == 200
