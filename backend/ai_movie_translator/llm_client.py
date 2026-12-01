"""Shared client for OpenAI-compatible chat completions."""

from collections.abc import Mapping
from typing import Literal

import httpx2
from pydantic import BaseModel, Field, ValidationError

LLMProvider = Literal["lm_studio", "openai", "openrouter"]
_PROVIDERS: dict[LLMProvider, tuple[str, str]] = {
    "lm_studio": ("LM Studio", "http://127.0.0.1:1234/v1"),
    "openai": ("OpenAI", "https://api.openai.com/v1"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1"),
}


class LLMRequestError(RuntimeError):
    """The provider could not be reached or returned an unsuccessful HTTP status."""


class LLMResponseError(RuntimeError):
    """The provider returned an unusable completion."""


class _CompletionMessage(BaseModel):
    content: str | None


class _CompletionChoice(BaseModel):
    finish_reason: str
    message: _CompletionMessage


class _Completion(BaseModel):
    choices: list[_CompletionChoice] = Field(min_length=1)


class ChatCompletionsClient:
    """Request structured completions with a caller-owned async HTTP client."""

    def __init__(
        self,
        http_client: httpx2.AsyncClient,
        *,
        model: str,
        provider: LLMProvider = "lm_studio",
        base_url: str | None = None,
        api_key: str | None = None,
    ) -> None:
        provider_name, default_url = _PROVIDERS[provider]
        if provider != "lm_studio" and (api_key is None or not api_key.strip()):
            raise ValueError(f"{provider_name} requires an API key.")

        self._http_client = http_client
        self._model = model
        self._provider = provider
        self._provider_name = provider_name
        url = default_url if base_url is None else base_url
        self._url = f"{url.rstrip('/')}/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key is not None else None

    async def complete(self, *, system: str, prompt: str, schema: Mapping[str, object]) -> str:
        """Return the assistant's JSON text for the caller to validate against its schema."""
        payload: dict[str, object] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "subtitle_simplification",
                    "strict": True,
                    "schema": dict(schema),
                },
            },
        }
        if self._provider == "lm_studio":
            payload["temperature"] = 0.2
        elif self._provider == "openrouter":
            # Restrict routing to endpoints that support the requested JSON schema.
            payload["provider"] = {"require_parameters": True}

        name = self._provider_name
        try:
            response = await self._http_client.post(
                self._url,
                headers=self._headers,
                json=payload,
            )
        except httpx2.TimeoutException:
            raise LLMRequestError(
                f"{name} timed out. Check model availability and the configured timeout."
            ) from None
        except (httpx2.RequestError, httpx2.InvalidURL):
            raise LLMRequestError(
                f"Could not reach {name}. Check the base URL and network connection."
            ) from None

        if not response.is_success:
            code = response.status_code
            hint = {
                400: "Check the model identifier and its structured-output support.",
                401: f"Check the {name} API key.",
                403: f"Check the {name} API key and permissions.",
                404: "Check the base URL and model identifier.",
                422: "Check the model's structured-output support and the JSON schema.",
            }.get(code, "Check the server and model status.")
            raise LLMRequestError(f"{name} returned HTTP {code}. {hint}")

        try:
            choice = _Completion.model_validate_json(response.content).choices[0]
        except ValidationError:
            raise LLMResponseError(
                f"{name} returned an invalid chat completion response."
            ) from None

        if choice.finish_reason == "length":
            raise LLMResponseError(
                f"{name} truncated the response. Try a smaller transcript chunk."
            )
        if choice.finish_reason != "stop":
            raise LLMResponseError(f"{name} did not finish generating a text completion.")

        content = choice.message.content
        if not content or not content.strip():
            raise LLMResponseError(f"{name} returned an empty completion.")
        return content
