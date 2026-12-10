import secrets
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import LOCK_REGISTER, LOCK_USER_LISTS, advisory_lock, get_db
from app.mail import OutgoingMail
from app.models import List, User
from app.schemas import (
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    SetPasswordRequest,
    TokenResponse,
    UserRead,
    VerifyEmailRequest,
)
from app.security import (
    DUMMY_HASH,
    CurrentUser,
    create_access_token,
    create_email_verify_token,
    create_password_reset_token,
    decode_email_verify_token,
    decode_password_reset_token,
    hash_password,
    verify_password,
)

router = APIRouter(tags=["auth"])

Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    data: RegisterRequest, db: Db, mailer: OutgoingMail, settings: AppSettings
) -> RegisterResponse:
    email = data.email.strip().lower()

    # held until commit so two registrations can't both pass the seller cap
    advisory_lock(db, LOCK_REGISTER)

    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "E-Mail wird bereits verwendet")

    seller_count = db.scalar(select(func.count()).where(User.role == "seller"))
    if seller_count >= settings.max_users:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "keine Plätze mehr frei")

    # nickname needs the id, which postgres assigns on insert
    user = User(
        email=email,
        username=secrets.token_hex(16),
        password_hash=hash_password(data.password),
        firstname=data.firstname,
        lastname=data.lastname,
        phone=data.phone,
        city=data.city,
        tnc_accepted_at=datetime.now(UTC),
    )
    db.add(user)
    db.flush()
    nickname = f"{secrets.choice(settings.nickname_words)}{user.id}"
    user.username = nickname
    if settings.smtp_host:
        db.commit()
        token = create_email_verify_token(user.id)
        link = f"{settings.public_app_url.rstrip('/')}/public/verify-email?sec={token}"
        mailer.send(user.email, "E-Mail bestätigen", f"E-Mail bestätigen: {link}")
    else:
        user.email_verified_at = datetime.now(UTC)
        db.commit()
    return RegisterResponse(nickname=nickname)


@router.post("/verify-email")
def verify_email(data: VerifyEmailRequest, db: Db, settings: AppSettings) -> str:
    user_id = decode_email_verify_token(data.secret)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "secret nicht gefunden")

    if user.email_verified_at is None:
        user.email_verified_at = datetime.now(UTC)
        if user.role == "seller" and settings.max_lists_per_seller >= 1:
            advisory_lock(db, LOCK_USER_LISTS, user.id)
            list_count = (
                db.scalar(select(func.count()).where(List.user_id == user.id)) or 0
            )
            if list_count == 0:
                db.add(List(user_id=user.id, name=user.username))
        db.commit()
    return "OK"


@router.post("/login")
def login(data: LoginRequest, db: Db) -> TokenResponse:
    username = data.username.strip()
    user = db.scalar(
        select(User).where(
            or_(func.lower(User.email) == username.lower(), User.username == username)
        )
    )

    # verify a hash even with no user, so timing doesn't reveal which accounts exist
    hashed = user.password_hash if user else DUMMY_HASH
    if not verify_password(data.password, hashed) or user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Benutzername oder Passwort falsch"
        )

    if user.role == "seller" and user.email_verified_at is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "E-Mail noch nicht bestätigt")

    return TokenResponse(token=create_access_token(user.id))


@router.get("/me")
def me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.post("/reset-password")
def reset_password(data: ResetPasswordRequest, db: Db, mailer: OutgoingMail) -> str:
    email = data.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is not None:
        token = create_password_reset_token(user.id)
        link = f"{get_settings().public_app_url.rstrip('/')}/public/set-password?sec={token}"
        mailer.send(
            user.email, "Passwort zurücksetzen", f"Neues Passwort setzen: {link}"
        )
    return "OK"


@router.post("/set-password")
def set_password(data: SetPasswordRequest, db: Db) -> str:
    user_id = decode_password_reset_token(data.secret)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "secret nicht gefunden")
    user.password_hash = hash_password(data.password)
    db.commit()
    return "OK"
