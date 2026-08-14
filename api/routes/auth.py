"""Authentication endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from api.config import get_settings
from api.deps import CurrentUser, DbSession, client_ip
from api.models import AuditResult
from api.schemas.user import (
    LoginRequest,
    PasswordChangeRequest,
    RefreshRequest,
    TokenResponse,
    UserRead,
)
from api.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from api.services import audit_service, user_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _token_response(username: str, role: str) -> TokenResponse:
    settings = get_settings()
    return TokenResponse(
        access_token=create_access_token(username, role),
        refresh_token=create_refresh_token(username),
        expires_in=settings.access_token_expire_minutes * 60,
        role=role,
        username=username,
    )


@router.post("/login", response_model=TokenResponse, summary="Obtain a token pair")
def login(payload: LoginRequest, request: Request, db: DbSession) -> TokenResponse:
    user = user_service.authenticate(db, payload.username, payload.password)
    if user is None:
        audit_service.record(
            db,
            username=payload.username,
            action="login",
            result=AuditResult.FAILURE,
            details={"reason": "invalid credentials"},
            ip_address=client_ip(request),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    audit_service.record(
        db,
        username=user.username,
        action="login",
        target=user.username,
        ip_address=client_ip(request),
    )
    return _token_response(user.username, user.role.value)


@router.post("/refresh", response_model=TokenResponse, summary="Exchange a refresh token")
def refresh(payload: RefreshRequest, db: DbSession) -> TokenResponse:
    try:
        claims = decode_token(payload.refresh_token, expected_type="refresh")
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)
        ) from exc

    user = user_service.get_by_username(db, claims.get("sub", ""))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive or unknown"
        )
    return _token_response(user.username, user.role.value)


@router.get("/me", response_model=UserRead, summary="Current user profile")
def me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.post("/change-password", summary="Change your own password")
def change_password(
    payload: PasswordChangeRequest, request: Request, user: CurrentUser, db: DbSession
) -> dict[str, str]:
    if not verify_password(payload.current_password, user.hashed_password):
        audit_service.record(
            db,
            username=user.username,
            action="change_password",
            result=AuditResult.FAILURE,
            ip_address=client_ip(request),
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect"
        )

    user.hashed_password = hash_password(payload.new_password)
    db.commit()
    audit_service.record(
        db,
        username=user.username,
        action="change_password",
        target=user.username,
        ip_address=client_ip(request),
    )
    return {"detail": "Password updated"}
