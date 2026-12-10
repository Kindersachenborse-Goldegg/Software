from sqlalchemy import func, select

from app.models import AuditEvent
from tests.conftest import auth, register_and_login
from tests.test_sales import _imported_barcodes, _staff
from tests.test_vouchers import _admin


def test_audit_records_import_sale_and_voucher(client, db):
    _, seller = register_and_login(client, "audit-seller@example.com")
    staff = _staff(client, db, "audit-kasse@example.com")
    admin = _admin(client, db, "audit-admin@example.com")
    _, barcodes = _imported_barcodes(client, seller, staff, ["Hose"])
    assert (
        client.post(
            "/api/admin/vouchers",
            json={"code": "AUDIT1", "value": 2},
            headers=auth(admin),
        ).status_code
        == 201
    )
    sale_id = client.post("/api/internal/sale/create", headers=auth(staff)).json()["id"]
    assert (
        client.post(
            f"/api/internal/sale/{sale_id}/sell",
            json={"barcode": barcodes[0]},
            headers=auth(staff),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/internal/sale/{sale_id}/sell",
            json={"barcode": "AUDIT1"},
            headers=auth(staff),
        ).status_code
        == 200
    )

    denied = client.get("/api/admin/audit", headers=auth(staff))
    assert denied.status_code == 403
    assert client.get("/api/admin/audit", headers=auth(seller)).status_code == 403
    assert client.get("/api/admin/audit").status_code == 401

    log = client.get("/api/admin/audit", headers=auth(admin))
    assert log.status_code == 200
    actions = [row["action"] for row in log.json()]
    assert actions[:3] == ["voucher", "sale", "import"]
    assert log.json()[2]["detail"].startswith("Barcode ")
    assert log.json()[2]["actorNickname"]
    assert db.scalar(select(func.count()).select_from(AuditEvent)) >= 3

    imports = db.scalar(select(func.count()).where(AuditEvent.action == "import"))
    again = client.post(
        "/api/internal/import", json={"barcode": barcodes[0]}, headers=auth(staff)
    )
    assert again.status_code == 306
    assert (
        db.scalar(select(func.count()).where(AuditEvent.action == "import")) == imports
    )
