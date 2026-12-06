from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.models import Item, List, Sale, User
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


def test_sale_marks_imported_items_sold(client: TestClient, db: Session):
    _, seller = register_and_login(client)
    staff = _staff(client, db, "kasse@example.com")
    _, barcodes = _imported_barcodes(client, seller, staff, ["Hose", "Shirt"])

    response = client.post(
        "/api/internal/sales", json={"barcodes": barcodes}, headers=auth(staff)
    )

    assert response.status_code == 201
    body = response.json()
    assert body["total"] == 16
    assert body["discount"] == 0
    assert body["due"] == 16
    assert [row["name"] for row in body["items"]] == ["Hose", "Shirt"]
    assert {row["barcode"] for row in body["items"]} == set(barcodes)
    stored = db.scalars(
        select(Item).where(Item.barcode.in_([str(b) for b in barcodes]))
    ).all()
    assert all(row.sold_at is not None for row in stored)
    edit = client.post(
        f"/api/item/{barcodes[0]}", json={"deleted": True}, headers=auth(seller)
    )
    assert edit.status_code == 403


def test_sale_is_atomic_when_one_item_is_bad(client: TestClient, db: Session):
    _, seller = register_and_login(client)
    staff = _staff(client, db, "kasse2@example.com")
    _, barcodes = _imported_barcodes(client, seller, staff, ["Hose", "Shirt"])
    stored = db.scalar(select(Item).where(Item.barcode == str(barcodes[1])))
    assert stored is not None
    stored.deleted = True
    db.commit()

    response = client.post(
        "/api/internal/sales", json={"barcodes": barcodes}, headers=auth(staff)
    )

    assert response.status_code == 410
    stored = db.scalar(select(Item).where(Item.barcode == str(barcodes[0])))
    assert stored is not None and stored.sold_at is None


@pytest.mark.parametrize(
    "setup,expected",
    [("missing", 404), ("plain", 409), ("sold", 409)],
)
def test_sale_rejects_items_that_cannot_be_sold(
    client: TestClient, db: Session, setup: str, expected: int
):
    _, seller = register_and_login(client, f"{setup}@example.com")
    staff = _staff(client, db, f"kasse-{setup}@example.com")
    if setup == "missing":
        barcodes = [1234567890123]
    else:
        _, barcodes = _imported_barcodes(client, seller, staff, ["Hose"])
        if setup == "plain":
            row = db.scalar(select(Item).where(Item.barcode == str(barcodes[0])))
            assert row is not None
            row.imported = False
            db.commit()
        if setup == "sold":
            first = client.post(
                "/api/internal/sales", json={"barcodes": barcodes}, headers=auth(staff)
            )
            assert first.status_code == 201

    response = client.post(
        "/api/internal/sales", json={"barcodes": barcodes}, headers=auth(staff)
    )
    assert response.status_code == expected


@pytest.mark.parametrize(
    "payload",
    [{}, {"barcodes": []}, {"barcodes": [1, 1]}, {"barcodes": [0]}],
)
def test_sale_rejects_a_bad_body(client: TestClient, db: Session, payload: dict):
    staff = _staff(client, db, "kasse-body@example.com")

    response = client.post("/api/internal/sales", json=payload, headers=auth(staff))

    assert response.status_code == 422


def test_seller_and_stranger_cannot_sell(client: TestClient, db: Session):
    _, seller = register_and_login(client)
    staff = _staff(client, db, "kasse-role@example.com")
    _, barcodes = _imported_barcodes(client, seller, staff, ["Hose"])

    assert (
        client.post(
            "/api/internal/sales", json={"barcodes": barcodes}, headers=auth(seller)
        ).status_code
        == 403
    )
    assert (
        client.post("/api/internal/sales", json={"barcodes": barcodes}).status_code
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
            barcode="3234567890123",
            imported=True,
        )
        db.add(item)
        db.commit()
        token = create_access_token(staff.id)

        def once() -> int:
            from fastapi.testclient import TestClient

            from app.main import app

            with TestClient(app) as local:
                return local.post(
                    "/api/internal/sales",
                    json={"barcodes": [3234567890123]},
                    headers={"Authorization": f"Bearer {token}"},
                ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(lambda _: once(), range(2)))
        assert codes == [201, 409]
        db.expire_all()
        stored = db.scalar(select(Item).where(Item.barcode == "3234567890123"))
        assert stored is not None and stored.sold_at is not None
        assert db.scalar(select(Sale.id).where(Sale.actor_id == staff.id)) is not None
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
