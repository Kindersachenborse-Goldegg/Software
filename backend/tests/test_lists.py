import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import app
from app.models import User
from tests.conftest import auth, register_and_login

LIST_KEYS = {"id", "userId", "name", "maxItemCount", "items"}


def create_list(client: TestClient, token: str) -> list[dict]:
    response = client.post(
        "/api/list",
        content=b"null",
        headers={**auth(token), "Content-Type": "application/json"},
    )
    assert response.status_code == 200
    return response.json()


def test_create_list_names_it_and_returns_only_own_lists(client: TestClient):
    nickname, token = register_and_login(client)
    headers = auth(token)
    assert client.get("/api/list", headers=headers).json() == []

    first = create_list(client, token)
    assert [row["name"] for row in first] == [nickname]
    assert set(first[0]) == LIST_KEYS
    assert first[0]["items"] == []
    assert first[0]["maxItemCount"] == get_settings().max_items_per_list
    me = client.get("/api/me", headers=headers).json()
    assert first[0]["userId"] == me["id"]

    second = create_list(client, token)
    assert [row["name"] for row in second] == [nickname, f"{nickname} 1"]

    _, other = register_and_login(client, "bert@example.com")
    assert create_list(client, other)[0]["name"]
    assert [row["name"] for row in client.get("/api/list", headers=headers).json()] == [
        nickname,
        f"{nickname} 1",
    ]


def test_get_rename_and_delete_one_list(client: TestClient, db: Session):
    nickname, token = register_and_login(client)
    headers = auth(token)
    created = create_list(client, token)[0]

    one = client.get(f"/api/list/{created['id']}", headers=headers)
    assert one.status_code == 200
    assert one.json() == created

    renamed = client.patch(
        f"/api/list/{created['id']}", json={"name": "  Winter  "}, headers=headers
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Winter"
    stored = db.get(User, created["userId"])
    assert stored is not None
    assert stored.lists[0].name == "Winter"

    removed = client.delete(f"/api/list/{created['id']}", headers=headers)
    assert removed.status_code == 204
    assert removed.content == b""
    assert client.get("/api/list", headers=headers).json() == []
    assert db.scalar(select(User.id).where(User.username == nickname)) is not None


def test_list_with_unimported_items_can_be_deleted(client: TestClient):
    from tests.test_items import add_item

    _, token = register_and_login(client)
    headers = auth(token)
    list_id = create_list(client, token)[0]["id"]
    add_item(client, token, list_id)

    removed = client.delete(f"/api/list/{list_id}", headers=headers)
    assert removed.status_code == 204
    assert client.get("/api/list", headers=headers).json() == []


def test_list_with_imported_item_cannot_be_deleted(client: TestClient, db: Session):
    from tests.test_items import add_item

    _, seller = register_and_login(client)
    nickname, staff = register_and_login(client, "intake-list@example.com")
    user = db.scalar(select(User).where(User.username == nickname))
    assert user is not None
    user.role = "internal"
    db.commit()
    list_id = create_list(client, seller)[0]["id"]
    barcode = add_item(client, seller, list_id)["items"][0]["barcode"]
    imported = client.post(
        "/api/internal/import", json={"barcode": barcode}, headers=auth(staff)
    )
    assert imported.status_code == 200

    removed = client.delete(f"/api/list/{list_id}", headers=auth(seller))
    assert removed.status_code == 403
    assert client.get(f"/api/list/{list_id}", headers=auth(seller)).status_code == 200


def test_list_cap_is_per_seller(client: TestClient):
    _, anna = register_and_login(client)
    _, bert = register_and_login(client, "bert@example.com")
    capped = get_settings().model_copy(update={"max_lists_per_seller": 1})
    app.dependency_overrides[get_settings] = lambda: capped

    assert create_list(client, anna)[0]["name"]
    again = client.post("/api/list", headers=auth(anna))
    assert again.status_code == 403
    assert len(create_list(client, bert)) == 1


@pytest.mark.parametrize("payload", [{}, {"name": "   "}, {"name": "x" * 256}])
def test_rename_rejects_a_bad_name(client: TestClient, payload: dict):
    _, token = register_and_login(client)
    headers = auth(token)
    list_id = create_list(client, token)[0]["id"]

    response = client.patch(f"/api/list/{list_id}", json=payload, headers=headers)

    assert response.status_code == 422


def test_missing_list_is_404(client: TestClient):
    _, token = register_and_login(client)
    headers = auth(token)

    assert client.get("/api/list/999999", headers=headers).status_code == 404
    assert (
        client.patch(
            "/api/list/999999", json={"name": "Neu"}, headers=headers
        ).status_code
        == 404
    )
    assert client.delete("/api/list/999999", headers=headers).status_code == 404


def test_other_seller_is_403(client: TestClient):
    _, owner = register_and_login(client)
    list_id = create_list(client, owner)[0]["id"]
    _, other = register_and_login(client, "bert@example.com")
    headers = auth(other)

    assert client.get(f"/api/list/{list_id}", headers=headers).status_code == 403
    assert (
        client.patch(
            f"/api/list/{list_id}", json={"name": "Fremd"}, headers=headers
        ).status_code
        == 403
    )
    assert client.delete(f"/api/list/{list_id}", headers=headers).status_code == 403
    assert client.get(f"/api/list/{list_id}", headers=auth(owner)).json()["name"]


def test_internal_user_cannot_use_seller_lists(client: TestClient, db: Session):
    nickname, token = register_and_login(client)
    user = db.scalar(select(User).where(User.username == nickname))
    assert user is not None
    user.role = "internal"
    db.commit()
    headers = auth(token)

    assert client.get("/api/list", headers=headers).status_code == 403
    assert client.post("/api/list", headers=headers).status_code == 403


def test_list_id_must_be_an_integer(client: TestClient):
    _, token = register_and_login(client)

    assert client.get("/api/list/abc", headers=auth(token)).status_code == 422


@pytest.mark.parametrize("method,path", [("get", "/api/list"), ("post", "/api/list")])
def test_lists_need_a_token(client: TestClient, method: str, path: str):
    assert getattr(client, method)(path).status_code == 401
    bad = getattr(client, method)(path, headers={"Authorization": "Bearer kaputt"})
    assert bad.status_code == 401
