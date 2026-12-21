import jwt
import pytest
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
