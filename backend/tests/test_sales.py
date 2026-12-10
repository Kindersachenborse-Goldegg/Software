from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Item, List, Sale, User
from app.security import create_access_token, hash_password
from tests.conftest import auth, register_and_login
from tests.test_items import add_item
from tests.test_lists import create_list


def _staff(client: TestClient, db: Session, email: str) -> str:
    nickname, token = register_and_login(client, email)
    user = db.scalar(select(User).where(User.username == nickname))
    assert user is not None
    user.role = "internal"
    db.commit()
    return token


def _imported_barcodes(client: TestClient, seller: str, staff: str, names: list[str]):
    list_id = create_list(client, seller)[0]["id"]
    barcodes = []
    for name in names:
        body = add_item(client, seller, list_id, name=name, price=8, size="")
        barcode = body["items"][-1]["barcode"]
        imported = client.post(
            "/api/internal/import", json={"barcode": barcode}, headers=auth(staff)
        )
        assert imported.status_code == 200
        barcodes.append(barcode)
    return list_id, barcodes


def test_sale_create_scan_and_note(client: TestClient, db: Session):
    _, seller = register_and_login(client)
    staff = _staff(client, db, "kasse@example.com")
    _, barcodes = _imported_barcodes(client, seller, staff, ["Hose", "Shirt"])

    created = client.post("/api/internal/receipt", headers=auth(staff))
    assert created.status_code == 201
    sale_id = created.json()["id"]
    assert created.json()["total"] == 0
    assert created.json()["items"] == []

    first = client.post(
        f"/api/internal/receipt/{sale_id}",
        json={"barcode": barcodes[0]},
        headers=auth(staff),
    )
    assert first.status_code == 200
    assert first.json()["total"] == 8
    assert first.json()["due"] == 8
    assert [row["name"] for row in first.json()["items"]] == ["Hose"]

    second = client.post(
        f"/api/internal/receipt/{sale_id}",
        json={"barcode": barcodes[1]},
        headers=auth(staff),
    )
    assert second.status_code == 200
    body = second.json()
    assert body["total"] == 16
    assert body["discount"] == 0
    assert body["due"] == 16
    assert [row["name"] for row in body["items"]] == ["Hose", "Shirt"]
    assert {row["barcode"] for row in body["items"]} == set(barcodes)
    assert body["items"][0]["receipt"]["id"] == sale_id
    assert body["items"][0]["receipt"]["total"] == 16

    removed = client.delete(
        f"/api/internal/receipt/{sale_id}/{barcodes[1]}", headers=auth(staff)
    )
    assert removed.status_code == 200
    assert [row["name"] for row in removed.json()["items"]] == ["Hose"]
    assert removed.json()["total"] == 8
    gone = db.scalar(select(Item).where(Item.barcode == str(barcodes[1])))
    assert gone is not None and gone.sold_at is None
    missing = client.delete(
        f"/api/internal/receipt/{sale_id}/{barcodes[1]}", headers=auth(staff)
    )
    assert missing.status_code == 409
    assert missing.json()["detail"]

    noted = client.patch(
        f"/api/internal/receipt/{sale_id}",
        json={"note": "  Spende an Volksschule  "},
        headers=auth(staff),
    )
    assert noted.status_code == 200
    assert noted.json()["note"] == "Spende an Volksschule"

    fetched = client.get(f"/api/internal/receipt/{sale_id}", headers=auth(staff))
    assert fetched.status_code == 200
    assert fetched.json()["note"] == "Spende an Volksschule"

    kept = db.scalar(select(Item).where(Item.barcode == str(barcodes[0])))
    assert kept is not None and kept.sold_at is not None
    edit = client.post(
        f"/api/item/{barcodes[0]}", json={"deleted": True}, headers=auth(seller)
    )
    assert edit.status_code == 403


