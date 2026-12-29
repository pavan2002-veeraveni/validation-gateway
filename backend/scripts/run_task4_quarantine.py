"""Task 4: Quarantine persistence to quarantine/ and proof failed output is never returned."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.services.gateway_service import ValidationGatewayService

q_dir = Path(__file__).resolve().parents[2] / "quarantine"
gateway = ValidationGatewayService(
    settings=Settings(quarantine_dir=q_dir),
    write_quarantine_files=True,
)

bad_candidate = {
    "id": "INC-401",
    "title": "Leaked AWS credential",
    "description": "Saw AKIAIOSFODNN7EXAMPLE in CI stdout",
    "severity": 4,
    "status": "open",
    "reporter_email": "alice@acme.example",
}

print("=== Task 4: Quarantine ===")
decision = gateway.process(candidate=bad_candidate)
print("API response (validated_output MUST be null):", json.dumps(decision.to_api_dict(), indent=2))
q_rec = gateway.repo.get_quarantine(decision.quarantine_id or "")
print("Stored quarantine record (redacted):", json.dumps(q_rec, indent=2))
