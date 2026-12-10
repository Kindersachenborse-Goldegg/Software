import os
from collections.abc import Iterator

os.environ.setdefault("PUBLIC_APP_URL", "http://127.0.0.1:4200")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import engine, get_db
from app.main import app


@pytest.fixture
def db() -> Iterator[Session]:
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        yield session
        session.close()
        transaction.rollback()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def register_payload(email: str = "anna@example.com", **overrides) -> dict:
    return {
        "firstname": "Anna",
        "lastname": "Huber",
        "phone": "0664 1234567",
        "city": "Goldegg",
        "email": email,
        "password": "geheim123",
        "accept_tnc": True,
    } | overrides


def register_and_login(
    client: TestClient, email: str = "anna@example.com"
) -> tuple[str, str]:
    nickname = client.post("/api/register", json=register_payload(email)).json()[
        "nickname"
    ]
    token = client.post(
        "/api/login", json={"username": nickname, "password": "geheim123"}
    ).json()["token"]
    return nickname, token


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
