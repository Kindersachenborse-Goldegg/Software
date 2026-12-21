import pytest
from pydantic import ValidationError

from app.config import PUBLISHED_PLACEHOLDER_SECRETS, Settings

_SETTINGS = {
    "database_url": "postgresql+psycopg://ksb:ksb@localhost:5432/ksb",
    "max_users": 10,
    "max_lists_per_seller": 1,
    "max_items_per_list": 10,
    "access_token_expire_minutes": 60,
    "public_app_url": "https://ksb.example",
}


def test_settings_rejects_published_placeholder_secret():
    published = next(iter(PUBLISHED_PLACEHOLDER_SECRETS))
    with pytest.raises(ValidationError, match="published"):
        Settings(**_SETTINGS, secret_key=published)


def test_settings_accepts_a_unique_secret():
    Settings(**_SETTINGS, secret_key="a-unique-locally-generated-secret-key-ok")
