"""Talking to a language model. Two kinds: Ollama on this computer, or a hosted API."""

from typing import Protocol

import httpx2

from deposit_monitor.config import Settings

TIMEOUT_SECONDS = 240
# A note needs about 400 tokens. Without a limit the model sometimes never stops writing.
MAX_TOKENS = 1200


class ModelError(Exception):
    pass


class ModelTimeout(ModelError):
    """This one answer took too long. Trying again makes sense."""


class Model(Protocol):
    name: str

    def ask(self, messages: list[dict], schema: dict, attempt: int) -> str:
        """Return the raw text of the answer. The caller checks everything about it."""
        ...


def _post(url: str, body: dict, headers: dict | None = None) -> dict:
    try:
        response = httpx2.post(url, json=body, headers=headers, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        return response.json()
    except httpx2.ConnectError as error:
        raise ModelError(f"Could not reach the model at {url}. Is it running?") from error
    except httpx2.HTTPStatusError as error:
        text = error.response.text[:300]
        raise ModelError(f"The model answered HTTP {error.response.status_code}: {text}") from error
    except httpx2.TimeoutException as error:
        raise ModelTimeout(f"No answer from the model in {TIMEOUT_SECONDS} seconds.") from error
    except (httpx2.HTTPError, ValueError) as error:
        raise ModelError(f"Request to the model failed: {error}") from error


class OllamaModel:
    def __init__(self, name: str, url: str):
        self.name, self._url = name, url.rstrip("/")

    def ask(self, messages: list[dict], schema: dict, attempt: int) -> str:
        body = {
            "model": self.name,
            "messages": messages,
            "stream": False,
            "format": schema,
            # Thinking is slow and this task is mostly copying. Older Ollama versions ignored
            # `format` for Qwen 3.5 in this mode, so we validate the answer in every case.
            "think": False,
            "options": {
                # A fixed seed makes runs repeatable. Later attempts are allowed to vary more,
                # because at a low temperature the model repeats the sentence we refused.
                "seed": attempt,
                "temperature": 0.2 * attempt,
                "num_ctx": 8192,
                "num_predict": MAX_TOKENS,
            },
        }
        answer = _post(f"{self._url}/api/chat", body)
        return answer.get("message", {}).get("content", "")


class ApiModel:
    """Any service with an OpenAI-compatible chat endpoint."""

    def __init__(self, name: str, url: str, key: str):
        if not (name and url and key):
            raise ModelError("Set LLM_MODEL, LLM_API_URL and LLM_API_KEY in .env.")
        self.name, self._url, self._key = name, url.rstrip("/"), key

    def ask(self, messages: list[dict], schema: dict, attempt: int) -> str:
        body = {
            "model": self.name,
            "messages": messages,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "note", "strict": True, "schema": schema},
            },
        }
        headers = {"Authorization": f"Bearer {self._key}"}
        answer = _post(f"{self._url}/chat/completions", body, headers)
        try:
            return answer["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as error:
            raise ModelError("The model's answer has an unexpected format.") from error


def from_settings(settings: Settings) -> Model:
    if settings.llm_provider == "api":
        key = settings.llm_api_key.get_secret_value()
        return ApiModel(settings.llm_model, settings.llm_api_url, key)
    return OllamaModel(settings.llm_model, settings.ollama_url)
