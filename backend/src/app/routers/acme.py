import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.models import AcmeChallenge
from app.schemas import AcmeChallengeCreate

router = APIRouter(tags=["acme"])

Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
TokenParam = Annotated[str, Path(min_length=1, max_length=255)]


def require_acme_secret(
    settings: AppSettings,
    x_acme_secret: Annotated[str | None, Header()] = None,
) -> None:
    expected = settings.acme_secret
    if not expected or not expected.strip():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "ACME nicht konfiguriert"
        )
    if x_acme_secret is None or not hmac.compare_digest(
        x_acme_secret.encode("utf-8"), expected.encode("utf-8")
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Ungültiges Secret")


@router.post("/api/acme/{token}", dependencies=[Depends(require_acme_secret)])
def set_challenge(
    token: TokenParam, data: AcmeChallengeCreate, db: Db
) -> dict[str, str]:
    row = db.get(AcmeChallenge, token)
    if row is None:
        db.add(AcmeChallenge(token=token, challenge=data.challenge))
    else:
        row.challenge = data.challenge
    db.commit()
    return {"status": "ok"}


@router.delete(
    "/api/acme/{token}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_acme_secret)],
)
def delete_challenge(token: TokenParam, db: Db) -> Response:
    row = db.get(AcmeChallenge, token)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Challenge nicht gefunden")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/.well-known/acme-challenge/{token}")
def get_challenge(token: TokenParam, db: Db) -> PlainTextResponse:
    row = db.get(AcmeChallenge, token)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Challenge nicht gefunden")
    return PlainTextResponse(row.challenge)
