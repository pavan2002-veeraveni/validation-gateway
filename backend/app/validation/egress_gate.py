from __future__ import annotations

from typing import Any

from app.validation.safety_filter import safety_no_pii_egress, safety_no_secrets
from app.validation.types import CheckResult


class EgressBlockedError(RuntimeError):
    """Raised if any caller attempts to send unvalidated or unsafe data across an egress boundary."""


def egress_policy_gate(payload: dict[str, Any]) -> CheckResult:
    """Stage 4: Final egress policy check before payload may leave the gateway."""
    ok_secret, reason_secret = safety_no_secrets(payload)
    if not ok_secret:
        return False, f"Egress policy denied: {reason_secret}"
    ok_pii, reason_pii = safety_no_pii_egress(payload)
    if not ok_pii:
        return False, f"Egress policy denied: {reason_pii}"
    status = str(payload.get("status", "")).strip().lower()
    if status == "closed" and payload.get("severity", 0) == 5:
        return False, "Egress policy denied: severity-5 incident cannot be auto-egressed as closed"
    return True, ""


class EgressServiceBoundary:
    """Explicit service boundary enforcing that only validated, safety-cleared payloads can egress."""

    def __init__(self) -> None:
        self.dispatched_records: list[dict[str, Any]] = []

    def dispatch(self, *, validated: bool, egress_allowed: bool, payload: dict[str, Any] | None) -> dict[str, Any]:
        if not validated or not egress_allowed or payload is None:
            raise EgressBlockedError("Blocked attempt to egress unvalidated or safety-rejected output")
        # Defense-in-depth re-check at the boundary
        ok, reason = egress_policy_gate(payload)
        if not ok:
            raise EgressBlockedError(reason)
        receipt = {
            "egress_status": "cleared_local_boundary",
            "incident_id": payload["id"],
            "note": "No external destination configured; validated at service boundary.",
        }
        self.dispatched_records.append(receipt)
        return receipt
