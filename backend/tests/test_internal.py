from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal
from app.main import app
from app.models import AuditEvent, Item, List, User
from app.security import create_access_token, hash_password
from tests.conftest import auth, register_and_login
from tests.test_items import add_item
from tests.test_lists import create_list
from tests.test_vouchers import _admin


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
    assert body["list"]["userId"] > 0
    assert body["list"]["itemCount"] == 1
    assert body["list"]["importedCount"] == 1
    assert body["list"]["returnedCount"] == 0
    assert body["list"]["soldCount"] == 0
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
    sold_item = next(row for row in sold.json() if row["barcode"] == barcode)
    assert sold_item["receipt"]["id"] == sale_id
    assert sold_item["receipt"]["note"] == ""
    assert sold_item["list"]["soldCount"] == 1


def test_sellers_returns_seller_users_and_list_counts(client, db: Session):
    _, seller_with_items = register_and_login(client, "seller-one@example.com")
    register_and_login(client, "seller-two@example.com")
    staff = _staff(client, db, "sellers-staff@example.com")
    _admin(client, db, "sellers-admin@example.com")

    list_id = create_list(client, seller_with_items)[0]["id"]
    first = add_item(client, seller_with_items, list_id, name="A", price=5, size="")
    second = add_item(client, seller_with_items, list_id, name="B", price=6, size="")
    third = add_item(client, seller_with_items, list_id, name="C", price=7, size="")
    fourth = add_item(client, seller_with_items, list_id, name="D", price=8, size="")

    b1 = first["items"][0]["barcode"]
    b2 = second["items"][-1]["barcode"]
    b3 = third["items"][-1]["barcode"]
    b4 = fourth["items"][-1]["barcode"]

    for barcode in (b2, b3, b4):
        assert (
            client.post(
                "/api/internal/import", json={"barcode": barcode}, headers=auth(staff)
            ).status_code
            == 200
        )

    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]
    assert (
        client.post(
            f"/api/internal/receipt/{sale_id}",
            json={"barcode": b2},
            headers=auth(staff),
        ).status_code
        == 200
    )

    returned_item = db.scalar(select(Item).where(Item.barcode == str(b3)))
    assert returned_item is not None
    returned_item.returned = True
    db.commit()

    assert (
        client.post(
            f"/api/item/{b4}", json={"deleted": True}, headers=auth(seller_with_items)
        ).status_code
        == 200
    )

    response = client.get("/api/internal/sellers", headers=auth(staff))
    assert response.status_code == 200
    assert "password" not in response.text
    rows = response.json()
    emails = [row["email"] for row in rows]
    assert "seller-one@example.com" in emails
    assert "seller-two@example.com" in emails
    assert "sellers-staff@example.com" not in emails
    assert "sellers-admin@example.com" not in emails
    assert all(row["role"] == "seller" for row in rows)

    one = next(row for row in rows if row["email"] == "seller-one@example.com")
    assert set(one) == {
        "id",
        "email",
        "nickname",
        "firstname",
        "lastname",
        "phone",
        "city",
        "role",
        "sellerNumber",
        "tnc_accepted_at",
        "lists",
    }
    assert len(one["lists"]) == 1
    summary = one["lists"][0]
    assert set(summary) == {
        "id",
        "userId",
        "name",
        "maxItemCount",
        "itemCount",
        "importedCount",
        "returnedCount",
        "soldCount",
    }
    assert summary["id"] == list_id
    assert summary["userId"] == one["id"]
    assert summary["maxItemCount"] == get_settings().max_items_per_list
    assert summary["itemCount"] == 3
    assert summary["importedCount"] == 2
    assert summary["returnedCount"] == 1
    assert summary["soldCount"] == 1
    assert b1 != b2

    two = next(row for row in rows if row["email"] == "seller-two@example.com")
    assert two["lists"] == []


def test_internal_list_detail_includes_deleted_and_receipt(client, db: Session):
    _, seller = register_and_login(client, "detail-seller@example.com")
    staff = _staff(client, db, "detail-staff@example.com")
    me = client.get("/api/me", headers=auth(seller)).json()
    list_id = create_list(client, seller)[0]["id"]
    first = add_item(client, seller, list_id, name="Hose", price=10, size="104")
    second = add_item(client, seller, list_id, name="Shirt", price=5, size="")
    b1 = first["items"][0]["barcode"]
    b2 = second["items"][-1]["barcode"]

    assert (
        client.post(
            "/api/internal/import", json={"barcode": b1}, headers=auth(staff)
        ).status_code
        == 200
    )
    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]
    assert (
        client.post(
            f"/api/internal/receipt/{sale_id}",
            json={"barcode": b1},
            headers=auth(staff),
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/internal/receipt/{sale_id}",
            json={"note": "Bar"},
            headers=auth(staff),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/item/{b2}", json={"deleted": True}, headers=auth(seller)
        ).status_code
        == 200
    )

    response = client.get(f"/api/internal/list/{list_id}", headers=auth(staff))
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"id", "userId", "name", "maxItemCount", "items"}
    assert body["id"] == list_id
    assert body["userId"] == me["id"]
    assert body["maxItemCount"] == get_settings().max_items_per_list
    assert len(body["items"]) == 2

    item_keys = {
        "name",
        "size",
        "price",
        "deleted",
        "imported",
        "returned",
        "barcode",
        "positionInList",
        "receipt",
    }
    assert set(body["items"][0]) == item_keys
    assert set(body["items"][1]) == item_keys
    assert body["items"][0]["barcode"] == b1
    assert body["items"][0]["positionInList"] == 1
    assert body["items"][0]["deleted"] is False
    assert body["items"][0]["imported"] is True
    assert body["items"][0]["receipt"] == {"id": sale_id, "note": "Bar", "total": 10}
    assert body["items"][1]["barcode"] == b2
    assert body["items"][1]["positionInList"] == 2
    assert body["items"][1]["deleted"] is True
    assert body["items"][1]["receipt"] is None

    missing = client.get("/api/internal/list/999999", headers=auth(staff))
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Liste nicht gefunden"


