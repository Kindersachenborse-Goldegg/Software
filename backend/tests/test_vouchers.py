from sqlalchemy import select

from app.models import Item, User, Voucher
from app.printing import is_valid_ean13
from tests.conftest import auth, register_and_login
from tests.test_items import add_item
from tests.test_lists import create_list
from tests.test_sales import _imported_barcodes, _staff


def _admin(client, db, email: str = "admin@example.com") -> str:
    nickname, token = register_and_login(client, email)
    user = db.scalar(select(User).where(User.username == nickname))
    assert user is not None
    user.role = "admin"
    db.commit()
    return token


def test_voucher_reduces_the_sale_once(client, db):
    _, seller = register_and_login(client)
    staff = _staff(client, db, "gutschein-kasse@example.com")
    admin = _admin(client, db)
    list_id = create_list(client, seller)[0]["id"]
    first = add_item(client, seller, list_id, name="Hose", price=10, size="")
    second = add_item(client, seller, list_id, name="Shirt", price=5, size="")
    barcodes = [first["items"][0]["barcode"], second["items"][-1]["barcode"]]
    for barcode in barcodes:
        assert (
            client.post(
                "/api/internal/import", json={"barcode": barcode}, headers=auth(staff)
            ).status_code
            == 200
        )

    created = client.post(
        "/api/admin/vouchers", json={"code": " ab12 ", "value": 3}, headers=auth(admin)
    )
    assert created.status_code == 201
    assert created.json()["code"] == "AB12"
    assert created.json()["redeemedAt"] is None

    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]
    for barcode in (*barcodes, "ab12"):
        assert (
            client.post(
                f"/api/internal/receipt/{sale_id}",
                json={"barcode": barcode},
                headers=auth(staff),
            ).status_code
            == 200
        )
    body = client.get(f"/api/internal/receipt/{sale_id}", headers=auth(staff)).json()
    assert body["total"] == 15
    assert body["discount"] == 3
    assert body["due"] == 12
    assert [row["code"] for row in body["vouchers"]] == ["AB12"]

    again = client.post(
        f"/api/internal/receipt/{sale_id}",
        json={"barcode": "AB12"},
        headers=auth(staff),
    )
    assert again.status_code == 409
    stored = db.scalar(select(Voucher).where(Voucher.code == "AB12"))
    assert stored is not None and stored.sale_id == body["id"]


def test_voucher_comes_off_the_sale_and_cannot_be_reused(client, db):
    _, seller = register_and_login(client, "gutschein2@example.com")
    staff = _staff(client, db, "gutschein-kasse2@example.com")
    admin = _admin(client, db, "admin2@example.com")
    _, barcodes = _imported_barcodes(client, seller, staff, ["Hose"])
    assert (
        client.post(
            "/api/admin/vouchers",
            json={"code": "GROSS", "value": 50},
            headers=auth(admin),
        ).status_code
        == 201
    )

    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]
    for barcode in (*barcodes, "gross"):
        assert (
            client.post(
                f"/api/internal/receipt/{sale_id}",
                json={"barcode": barcode},
                headers=auth(staff),
            ).status_code
            == 200
        )
    sold = client.get(f"/api/internal/receipt/{sale_id}", headers=auth(staff))
    assert sold.json()["total"] == 8
    assert sold.json()["discount"] == 50
    assert sold.json()["due"] == -42

    _, more = _imported_barcodes(client, seller, staff, ["Noch"])
    other = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]
    reused = client.post(
        f"/api/internal/receipt/{other}",
        json={"barcode": "GROSS"},
        headers=auth(staff),
    )
    assert reused.status_code == 409
    left = db.scalar(select(Item).where(Item.barcode == str(more[0])))
    assert left is not None and left.sold_at is None


def test_alphanumeric_voucher_can_be_removed_from_the_sale(client, db):
    _, seller = register_and_login(client, "gutschein-void@example.com")
    staff = _staff(client, db, "gutschein-kasse-void@example.com")
    admin = _admin(client, db, "admin-void@example.com")
    _, barcodes = _imported_barcodes(client, seller, staff, ["Hose"])
    assert (
        client.post(
            "/api/admin/vouchers",
            json={"code": "ab12", "value": 3},
            headers=auth(admin),
        ).status_code
        == 201
    )

    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]
    scanned = client.post(
        f"/api/internal/receipt/{sale_id}",
        json={"barcode": "AB12"},
        headers=auth(staff),
    )
    assert scanned.status_code == 200
    assert scanned.json()["discount"] == 3
    assert [row["code"] for row in scanned.json()["vouchers"]] == ["AB12"]

    removed = client.delete(
        f"/api/internal/receipt/{sale_id}/ab12", headers=auth(staff)
    )
    assert removed.status_code == 200
    assert removed.json()["discount"] == 0
    assert removed.json()["vouchers"] == []
    stored = db.scalar(select(Voucher).where(Voucher.code == "AB12"))
    assert stored is not None
    assert stored.redeemed_at is None
    assert stored.sale_id is None

    again = client.post(
        f"/api/internal/receipt/{sale_id}",
        json={"barcode": barcodes[0]},
        headers=auth(staff),
    )
    assert again.status_code == 200
    reused = client.post(
        f"/api/internal/receipt/{sale_id}",
        json={"barcode": "AB12"},
        headers=auth(staff),
    )
    assert reused.status_code == 200
    assert reused.json()["discount"] == 3


def test_unknown_or_bad_voucher_does_not_sell(client, db):
    _, seller = register_and_login(client, "gutschein3@example.com")
    staff = _staff(client, db, "gutschein-kasse3@example.com")
    _, barcodes = _imported_barcodes(client, seller, staff, ["Hose"])

    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]
    missing = client.post(
        f"/api/internal/receipt/{sale_id}",
        json={"barcode": "NEIN"},
        headers=auth(staff),
    )
    assert missing.status_code == 404
    stored = db.scalar(select(Item).where(Item.barcode == str(barcodes[0])))
    assert stored is not None and stored.sold_at is None

    assert (
        client.post(
            f"/api/internal/receipt/{sale_id}",
            json={"barcode": "a"},
            headers=auth(staff),
        ).status_code
        == 404
    )


def test_admin_can_create_a_voucher_without_a_code(client, db):
    admin = _admin(client, db, "admin-code@example.com")
    created = client.post("/api/admin/vouchers", json={"value": 4}, headers=auth(admin))
    assert created.status_code == 201
    assert is_valid_ean13(created.json()["code"])

    blank = client.post(
        "/api/admin/vouchers", json={"code": "  ", "value": 4}, headers=auth(admin)
    )
    assert blank.status_code == 201
    assert is_valid_ean13(blank.json()["code"])
    assert blank.json()["code"] != created.json()["code"]


def test_only_an_admin_can_create_a_voucher(client, db):
    _, seller = register_and_login(client, "gutschein4@example.com")
    staff = _staff(client, db, "gutschein-kasse4@example.com")
    admin = _admin(client, db, "admin4@example.com")
    payload = {"code": "CODE4", "value": 5}

    assert client.post("/api/admin/vouchers", json=payload).status_code == 401
    assert (
        client.post(
            "/api/admin/vouchers", json=payload, headers=auth(seller)
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/admin/vouchers", json=payload, headers=auth(staff)
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/admin/vouchers", json=payload, headers=auth(admin)
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/admin/vouchers", json=payload, headers=auth(admin)
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/admin/vouchers", json={"code": "x", "value": 0}, headers=auth(admin)
        ).status_code
        == 422
    )
