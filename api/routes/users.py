"""User management (administrators only)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from api.deps import DbSession, PageParams, RequireAdmin, client_ip
from api.models import Role, User
from api.schemas.common import Page
from api.schemas.user import UserCreate, UserRead, UserUpdate
from api.security import hash_password
from api.services import audit_service, user_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=Page[UserRead], summary="List users")
def list_users(admin: RequireAdmin, db: DbSession, page: PageParams) -> Page[UserRead]:
    users, total = user_service.list_users(db, limit=page.limit, offset=page.offset)
    return Page[UserRead](
        items=[UserRead.model_validate(user) for user in users],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.post(
    "", response_model=UserRead, status_code=status.HTTP_201_CREATED, summary="Create a user"
)
def create_user(
    payload: UserCreate, request: Request, admin: RequireAdmin, db: DbSession
) -> UserRead:
    try:
        user = user_service.create_user(
            db,
            username=payload.username,
            password=payload.password,
            role=payload.role,
            email=payload.email,
            is_active=payload.is_active,
        )
    except user_service.UserAlreadyExists as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    audit_service.record(
        db,
        username=admin.username,
        action="create_user",
        target=user.username,
        details={"role": user.role.value},
        ip_address=client_ip(request),
    )
    return UserRead.model_validate(user)


@router.get("/{user_id}", response_model=UserRead, summary="Get a user")
def get_user(user_id: int, admin: RequireAdmin, db: DbSession) -> UserRead:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return UserRead.model_validate(user)


@router.patch("/{user_id}", response_model=UserRead, summary="Update a user")
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    admin: RequireAdmin,
    db: DbSession,
) -> UserRead:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    data = payload.model_dump(exclude_unset=True)
    demoting = (
        user.role == Role.ADMIN
        and (data.get("role", user.role) != Role.ADMIN or data.get("is_active") is False)
    )
    if demoting and user_service.count_admins(db, exclude_user_id=user.id) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove the last active administrator",
        )

    if "password" in data and data["password"]:
        user.hashed_password = hash_password(data.pop("password"))
    data.pop("password", None)
    for field, value in data.items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)

    audit_service.record(
        db,
        username=admin.username,
        action="update_user",
        target=user.username,
        details={key: str(value) for key, value in data.items()},
        ip_address=client_ip(request),
    )
    return UserRead.model_validate(user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT,
    response_model=None, summary="Delete a user")
def delete_user(
    user_id: int, request: Request, admin: RequireAdmin, db: DbSession
) -> None:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot delete your own account"
        )
    if user.role == Role.ADMIN and user_service.count_admins(db, exclude_user_id=user.id) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove the last active administrator",
        )

    username = user.username
    db.delete(user)
    db.commit()
    audit_service.record(
        db,
        username=admin.username,
        action="delete_user",
        target=username,
        ip_address=client_ip(request),
    )
