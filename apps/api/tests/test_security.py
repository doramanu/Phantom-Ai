import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core import security


def _creds(token="x"):
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


class _Client:
    def __init__(self, exc):
        self.exc = exc

    def get_signing_key_from_jwt(self, token):
        raise self.exc


@pytest.mark.parametrize(
    ("exc", "detail_start"),
    [
        (jwt.ExpiredSignatureError(), "Token has expired"),
        (jwt.DecodeError("bad"), "Invalid authentication token"),
        (jwt.PyJWKClientError("jwks down"), "Invalid authentication token"),
    ],
)
def test_bad_tokens_return_401(monkeypatch, exc, detail_start):
    monkeypatch.setattr(security, "get_jwk_client", lambda: _Client(exc))

    with pytest.raises(HTTPException) as info:
        security.get_current_user(_creds())

    assert info.value.status_code == 401
    assert info.value.detail.startswith(detail_start)


URL = "https://project.test/auth/v1/.well-known/jwks.json"
KEY = ec.generate_private_key(ec.SECP256R1())
PUBLIC = jwt.algorithms.ECAlgorithm.to_jwk(KEY.public_key(), as_dict=True) | {
    "kid": "k",
    "use": "sig",
}


@pytest.fixture
def supabase(monkeypatch):
    """Gives the keys, or no answer. The clock can be moved."""
    state = {"online": True, "now": 1000.0, "asked": 0}

    def fetch(_self):
        state["asked"] += 1
        if not state["online"]:
            raise jwt.PyJWKClientConnectionError("no internet")
        return {"keys": [PUBLIC]}

    keys = security.SavedKeys(URL)
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", fetch)
    monkeypatch.setattr("time.monotonic", lambda: state["now"])
    monkeypatch.setattr(security, "get_jwk_client", lambda: keys)
    return state


def _login(key=KEY, **claims):
    claims = {"sub": "me", "aud": "authenticated", "exp": 4_000_000_000} | claims
    return _creds(jwt.encode(claims, key, algorithm="ES256", headers={"kid": "k"}))


def test_a_break_in_the_connection_does_not_end_a_login(supabase):
    assert security.get_current_user(_login())["sub"] == "me"
    supabase |= {"online": False, "now": 1000.0 + 6 * 60}
    assert security.get_current_user(_login())["sub"] == "me"
    asked = supabase["asked"]
    security.get_current_user(_login())
    assert supabase["asked"] == asked  # it does not wait for every request


def test_old_keys_are_not_kept_for_ever(supabase):
    security.get_current_user(_login())
    supabase |= {"online": False, "now": 1000.0 + security.KEEP_KEYS_S + 1}
    with pytest.raises(HTTPException) as info:
        security.get_current_user(_login())
    assert info.value.status_code == 503  # not 401: nobody was signed out


def test_without_any_keys_nobody_gets_in(supabase):
    supabase["online"] = False
    with pytest.raises(HTTPException) as info:
        security.get_current_user(_login())
    assert info.value.status_code == 503


@pytest.mark.parametrize(
    "login",
    [
        lambda: _login(exp=1),
        lambda: _login(aud="somebody else"),
        lambda: _login(key=ec.generate_private_key(ec.SECP256R1())),
    ],
)
def test_bad_logins_stay_out_while_there_is_no_connection(supabase, login):
    security.get_current_user(_login())
    supabase |= {"online": False, "now": 1000.0 + 6 * 60}
    with pytest.raises(HTTPException) as info:
        security.get_current_user(login())
    assert info.value.status_code == 401


def test_a_database_that_is_not_reached_is_named(client, monkeypatch):
    def lost(_user):
        raise httpx.ConnectError("getaddrinfo failed")

    monkeypatch.setattr("app.routes.night.problems.overview", lost)
    origin = {"Origin": "http://localhost:3000"}
    res = client.get("/api/home", headers=origin)
    assert res.status_code == 503
    assert res.json()["detail"] == security.NO_CONNECTION
    # Without this, the browser hides the answer from the page.
    assert res.headers["access-control-allow-origin"] == origin["Origin"]
