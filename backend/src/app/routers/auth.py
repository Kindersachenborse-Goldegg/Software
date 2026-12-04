import secrets
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.deps import CurrentUser
from app.core.mail import Mailer, get_mailer
from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    create_password_reset_token,
    decode_password_reset_token,
    hash_password,
    verify_password,
)
from app.models import User
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    SetPasswordRequest,
    TokenResponse,
    UserRead,
)

router = APIRouter(tags=["auth"])

Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
OutgoingMail = Annotated[Mailer, Depends(get_mailer)]


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, db: Db, settings: AppSettings) -> RegisterResponse:
    email = data.email.strip().lower()

    # held until commit so two registrations can't both pass the seller cap
    db.execute(text("SELECT pg_advisory_xact_lock(1)"))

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
    db.commit()
    return RegisterResponse(nickname=nickname)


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