def test_internal_item_delete_restore_and_cap(client, db: Session):
    _, seller = register_and_login(client, "toggle-seller@example.com")
    staff = _staff(client, db, "toggle-staff@example.com")
    list_id = create_list(client, seller)[0]["id"]
    barcode = add_item(client, seller, list_id, name="Jacke", price=12, size="110")[
        "items"
    ][0]["barcode"]

    deleted = client.post(
        f"/api/internal/item/{barcode}",
        json={"deleted": True},
        headers=auth(staff),
    )
    assert deleted.status_code == 200
    assert set(deleted.json()) == {"id", "userId", "name", "maxItemCount", "items"}
    assert deleted.json()["id"] == list_id
    assert deleted.json()["items"][0]["deleted"] is True

    restored = client.post(
        f"/api/internal/item/{barcode}",
        json={"deleted": False},
        headers=auth(staff),
    )
    assert restored.status_code == 200
    assert restored.json()["items"][0]["deleted"] is False

    stored = db.scalar(select(Item).where(Item.barcode == str(barcode)))
    assert stored is not None
    actions = db.scalars(
        select(AuditEvent.action)
        .where(
            AuditEvent.subject_type == "item",
            AuditEvent.subject_id == stored.id,
        )
        .order_by(AuditEvent.id.desc())
        .limit(2)
    ).all()
    assert actions == ["restore", "delete"]

    capped = get_settings().model_copy(update={"max_items_per_list": 1})
    app.dependency_overrides[get_settings] = lambda: capped
    assert (
        client.post(
            f"/api/internal/item/{barcode}",
            json={"deleted": True},
            headers=auth(staff),
        ).status_code
        == 200
    )
    add_item(client, seller, list_id, name="Muetze", price=4, size="")
    blocked = client.post(
        f"/api/internal/item/{barcode}",
        json={"deleted": False},
        headers=auth(staff),
    )
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "Keine Artikel mehr frei"

    missing = client.post(
        "/api/internal/item/1234567890123",
        json={"deleted": True},
        headers=auth(staff),
    )
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Artikel nicht gefunden"


def test_internal_item_rejects_sold_item(client, db: Session):
    _, seller = register_and_login(client, "sold-toggle-seller@example.com")
    staff = _staff(client, db, "sold-toggle-staff@example.com")
    list_id = create_list(client, seller)[0]["id"]
    barcode = add_item(client, seller, list_id, name="Schuhe", price=15, size="28")[
        "items"
    ][0]["barcode"]
    assert (
        client.post(
            "/api/internal/import", json={"barcode": barcode}, headers=auth(staff)
        ).status_code
        == 200
    )
    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]
    assert (
        client.post(
            f"/api/internal/receipt/{sale_id}",
            json={"barcode": barcode},
            headers=auth(staff),
        ).status_code
        == 200
    )

    response = client.post(
        f"/api/internal/item/{barcode}",
        json={"deleted": True},
        headers=auth(staff),
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Artikel bereits verkauft"
    stored = db.scalar(select(Item).where(Item.barcode == str(barcode)))
    assert stored is not None and stored.deleted is False


def test_internal_seller_list_and_item_require_internal_role(client, db: Session):
    _, seller = register_and_login(client, "role-seller@example.com")
    admin = _admin(client, db, "role-admin@example.com")
    list_id = create_list(client, seller)[0]["id"]
    barcode = add_item(client, seller, list_id)["items"][0]["barcode"]

    calls = [
        ("get", "/api/internal/sellers", None),
        ("get", f"/api/internal/list/{list_id}", None),
        ("post", f"/api/internal/item/{barcode}", {"deleted": True}),
    ]
    for method, path, payload in calls:
        kwargs = {"json": payload} if payload is not None else {}
        assert getattr(client, method)(path, **kwargs).status_code == 401
        assert (
            getattr(client, method)(
                path, headers={"Authorization": "Bearer kaputt"}, **kwargs
            ).status_code
            == 401
        )
        assert (
            getattr(client, method)(path, headers=auth(seller), **kwargs).status_code
            == 403
        )
        assert (
            getattr(client, method)(path, headers=auth(admin), **kwargs).status_code
            == 403
        )
