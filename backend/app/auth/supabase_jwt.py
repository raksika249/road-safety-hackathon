from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Header, HTTPException, status
from jwt import PyJWKClient, PyJWKClientConnectionError, PyJWKClientError

from app.settings import Settings, get_settings

ASYMMETRIC_ALGORITHMS = {"ES256", "RS256", "EdDSA"}


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: UUID
    access_token: str


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "unauthorized", "message": "A valid Supabase access token is required."},
        headers={"WWW-Authenticate": "Bearer"},
    )


@lru_cache
def _jwks_client(url: str) -> PyJWKClient:
    return PyJWKClient(url, cache_keys=True)


def verify_access_token(token: str, settings: Settings) -> UUID:
    if settings.supabase_url is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "auth_not_configured",
                "message": "Authentication is not configured for this service.",
            },
        )

    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError as exc:
        raise _unauthorized() from exc

    algorithm = header.get("alg")
    if algorithm == "HS256":
        if settings.supabase_jwt_secret is None:
            raise _unauthorized()
        signing_key = settings.supabase_jwt_secret.get_secret_value()
    elif algorithm in ASYMMETRIC_ALGORITHMS:
        try:
            signing_key = (
                _jwks_client(settings.supabase_jwks_url).get_signing_key_from_jwt(token).key
            )
        except PyJWKClientConnectionError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "code": "auth_provider_unavailable",
                    "message": "Authentication could not be verified right now.",
                },
            ) from exc
        except PyJWKClientError as exc:
            raise _unauthorized() from exc
    else:
        raise _unauthorized()

    try:
        claims = jwt.decode(
            token,
            signing_key,
            algorithms=[algorithm],
            audience=settings.supabase_jwt_audience,
            issuer=settings.supabase_issuer,
            options={"require": ["exp", "sub", "iss", "aud"]},
        )
        return UUID(claims["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise _unauthorized() from exc


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
) -> UUID:
    return get_authenticated_user_from_header(authorization).user_id


def get_authenticated_user_from_header(
    authorization: str | None,
) -> AuthenticatedUser:
    if authorization is None:
        raise _unauthorized()

    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise _unauthorized()

    access_token = token.strip()
    return AuthenticatedUser(
        user_id=verify_access_token(access_token, get_settings()),
        access_token=access_token,
    )


def get_authenticated_user(
    authorization: Annotated[str | None, Header()] = None,
) -> AuthenticatedUser:
    return get_authenticated_user_from_header(authorization)
