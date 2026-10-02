from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # env_ignore_empty: пустые переменные (`FOO=`) трактуются как незаданные
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    database_url: str = Field(..., alias="DATABASE_URL")
    jwt_secret: str = Field(..., alias="JWT_SECRET")
    jwt_issuer: str = "clerkai-auth"
    service_token: str = Field(..., alias="SERVICE_TOKEN")
    log_level: str = Field("INFO", alias="LOG_LEVEL")
    notification_service_url: str = Field("http://notification-service:8004", alias="NOTIFICATION_SERVICE_URL")

    # DaData (опционально). Для findById/party достаточно API-ключа;
    # секрет нужен только для API стандартизации и здесь не используется.
    dadata_api_key: str | None = Field(None, alias="DADATA_API_KEY")
    dadata_secret: str | None = Field(None, alias="DADATA_SECRET")

    @field_validator("jwt_secret")
    @classmethod
    def _secret_len(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("JWT_SECRET должен быть не короче 32 символов")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
