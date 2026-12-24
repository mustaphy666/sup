from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from jwt.exceptions import InvalidTokenError

from app.core.config import (
    SECRET_KEY,
    ALGORITHM,
    ACCESS_TOKEN_EXPIRE_MINUTES,
)


# Password hashing configuration
password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """
    Convert a plain-text password into a secure password hash.
    """
    return password_hash.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    """
    Verify a submitted password against its stored hash.
    """
    return password_hash.verify(
        plain_password,
        hashed_password,
    )


def create_access_token(
    user_id: str, token_type: str = "access", minutes: int = ACCESS_TOKEN_EXPIRE_MINUTES
) -> str:
    """
    Generate a signed JWT access token.
    """

    now = datetime.now(timezone.utc)

    expire = now + timedelta(
        minutes=minutes
    )

    payload = {
        "sub": user_id,
        "iat": now,
        "exp": expire,
        "type": token_type,
    }

    token = jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    return token


def decode_access_token(token: str, token_type: str = "access") -> dict:
    """
    Verify and decode a JWT access token.
    """

    payload = jwt.decode(
        token,
        SECRET_KEY,
        algorithms=[ALGORITHM],
        options={
            "require": ["sub", "exp", "iat"],
        },
    )

    if payload.get("type") != token_type:
        raise InvalidTokenError("Invalid token type.")

    return payload