@pytest.mark.parametrize(
    "setup,expected",
    [("missing", 404), ("deleted", 409), ("plain", 409), ("sold", 409)],
)
def test_sale_rejects_items_that_cannot_be_sold(
    client: TestClient, db: Session, setup: str, expected: int
):
    _, seller = register_and_login(client, f"{setup}@example.com")
    staff = _staff(client, db, f"kasse-{setup}@example.com")
    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]

    if setup == "missing":
        barcode = 1234567890123
    else:
        _, barcodes = _imported_barcodes(client, seller, staff, ["Hose"])
        barcode = barcodes[0]
        if setup == "deleted":
            client.post(
                f"/api/item/{barcode}", json={"deleted": True}, headers=auth(seller)
            )
        elif setup == "plain":
            row = db.scalar(select(Item).where(Item.barcode == str(barcode)))
            assert row is not None
            row.imported = False
            db.commit()
        elif setup == "sold":
            first = client.post(
                f"/api/internal/receipt/{sale_id}",
                json={"barcode": barcode},
                headers=auth(staff),
            )
            assert first.status_code == 200

    response = client.post(
        f"/api/internal/receipt/{sale_id}",
        json={"barcode": barcode},
        headers=auth(staff),
    )
    assert response.status_code == expected


@pytest.mark.parametrize(
    "payload",
    [{}, {"barcode": ""}, {"barcode": "   "}, {"barcode": 0}, {"barcode": -5}],
)
def test_sale_rejects_a_bad_body(client: TestClient, db: Session, payload: dict):
    staff = _staff(client, db, "kasse-body@example.com")
    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]

    response = client.post(
        f"/api/internal/receipt/{sale_id}", json=payload, headers=auth(staff)
    )

    assert response.status_code == 422


def test_seller_and_stranger_cannot_sell(client: TestClient, db: Session):
    _, seller = register_and_login(client)
    staff = _staff(client, db, "kasse-role@example.com")
    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]
    _, barcodes = _imported_barcodes(client, seller, staff, ["Hose"])

    assert client.post("/api/internal/receipt", headers=auth(seller)).status_code == 403
    assert client.post("/api/internal/receipt").status_code == 401
    assert (
        client.post(
            f"/api/internal/receipt/{sale_id}",
            json={"barcode": barcodes[0]},
            headers=auth(seller),
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/internal/receipt/{sale_id}", json={"barcode": barcodes[0]}
        ).status_code
        == 401
    )


def test_two_registers_cannot_sell_the_same_item():
    db = SessionLocal()
    try:
        seller = User(
            email="sale-race-seller@example.com",
            username="Rennen1",
            password_hash=hash_password("geheim123"),
            firstname="A",
            lastname="B",
            phone="1",
            city="Goldegg",
            tnc_accepted_at=datetime.now(UTC),
            role="seller",
        )
        staff = User(
            email="sale-race-staff@example.com",
            username="RennenKasse",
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
        sale_list = List(user_id=seller.id, name="Rennen1")
        db.add(sale_list)
        db.flush()
        item = Item(
            list_id=sale_list.id,
            name="Hose",
            price=8,
            barcode="2000000000022",
            imported=True,
        )
        sale1 = Sale(actor_id=staff.id, total=0, discount=0)
        sale2 = Sale(actor_id=staff.id, total=0, discount=0)
        db.add_all([item, sale1, sale2])
        db.commit()
        token = create_access_token(staff.id)
        sale_ids = [sale1.id, sale2.id]

        def once(sid: int) -> int:
            from fastapi.testclient import TestClient

            from app.main import app

            with TestClient(app) as local:
                return local.post(
                    f"/api/internal/receipt/{sid}",
                    json={"barcode": 2000000000022},
                    headers={"Authorization": f"Bearer {token}"},
                ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(once, sale_ids))
        assert codes == [200, 409]
        db.expire_all()
        stored = db.scalar(select(Item).where(Item.barcode == "2000000000022"))
        assert stored is not None and stored.sold_at is not None
    finally:
        db.rollback()
        staff_row = db.scalar(
            select(User).where(User.email == "sale-race-staff@example.com")
        )
        if staff_row is not None:
            for row in db.scalars(select(Sale).where(Sale.actor_id == staff_row.id)):
                db.delete(row)
            db.commit()
        for email in ("sale-race-seller@example.com", "sale-race-staff@example.com"):
            user = db.scalar(select(User).where(User.email == email))
            if user is not None:
                db.delete(user)
        db.commit()
        db.close()
