from sqlalchemy import select

from app.models import User
from app.routers.seller import print_secret
from tests.conftest import auth, register_and_login
from tests.test_items import add_item
from tests.test_lists import create_list


def test_print_link_opens_without_a_token(client):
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

    page = client.get(url)
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert nickname in page.text
    assert "Anna Huber" in page.text
    assert "0664 1234567" in page.text
    assert "Goldegg" in page.text
    assert "anna@example.com" in page.text
    assert "Hose" in page.text
    assert str(barcode) in page.text
    assert f'data-barcode="{barcode}"' in page.text
    assert "<svg" in page.text
    assert '<tr class="deleted">' in page.text
    assert "Geloescht" in page.text
    assert f'data-barcode="{gone}"' not in page.text
    assert client.get(f"/api/list/{list_id}/print/nein").status_code == 403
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
