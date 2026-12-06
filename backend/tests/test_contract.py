from sqlalchemy import select

from app.models import User
from tests.conftest import auth, register_and_login, register_payload
from tests.test_items import add_item
from tests.test_lists import create_list


def test_register_body_and_profile_fields(client):
    payload = register_payload()
    payload["password2"] = payload["password"]
    created = client.post("/api/register", json=payload)
    assert created.status_code == 201
    assert set(created.json()) == {"nickname"}

    token = client.post(
        "/api/login",
        json={"username": payload["email"], "password": payload["password"]},
    ).json()["token"]
    me = client.get("/api/me", headers=auth(token)).json()
    assert set(me) >= {
        "id",
        "email",
        "nickname",
        "firstname",
        "lastname",
        "phone",
        "city",
        "role",
        "tnc_accepted_at",
    }
    assert "tncAcceptedAt" not in me
    assert me["role"] == "seller"


def test_empty_size_is_a_string_on_a_list_and_on_import(client, db):
    _, seller = register_and_login(client, "shape-seller@example.com")
    list_id = create_list(client, seller)[0]["id"]
    listed = add_item(client, seller, list_id, name="Hose", price=8, size="")
    assert listed["items"][-1]["size"] == ""
    assert set(listed["items"][-1]) == {
        "name",
        "size",
        "price",
        "deleted",
        "imported",
        "sold",
        "barcode",
        "positionInList",
    }

    nickname, token = register_and_login(client, "shape-staff@example.com")
    user = db.scalar(select(User).where(User.username == nickname))
    assert user is not None
    user.role = "internal"
    db.commit()
    barcode = listed["items"][-1]["barcode"]
    imported = client.post(
        "/api/internal/import", json={"barcode": barcode}, headers=auth(token)
    )
    assert imported.status_code == 200
    body = imported.json()
    assert body["size"] == ""
    assert set(body["list"]["user"]) >= {
        "id",
        "email",
        "nickname",
        "firstname",
        "lastname",
        "phone",
        "city",
        "role",
        "tnc_accepted_at",
    }
    assert "tncAcceptedAt" not in body["list"]["user"]
