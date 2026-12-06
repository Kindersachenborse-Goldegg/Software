from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import app
from app.models import Item, User
from tests.conftest import auth, register_and_login
from tests.test_lists import create_list

ITEM_KEYS = {
    "name",
    "size",
    "price",
    "deleted",
    "imported",
    "sold",
    "barcode",
    "positionInList",
}


def add_item(client: TestClient, token: str, list_id: int, **overrides) -> dict:
    payload = {"name": "  Hose  ", "price": 12.5, "size": "  104  "} | overrides
    response = client.post(f"/api/list/{list_id}", json=payload, headers=auth(token))
    assert response.status_code == 200, response.text
    return response.json()


def test_add_item_returns_the_whole_list(client: TestClient):
    _, token = register_and_login(client)
    list_id = create_list(client, token)[0]["id"]

    body = add_item(client, token, list_id, description="blau", color="   ")
    item = body["items"][0]

    assert body["id"] == list_id
    assert set(item) == ITEM_KEYS
    assert item["name"] == "Hose"
    assert item["size"] == "104"
    assert item["price"] == 12.5
    assert item["deleted"] is False
    assert item["imported"] is False
    assert item["sold"] is False
    assert item["positionInList"] == 1
    assert isinstance(item["barcode"], int)
    assert len(str(item["barcode"])) == 13

    again = add_item(client, token, list_id, name="Shirt", price=8, size="")
    assert [row["name"] for row in again["items"]] == ["Hose", "Shirt"]
    assert [row["positionInList"] for row in again["items"]] == [1, 2]
    assert again["items"][1]["size"] == ""
    assert again["items"][0]["barcode"] != again["items"][1]["barcode"]


def test_toggle_deleted_by_barcode(client: TestClient, db: Session):
    _, token = register_and_login(client)
    headers = auth(token)
    list_id = create_list(client, token)[0]["id"]
    created = add_item(client, token, list_id)
    barcode = created["items"][0]["barcode"]

    deleted = client.post(
        f"/api/item/{barcode}", json={"deleted": True}, headers=headers
    )
    assert deleted.status_code == 200
    assert deleted.json()["items"][0]["deleted"] is True
    assert deleted.json()["items"][0]["positionInList"] == 1
    stored = select_item(db, barcode)
    assert stored is not None and stored.deleted is True

    restored = client.post(
        f"/api/item/{barcode}", json={"deleted": False}, headers=headers
    )
    assert restored.status_code == 200
    assert restored.json()["items"][0]["deleted"] is False


def select_item(db: Session, barcode: int) -> Item | None:
    return db.scalar(select(Item).where(Item.barcode == str(barcode)))


def test_item_cap_ignores_deleted_items(client: TestClient):
    _, token = register_and_login(client)
    headers = auth(token)
    full = create_list(client, token)[0]["id"]
    other = create_list(client, token)[-1]["id"]
    assert full != other
    capped = get_settings().model_copy(update={"max_items_per_list": 1})
    app.dependency_overrides[get_settings] = lambda: capped

    first = add_item(client, token, full, name="Hose", size="")
    blocked = client.post(
        f"/api/list/{full}",
        json={"name": "Shirt", "price": 8, "size": ""},
        headers=headers,
    )
    on_other = add_item(client, token, other, name="Rock", size="")
    assert blocked.status_code == 403
    assert len(on_other["items"]) == 1

    barcode = first["items"][0]["barcode"]
    assert (
        client.post(
            f"/api/item/{barcode}", json={"deleted": True}, headers=headers
        ).status_code
        == 200
    )
    freed = add_item(client, token, full, name="Shirt", size="")
    assert [row["name"] for row in freed["items"]] == ["Hose", "Shirt"]
    restore = client.post(
        f"/api/item/{barcode}", json={"deleted": False}, headers=headers
    )
    assert restore.status_code == 403


