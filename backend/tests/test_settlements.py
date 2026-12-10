from tests.conftest import auth, register_and_login
from tests.test_items import add_item
from tests.test_lists import create_list
from tests.test_sales import _staff
from tests.test_vouchers import _admin


def test_settlement_pays_sellers_the_full_item_price(client, db):
    anna_name, anna = register_and_login(client, "bill-a@example.com")
    bert_name, bert = register_and_login(client, "bill-b@example.com")
    idle_name, _idle = register_and_login(client, "bill-c@example.com")
    staff = _staff(client, db, "bill-kasse@example.com")
    admin = _admin(client, db, "bill-admin@example.com")
    anna_list = create_list(client, anna)[0]["id"]
    bert_list = create_list(client, bert)[0]["id"]
    hose = add_item(client, anna, anna_list, name="Hose", price=10, size="")["items"][
        -1
    ]["barcode"]
    shirt = add_item(client, bert, bert_list, name="Shirt", price=5, size="")["items"][
        -1
    ]["barcode"]
    for barcode in (hose, shirt):
        assert (
            client.post(
                "/api/internal/import", json={"barcode": barcode}, headers=auth(staff)
            ).status_code
            == 200
        )
    assert (
        client.post(
            "/api/admin/vouchers",
            json={"code": "BILL3", "value": 3},
            headers=auth(admin),
        ).status_code
        == 201
    )
    sale_id = client.post("/api/internal/sale/create", headers=auth(staff)).json()["id"]
    for barcode in (hose, shirt, "BILL3"):
        assert (
            client.post(
                f"/api/internal/sale/{sale_id}/sell",
                json={"barcode": barcode},
                headers=auth(staff),
            ).status_code
            == 200
        )

    assert client.get("/api/admin/settlements", headers=auth(staff)).status_code == 403
    assert client.get("/api/admin/settlements").status_code == 401

    overview = client.get("/api/admin/settlements", headers=auth(admin))
    assert overview.status_code == 200
    by_name = {row["nickname"]: row for row in overview.json()}
    assert by_name[anna_name]["soldCount"] == 1
    assert by_name[anna_name]["soldTotal"] == 10
    assert by_name[anna_name]["owed"] == 10
    assert by_name[bert_name]["soldTotal"] == 5
    assert by_name[bert_name]["owed"] == 5
    assert by_name[idle_name]["soldCount"] == 0
    assert by_name[idle_name]["owed"] == 0
