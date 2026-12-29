"""Topic 9 structured output validation package (Pydantic v2 strict JSON Schema)."""
from app.structured.coercion import (
    CoercionViolation,
    detect_coercions,
    validate_strict_no_coercion,
)
from app.structured.fuzz import (
    build_fuzz_100_dataset,
    run_fuzz_benchmark_100,
)
from app.structured.repair import (
    RepairAttemptRecord,
    RepairResult,
    extract_with_repair,
    run_structured_agent_loop,
)
from app.structured.schemas import (
    StrictIncidentReport,
    build_response_format,
    build_strict_json_schema,
)

__all__ = [
    "StrictIncidentReport",
    "build_strict_json_schema",
    "build_response_format",
    "CoercionViolation",
    "detect_coercions",
    "validate_strict_no_coercion",
    "RepairAttemptRecord",
    "RepairResult",
    "extract_with_repair",
    "run_structured_agent_loop",
    "build_fuzz_100_dataset",
    "run_fuzz_benchmark_100",
]
