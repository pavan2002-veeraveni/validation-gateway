from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol

from app.config import Settings, get_settings
from app.logging_utils import emit_trace_event
from app.providers.base import ModelProvider
from app.validation.chain import ValidationChain
from app.validation.egress_gate import EgressServiceBoundary
from app.validation.guardrails import (
    BudgetExceededError,
    GuardrailError,
    StepLimiter,
    check_input_budget,
    execute_with_retry,
)
from app.validation.quarantine_fs import write_quarantine_file
from app.validation.safety_filter import redact_value


class GatewayRepository(Protocol):
    def save_run(self, run_data: dict[str, Any]) -> None: ...
    def save_quarantine(self, record: dict[str, Any]) -> None: ...
    def save_traces(self, traces: list[dict[str, Any]]) -> None: ...
    def get_run(self, run_id: str) -> dict[str, Any] | None: ...
    def list_quarantine(
        self, limit: int = 50, offset: int = 0, failing_rule_id: str | None = None
    ) -> list[dict[str, Any]]: ...
    def get_quarantine(self, quarantine_id: str) -> dict[str, Any] | None: ...
    def save_metric_snapshot(self, snapshot: dict[str, Any]) -> None: ...
    def get_latest_metric_snapshot(self) -> dict[str, Any] | None: ...
    def list_all_runs(self) -> list[dict[str, Any]]: ...


class InMemoryGatewayRepository:
    """Lightweight repository for CLI scripts and pure unit tests (no DB driver required)."""

    def __init__(self) -> None:
        self.runs: dict[str, dict[str, Any]] = {}
        self.quarantine: dict[str, dict[str, Any]] = {}
        self.traces: list[dict[str, Any]] = []
        self.snapshots: list[dict[str, Any]] = []

    def save_run(self, run_data: dict[str, Any]) -> None:
        self.runs[run_data["run_id"]] = run_data

    def save_quarantine(self, record: dict[str, Any]) -> None:
        self.quarantine[record["quarantine_id"]] = record

    def save_traces(self, traces: list[dict[str, Any]]) -> None:
        self.traces.extend(traces)

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        run = self.runs.get(run_id)
        if not run:
            return None
        run_traces = [t for t in self.traces if t.get("run_id") == run_id]
        return {**run, "traces": run_traces}

    def list_quarantine(
        self, limit: int = 50, offset: int = 0, failing_rule_id: str | None = None
    ) -> list[dict[str, Any]]:
        items = list(reversed(list(self.quarantine.values())))
        if failing_rule_id:
            items = [i for i in items if i.get("failing_rule_id") == failing_rule_id]
        return items[offset : offset + limit]

    def get_quarantine(self, quarantine_id: str) -> dict[str, Any] | None:
        return self.quarantine.get(quarantine_id)

    def save_metric_snapshot(self, snapshot: dict[str, Any]) -> None:
        self.snapshots.append(snapshot)

    def get_latest_metric_snapshot(self) -> dict[str, Any] | None:
        return self.snapshots[-1] if self.snapshots else None

    def list_all_runs(self) -> list[dict[str, Any]]:
        return list(self.runs.values())


@dataclass
class GatewayDecision:
    run_id: str
    correlation_id: str
    status: str  # "accepted" | "rejected" | "infrastructure_error"
    source_mode: str  # "user_supplied_candidate" | "provider_generated" | "local_dev_fixture"
    timestamp: str
    egress_allowed: bool
    validated_output: dict[str, Any] | None = None
    egress_receipt: dict[str, Any] | None = None
    failing_rule_id: str | None = None
    safe_reason: str = ""
    error_category: str | None = None
    quarantine_id: str | None = None
    outcomes: list[dict[str, Any]] = field(default_factory=list)
    traces: list[dict[str, Any]] = field(default_factory=list)
    total_duration_ms: float = 0.0

    def to_api_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "correlation_id": self.correlation_id,
            "status": self.status,
            "source_mode": self.source_mode,
            "timestamp": self.timestamp,
            "egress_allowed": self.egress_allowed,
            "validated_output": self.validated_output if self.status == "accepted" else None,
            "egress_receipt": self.egress_receipt if self.status == "accepted" else None,
            "failing_rule_id": self.failing_rule_id,
            "safe_reason": self.safe_reason,
            "error_category": self.error_category,
            "quarantine_id": self.quarantine_id,
            "outcomes": self.outcomes,
            "total_duration_ms": round(self.total_duration_ms, 3),
        }


