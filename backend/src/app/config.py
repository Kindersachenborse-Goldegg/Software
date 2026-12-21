from functools import lru_cache

from pydantic import Field, PositiveInt, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Values that were committed to the public ansible inventory. Anyone can mint
# HS256 access tokens with them, so refuse to boot rather than stay forgeable.
PUBLISHED_PLACEHOLDER_SECRETS = frozenset(
    {
        "this-is-a-test-secret-key-and-again-this-is-a-test-secret-key",
    }
)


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

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("secret_key")
    @classmethod
    def reject_published_placeholder(cls, value: str) -> str:
        if value in PUBLISHED_PLACEHOLDER_SECRETS:
            raise ValueError(
                "SECRET_KEY matches a value published in the public ansible "
                "inventory; generate a unique key (openssl rand -base64 48)"
            )
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
