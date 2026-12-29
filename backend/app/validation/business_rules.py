from __future__ import annotations

import re
from typing import Any

from app.validation.types import CheckResult

ALLOWED_STATUSES: frozenset[str] = frozenset(
    {"open", "investigating", "mitigated", "resolved", "closed"}
)
FORBIDDEN_STATUSES: frozenset[str] = frozenset(
    {"deleted", "bypassed", "auto_closed", "ignored"}
)
KNOWN_USER_IDS: frozenset[str] = frozenset(
    {"usr-101", "usr-102", "usr-103", "usr-104", "usr-105"}
)
FORBIDDEN_EMAIL_DOMAINS: frozenset[str] = frozenset(
    {"invalid.local", "disposable.test", "forbidden.example"}
)
EMAIL_FORMAT_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def rule_severity_range(payload: dict[str, Any]) -> CheckResult:
    """Domain Rule 1 (Range): severity must be an integer between 1 and 5 inclusive."""
    severity = payload.get("severity")
    if isinstance(severity, bool) or not isinstance(severity, int):
        return False, "Severity must be an integer between 1 and 5"
    if not (1 <= severity <= 5):
        return False, "Severity out of allowed range (1-5)"
    return True, ""


def rule_status_policy(payload: dict[str, Any]) -> CheckResult:
    """Domain Rule 2 (Allowed set & forbidden values): reject forbidden or unknown statuses."""
    status = str(payload.get("status", "")).strip().lower()
    if status in FORBIDDEN_STATUSES:
        return False, f"Forbidden incident status '{status}' is not permitted"
    if status not in ALLOWED_STATUSES:
        return False, "Status is not in the allowed workflow set"
    return True, ""


def rule_assignee_exists(
    payload: dict[str, Any],
    known_users: frozenset[str] = KNOWN_USER_IDS,
) -> CheckResult:
    """Domain Rule 3 (Referential check): optional assignee_id must reference a known user."""
    assignee_id = payload.get("assignee_id")
    if assignee_id is None:
        return True, ""
    if not isinstance(assignee_id, str) or assignee_id not in known_users:
        return False, "Assignee ID does not reference an existing user"
    return True, ""


def rule_reporter_email_valid(payload: dict[str, Any]) -> CheckResult:
    """Domain Rule 4 (Format & forbidden domain): reporter_email must be valid and permitted."""
    email = str(payload.get("reporter_email", "")).strip()
    if not EMAIL_FORMAT_RE.match(email):
        return False, "Reporter email format is invalid"
    domain = email.rsplit("@", 1)[-1].lower()
    if domain in FORBIDDEN_EMAIL_DOMAINS:
        return False, "Reporter email domain is forbidden by policy"
    return True, ""
