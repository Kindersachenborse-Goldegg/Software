from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload

from app.models import List, Sale, SaleItem, User
from app.printing import render_print_html, render_receipt_html
from app.routers.internal import receipt_print_secret
from app.routers.seller import print_secret
from tests.conftest import auth, register_and_login
from tests.test_items import add_item
from tests.test_lists import create_list
from tests.test_sales import _imported_barcodes, _staff
from tests.test_vouchers import _admin


def test_print_link_opens_without_a_token(client, db):
    nickname, token = register_and_login(client)
    headers = auth(token)
    list_id = create_list(client, token)[0]["id"]
    barcode = add_item(client, token, list_id)["items"][0]["barcode"]
    gone = add_item(client, token, list_id, name="Geloescht", price=4, size="")[
        "items"
    ][-1]["barcode"]
    assert (
        client.post(
            f"/api/item/{gone}", json={"deleted": True}, headers=headers
        ).status_code
        == 200
    )

    link = client.post(f"/api/list/{list_id}/print", headers=headers)
    assert link.status_code == 200
    url = link.json()["unauthenticatedUrl"]
    assert url == f"/api/list/{list_id}/print/{print_secret(list_id)}"

    pdf = client.get(url)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"].startswith("inline")
    assert pdf.content.startswith(b"%PDF")

    row = db.scalar(
        select(List)
        .where(List.id == list_id)
        .options(selectinload(List.items), joinedload(List.user))
    )
    assert row is not None
    html = render_print_html(row)
    assert nickname in html
    assert "Anna Huber" in html
    assert "0664 1234567" in html
    assert "Goldegg" in html
    assert "anna@example.com" in html
    assert "Hose" in html
    assert str(barcode) in html
    assert f'data-barcode="{barcode}"' in html
    assert "<svg" in html
    assert '<tr class="deleted">' in html
    assert "Geloescht" in html
    assert f'data-barcode="{gone}"' not in html

    assert client.get(f"/api/list/{list_id}/print/nein").status_code == 403
    assert client.get(f"/api/list/{list_id}/print/{'ä' * 64}").status_code == 403
    assert client.get(f"/api/list/{list_id}/print/{'ä' * 32}").status_code == 403
    assert client.get("/api/list/999999/print/" + ("ab" * 32)).status_code == 404


def test_print_link_is_only_for_the_owner(client):
    _, owner = register_and_login(client)
    list_id = create_list(client, owner)[0]["id"]
    _, other = register_and_login(client, "bert@example.com")

    assert client.post(f"/api/list/{list_id}/print").status_code == 401
    assert (
        client.post(f"/api/list/{list_id}/print", headers=auth(other)).status_code
        == 403
    )
    assert client.post("/api/list/999999/print", headers=auth(owner)).status_code == 404


def test_internal_user_cannot_print(client, db):
    nickname, token = register_and_login(client)
    user = db.scalar(select(User).where(User.username == nickname))
    assert user is not None
    user.role = "internal"
    db.commit()

    assert client.post("/api/list/1/print", headers=auth(token)).status_code == 403


