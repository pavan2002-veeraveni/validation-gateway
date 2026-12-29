from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.validation.safety_filter import redact_value

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9_-]")


def _safe_token(value: str) -> str:
    return SAFE_FILENAME_RE.sub("_", value)[:64]


def write_quarantine_file(
    *,
    quarantine_dir: Path,
    quarantine_id: str,
    run_id: str,
    correlation_id: str,
    failing_rule_id: str,
    safe_reason: str,
    raw_payload: Any,
    retention_days: int = 14,
) -> tuple[Path, dict[str, Any]]:
    """Persist a redacted quarantine record to disk using a sanitized filename."""
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=retention_days)
    redacted_payload = redact_value(raw_payload)

    record: dict[str, Any] = {
        "quarantine_id": quarantine_id,
        "run_id": run_id,
        "correlation_id": correlation_id,
        "timestamp": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "failing_rule_id": failing_rule_id,
        "safe_reason": safe_reason,
        "redacted_payload": redacted_payload,
    }
    filename = f"{_safe_token(quarantine_id)}_{_safe_token(failing_rule_id)}.json"
    path = quarantine_dir / filename
    path.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
    return path, record


def purge_expired_quarantine_files(quarantine_dir: Path, now: datetime | None = None) -> int:
    """Delete quarantine files past their configured expires_at timestamp."""
    if not quarantine_dir.exists():
        return 0
    current_time = now or datetime.now(timezone.utc)
    removed = 0
    for file_path in quarantine_dir.glob("*.json"):
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
            expires_raw = data.get("expires_at")
            if expires_raw and datetime.fromisoformat(expires_raw) <= current_time:
                file_path.unlink()
                removed += 1
        except (ValueError, OSError):
            continue
    return removed
