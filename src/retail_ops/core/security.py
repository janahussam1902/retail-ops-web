import hashlib
import hmac
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..identity.models import User, UserLocation
from .config import get_settings
from .db import get_session
from .errors import ForbiddenError

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_KEY_LEN = 32

# checked for unknown emails so they take as long as known ones
UNKNOWN_USER_HASH = f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${'00' * 16}${'00' * _KEY_LEN}"

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    user_id: int
    email: str
    role: str
    # None = all locations
    location_ids: frozenset[int] | None = frozenset()
    token_version: int = 0

    def check_location(self, *location_ids: int) -> None:
        if self.location_ids is not None and self.location_ids.isdisjoint(location_ids):
            raise ForbiddenError("no access to this location")


def hash_password(password: str) -> str:
    if not password or len(password) < 10:
        raise ValueError("password must be at least 10 characters")
    salt = os.urandom(16)
    digest = hashlib.scrypt(
        password.encode(errors="surrogatepass"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=_KEY_LEN
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, digest_hex = encoded.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    digest = hashlib.scrypt(
        password.encode(errors="surrogatepass"),
        salt=bytes.fromhex(salt_hex),
        n=int(n),
        r=int(r),
        p=int(p),
        dklen=len(bytes.fromhex(digest_hex)),
    )
    return hmac.compare_digest(digest.hex(), digest_hex)


def create_access_token(
    subject: str, role: str, user_id: int, version: int = 0
) -> tuple[str, int]:
    settings = get_settings()
    expires_in = settings.jwt_ttl_minutes * 60
    now = datetime.now(UTC)
    payload = {
        "sub": subject,
        "role": role,
        "uid": user_id,
        "ver": version,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_access_token(token: str) -> Principal:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "uid"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "token expired") from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from exc
    try:
        return Principal(
            user_id=int(payload["uid"]),
            email=str(payload["sub"]),
            role=str(payload["role"]),
            token_version=int(payload.get("ver", 0)),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token claims") from exc


def get_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Depends(get_session),
) -> Principal:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    principal = decode_access_token(credentials.credentials)
    user = session.get(User, principal.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "account is not active")
    if principal.token_version != user.token_version:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "log in again")
    request.state.user_id = user.id
    session.info["user_email"] = user.email
    location_ids = None
    if user.role != "admin":
        location_ids = frozenset(
            session.scalars(select(UserLocation.location_id).where(UserLocation.user_id == user.id))
        )
    return Principal(
        user_id=user.id, email=user.email, role=user.role, location_ids=location_ids
    )


def require_roles(*roles: str):
    def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        if roles and principal.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "insufficient role")
        return principal

    return dependency

