from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.incident_agent import run_incident_triage_agent
from app.config import Settings
from app.providers.fixture import LocalFixtureProvider
from app.services.gateway_service import InMemoryGatewayRepository, ValidationGatewayService
from app.services.metrics_service import run_benchmark_100
from app.validation.chain import DEFAULT_VALIDATOR_ORDER, run_validation_chain
from app.validation.egress_gate import EgressBlockedError, EgressServiceBoundary
from app.validation.guardrails import StepLimiter, StepLimitExceededError, check_input_budget
from app.validation.safety_filter import redact_text, redact_value


VALID_INCIDENT = {
    "id": "INC-9001",
    "title": "Elevated API error rate",
    "description": "EU-west edge nodes returning HTTP 502 on /v1/orders.",
    "severity": 3,
    "status": "investigating",
    "reporter_email": "oncall@acme.example",
    "assignee_id": "usr-101",
}


class TestValidationGatewayCore(unittest.TestCase):
    # Task 1: Ordered validator chain
    def test_chain_passes_valid_incident_in_fixed_order(self) -> None:
        res = run_validation_chain(VALID_INCIDENT)
        self.assertTrue(res.passed)
        self.assertTrue(res.egress_allowed)
        self.assertEqual(res.validated_payload["id"], "INC-9001")
        self.assertEqual(
            [o.rule_id for o in res.outcomes],
            [spec.rule_id for spec in DEFAULT_VALIDATOR_ORDER],
        )
        self.assertTrue(all(o.status == "pass" for o in res.outcomes))

    def test_chain_stops_at_first_failure_and_marks_remaining_skipped(self) -> None:
        res = run_validation_chain("{broken-json")
        self.assertFalse(res.passed)
        self.assertFalse(res.egress_allowed)
        self.assertIsNone(res.validated_payload)
        self.assertEqual(res.failing_rule_id, "schema_and_types")
        self.assertEqual(res.outcomes[0].status, "fail")
        self.assertTrue(all(o.status == "skipped" for o in res.outcomes[1:]))

    # Task 2: Business rules (each has success & failure)
    def test_business_rule_severity_range(self) -> None:
        ok_case = {**VALID_INCIDENT, "severity": 5, "status": "open"}
        self.assertTrue(run_validation_chain(ok_case).passed)

        bad_high = {**VALID_INCIDENT, "severity": 6}
        res_high = run_validation_chain(bad_high)
        self.assertFalse(res_high.passed)
        self.assertEqual(res_high.failing_rule_id, "rule_severity_range")

        bad_bool = {**VALID_INCIDENT, "severity": True}
        res_bool = run_validation_chain(bad_bool)
        self.assertFalse(res_bool.passed)
        self.assertEqual(res_bool.failing_rule_id, "schema_and_types")

    def test_business_rule_status_policy_and_forbidden_values(self) -> None:
        ok_case = {**VALID_INCIDENT, "status": "mitigated"}
        self.assertTrue(run_validation_chain(ok_case).passed)

        bad_forbidden = {**VALID_INCIDENT, "status": "bypassed"}
        res = run_validation_chain(bad_forbidden)
        self.assertFalse(res.passed)
        self.assertEqual(res.failing_rule_id, "rule_status_policy")
        self.assertIn("Forbidden", res.safe_reason)

    def test_business_rule_assignee_referential_check(self) -> None:
        ok_none = {**VALID_INCIDENT, "assignee_id": None}
        self.assertTrue(run_validation_chain(ok_none).passed)

        bad_ref = {**VALID_INCIDENT, "assignee_id": "usr-unknown"}
        res = run_validation_chain(bad_ref)
        self.assertFalse(res.passed)
        self.assertEqual(res.failing_rule_id, "rule_assignee_exists")

    def test_business_rule_reporter_email_valid(self) -> None:
        bad_email = {**VALID_INCIDENT, "reporter_email": "ops@invalid.local"}
        res = run_validation_chain(bad_email)
        self.assertFalse(res.passed)
        self.assertEqual(res.failing_rule_id, "rule_reporter_email_valid")

    # Task 3: Safety filter (secrets & PII + redaction)
    def test_safety_blocks_secrets_and_redacts(self) -> None:
        leaked = {**VALID_INCIDENT, "description": "Key sk-TESTFAKE0000000000000001 leaked"}
        res = run_validation_chain(leaked)
        self.assertFalse(res.passed)
        self.assertEqual(res.failing_rule_id, "safety_no_secrets")
        redacted = redact_value(leaked)
        self.assertNotIn("sk-TESTFAKE", json.dumps(redacted))
        self.assertIn("[REDACTED_SECRET:openai_like_key]", redacted["description"])

    def test_safety_blocks_pii_in_free_text_and_redacts(self) -> None:
        leaked_pii = {**VALID_INCIDENT, "description": "Call 415-555-0199 or SSN 123-45-6789"}
        res = run_validation_chain(leaked_pii)
        self.assertFalse(res.passed)
        self.assertEqual(res.failing_rule_id, "safety_no_pii_egress")
        safe_txt = redact_text(leaked_pii["description"])
        self.assertNotIn("415-555-0199", safe_txt)
        self.assertNotIn("123-45-6789", safe_txt)

    # Task 4: Quarantine persistence & never returned as accepted
    def test_quarantine_persists_redacted_file_and_blocks_egress(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            q_dir = Path(tmpdir) / "quarantine"
            egress = EgressServiceBoundary()
            gw = ValidationGatewayService(
                repository=InMemoryGatewayRepository(),
                settings=Settings(quarantine_dir=q_dir),
                egress_boundary=egress,
                write_quarantine_files=True,
            )
            bad = {**VALID_INCIDENT, "description": "AWS AKIAIOSFODNN7EXAMPLE leaked"}
            decision = gw.process(candidate=bad)

            self.assertEqual(decision.status, "rejected")
            self.assertFalse(decision.egress_allowed)
            self.assertIsNone(decision.validated_output)
            self.assertEqual(len(egress.dispatched_records), 0)
            self.assertIsNotNone(decision.quarantine_id)

            files = list(q_dir.glob("*.json"))
            self.assertEqual(len(files), 1)
            raw_disk = files[0].read_text(encoding="utf-8")
            self.assertNotIn("AKIAIOSFODNN7EXAMPLE", raw_disk)
            self.assertIn("safety_no_secrets", raw_disk)

            with self.assertRaises(EgressBlockedError):
                egress.dispatch(validated=False, egress_allowed=False, payload=bad)

    # Guardrails: Budget, Step limit, Retry backoff, Timeout
    def test_guardrail_budget_rejection(self) -> None:
        check = check_input_budget("A" * 500, max_bytes=100, max_estimated_tokens=50)
        self.assertFalse(check.ok)
        self.assertIn("byte budget", check.reason)

    def test_guardrail_step_limit(self) -> None:
        stepper = StepLimiter(max_steps=2)
        stepper.next_step("s1")
        stepper.next_step("s2")
        with self.assertRaises(StepLimitExceededError):
            stepper.next_step("s3")

    def test_guardrail_retry_recovers_transient_error(self) -> None:
        gw = ValidationGatewayService(
            settings=Settings(max_provider_retries=3, retry_base_delay_seconds=0.001, retry_max_delay_seconds=0.01),
            write_quarantine_files=False,
        )
        provider = LocalFixtureProvider(fail_first_n_transient=2)
        dec = gw.process(prompt="Draft incident", provider=provider, sleep_fn=lambda _: None)
        self.assertEqual(dec.status, "accepted")
        attempts = [t["attempt"] for t in dec.traces if t["stage"] == "provider_adapter"]
        self.assertEqual(attempts, [1, 2, 3])

    def test_guardrail_timeout_fires_gracefully(self) -> None:
        gw = ValidationGatewayService(
            settings=Settings(provider_timeout_seconds=0.03, max_provider_retries=1),
            write_quarantine_files=False,
        )
        slow_provider = LocalFixtureProvider(sleep_seconds=0.2)
        dec = gw.process(prompt="Slow", provider=slow_provider, sleep_fn=lambda _: None)
        self.assertEqual(dec.status, "infrastructure_error")
        self.assertFalse(dec.egress_allowed)
        self.assertIsNone(dec.validated_output)

    # Task 5: 100-run metrics & JSON export
    def test_metrics_100_runs_and_json_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "metrics.json"
            metrics = run_benchmark_100(output_path=out_path)
            self.assertTrue(out_path.exists())
            loaded = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(loaded["summary"]["total_runs"], 100)
            self.assertEqual(loaded["summary"]["accepted"], 55)
            self.assertEqual(loaded["summary"]["rejected"], 45)
            self.assertEqual(len(loaded["per_validator"]), len(DEFAULT_VALIDATOR_ORDER))
            self.assertEqual(metrics["summary"]["total_runs"], 100)

    # Stretch Task: Agent loop changes behavior after validation failure
    def test_stretch_agent_loop_revises_after_quarantine(self) -> None:
        provider = LocalFixtureProvider(
            responses=[
                {**VALID_INCIDENT, "severity": 99},  # Rejected on step 1
                {**VALID_INCIDENT, "severity": 3},   # Accepted on step 2
            ]
        )
        gw = ValidationGatewayService(write_quarantine_files=False)
        res = run_incident_triage_agent(goal="Triage outage", provider=provider, gateway=gw, max_agent_steps=4)
        self.assertTrue(res.succeeded)
        self.assertEqual(res.steps_executed, 2)
        self.assertEqual(res.trace[0].action, "revise_after_quarantine")
        self.assertEqual(res.trace[1].action, "egress_accepted_incident")


if __name__ == "__main__":
    unittest.main()
