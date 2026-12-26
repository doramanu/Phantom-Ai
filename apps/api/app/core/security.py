import logging
import time
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient

from app.core.config import settings

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer()

KEEP_KEYS_S = 60 * 60  # without a new answer; a login is valid for as long
KEYS_TIMEOUT_S = 5
NO_CONNECTION = (
    "Phantom can not reach its database. Check the internet connection and try again."
)


class SavedKeys(PyJWKClient):
    """Goes on with the last keys if Supabase can not be reached. They are fetched again
    every five minutes, and a short break in the connection must not end all logins."""

    _saved: dict | None = None
    _saved_at = 0.0

    def fetch_data(self) -> dict:
        try:
            self._saved = super().fetch_data()
            self._saved_at = time.monotonic()
        except jwt.PyJWKClientConnectionError:
            too_old = time.monotonic() - self._saved_at > KEEP_KEYS_S
            if self._saved is None or too_old:
                raise
            logger.warning("Supabase was not reached, so the last login keys are used")
        return self._saved


# Supabase publishes its public signing keys at this well-known URL.
# The client fetches and caches them automatically -- no shared secret needed.
@lru_cache
def get_jwk_client() -> PyJWKClient:
    # Created lazily so importing this module needs no network or env vars.
    return SavedKeys(
        f"{settings.SUPABASE_URL}/auth/v1/.well-known/jwks.json", timeout=KEYS_TIMEOUT_S
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> dict:
    """
    Verifies the JWT sent by the frontend (issued by Supabase Auth) using
    Supabase's public JWKS keys. Returns the decoded token payload, which
    includes 'sub' (the user's UUID) and 'email'.
    """
    token = credentials.credentials

    try:
        signing_key = get_jwk_client().get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256"],
            audience="authenticated",
        )
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
        ) from None
    except jwt.PyJWKClientConnectionError:
        # Says nothing about the login. With 401, pages said "You were signed out".
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=NO_CONNECTION
        ) from None
    except jwt.PyJWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid authentication token: {e}",
        ) from e
