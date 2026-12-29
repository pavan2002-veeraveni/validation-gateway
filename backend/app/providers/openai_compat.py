from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from app.providers.base import ProviderOutput
from app.structured.schemas import StrictIncidentReport, build_response_format
from app.validation.guardrails import TransientProviderError


class OpenAICompatProvider:
    """HTTP adapter for OpenAI-compatible chat completions using strict json_schema outputs.

    Reads credentials strictly from the passed Settings (loaded from environment variables).
    """

    is_fixture: bool = False

    def __init__(
        self,
        *,
        api_base: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 5.0,
        response_format: dict[str, Any] | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("PROVIDER_API_KEY environment variable is required for openai_compat mode")
        self.api_base = api_base.rstrip("/")
        self._api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.response_format = response_format or build_response_format(
            StrictIncidentReport, strict=True
        )
        self.label = f"openai_compat:{model}"

    def build_request_body(
        self,
        messages: list[dict[str, str]],
        response_format: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build the OpenAI-compatible chat completion payload with strict json_schema."""
        return {
            "model": self.model,
            "temperature": 0,
            "response_format": response_format or self.response_format,
            "messages": messages,
        }

    def call(
        self,
        messages: list[dict[str, str]],
        response_format: dict[str, Any],
        *,
        attempt: int = 1,
    ) -> str:
        url = f"{self.api_base}/chat/completions"
        body = json.dumps(self.build_request_body(messages, response_format)).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
                content: str = raw["choices"][0]["message"]["content"]
                return content
        except urllib.error.HTTPError as exc:
            if exc.code in {429, 500, 502, 503, 504}:
                raise TransientProviderError(f"Transient provider HTTP {exc.code}") from exc
            raise RuntimeError(f"Non-retryable provider HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise TransientProviderError("Transient network error calling provider") from exc

    def generate_incident(self, prompt: str, *, attempt: int = 1) -> ProviderOutput:
        messages = [
            {
                "role": "system",
                "content": (
                    "Return a strictly typed JSON object for an incident report matching the schema. "
                    "Use integer 1-5 for severity (never a string or boolean)."
                ),
            },
            {"role": "user", "content": prompt},
        ]
        content = self.call(messages, self.response_format, attempt=attempt)
        return ProviderOutput(candidate=content, provider_label=self.label, is_fixture=False)
