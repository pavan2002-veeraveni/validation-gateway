from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict

# Stable tuple contract required by Topic 10: (ok, safe_reason)
CheckResult = tuple[bool, str]
ValidatorFn = Callable[[Any], CheckResult]

ValidatorStatus = Literal["pass", "fail", "skipped"]


class IncidentReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    description: str
    severity: int
    status: str
    reporter_email: str
    assignee_id: str | None = None


@dataclass(frozen=True)
class ValidatorSpec:
    rule_id: str
    stage: str
    fn: ValidatorFn


@dataclass(frozen=True)
class ValidatorOutcome:
    rule_id: str
    stage: str
    status: ValidatorStatus
    ok: bool
    safe_reason: str
    duration_ms: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "stage": self.stage,
            "status": self.status,
            "ok": self.ok,
            "safe_reason": self.safe_reason,
            "duration_ms": round(self.duration_ms, 3),
        }


@dataclass
class ChainResult:
    passed: bool
    egress_allowed: bool
    failing_rule_id: str | None = None
    safe_reason: str = ""
    error_category: str | None = None
    validated_payload: dict[str, Any] | None = None
    outcomes: list[ValidatorOutcome] = field(default_factory=list)
    total_duration_ms: float = 0.0
