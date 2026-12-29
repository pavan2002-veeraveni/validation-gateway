from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from app.validation.types import CheckResult


@dataclass(frozen=True)
class SafetyPatternConfig:
    """Configurable regex patterns for secret and PII detection.

    Limitations: Regular expressions are a fast first-line guardrail, NOT a complete
    PII/secret detector. Obfuscated credentials, contextual personal data, or novel
    key formats may evade regex matching and require dedicated DLP/ML classifiers.
    """

    secret_patterns: tuple[tuple[str, re.Pattern[str]], ...] = (
        ("openai_like_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
        ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
        ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
        ("bearer_token", re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{16,}")),
        ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
        ("inline_api_key", re.compile(r"(?i)(?<![A-Z_])(api[_-]?key|secret|password)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{8,}")),
    )
    pii_patterns: tuple[tuple[str, re.Pattern[str]], ...] = (
        ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
        ("phone", re.compile(r"(?<!\d)(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}(?!\d)")),
        ("ssn_like", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    )


DEFAULT_SAFETY_CONFIG = SafetyPatternConfig()


def redact_text(text: str, config: SafetyPatternConfig = DEFAULT_SAFETY_CONFIG) -> str:
    """Redact secrets and PII patterns from arbitrary text before logging or UI display."""
    redacted = text
    for label, pattern in config.secret_patterns:
        redacted = pattern.sub(f"[REDACTED_SECRET:{label}]", redacted)
    for label, pattern in config.pii_patterns:
        redacted = pattern.sub(f"[REDACTED_PII:{label}]", redacted)
    return redacted


def redact_value(value: Any, config: SafetyPatternConfig = DEFAULT_SAFETY_CONFIG) -> Any:
    """Recursively redact secrets and PII in nested dicts, lists, and strings."""
    if isinstance(value, str):
        return redact_text(value, config)
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for k, v in value.items():
            if k.lower() in {"reporter_email", "email", "authorization", "api_key", "token", "password"} and isinstance(v, str):
                result[k] = redact_text(v, config)
                if result[k] == v:
                    result[k] = "[REDACTED_SENSITIVE_FIELD]"
            else:
                result[k] = redact_value(v, config)
        return result
    if isinstance(value, list):
        return [redact_value(item, config) for item in value]
    return value


def safety_no_secrets(
    payload: dict[str, Any],
    config: SafetyPatternConfig = DEFAULT_SAFETY_CONFIG,
) -> CheckResult:
    """Stage 3a: Detect credential/secret patterns anywhere in the payload."""
    serialized = json.dumps(payload, default=str)
    for label, pattern in config.secret_patterns:
        if pattern.search(serialized):
            return False, f"Secret pattern detected ({label}); egress blocked"
    return True, ""


def safety_no_pii_egress(
    payload: dict[str, Any],
    config: SafetyPatternConfig = DEFAULT_SAFETY_CONFIG,
) -> CheckResult:
    """Stage 3b: Detect unredacted PII in free-text fields (title, description, id, status).

    Note: 'reporter_email' is a structured domain field validated in Stage 2 and redacted
    in logs/quarantine. Any email, phone number, or SSN leaked into free-text fields blocks egress.
    """
    free_text_fields = {
        k: v for k, v in payload.items() if k != "reporter_email"
    }
    serialized = json.dumps(free_text_fields, default=str)
    for label, pattern in config.pii_patterns:
        if pattern.search(serialized):
            return False, f"PII pattern detected in free text ({label}); egress blocked"
    return True, ""
