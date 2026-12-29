from __future__ import annotations

import json
import random
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
from typing import Any, Callable, TypeVar

T = TypeVar("T")


class GuardrailError(Exception):
    error_category: str = "guardrail_error"

    def __init__(self, message: str, error_category: str | None = None) -> None:
        super().__init__(message)
        if error_category:
            self.error_category = error_category


class BudgetExceededError(GuardrailError):
    error_category = "budget_exceeded"


class StepLimitExceededError(GuardrailError):
    error_category = "step_limit_exceeded"


class ProviderTimeoutError(GuardrailError):
    error_category = "provider_timeout"


class TransientProviderError(GuardrailError):
    error_category = "provider_transient_error"


class RetryExhaustedError(GuardrailError):
    error_category = "provider_retries_exhausted"


@dataclass(frozen=True)
class BudgetCheckResult:
    ok: bool
    byte_length: int
    estimated_tokens: int
    reason: str = ""
    estimation_method: str = "estimated_chars_div_4"


def check_input_budget(
    payload: Any,
    *,
    max_bytes: int = 16384,
    max_estimated_tokens: int = 2000,
) -> BudgetCheckResult:
    """Enforce both a hard byte limit and an explicitly labeled estimated token budget."""
    text = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    byte_length = len(text.encode("utf-8"))
    estimated_tokens = max(1, len(text) // 4) if text else 0

    if byte_length > max_bytes:
        return BudgetCheckResult(
            ok=False,
            byte_length=byte_length,
            estimated_tokens=estimated_tokens,
            reason=f"Input exceeds hard byte budget ({byte_length} > {max_bytes} bytes)",
        )
    if estimated_tokens > max_estimated_tokens:
        return BudgetCheckResult(
            ok=False,
            byte_length=byte_length,
            estimated_tokens=estimated_tokens,
            reason=(
                f"Input exceeds estimated token budget "
                f"({estimated_tokens} > {max_estimated_tokens} estimated tokens)"
            ),
        )
    return BudgetCheckResult(
        ok=True,
        byte_length=byte_length,
        estimated_tokens=estimated_tokens,
    )


class StepLimiter:
    """Hard cap on loop iterations or workflow hops."""

    def __init__(self, max_steps: int = 5) -> None:
        if max_steps < 1:
            raise ValueError("max_steps must be >= 1")
        self.max_steps = max_steps
        self.current_step = 0

    def next_step(self, stage_name: str = "step") -> int:
        self.current_step += 1
        if self.current_step > self.max_steps:
            raise StepLimitExceededError(
                f"Step limit reached ({self.max_steps} max steps) before stage '{stage_name}'"
            )
        return self.current_step


def run_with_timeout(fn: Callable[[], T], timeout_seconds: float) -> T:
    """Execute a callable with a hard wall-clock timeout so hanging calls cannot block a run."""
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(fn)
    try:
        return future.result(timeout=timeout_seconds)
    except FuturesTimeoutError as exc:
        future.cancel()
        raise ProviderTimeoutError(
            f"Provider call timed out after {timeout_seconds:.2f}s"
        ) from exc
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def execute_with_retry(
    fn: Callable[[int], T],
    *,
    max_attempts: int = 3,
    timeout_seconds: float = 5.0,
    base_delay_seconds: float = 0.25,
    max_delay_seconds: float = 2.0,
    on_attempt: Callable[[int, str, float, str | None], None] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> T:
    """Run a provider call with per-call timeout and capped exponential backoff + jitter.

    Only retries TransientProviderError and ProviderTimeoutError.
    Validation errors are NEVER retried here.
    """
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        t0 = time.perf_counter()
        try:
            result = run_with_timeout(lambda: fn(attempt), timeout_seconds=timeout_seconds)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if on_attempt:
                on_attempt(attempt, "success", elapsed_ms, None)
            return result
        except (TransientProviderError, ProviderTimeoutError) as exc:
            last_exc = exc
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if on_attempt:
                on_attempt(attempt, "retryable_failure", elapsed_ms, exc.error_category)
            if attempt < max_attempts:
                delay = min(max_delay_seconds, base_delay_seconds * (2 ** (attempt - 1)))
                jitter = random.uniform(0.0, delay * 0.25)
                sleep_fn(delay + jitter)

    raise RetryExhaustedError(
        f"Provider call failed after {max_attempts} attempts: {last_exc}"
    ) from last_exc
