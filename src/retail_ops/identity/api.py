import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from ..core.audit import transactional
from ..core.db import get_session
from ..core.security import Principal, create_access_token, get_principal, require_roles
from .models import User
from .schemas import (
    MeResponse,
    PasswordChange,
    TokenResponse,
    UserCreate,
    UserLocationsRead,
    UserLocationsRequest,
    UserRead,
    UserUpdate,
)
from .service import AuthService

logger = logging.getLogger("retail_ops.auth")

router = APIRouter(prefix="/api/v1/auth", tags=["identity"])

admin_only = require_roles("admin")


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def _user_read(user: User, location_ids: list[int]) -> UserRead:
    return UserRead(
        id=user.id,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        location_ids=location_ids,
    )


@router.post("/token", response_model=TokenResponse)
@transactional
def issue_token(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    session: Session = Depends(get_session),
) -> TokenResponse:
    ip = _client_ip(request)
    user = AuthService(session).login(form.username, form.password, ip)
    if user is None:
        logger.warning("login_failed", extra={"email": form.username[:320], "ip": ip})
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token, expires_in = create_access_token(
        subject=user.email, role=user.role, user_id=user.id, version=user.token_version
    )
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.get("/me", response_model=MeResponse)
def me(principal: Principal = Depends(get_principal)) -> MeResponse:
    ids = principal.location_ids
    return MeResponse(
        user_id=principal.user_id,
        email=principal.email,
        role=principal.role,
        location_ids=None if ids is None else sorted(ids),
    )


@router.put("/user-locations", response_model=UserLocationsRead)
@transactional
def set_user_locations(
    payload: UserLocationsRequest,
    session: Session = Depends(get_session),
    _: Principal = Depends(admin_only),
) -> UserLocationsRead:
    user = AuthService(session).set_locations(payload.email, payload.location_ids)
    return UserLocationsRead(email=user.email, location_ids=sorted(set(payload.location_ids)))


@router.post("/password", status_code=204)
@transactional
def change_password(
    request: Request,
    payload: PasswordChange,
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_principal),
) -> None:
    changed = AuthService(session).change_password(
        principal.email, payload.current_password, payload.new_password, _client_ip(request)
    )
    if not changed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "the current password is wrong")


@router.get("/users", response_model=list[UserRead])
def list_users(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=10_000_000),
    session: Session = Depends(get_session),
    _: Principal = Depends(admin_only),
) -> list[UserRead]:
    return [_user_read(user, ids) for user, ids in AuthService(session).users(limit, offset)]


@router.post("/users", response_model=UserRead, status_code=201)
@transactional
def create_user(
    payload: UserCreate,
    session: Session = Depends(get_session),
    _: Principal = Depends(admin_only),
) -> UserRead:
    service = AuthService(session)
    user = service.create_user(payload.email, payload.password, payload.role)
    service.set_locations(user.email, payload.location_ids)
    return _user_read(user, sorted(set(payload.location_ids)))


@router.patch("/users/{user_id}", response_model=UserRead)
@transactional
def update_user(
    user_id: int,
    payload: UserUpdate,
    session: Session = Depends(get_session),
    principal: Principal = Depends(admin_only),
) -> UserRead:
    user, location_ids = AuthService(session).update_user(
        user_id, payload.model_dump(exclude_none=True), principal.user_id
    )
    return _user_read(user, location_ids)
