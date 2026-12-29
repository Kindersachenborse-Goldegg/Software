import pytest
from fastapi.testclient import TestClient

from app.config import get_settings


@pytest.fixture
def acme_secret(monkeypatch: pytest.MonkeyPatch) -> str:
    secret = "test-acme-secret-value"
    monkeypatch.setenv("ACME_SECRET", secret)
    get_settings.cache_clear()
    yield secret
    get_settings.cache_clear()


def test_acme_create_read_update_and_delete(client: TestClient, acme_secret: str):
    headers = {"X-Acme-Secret": acme_secret}

    created = client.post(
        "/api/acme/token-abc_123",
        json={"challenge": "token-abc_123.thumbprint"},
        headers=headers,
    )
    assert created.status_code == 200

    fetched = client.get("/.well-known/acme-challenge/token-abc_123")
    assert fetched.status_code == 200
    assert fetched.headers["content-type"].startswith("text/plain")
    assert fetched.text == "token-abc_123.thumbprint"

    updated = client.post(
        "/api/acme/token-abc_123",
        json={"challenge": "token-abc_123.new-thumbprint"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert (
        client.get("/.well-known/acme-challenge/token-abc_123").text
        == "token-abc_123.new-thumbprint"
    )

    deleted = client.delete("/api/acme/token-abc_123", headers=headers)
    assert deleted.status_code == 204
    assert client.get("/.well-known/acme-challenge/token-abc_123").status_code == 404
    assert client.delete("/api/acme/token-abc_123", headers=headers).status_code == 404


def test_acme_rejects_missing_or_wrong_secret(client: TestClient, acme_secret: str):
    assert (
        client.post("/api/acme/tok", json={"challenge": "val"}).status_code == 401
    )
    assert (
        client.post(
            "/api/acme/tok",
            json={"challenge": "val"},
            headers={"X-Acme-Secret": "wrong"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/acme/tok",
            json={"challenge": "val"},
            headers={"X-Acme-Secret": ""},
        ).status_code
        == 401
    )
    assert client.delete("/api/acme/tok").status_code == 401
    assert (
        client.delete("/api/acme/tok", headers={"X-Acme-Secret": "wrong"}).status_code
        == 401
    )
    assert client.get("/.well-known/acme-challenge/unknown").status_code == 404


def test_acme_rejects_when_unconfigured(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv("ACME_SECRET", raising=False)
    get_settings.cache_clear()
    try:
        assert (
            client.post(
                "/api/acme/tok",
                json={"challenge": "val"},
                headers={"X-Acme-Secret": "anything"},
            ).status_code
            == 503
        )
        assert (
            client.delete(
                "/api/acme/tok", headers={"X-Acme-Secret": "anything"}
            ).status_code
            == 503
        )
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize("payload", [{}, {"challenge": ""}])
def test_acme_rejects_empty_challenge(
    client: TestClient, acme_secret: str, payload: dict
):
    response = client.post(
        "/api/acme/tok",
        json=payload,
        headers={"X-Acme-Secret": acme_secret},
    )
    assert response.status_code == 422
