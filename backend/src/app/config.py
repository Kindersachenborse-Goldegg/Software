from functools import lru_cache

from pydantic import Field, PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str

    max_users: PositiveInt
    max_lists_per_seller: PositiveInt
    max_items_per_list: PositiveInt
    nickname_words: list[str] = [
        "Apfel", "Birne", "Kirsche", "Traube", "Pflaume", "Banane", "Zitrone", "Melone",
        "Erdbeere", "Himbeere", "Igel", "Fuchs", "Dachs", "Eule", "Biber", "Hase",
        "Reh", "Otter", "Spatz", "Marder",
    ]  # fmt: skip

    secret_key: str = Field(min_length=32)
    access_token_expire_minutes: PositiveInt
    password_reset_expire_minutes: PositiveInt = 120
    email_verify_expire_minutes: PositiveInt = 1440
    public_app_url: str

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None

    acme_secret: str | None = None

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
