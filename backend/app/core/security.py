"""Password hashing (Argon2id) and JWT token helpers."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
import jwt
from jwt import ExpiredSignatureError, InvalidTokenError as PyJWTInvalidTokenError

from .config import Settings
from .exceptions import InvalidTokenError, TokenExpiredError

_PASSWORD_HASHER = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=2,
)


@dataclass(frozen=True)
class TokenPayload:
    """Validated claims extracted from a Twiggy Genie JWT access token."""

    sub: str
    jti: str
    role: str
    iat: datetime
    exp: datetime
    token_type: str = "access"


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    if not password or not password_hash:
        return False
    try:
        return _PASSWORD_HASHER.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def create_access_token(
    *,
    user_id: str,
    role: str,
    settings: Settings,
    expires_minutes: Optional[int] = None,
) -> Tuple[str, TokenPayload]:
    """Create a signed JWT bearer token with unique JTI and UTC expiry."""
    ttl_minutes = expires_minutes or settings.access_token_expire_minutes
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=ttl_minutes)
    jti = uuid.uuid4().hex

    claims = {
        "sub": user_id,
        "jti": jti,
        "role": role,
        "token_type": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(
        claims,
        settings.get_jwt_secret(),
        algorithm=settings.jwt_algorithm,
    )
    payload = TokenPayload(
        sub=user_id,
        jti=jti,
        role=role,
        iat=now,
        exp=exp,
        token_type="access",
    )
    return token, payload


def decode_access_token(token: str, settings: Settings) -> TokenPayload:
    """Validate signature, expiration, and required claims of a JWT bearer token."""
    if not token or not token.strip():
        raise InvalidTokenError("Empty authentication token.")

    try:
        decoded = jwt.decode(
            token.strip(),
            settings.get_jwt_secret(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "jti", "exp", "iat"]},
        )
    except ExpiredSignatureError as exc:
        raise TokenExpiredError() from exc
    except PyJWTInvalidTokenError as exc:
        raise InvalidTokenError() from exc

    sub = decoded.get("sub")
    jti = decoded.get("jti")
    role = decoded.get("role", "user")
    token_type = decoded.get("token_type", "access")
    if not isinstance(sub, str) or not sub.strip() or not isinstance(jti, str) or not jti.strip():
        raise InvalidTokenError()
    if token_type != "access":
        raise InvalidTokenError()

    iat = datetime.fromtimestamp(int(decoded["iat"]), tz=timezone.utc)
    exp = datetime.fromtimestamp(int(decoded["exp"]), tz=timezone.utc)
    return TokenPayload(
        sub=sub,
        jti=jti,
        role=str(role),
        iat=iat,
        exp=exp,
        token_type=token_type,
    )
