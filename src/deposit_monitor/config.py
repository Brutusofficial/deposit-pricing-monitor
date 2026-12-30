"""Settings. The API key comes from .env or the environment, never from code."""

from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # SecretStr prints as '**********', so the key cannot leak into a log by accident.
    evds_api_key: SecretStr = SecretStr("")

    # The model that writes the weekly note. "ollama" runs on this computer;
    # "api" is any service that speaks the OpenAI chat format.
    llm_provider: Literal["ollama", "api"] = "ollama"
    llm_model: str = "qwen3.5:9b"
    ollama_url: str = "http://localhost:11434"
    llm_api_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
