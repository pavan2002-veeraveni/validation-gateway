"""Demonstrates all guardrails: step limit, timeout, capped exponential backoff retry, token/byte budget."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.providers.fixture import LocalFixtureProvider
from app.services.gateway_service import ValidationGatewayService
from app.validation.guardrails import StepLimiter, StepLimitExceededError

print("=== Guardrails Demo ===")

# 1. Step limit
stepper = StepLimiter(max_steps=2)
try:
    stepper.next_step("stage_1")
    stepper.next_step("stage_2")
    stepper.next_step("stage_3")
except StepLimitExceededError as exc:
    print("[STEP LIMIT]", str(exc))

# 2. Budget rejection
gw_small = ValidationGatewayService(
    settings=Settings(max_input_bytes=120, max_estimated_tokens=30),
    write_quarantine_files=False,
)
budget_dec = gw_small.process(candidate={"id": "INC-BIG", "description": "X" * 300})
print("[BUDGET REJECTION]", json.dumps(budget_dec.to_api_dict()))

# 3. Retry with exponential backoff (fails first 2 attempts transiently, succeeds on attempt 3)
gw_retry = ValidationGatewayService(
    settings=Settings(max_provider_retries=3, retry_base_delay_seconds=0.01, retry_max_delay_seconds=0.05),
    write_quarantine_files=False,
)
flaky_provider = LocalFixtureProvider(fail_first_n_transient=2)
retry_dec = gw_retry.process(prompt="Summarize outage", provider=flaky_provider)
print("[RETRY SUCCESS ON ATTEMPT 3]", json.dumps({
    "status": retry_dec.status,
    "attempts_logged": [t["attempt"] for t in retry_dec.traces if t["stage"] == "provider_adapter"],
}))

# 4. Timeout firing
gw_timeout = ValidationGatewayService(
    settings=Settings(provider_timeout_seconds=0.05, max_provider_retries=1),
    write_quarantine_files=False,
)
slow_provider = LocalFixtureProvider(sleep_seconds=0.25)
timeout_dec = gw_timeout.process(prompt="Slow call", provider=slow_provider)
print("[TIMEOUT FIRED]", json.dumps({
    "status": timeout_dec.status,
    "error_category": timeout_dec.error_category,
    "safe_reason": timeout_dec.safe_reason,
}))
