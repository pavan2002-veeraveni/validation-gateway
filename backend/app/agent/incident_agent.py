from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from app.providers.base import ModelProvider
from app.services.gateway_service import GatewayDecision, ValidationGatewayService
from app.validation.guardrails import StepLimiter, StepLimitExceededError


@dataclass
class AgentStepRecord:
    step: int
    action: str
    run_id: str | None
    validation_status: str
    safe_feedback: str


@dataclass
class AgentRunResult:
    goal: str
    correlation_id: str
    succeeded: bool
    steps_executed: int
    final_incident: dict[str, Any] | None = None
    trace: list[AgentStepRecord] = field(default_factory=list)


def run_incident_triage_agent(
    *,
    goal: str,
    provider: ModelProvider,
    gateway: ValidationGatewayService,
    max_agent_steps: int = 4,
) -> AgentRunResult:
    """Stretch Task: Bounded agent loop wired directly into the ValidationGatewayService.

    When the model produces an invalid or unsafe incident report (e.g., leaking a secret or
    using an out-of-range severity), the gateway blocks and quarantines it and returns ONLY
    the safe failure reason. The agent uses that safe feedback to revise its next attempt,
    demonstrating validation actively changing agent behavior within a strict step cap.
    """
    corr_id = f"agent-{uuid.uuid4().hex[:10]}"
    stepper = StepLimiter(max_steps=max_agent_steps)
    trace: list[AgentStepRecord] = []
    prompt = goal

    while True:
        try:
            step_num = stepper.next_step("agent_draft_and_validate")
        except StepLimitExceededError as exc:
            trace.append(
                AgentStepRecord(
                    step=max_agent_steps,
                    action="halt_step_limit",
                    run_id=None,
                    validation_status="step_limit_exceeded",
                    safe_feedback=str(exc),
                )
            )
            return AgentRunResult(
                goal=goal,
                correlation_id=corr_id,
                succeeded=False,
                steps_executed=max_agent_steps,
                final_incident=None,
                trace=trace,
            )

        decision: GatewayDecision = gateway.process(
            prompt=prompt,
            provider=provider,
            correlation_id=corr_id,
        )

        if decision.status == "accepted":
            trace.append(
                AgentStepRecord(
                    step=step_num,
                    action="egress_accepted_incident",
                    run_id=decision.run_id,
                    validation_status="accepted",
                    safe_feedback="Validated and cleared for egress.",
                )
            )
            return AgentRunResult(
                goal=goal,
                correlation_id=corr_id,
                succeeded=True,
                steps_executed=step_num,
                final_incident=decision.validated_output,
                trace=trace,
            )

        feedback = (
            f"Previous draft rejected by rule '{decision.failing_rule_id}': "
            f"{decision.safe_reason}. Revise the incident report to comply."
        )
        trace.append(
            AgentStepRecord(
                step=step_num,
                action="revise_after_quarantine",
                run_id=decision.run_id,
                validation_status=decision.status,
                safe_feedback=feedback,
            )
        )
        prompt = f"{goal}\nCorrection required: {feedback}"
