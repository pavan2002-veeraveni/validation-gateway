from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class ProviderOutput:
    candidate: dict[str, Any] | str
    provider_label: str
    is_fixture: bool = False


class ModelProvider(Protocol):
    label: str
    is_fixture: bool

    def generate_incident(self, prompt: str, *, attempt: int = 1) -> ProviderOutput:
        ...
