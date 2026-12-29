"""Topic 9 Stretch Task: Wire strict JSON outputs + repair loop into an agent loop."""
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.structured.repair import run_structured_agent_loop


class AgentDraftCaller:
    label = "stretch_agent_fixture"
    is_fixture = True

    def __init__(self) -> None:
        self._drafts = [
            # Attempt 1: string severity triggers coercion rejection
            '{"id": "INC-909", "title": "DNS timeout", "description": "Resolver timeouts in ap-south.", "severity": "5", "status": "open", "reporter_email": "sre@acme.example", "assignee_id": null}',
            # Attempt 2: agent revises based on exact feedback -> accepted for tool call
            '{"id": "INC-909", "title": "DNS timeout", "description": "Resolver timeouts in ap-south.", "severity": 5, "status": "open", "reporter_email": "sre@acme.example", "assignee_id": "usr-101"}',
        ]

    def call(
        self,
        messages: list[dict[str, str]],
        response_format: dict[str, Any],
        *,
        attempt: int = 1,
    ) -> str:
        return self._drafts[min(attempt - 1, len(self._drafts) - 1)]


print("=== Topic 9 Stretch Task: Structured Outputs in Agent Loop ===")
with tempfile.TemporaryDirectory() as tmp:
    trace = run_structured_agent_loop(
        goal="Create a validated incident report for DNS resolver timeouts in ap-south.",
        caller=AgentDraftCaller(),
        max_attempts=3,
        quarantine_dir=Path(tmp),
    )
    print(json.dumps(trace, indent=2))
    assert trace["succeeded"] is True
    assert trace["behavior_changed"] is True
