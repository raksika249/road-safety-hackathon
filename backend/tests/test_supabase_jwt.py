from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi import HTTPException
from pydantic import SecretStr

from app.auth.supabase_jwt import verify_access_token
from app.settings import Settings

TEST_SECRET = "test-only-signing-secret-not-for-production"


def make_settings(**overrides: object) -> Settings:
    return Settings(
        _env_file=None,
        supabase_url="https://project.example",
        supabase_jwt_secret=SecretStr(TEST_SECRET),
        **overrides,
    )


def create_token(
    *,
    subject: str,
    issuer: str = "https://project.example/auth/v1",
    audience: str = "authenticated",
    expires_delta: timedelta = timedelta(minutes=5),
) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": subject,
            "iss": issuer,
            "aud": audience,
            "iat": now,
            "exp": now + expires_delta,
        },
        TEST_SECRET,
        algorithm="HS256",
    )


def test_verified_token_returns_only_the_uuid_subject() -> None:
    user_id = uuid4()

    assert verify_access_token(create_token(subject=str(user_id)), make_settings()) == user_id


@pytest.mark.parametrize(
    "token",
    [
        create_token(subject=str(uuid4()), issuer="https://wrong.example/auth/v1"),
        create_token(subject=str(uuid4()), audience="anonymous"),
        create_token(subject="not-a-uuid"),
        create_token(subject=str(uuid4()), expires_delta=timedelta(seconds=-1)),
    ],
)
def test_invalid_claims_are_rejected(token: str) -> None:
    with pytest.raises(HTTPException) as error:
        verify_access_token(token, make_settings())

    assert error.value.status_code == 401
