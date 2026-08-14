"""User management and authentication logic."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import Role, User
from api.security import hash_password, verify_password
from api.utils import utcnow


class UserAlreadyExists(ValueError):
    pass


def get_by_username(db: Session, username: str) -> User | None:
    stmt = select(User).where(func.lower(User.username) == username.lower())
    return db.execute(stmt).scalars().first()


def create_user(
    db: Session,
    *,
    username: str,
    password: str,
    role: Role = Role.VIEWER,
    email: str | None = None,
    is_active: bool = True,
    commit: bool = True,
) -> User:
    if get_by_username(db, username) is not None:
        raise UserAlreadyExists(f"username '{username}' is already taken")
    user = User(
        username=username,
        email=email,
        hashed_password=hash_password(password),
        role=role,
        is_active=is_active,
    )
    db.add(user)
    if commit:
        db.commit()
        db.refresh(user)
    else:
        db.flush()
    return user


def authenticate(db: Session, username: str, password: str) -> User | None:
    """Return the user when the credentials are valid and the account is active."""
    user = get_by_username(db, username)
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    user.last_login_at = utcnow()
    db.commit()
    return user


def list_users(db: Session, limit: int = 100, offset: int = 0) -> tuple[list[User], int]:
    stmt = select(User)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(User.username).limit(limit).offset(offset)).scalars().all()
    return list(rows), int(total)


def count_admins(db: Session, exclude_user_id: int | None = None) -> int:
    stmt = select(func.count(User.id)).where(
        User.role == Role.ADMIN, User.is_active.is_(True)
    )
    if exclude_user_id is not None:
        stmt = stmt.where(User.id != exclude_user_id)
    return int(db.scalar(stmt) or 0)


def bootstrap_admin(db: Session) -> User | None:
    """Create the default administrator the first time the app starts."""
    settings = get_settings()
    if not settings.bootstrap_admin:
        return None
    existing_admins = db.scalar(select(func.count(User.id)).where(User.role == Role.ADMIN))
    if existing_admins:
        return None
    return create_user(
        db,
        username=settings.default_admin_username,
        password=settings.default_admin_password,
        role=Role.ADMIN,
        email=settings.default_admin_email,
    )
