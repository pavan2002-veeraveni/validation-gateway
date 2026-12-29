"""Task 3: Safety filter (PII & secret detection blocking egress with redacted log)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.gateway_service import ValidationGatewayService

gateway = ValidationGatewayService(write_quarantine_files=False)

secret_payload = {
    "id": "INC-301",
    "title": "API key exposed",
    "description": "Found sk-DEMO00000000000000000001 in application logs",
    "severity": 5,
    "status": "open",
    "reporter_email": "sec@acme.example",
}
pii_payload = {
    "id": "INC-302",
    "title": "User complaint",
    "description": "Caller phone 415-555-0199 and SSN 123-45-6789 included",
    "severity": 3,
    "status": "open",
    "reporter_email": "support@acme.example",
}

print("=== Task 3: Safety Filter & Redacted Logs ===")
d1 = gateway.process(candidate=secret_payload)
d2 = gateway.process(candidate=pii_payload)
print("Secret decision:", json.dumps(d1.to_api_dict(), indent=2))
print("PII decision:", json.dumps(d2.to_api_dict(), indent=2))
