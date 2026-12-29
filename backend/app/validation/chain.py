from __future__ import annotations

import time
from typing import Any

from app.validation.business_rules import (
    rule_assignee_exists,
    rule_reporter_email_valid,
    rule_severity_range,
    rule_status_policy,
)
from app.validation.egress_gate import egress_policy_gate
from app.validation.safety_filter import safety_no_pii_egress, safety_no_secrets
from app.validation.schema_validator import parse_candidate, validate_schema_and_types
from app.validation.types import ChainResult, IncidentReport, ValidatorOutcome, ValidatorSpec

DEFAULT_VALIDATOR_ORDER: tuple[ValidatorSpec, ...] = (
    ValidatorSpec("schema_and_types", "schema", validate_schema_and_types),
    ValidatorSpec("rule_severity_range", "domain_rules", rule_severity_range),
    ValidatorSpec("rule_status_policy", "domain_rules", rule_status_policy),
    ValidatorSpec("rule_assignee_exists", "domain_rules", rule_assignee_exists),
    ValidatorSpec("rule_reporter_email_valid", "domain_rules", rule_reporter_email_valid),
    ValidatorSpec("safety_no_secrets", "safety", safety_no_secrets),
    ValidatorSpec("safety_no_pii_egress", "safety", safety_no_pii_egress),
    ValidatorSpec("egress_policy_gate", "egress", egress_policy_gate),
)


class ValidationChain:
    """Ordered, composable validator chain that stops at the first failure."""

    def __init__(self, validators: tuple[ValidatorSpec, ...] = DEFAULT_VALIDATOR_ORDER) -> None:
        self.validators = validators

    def run(self, raw_payload: Any) -> ChainResult:
        chain_start = time.perf_counter()
        outcomes: list[ValidatorOutcome] = []
        failed = False
        failing_rule_id: str | None = None
        safe_reason = ""
        error_category: str | None = None

        parsed_payload, _ = parse_candidate(raw_payload)
        current_input: Any = parsed_payload if parsed_payload is not None else raw_payload

        for spec in self.validators:
            if failed:
                outcomes.append(
                    ValidatorOutcome(
                        rule_id=spec.rule_id,
                        stage=spec.stage,
                        status="skipped",
                        ok=False,
                        safe_reason="Skipped due to earlier validation failure",
                        duration_ms=0.0,
                    )
                )
                continue

            t0 = time.perf_counter()
            ok, reason = spec.fn(current_input)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            if ok:
                outcomes.append(
                    ValidatorOutcome(
                        rule_id=spec.rule_id,
                        stage=spec.stage,
                        status="pass",
                        ok=True,
                        safe_reason="",
                        duration_ms=elapsed_ms,
                    )
                )
                # Once schema passes, normalize dict for subsequent validators
                if spec.rule_id == "schema_and_types" and isinstance(current_input, str):
                    parsed_after, _ = parse_candidate(current_input)
                    if parsed_after is not None:
                        current_input = parsed_after
            else:
                failed = True
                failing_rule_id = spec.rule_id
                safe_reason = reason or f"Validation failed at {spec.rule_id}"
                error_category = f"validation_{spec.stage}_error"
                outcomes.append(
                    ValidatorOutcome(
                        rule_id=spec.rule_id,
                        stage=spec.stage,
                        status="fail",
                        ok=False,
                        safe_reason=safe_reason,
                        duration_ms=elapsed_ms,
                    )
                )

        total_ms = (time.perf_counter() - chain_start) * 1000.0
        if failed:
            return ChainResult(
                passed=False,
                egress_allowed=False,
                failing_rule_id=failing_rule_id,
                safe_reason=safe_reason,
                error_category=error_category,
                validated_payload=None,
                outcomes=outcomes,
                total_duration_ms=round(total_ms, 3),
            )

        # Final typed model construction guarantees schema fidelity
        validated_model = IncidentReport.model_validate(current_input)
        return ChainResult(
            passed=True,
            egress_allowed=True,
            failing_rule_id=None,
            safe_reason="",
            error_category=None,
            validated_payload=validated_model.model_dump(),
            outcomes=outcomes,
            total_duration_ms=round(total_ms, 3),
        )


def run_validation_chain(raw_payload: Any) -> ChainResult:
    return ValidationChain().run(raw_payload)
