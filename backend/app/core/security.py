from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hmac
from typing import Literal

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import Settings, get_settings

UserRoleLiteral = Literal["STUDENT", "TEACHER"]

_password_hash = PasswordHash((Argon2Hasher(),))


@dataclass(frozen=True)
class TokenPayload:
    """Decoded and validated JWT claims."""

    user_id: int
    role: UserRoleLiteral
    exp: datetime


def hash_password(password: str) -> str:
    """Hash a plain-text password with Argon2id."""
    return _password_hash.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plain-text password against a stored Argon2id hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return _password_hash.verify(plain_password, password_hash)
    except (ValueError, TypeError):
        return False


def safe_timing_equal(left: str, right: str) -> bool:
    """Constant-time string comparison for secrets such as invite codes."""
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def create_access_token(
    user_id: int,
    role: UserRoleLiteral,
    settings: Settings | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    """Sign a JWT access token carrying user subject, role, issuer, and expiry."""
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    delta = expires_delta or timedelta(minutes=cfg.jwt_expire_minutes)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iss": cfg.jwt_issuer,
        "iat": int(now.timestamp()),
        "exp": int((now + delta).timestamp()),
    }
    return jwt.encode(payload, cfg.jwt_secret_key, algorithm=cfg.jwt_algorithm)


def decode_access_token(token: str, settings: Settings | None = None) -> TokenPayload | None:
    """Validate signature, issuer, and expiration of a JWT access token."""
    cfg = settings or get_settings()
    try:
        claims = jwt.decode(
            token,
            cfg.jwt_secret_key,
            algorithms=[cfg.jwt_algorithm],
            issuer=cfg.jwt_issuer,
            options={"require": ["sub", "role", "exp", "iss"]},
        )
        user_id = int(claims["sub"])
        role = claims["role"]
        if role not in ("STUDENT", "TEACHER"):
            return None
        exp = datetime.fromtimestamp(int(claims["exp"]), tz=timezone.utc)
        return TokenPayload(user_id=user_id, role=role, exp=exp)
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        return None