class ValidationGatewayService:
    """Orchestrates budget guard -> optional provider -> ordered validator chain -> egress/quarantine."""

    def __init__(
        self,
        *,
        repository: GatewayRepository | None = None,
        settings: Settings | None = None,
        chain: ValidationChain | None = None,
        egress_boundary: EgressServiceBoundary | None = None,
        write_quarantine_files: bool = True,
    ) -> None:
        self.repo = repository or InMemoryGatewayRepository()
        self.settings = settings or get_settings()
        self.chain = chain or ValidationChain()
        self.egress = egress_boundary or EgressServiceBoundary()
        self.write_quarantine_files = write_quarantine_files

    def process(
        self,
        *,
        candidate: Any = None,
        prompt: str | None = None,
        provider: ModelProvider | None = None,
        correlation_id: str | None = None,
        sleep_fn: Any = time.sleep,
    ) -> GatewayDecision:
        t_start = time.perf_counter()
        run_id = f"run-{uuid.uuid4().hex[:12]}"
        corr_id = correlation_id or f"corr-{uuid.uuid4().hex[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        traces: list[dict[str, Any]] = []
        stepper = StepLimiter(max_steps=self.settings.max_workflow_steps)

        source_mode = "user_supplied_candidate"
        if provider is not None:
            source_mode = "local_dev_fixture" if provider.is_fixture else "provider_generated"

        # 1. Budget gate
        stepper.next_step("budget_gate")
        t_budget = time.perf_counter()
        budget_input = prompt if (provider is not None and prompt is not None) else candidate
        budget = check_input_budget(
            budget_input,
            max_bytes=self.settings.max_input_bytes,
            max_estimated_tokens=self.settings.max_estimated_tokens,
        )
        budget_ms = (time.perf_counter() - t_budget) * 1000.0
        traces.append(
            emit_trace_event(
                correlation_id=corr_id,
                run_id=run_id,
                stage="budget_gate",
                outcome="pass" if budget.ok else "rejected",
                duration_ms=budget_ms,
                error_category=None if budget.ok else BudgetExceededError.error_category,
                details={
                    "byte_length": budget.byte_length,
                    "estimated_tokens": budget.estimated_tokens,
                    "estimation_method": budget.estimation_method,
                    "reason": budget.reason,
                },
            )
        )
        if not budget.ok:
            total_ms = (time.perf_counter() - t_start) * 1000.0
            decision = GatewayDecision(
                run_id=run_id,
                correlation_id=corr_id,
                status="rejected",
                source_mode=source_mode,
                timestamp=now_iso,
                egress_allowed=False,
                failing_rule_id="budget_gate",
                safe_reason=budget.reason,
                error_category=BudgetExceededError.error_category,
                traces=traces,
                total_duration_ms=total_ms,
            )
            self._persist_run_and_traces(decision)
            return decision

        # 2. Optional provider stage (skipped when user supplies candidate directly)
        stepper.next_step("provider_adapter")
        untrusted_candidate: Any = candidate
        if provider is None:
            traces.append(
                emit_trace_event(
                    correlation_id=corr_id,
                    run_id=run_id,
                    stage="provider_adapter",
                    provider_label="none_user_supplied",
                    outcome="skipped",
                    duration_ms=0.0,
                    details={"reason": "User-supplied candidate JSON; no model call executed"},
                )
            )
        else:
            def _on_attempt(attempt: int, outcome: str, elapsed_ms: float, err_cat: str | None) -> None:
                traces.append(
                    emit_trace_event(
                        correlation_id=corr_id,
                        run_id=run_id,
                        stage="provider_adapter",
                        provider_label=provider.label,
                        attempt=attempt,
                        outcome=outcome,
                        duration_ms=elapsed_ms,
                        error_category=err_cat,
                        details={"is_fixture": provider.is_fixture},
                    )
                )

            try:
                provider_output = execute_with_retry(
                    lambda attempt: provider.generate_incident(prompt or "", attempt=attempt),
                    max_attempts=self.settings.max_provider_retries,
                    timeout_seconds=self.settings.provider_timeout_seconds,
                    base_delay_seconds=self.settings.retry_base_delay_seconds,
                    max_delay_seconds=self.settings.retry_max_delay_seconds,
                    on_attempt=_on_attempt,
                    sleep_fn=sleep_fn,
                )
                untrusted_candidate = provider_output.candidate
            except GuardrailError as exc:
                total_ms = (time.perf_counter() - t_start) * 1000.0
                decision = GatewayDecision(
                    run_id=run_id,
                    correlation_id=corr_id,
                    status="infrastructure_error",
                    source_mode=source_mode,
                    timestamp=now_iso,
                    egress_allowed=False,
                    failing_rule_id="provider_adapter",
                    safe_reason="Provider call failed within configured timeout/retry limits",
                    error_category=exc.error_category,
                    traces=traces,
                    total_duration_ms=total_ms,
                )
                self._persist_run_and_traces(decision)
                return decision

        # 3. Ordered validator chain (NEVER bypassed)
        stepper.next_step("validator_chain")
        chain_result = self.chain.run(untrusted_candidate)
        outcome_dicts = [o.to_dict() for o in chain_result.outcomes]
        traces.append(
            emit_trace_event(
                correlation_id=corr_id,
                run_id=run_id,
                stage="validator_chain",
                outcome="pass" if chain_result.passed else "fail",
                duration_ms=chain_result.total_duration_ms,
                error_category=chain_result.error_category,
                details={
                    "failing_rule_id": chain_result.failing_rule_id,
                    "safe_reason": chain_result.safe_reason,
                    "validators_executed": sum(1 for o in chain_result.outcomes if o.status != "skipped"),
                    "validators_skipped": sum(1 for o in chain_result.outcomes if o.status == "skipped"),
                },
            )
        )

        # 4a. Fail -> Quarantine (NEVER return failed output as accepted)
        if not chain_result.passed:
            stepper.next_step("quarantine")
            t_q = time.perf_counter()
            quarantine_id = f"q-{uuid.uuid4().hex[:12]}"
            redacted = redact_value(untrusted_candidate)
            q_record: dict[str, Any] = {
                "quarantine_id": quarantine_id,
                "run_id": run_id,
                "correlation_id": corr_id,
                "timestamp": now_iso,
                "failing_rule_id": chain_result.failing_rule_id or "unknown",
                "safe_reason": chain_result.safe_reason,
                "redacted_payload": redacted,
                "retention_days": self.settings.quarantine_retention_days,
            }
            if self.write_quarantine_files:
                file_path, disk_record = write_quarantine_file(
                    quarantine_dir=self.settings.quarantine_dir,
                    quarantine_id=quarantine_id,
                    run_id=run_id,
                    correlation_id=corr_id,
                    failing_rule_id=q_record["failing_rule_id"],
                    safe_reason=q_record["safe_reason"],
                    raw_payload=untrusted_candidate,
                    retention_days=self.settings.quarantine_retention_days,
                )
                q_record["expires_at"] = disk_record["expires_at"]
                q_record["quarantine_file"] = file_path.name
            self.repo.save_quarantine(q_record)
            q_ms = (time.perf_counter() - t_q) * 1000.0
            traces.append(
                emit_trace_event(
                    correlation_id=corr_id,
                    run_id=run_id,
                    stage="quarantine",
                    outcome="quarantined",
                    duration_ms=q_ms,
                    error_category=chain_result.error_category,
                    details={
                        "quarantine_id": quarantine_id,
                        "failing_rule_id": q_record["failing_rule_id"],
                        "redacted_preview": redacted,
                    },
                )
            )
            total_ms = (time.perf_counter() - t_start) * 1000.0
            decision = GatewayDecision(
                run_id=run_id,
                correlation_id=corr_id,
                status="rejected",
                source_mode=source_mode,
                timestamp=now_iso,
                egress_allowed=False,
                validated_output=None,
                egress_receipt=None,
                failing_rule_id=chain_result.failing_rule_id,
                safe_reason=chain_result.safe_reason,
                error_category=chain_result.error_category,
                quarantine_id=quarantine_id,
                outcomes=outcome_dicts,
                traces=traces,
                total_duration_ms=total_ms,
            )
            self._persist_run_and_traces(decision)
            return decision

        # 4b. Pass -> Egress boundary
        stepper.next_step("egress_boundary")
        t_egress = time.perf_counter()
        receipt = self.egress.dispatch(
            validated=chain_result.passed,
            egress_allowed=chain_result.egress_allowed,
            payload=chain_result.validated_payload,
        )
        egress_ms = (time.perf_counter() - t_egress) * 1000.0
        traces.append(
            emit_trace_event(
                correlation_id=corr_id,
                run_id=run_id,
                stage="egress_boundary",
                outcome="cleared",
                duration_ms=egress_ms,
                details=receipt,
            )
        )
        total_ms = (time.perf_counter() - t_start) * 1000.0
        decision = GatewayDecision(
            run_id=run_id,
            correlation_id=corr_id,
            status="accepted",
            source_mode=source_mode,
            timestamp=now_iso,
            egress_allowed=True,
            validated_output=chain_result.validated_payload,
            egress_receipt=receipt,
            outcomes=outcome_dicts,
            traces=traces,
            total_duration_ms=total_ms,
        )
        self._persist_run_and_traces(decision)
        return decision

    def _persist_run_and_traces(self, decision: GatewayDecision) -> None:
        self.repo.save_run(decision.to_api_dict())
        self.repo.save_traces(decision.traces)
