from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient

from app.core.config import settings

bearer_scheme = HTTPBearer()


# Supabase publishes its public signing keys at this well-known URL.
# PyJWKClient fetches and caches them automatically -- no shared secret needed.
@lru_cache
def get_jwk_client() -> PyJWKClient:
    # Created lazily so importing this module needs no network or env vars.
    return PyJWKClient(f"{settings.SUPABASE_URL}/auth/v1/.well-known/jwks.json")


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
    except jwt.PyJWTError as e:  # incl. JWKS fetch failures
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid authentication token: {e}",
        ) from e
