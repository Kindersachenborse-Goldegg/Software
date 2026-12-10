from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.security import create_access_token, hash_password
from app.models import Item, List, User
from tests.conftest import auth, register_and_login
from tests.test_items import add_item
from tests.test_lists import create_list


def _staff(client, db: Session, email: str = "staff@example.com") -> str:
    nickname, token = register_and_login(client, email)
    user = db.scalar(select(User).where(User.username == nickname))
    assert user is not None
    user.role = "internal"
    db.commit()
    return token


def test_import_marks_the_item_and_reports_the_list(client, db: Session):
    _, seller = register_and_login(client)
    staff = _staff(client, db)
    list_id = create_list(client, seller)[0]["id"]
    listed = add_item(client, seller, list_id, name="Hose", price=8, size="104")
    add_item(client, seller, list_id, name="Weg", price=4, size="")
    barcode = listed["items"][0]["barcode"]
    gone = listed["items"][0]["barcode"]
    later = client.get(f"/api/list/{list_id}", headers=auth(seller)).json()
    gone = next(item["barcode"] for item in later["items"] if item["name"] == "Weg")
    client.post(f"/api/item/{gone}", json={"deleted": True}, headers=auth(seller))

    response = client.post(
        "/api/internal/import", json={"barcode": barcode}, headers=auth(staff)
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "name",
        "size",
        "price",
        "deleted",
        "imported",
        "returned",
        "barcode",
        "positionInList",
        "receipt",
        "list",
    }
    assert body["imported"] is True
    assert body["receipt"] is None
    assert body["name"] == "Hose"
    assert body["barcode"] == barcode
    assert body["positionInList"] == 1
    assert body["list"]["id"] == list_id
    assert body["list"]["itemCount"] == 1
    assert body["list"]["importedCount"] == 1
    assert body["list"]["maxItemCount"] == listed["maxItemCount"]
    assert body["list"]["user"]["nickname"]
    assert "password" not in response.text
    stored = db.scalar(select(Item).where(Item.barcode == str(barcode)))
    assert stored is not None and stored.imported is True

    again = client.post(
        "/api/internal/import", json={"barcode": barcode}, headers=auth(staff)
    )
    assert again.status_code == 306
    assert again.json()["name"] == "Hose"
    assert again.json()["list"]["importedCount"] == 1


def test_deleted_item_is_410_and_stays_unimported(client, db: Session):
    _, seller = register_and_login(client)
    staff = _staff(client, db, "staff2@example.com")
    list_id = create_list(client, seller)[0]["id"]
    barcode = add_item(client, seller, list_id)["items"][0]["barcode"]
    client.post(f"/api/item/{barcode}", json={"deleted": True}, headers=auth(seller))

    response = client.post(
        "/api/internal/import", json={"barcode": barcode}, headers=auth(staff)
    )

    assert response.status_code == 410
    assert response.json()["deleted"] is True
    stored = db.scalar(select(Item).where(Item.barcode == str(barcode)))
    assert stored is not None and stored.imported is False


def test_unknown_barcode_is_404(client, db: Session):
    staff = _staff(client, db, "staff3@example.com")

    response = client.post(
        "/api/internal/import",
        json={"barcode": 1234567890123},
        headers=auth(staff),
    )

    assert response.status_code == 404


@pytest.mark.parametrize("payload", [{}, {"barcode": 0}, {"barcode": "Hose"}])
def test_import_rejects_a_bad_barcode(client, db: Session, payload: dict):
    staff = _staff(client, db, "staff4@example.com")

    response = client.post("/api/internal/import", json=payload, headers=auth(staff))

    assert response.status_code == 422