def test_receipt_print_link_opens_without_a_token(client, db):
    _, seller = register_and_login(client, "receipt-seller@example.com")
    staff = _staff(client, db, "receipt-kasse@example.com")
    admin = _admin(client, db, "receipt-admin@example.com")
    list_id = create_list(client, seller)[0]["id"]
    first = add_item(client, seller, list_id, name="Hose", price=10, size="104")
    second = add_item(client, seller, list_id, name="Shirt", price=5, size="")
    barcodes = [first["items"][0]["barcode"], second["items"][-1]["barcode"]]
    for barcode in barcodes:
        assert (
            client.post(
                "/api/internal/import", json={"barcode": barcode}, headers=auth(staff)
            ).status_code
            == 200
        )

    assert (
        client.post(
            "/api/admin/vouchers",
            json={"code": "GUT1", "value": 3},
            headers=auth(admin),
        ).status_code
        == 201
    )

    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]
    for barcode in (*barcodes, "GUT1"):
        assert (
            client.post(
                f"/api/internal/receipt/{sale_id}",
                json={"barcode": barcode},
                headers=auth(staff),
            ).status_code
            == 200
        )
    assert (
        client.patch(
            f"/api/internal/receipt/{sale_id}",
            json={"note": "Barzahlung"},
            headers=auth(staff),
        ).status_code
        == 200
    )

    link = client.post(f"/api/internal/receipt/{sale_id}/print", headers=auth(staff))
    assert link.status_code == 200
    url = link.json()["unauthenticatedUrl"]
    assert url == f"/api/internal/receipt/{sale_id}/print/{receipt_print_secret(sale_id)}"
    assert receipt_print_secret(sale_id) != print_secret(sale_id)

    pdf = client.get(url)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"].startswith("inline")
    assert pdf.content.startswith(b"%PDF")

    sale = db.scalar(
        select(Sale)
        .where(Sale.id == sale_id)
        .options(
            selectinload(Sale.items).joinedload(SaleItem.item),
            selectinload(Sale.vouchers),
        )
    )
    assert sale is not None
    html = render_receipt_html(sale)
    assert f"Rechnung #{sale_id}" in html
    assert "Datum:" in html
    assert "Barzahlung" in html
    assert "Hose" in html
    assert "104" in html
    assert "10.00" in html
    assert "Shirt" in html
    assert "5.00" in html
    assert "Zwischensumme" in html
    assert "15.00" in html
    assert "Gutschein GUT1" in html
    assert "-3.00" in html
    assert "12.00" in html

    assert (
        client.get(f"/api/internal/receipt/{sale_id}/print/nein").status_code == 403
    )
    assert (
        client.get(
            f"/api/internal/receipt/{sale_id}/print/{print_secret(sale_id)}"
        ).status_code
        == 403
    )
    assert (
        client.get("/api/internal/receipt/999999/print/" + ("ab" * 32)).status_code
        == 404
    )


def test_receipt_print_without_voucher(client, db):
    _, seller = register_and_login(client, "receipt-plain@example.com")
    staff = _staff(client, db, "receipt-plain-kasse@example.com")
    _, barcodes = _imported_barcodes(client, seller, staff, ["Jacke"])

    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]
    assert (
        client.post(
            f"/api/internal/receipt/{sale_id}",
            json={"barcode": barcodes[0]},
            headers=auth(staff),
        ).status_code
        == 200
    )

    url = client.post(
        f"/api/internal/receipt/{sale_id}/print", headers=auth(staff)
    ).json()["unauthenticatedUrl"]
    pdf = client.get(url)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"].startswith("inline")
    assert pdf.content.startswith(b"%PDF")

    sale = db.scalar(
        select(Sale)
        .where(Sale.id == sale_id)
        .options(
            selectinload(Sale.items).joinedload(SaleItem.item),
            selectinload(Sale.vouchers),
        )
    )
    assert sale is not None
    html = render_receipt_html(sale)
    assert "Jacke" in html
    assert "8.00" in html
    assert "Gutschein" not in html
    assert "Zwischensumme" not in html


def test_receipt_print_link_requires_internal_role(client, db):
    _, seller = register_and_login(client, "receipt-role-seller@example.com")
    staff = _staff(client, db, "receipt-role-kasse@example.com")
    admin = _admin(client, db, "receipt-role-admin@example.com")
    sale_id = client.post("/api/internal/receipt", headers=auth(staff)).json()["id"]

    assert client.post(f"/api/internal/receipt/{sale_id}/print").status_code == 401
    assert (
        client.post(
            f"/api/internal/receipt/{sale_id}/print", headers=auth(seller)
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/internal/receipt/{sale_id}/print", headers=auth(admin)
        ).status_code
        == 403
    )
    assert (
        client.post("/api/internal/receipt/999999/print", headers=auth(staff)).status_code
        == 404
    )