def test_sold_item_cannot_be_changed(client: TestClient, db: Session):
    _, token = register_and_login(client)
    headers = auth(token)
    list_id = create_list(client, token)[0]["id"]
    barcode = add_item(client, token, list_id)["items"][0]["barcode"]
    stored = select_item(db, barcode)
    assert stored is not None
    stored.sold_at = datetime.now(UTC)
    db.commit()

    response = client.post(
        f"/api/item/{barcode}", json={"deleted": True}, headers=headers
    )

    assert response.status_code == 403
    db.refresh(stored)
    assert stored.deleted is False


def test_imported_item_cannot_be_changed(client: TestClient, db: Session):
    _, seller = register_and_login(client)
    nickname, staff = register_and_login(client, "intake@example.com")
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

    listed = client.get(f"/api/list/{list_id}", headers=auth(seller)).json()
    assert listed["items"][0]["imported"] is True
    assert listed["items"][0]["sold"] is False
    response = client.post(
        f"/api/item/{barcode}", json={"deleted": True}, headers=auth(seller)
    )

    assert response.status_code == 403
    stored = select_item(db, barcode)
    assert stored is not None
    assert stored.deleted is False
    assert stored.imported is True


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"name": "   ", "price": 8, "size": ""},
        {"name": "x" * 256, "price": 8, "size": ""},
        {"name": "Hose", "price": 0, "size": ""},
        {"name": "Hose", "price": -1, "size": ""},
        {"name": "Hose", "price": 1.234, "size": ""},
    ],
)
def test_add_item_rejects_bad_input(client: TestClient, payload: dict):
    _, token = register_and_login(client)
    list_id = create_list(client, token)[0]["id"]

    response = client.post(f"/api/list/{list_id}", json=payload, headers=auth(token))

    assert response.status_code == 422


def test_missing_list_or_barcode_is_404(client: TestClient):
    _, token = register_and_login(client)
    headers = auth(token)

    assert (
        client.post(
            "/api/list/999999",
            json={"name": "Hose", "price": 8, "size": ""},
            headers=headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/item/1234567890123", json={"deleted": True}, headers=headers
        ).status_code
        == 404
    )


def test_other_seller_cannot_add_or_change_items(client: TestClient):
    _, owner = register_and_login(client)
    list_id = create_list(client, owner)[0]["id"]
    barcode = add_item(client, owner, list_id)["items"][0]["barcode"]
    _, other = register_and_login(client, "bert@example.com")
    headers = auth(other)

    assert (
        client.post(
            f"/api/list/{list_id}",
            json={"name": "Fremd", "price": 8, "size": ""},
            headers=headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/item/{barcode}", json={"deleted": True}, headers=headers
        ).status_code
        == 403
    )
    assert add_item(client, owner, list_id)["items"][0]["deleted"] is False


def test_internal_user_cannot_change_items(client: TestClient, db: Session):
    nickname, token = register_and_login(client)
    user = db.scalar(select(User).where(User.username == nickname))
    assert user is not None
    user.role = "internal"
    db.commit()

    assert (
        client.post(
            "/api/item/1", json={"deleted": True}, headers=auth(token)
        ).status_code
        == 403
    )


@pytest.mark.parametrize(
    "payload",
    [{}, {"deleted": "nein"}],
)
def test_deleted_flag_must_be_boolean(client: TestClient, payload: dict):
    _, token = register_and_login(client)
    list_id = create_list(client, token)[0]["id"]
    barcode = add_item(client, token, list_id)["items"][0]["barcode"]

    response = client.post(f"/api/item/{barcode}", json=payload, headers=auth(token))

    assert response.status_code == 422


def test_items_need_a_token(client: TestClient):
    assert (
        client.post("/api/list/1", json={"name": "Hose", "price": 8}).status_code == 401
    )
    assert client.post("/api/item/1", json={"deleted": True}).status_code == 401
    bad = {"Authorization": "Bearer kaputt"}
    assert (
        client.post("/api/item/1", json={"deleted": True}, headers=bad).status_code
        == 401
    )
