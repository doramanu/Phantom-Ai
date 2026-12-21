"""Test setup: fake env vars so the app imports without real secrets/network."""

import os

for key, value in {
    "SUPABASE_URL": "http://localhost:54321",
    "SUPABASE_ANON_KEY": "anon-test-key",
    "SUPABASE_SERVICE_ROLE_KEY": "service-test-key",
    "SUPABASE_JWT_SECRET": "jwt-test-secret",
    "DATABASE_URL": "postgresql://test:test@localhost:5432/test",
    "GROQ_API_KEY": "groq-test-key",
    "GEMINI_API_KEY": "gemini-test-key",
}.items():
    os.environ.setdefault(key, value)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.security import get_current_user  # noqa: E402
from app.main import app  # noqa: E402

USER_ID = "11111111-1111-1111-1111-111111111111"


@pytest.fixture
def client():
    """Test client with auth bypassed (logged in as USER_ID)."""
    app.dependency_overrides[get_current_user] = lambda: {
        "sub": USER_ID,
        "email": "tester@example.com",
    }
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def anon_client():
    """Test client with real auth enforcement (no token)."""
    return TestClient(app)


@pytest.fixture(autouse=True)
def no_memory_by_default(monkeypatch):
    """Chat tests must never reach the database or embedding API for memory.
    Tests of memory itself patch these again (they run after this fixture)."""
    from app import main

    async def no_recall(*args, **kwargs):
        return []

    async def no_remember(*args, **kwargs):
        return None

    monkeypatch.setattr(main, "recall", no_recall)
    monkeypatch.setattr(main, "remember", no_remember)


@pytest.fixture(autouse=True)
def saved_traces(monkeypatch):
    """Collects finished traces instead of writing them to the database."""
    from app.services import trace_store

    rows: list[dict] = []
    monkeypatch.setattr(trace_store, "submit", lambda row: row and rows.append(row))
    return rows
