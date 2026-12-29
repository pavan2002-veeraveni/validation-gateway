from __future__ import annotations

import time
from typing import Any

from app.providers.base import ProviderOutput
from app.validation.guardrails import TransientProviderError


class LocalFixtureProvider:
    """Deterministic local development/test fixture provider.

    Explicitly labeled as a fixture (is_fixture=True) and never represented as a real model call.
    """

    label: str = "local_dev_fixture_provider"
    is_fixture: bool = True

    def __init__(
        self,
        *,
        fail_first_n_transient: int = 0,
        sleep_seconds: float = 0.0,
        responses: list[dict[str, Any] | str] | None = None,
    ) -> None:
        self.fail_first_n_transient = fail_first_n_transient
        self.sleep_seconds = sleep_seconds
        self._call_count = 0
        self._responses = responses or [
            {
                "id": "INC-FIXTURE-001",
                "title": "Database connection pool saturation",
                "description": "Read replica pool hit 95 percent utilization during batch sync.",
                "severity": 3,
                "status": "investigating",
                "reporter_email": "oncall@acme.example",
                "assignee_id": "usr-101",
            }
        ]

    def generate_incident(self, prompt: str, *, attempt: int = 1) -> ProviderOutput:
        self._call_count += 1
        if self.sleep_seconds > 0:
            time.sleep(self.sleep_seconds)
        if attempt <= self.fail_first_n_transient:
            raise TransientProviderError(
                f"Simulated transient 503 error on attempt {attempt}"
            )
        idx = min(self._call_count - 1, len(self._responses) - 1)
        return ProviderOutput(
            candidate=self._responses[idx],
            provider_label=self.label,
            is_fixture=True,
        )
