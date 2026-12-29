"""Topic 9 Task 3: Repair loop — feed validation error back and retry up to 3 times."""
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.structured.repair import extract_with_repair


class DemoRepairCaller:
    label = "demo_repair_fixture"
    is_fixture = True

    def __init__(self, responses: list[str]) -> None:
        self._responses = responses

    def call(
        self,
        messages: list[dict[str, str]],
        response_format: dict[str, Any],
        *,
        attempt: int = 1,
    ) -> str:
        idx = min(attempt - 1, len(self._responses) - 1)
        return self._responses[idx]


print("=== Topic 9 Task 3: Repair Loop (max 3 attempts) ===")
with tempfile.TemporaryDirectory() as tmp:
    # 1. Recovers on attempt 2 after feeding back coercion + missing field errors
    recovering_caller = DemoRepairCaller(
        [
            '{"id": "INC-301", "title": "Lag", "description": "Queue lag", "severity": "4", "status": "open", "reporter_email": "ops@acme.example"}',
            '{"id": "INC-301", "title": "Lag", "description": "Queue lag", "severity": 4, "status": "open", "reporter_email": "ops@acme.example", "assignee_id": null}',
        ]
    )
    ok_res = extract_with_repair(
        "Extract incident for queue lag.",
        caller=recovering_caller,
        max_attempts=3,
        quarantine_dir=Path(tmp),
    )
    print(f"Recovery case: succeeded={ok_res.succeeded}, attempts={ok_res.attempts_used}, output={ok_res.validated_output}")

    # 2. Exhausts 3 attempts -> quarantined, NEVER returns unvalidated output
    failing_caller = DemoRepairCaller(["{not json", '{"severity": 99}', '{"bad": true}'])
    fail_res = extract_with_repair(
        "Extract broken incident.",
        caller=failing_caller,
        max_attempts=3,
        quarantine_dir=Path(tmp),
    )
    print(
        json.dumps(
            {
                "failure_case_succeeded": fail_res.succeeded,
                "attempts_used": fail_res.attempts_used,
                "validated_output": fail_res.validated_output,
                "error_category": fail_res.error_category,
                "quarantine_id": fail_res.quarantine_id,
            },
            indent=2,
        )
    )
