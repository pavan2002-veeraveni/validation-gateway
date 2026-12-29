"""Task 2: Domain business rules demo (ranges, referential checks, forbidden values)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.validation.chain import run_validation_chain

cases = [
    ("severity_out_of_range", {"id": "INC-201", "title": "Disk full", "description": "Root volume 100%", "severity": 9, "status": "open", "reporter_email": "ops@acme.example"}),
    ("forbidden_status", {"id": "INC-202", "title": "Queue lag", "description": "Worker lag rising", "severity": 2, "status": "bypassed", "reporter_email": "ops@acme.example"}),
    ("unknown_assignee", {"id": "INC-203", "title": "Cache miss", "description": "Redis eviction spike", "severity": 2, "status": "open", "reporter_email": "ops@acme.example", "assignee_id": "usr-999"}),
    ("forbidden_email_domain", {"id": "INC-204", "title": "DNS timeout", "description": "Resolver timeout", "severity": 3, "status": "open", "reporter_email": "ops@invalid.local"}),
]

print("=== Task 2: Business Rules ===")
for name, payload in cases:
    r = run_validation_chain(payload)
    print(f"- {name}: passed={r.passed}, failing_rule={r.failing_rule_id}, reason={r.safe_reason}")
