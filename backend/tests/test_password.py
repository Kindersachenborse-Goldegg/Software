import re
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings
from app.core.mail import get_mailer
from app.core.security import ALGORITHM
from app.main import app
from tests.conftest import auth, register_and_login


class Mailbox:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.messages.append((to, subject, body))


def test_reset_mail_changes_the_password_and_hides_unknown_addresses(client):
    _, token = register_and_login(client)
    mailbox = Mailbox()
    app.dependency_overrides[get_mailer] = lambda: mailbox

    missing = client.post("/api/reset-password", json={"email": "niemand@example.com"})
    assert missing.status_code == 200
    assert missing.json() == "OK"
    assert mailbox.messages == []

    sent = client.post("/api/reset-password", json={"email": "ANNA@example.com"})
    assert sent.status_code == 200
    assert sent.json() == "OK"
    assert mailbox.messages[0][0] == "anna@example.com"
    secret = re.search(r"sec=(\S+)", mailbox.messages[0][2])
    assert secret is not None

    assert (
        client.get(
            "/api/me", headers={"Authorization": f"Bearer {secret.group(1)}"}
        ).status_code
        == 401
    )

    changed = client.post(
        "/api/set-password",
        json={"secret": secret.group(1), "password": "neuespass"},
    )
    assert changed.status_code == 200
    assert changed.json() == "OK"
    assert (
        client.post(
            "/api/login", json={"username": "anna@example.com", "password": "geheim123"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/login", json={"username": "anna@example.com", "password": "neuespass"}
        ).status_code
        == 200
    )
    assert client.get("/api/me", headers=auth(token)).status_code == 200


def test_set_password_rejects_a_bad_secret(client):
    register_and_login(client)
    login = client.post(
        "/api/login", json={"username": "anna@example.com", "password": "geheim123"}
    ).json()["token"]

    assert (
        client.post(
            "/api/set-password", json={"secret": login, "password": "neuespass"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/set-password", json={"secret": "kaputt", "password": "neuespass"}
        ).status_code
        == 404
    )
    expired = jwt.encode(
        {
            "sub": "1",
            "purpose": "password-reset",
            "exp": datetime.now(UTC) - timedelta(minutes=5),
        },
        get_settings().secret_key,
        algorithm=ALGORITHM,
    )
    assert (
        client.post(
            "/api/set-password", json={"secret": expired, "password": "neuespass"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/set-password", json={"secret": "x" * 20, "password": "kurz"}
        ).status_code
        == 422
    )