def test_seller_and_admin_cannot_import(client, db: Session):
    nickname, seller = register_and_login(client)
    list_id = create_list(client, seller)[0]["id"]
    barcode = add_item(client, seller, list_id)["items"][0]["barcode"]
    staff_check = client.post(
        "/api/internal/import", json={"barcode": barcode}, headers=auth(seller)
    )
    assert staff_check.status_code == 403

    user = db.scalar(select(User).where(User.username == nickname))
    assert user is not None
    user.role = "admin"
    db.commit()
    assert (
        client.post(
            "/api/internal/import", json={"barcode": barcode}, headers=auth(seller)
        ).status_code
        == 403
    )
    assert (
        client.post("/api/internal/import", json={"barcode": barcode}).status_code
        == 401
    )
    assert (
        client.post(
            "/api/internal/import",
            json={"barcode": barcode},
            headers={"Authorization": "Bearer kaputt"},
        ).status_code
        == 401
    )


def test_parallel_imports_only_count_once():
    from datetime import UTC, datetime

    db = SessionLocal()
    try:
        seller = User(
            email="parallel-seller@example.com",
            username="Parallel1",
            password_hash=hash_password("geheim123"),
            firstname="A",
            lastname="B",
            phone="1",
            city="Goldegg",
            tnc_accepted_at=datetime.now(UTC),
            role="seller",
        )
        staff = User(
            email="parallel-staff@example.com",
            username="ParallelStaff",
            password_hash=hash_password("geheim123"),
            firstname="C",
            lastname="D",
            phone="1",
            city="Goldegg",
            tnc_accepted_at=datetime.now(UTC),
            role="internal",
        )
        db.add_all([seller, staff])
        db.flush()
        sale_list = List(user_id=seller.id, name="Parallel1")
        db.add(sale_list)
        db.flush()
        item = Item(
            list_id=sale_list.id,
            name="Hose",
            price=8,
            barcode="1234567890123",
        )
        db.add(item)
        db.commit()
        token = create_access_token(staff.id)
        barcode = 1234567890123

        def once() -> int:
            from fastapi.testclient import TestClient

            from app.main import app

            with TestClient(app) as local:
                return local.post(
                    "/api/internal/import",
                    json={"barcode": barcode},
                    headers={"Authorization": f"Bearer {token}"},
                ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(lambda _: once(), range(2)))
        assert codes == [200, 306]
        db.expire_all()
        stored = db.scalar(select(Item).where(Item.barcode == "1234567890123"))
        assert stored is not None and stored.imported is True
    finally:
        db.rollback()
        for email in ("parallel-seller@example.com", "parallel-staff@example.com"):
            user = db.scalar(select(User).where(User.email == email))
            if user is not None:
                db.delete(user)
        db.commit()
        db.close()


def test_search_finds_items_and_shows_the_sale(client, db: Session):
    _, seller = register_and_login(client, "suche@example.com")
    staff = _staff(client, db, "suche-kasse@example.com")
    list_id = create_list(client, seller)[0]["id"]
    listed = add_item(client, seller, list_id, name="Hose", price=8, size="104")
    add_item(client, seller, list_id, name="Shirt", price=5, size="")
    barcode = listed["items"][0]["barcode"]
    assert (
        client.post(
            "/api/internal/import", json={"barcode": barcode}, headers=auth(staff)
        ).status_code
        == 200
    )

    empty = client.get("/api/internal/search", headers=auth(staff))
    assert empty.status_code == 200
    assert empty.json() == []

    found = client.get(
        "/api/internal/search", params={"query": "hose"}, headers=auth(staff)
    )
    assert found.status_code == 200
    assert [row["name"] for row in found.json()] == ["Hose"]
    assert found.json()[0]["imported"] is True
    assert found.json()[0]["receipt"] is None

    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]
    assert (
        client.post(
            f"/api/internal/receipt/{sale_id}",
            json={"barcode": barcode},
            headers=auth(staff),
        ).status_code
        == 200
    )
    again = client.post(
        "/api/internal/import", json={"barcode": barcode}, headers=auth(staff)
    )
    assert again.status_code == 306
    assert again.json()["receipt"]["id"] == sale_id
    assert again.json()["receipt"]["total"] == 8

    sold = client.get(
        "/api/internal/search", params={"query": "104"}, headers=auth(staff)
    )
    assert sold.json()[0]["receipt"]["id"] == sale_id
    assert sold.json()[0]["receipt"]["note"] == ""
