"""Stretch Task: Agent loop wired into ValidationGatewayService showing validation changing behavior."""
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.incident_agent import run_incident_triage_agent
from app.providers.fixture import LocalFixtureProvider
from app.services.gateway_service import ValidationGatewayService

# Step 1 draft leaks a secret (blocked & quarantined); Step 2 draft fixes it and passes!
provider = LocalFixtureProvider(
    responses=[
        {
            "id": "INC-AGENT-01",
            "title": "Payment webhook failures",
            "description": "Webhook signed with sk-AGENTFAKE0000000000000001 failed verification.",
            "severity": 4,
            "status": "open",
            "reporter_email": "triage@acme.example",
            "assignee_id": "usr-102",
        },
        {
            "id": "INC-AGENT-01",
            "title": "Payment webhook failures",
            "description": "Webhook signature verification failed; credential rotated and omitted from ticket.",
            "severity": 4,
            "status": "open",
            "reporter_email": "triage@acme.example",
            "assignee_id": "usr-102",
        },
    ]
)

gateway = ValidationGatewayService(write_quarantine_files=False)
result = run_incident_triage_agent(
    goal="Draft an incident report for payment webhook signature failures.",
    provider=provider,
    gateway=gateway,
    max_agent_steps=4,
)

print("=== Stretch Task: Agent Loop with Validation Gateway ===")
print(json.dumps({
    "goal": result.goal,
    "succeeded": result.succeeded,
    "steps_executed": result.steps_executed,
    "final_incident": result.final_incident,
    "trace": [asdict(s) for s in result.trace],
}, indent=2))
