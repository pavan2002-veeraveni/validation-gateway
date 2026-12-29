# Assessment Evidence Index (Topic 9 & Topic 10)

## Topic 9 — Create and Validate JSON Outputs

| Assessment Task / Control | Implementation Source | Automated Test (`test_topic9_structured.py`) | Runnable Command (from `backend/`) | Generated Artifact |
| :--- | :--- | :--- | :--- | :--- |
| **Task 1: Schema First** | `backend/app/structured/schemas.py` | `test_task1_schema_first_derives_strict_json_schema`, `test_task1_schema_rejects_extra_fields_missing_fields_and_bounds` | `python scripts/run_topic9_task1_schema.py` | `artifacts/topic9_evidence_outputs.txt` |
| **Task 2: Structured Output (`strict: true`)** | `backend/app/structured/schemas.py`, `backend/app/providers/openai_compat.py` | `test_task2_structured_output_response_format_strict_true`, `test_task2_openai_provider_requires_api_key` | `python scripts/run_topic9_task2_structured.py` | `artifacts/topic9_evidence_outputs.txt` |
| **Task 3: Repair Loop (<= 3 attempts)** | `backend/app/structured/repair.py` | `test_task3_repair_loop_feeds_error_back_and_recovers`, `test_task3_repair_loop_exhausts_3_attempts_and_quarantines` | `python scripts/run_topic9_task3_repair.py` | `artifacts/topic9_evidence_outputs.txt` |
| **Task 4: Type Coercion Rejection & Logs** | `backend/app/structured/coercion.py` | `test_task4_rejects_and_logs_silent_type_coercions`, `test_task4_rejects_non_finite_json_constants_and_malformed_inputs`, `test_task4_redacts_secret_inside_coerced_integer_field` | `python scripts/run_topic9_task4_coercion.py` | `artifacts/topic9_evidence_outputs.txt` |
| **Task 5: Fuzz Test (100 Noisy Inputs)** | `backend/app/structured/fuzz.py` | `test_task5_fuzz_100_improves_rate_and_never_returns_unvalidated` | `python scripts/run_topic9_task5_fuzz.py` | `artifacts/topic9_fuzz_100_runs.json`, `artifacts/topic9_evidence_outputs.txt` |
| **Guardrails (Budget, Timeout, Retry, Secret Redaction)** | `backend/app/structured/repair.py`, `backend/app/validation/guardrails.py` | `test_guardrails_budget_rejection_in_extract_with_repair`, `test_guardrails_timeout_and_retry_backoff_in_extract_with_repair`, `test_guardrails_secret_leak_is_blocked_and_redacted_in_quarantine` | `python scripts/run_guardrails_demo.py` | `artifacts/evidence_outputs.txt` |
| **Stretch Task: Structured Agent Loop** | `backend/app/structured/repair.py` (`run_structured_agent_loop`) | `test_stretch_structured_agent_loop_trace_shows_behavior_change` | `python scripts/run_topic9_stretch_agent.py` | `artifacts/topic9_evidence_outputs.txt` |
| **Full-Stack API Integration** | `backend/app/api/routes.py` (`/api/structured/*`) | `test_api_structured_schema_and_validate_endpoints` | `python -m pytest -v tests/test_topic9_structured.py` | HTTP `200` strict JSON responses |

---

## Topic 10 — Implement Validation in Code

| Assessment Task / Control | Implementation Source | Automated Test | Runnable Command (from `backend/`) | Generated Artifact |
| :--- | :--- | :--- | :--- | :--- |
| **Task 1: Validator Chain** | `backend/app/validation/chain.py`, `schema_validator.py` | `test_chain_passes_valid_incident_in_fixed_order`, `test_chain_stops_at_first_failure_and_marks_remaining_skipped`, `test_task1_custom_composable_chain_order_is_respected` | `python scripts/run_task1_chain.py` | `artifacts/evidence_outputs.txt` |
| **Task 2: Business Rules** | `backend/app/validation/business_rules.py` | `test_business_rule_severity_range`, `test_business_rule_status_policy_and_forbidden_values`, `test_business_rule_assignee_referential_check`, `test_business_rule_reporter_email_valid`, `test_task2_business_rules_edge_cases_and_unhashable_assignee` | `python scripts/run_task2_rules.py` | `artifacts/evidence_outputs.txt` |
| **Task 3: Safety Filter** | `backend/app/validation/safety_filter.py`, `egress_gate.py` | `test_safety_blocks_secrets_and_redacts`, `test_safety_blocks_pii_in_free_text_and_redacts`, `test_task3_safety_filter_pass_cases_and_case_insensitive_egress_block` | `python scripts/run_task3_safety.py` | `artifacts/evidence_outputs.txt` |
| **Task 4: Quarantine** | `backend/app/validation/quarantine_fs.py`, `gateway_service.py`, `db/repository.py` | `test_quarantine_persists_redacted_file_and_blocks_egress`, `test_task4_quarantine_retention_purge_removes_only_expired`, `test_api_health_and_validation_pass_and_fail_flow` | `python scripts/run_task4_quarantine.py` | `quarantine/*.json`, `artifacts/evidence_outputs.txt` |
| **Task 5: Metrics (100 runs)** | `backend/app/services/metrics_service.py` | `test_metrics_100_runs_and_json_export`, `test_task5_metrics_handles_empty_runs_and_skipped_denominator_correctly` | `python scripts/run_task5_metrics.py` | `artifacts/metrics_100_runs.json` |
| **Guardrails (Step, Timeout, Retry, Budget, Hygiene)** | `backend/app/validation/guardrails.py`, `config.py` | `test_guardrail_*` in `backend/tests/test_core_validation.py` | `python scripts/run_guardrails_demo.py` | `artifacts/evidence_outputs.txt` |
| **Stretch Task: Agent Loop** | `backend/app/agent/incident_agent.py` | `test_stretch_agent_loop_revises_after_quarantine` | `python scripts/run_stretch_agent.py` | `artifacts/evidence_outputs.txt` |
