"""Cognito access token checks. Kong verifies the signature first; the service never relies on that alone."""
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings
from app.errors import ApiError

ORGANIZER_GROUP = "organizer"
# A new token must not be refused because this host's clock is slightly behind the one that issued it.
CLOCK_SKEW_SECONDS = 30
bearer = HTTPBearer(auto_error=False, description="Amazon Cognito access token")


@dataclass(frozen=True)
class User:
    id: str
    is_organizer: bool


class TokenVerifier:
    def __init__(self, issuer: str, client_id: str, key_for_token):
        self._issuer, self._client_id, self._key_for_token = issuer, client_id, key_for_token

    def verify(self, token: str) -> User:
        claims = jwt.decode(
            token,
            self._key_for_token(token),
            algorithms=["RS256"],
            issuer=self._issuer,
            leeway=CLOCK_SKEW_SECONDS,
            options={"require": ["exp", "iss", "sub"], "verify_aud": False},
        )
        # Cognito access tokens carry client_id instead of aud. ID tokens are not accepted by the API.
        if claims.get("token_use") != "access" or claims.get("client_id") != self._client_id:
            raise jwt.InvalidTokenError("not an access token of this application")
        return User(id=claims["sub"], is_organizer=ORGANIZER_GROUP in claims.get("cognito:groups", []))


@lru_cache
def get_verifier() -> TokenVerifier:
    s = get_settings()
    jwks = jwt.PyJWKClient(f"{s.issuer}/.well-known/jwks.json", cache_keys=True, timeout=5)
    return TokenVerifier(s.issuer, s.cognito_client_id, lambda t: jwks.get_signing_key_from_jwt(t).key)


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    verifier: Annotated[TokenVerifier, Depends(get_verifier)],
) -> User:
    if credentials is None:
        raise ApiError(401, "UNAUTHENTICATED", "Sign in to continue.")
    try:
        return verifier.verify(credentials.credentials)
    except jwt.PyJWKClientConnectionError:
        raise ApiError(503, "IDENTITY_UNAVAILABLE", "Sign-in cannot be checked right now. Try again shortly.")
    except jwt.PyJWTError:
        raise ApiError(401, "INVALID_TOKEN", "Your session is not valid. Sign in again.")


def require_customer(user: Annotated[User, Depends(current_user)]) -> User:
    if user.is_organizer:
        raise ApiError(403, "CUSTOMER_ROLE_REQUIRED", "Organizer accounts cannot write reviews.")
    return user


def require_organizer(user: Annotated[User, Depends(current_user)]) -> User:
    if not user.is_organizer:
        raise ApiError(403, "ORGANIZER_ROLE_REQUIRED", "Only event organizers can do this.")
    return user


Customer = Annotated[User, Depends(require_customer)]
Organizer = Annotated[User, Depends(require_organizer)]
