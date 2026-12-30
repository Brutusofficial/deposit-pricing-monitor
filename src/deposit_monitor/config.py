"""Settings. The API key comes from .env or the environment, never from code."""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # SecretStr prints as '**********', so the key cannot leak into a log by accident.
    evds_api_key: SecretStr = SecretStr("")
