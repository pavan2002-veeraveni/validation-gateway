"""Task 1: Composable ordered validator chain demo."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.validation.chain import DEFAULT_VALIDATOR_ORDER, run_validation_chain

print("=== Task 1: Ordered Validator Chain ===")
print("Fixed order:", [v.rule_id for v in DEFAULT_VALIDATOR_ORDER])

valid_payload = {
    "id": "INC-1001",
    "title": "Checkout API latency",
    "description": "Elevated 502 rate on checkout gateway.",
    "severity": 3,
    "status": "investigating",
    "reporter_email": "sre@acme.example",
    "assignee_id": "usr-101",
}
res_ok = run_validation_chain(valid_payload)
print("\n[PASS CASE]", json.dumps({
    "passed": res_ok.passed,
    "egress_allowed": res_ok.egress_allowed,
    "outcomes": [o.to_dict() for o in res_ok.outcomes],
}, indent=2))

bad_payload = {"id": "INC-1002", "title": "Missing required fields"}
res_fail = run_validation_chain(bad_payload)
print("\n[FAIL CASE - stops at first failure]", json.dumps({
    "passed": res_fail.passed,
    "failing_rule_id": res_fail.failing_rule_id,
    "safe_reason": res_fail.safe_reason,
    "outcomes": [o.to_dict() for o in res_fail.outcomes],
}, indent=2))
