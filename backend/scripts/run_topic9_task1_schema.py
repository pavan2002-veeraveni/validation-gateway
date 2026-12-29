"""Topic 9 Task 1: Schema first — Pydantic model as single source of truth."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.structured.schemas import StrictIncidentReport, build_strict_json_schema

schema = build_strict_json_schema(StrictIncidentReport)
print("=== Topic 9 Task 1: Schema First (Pydantic -> JSON Schema) ===")
print(json.dumps(schema, indent=2))
assert schema["additionalProperties"] is False
assert set(schema["required"]) == set(StrictIncidentReport.model_fields.keys())
print("Verified: additionalProperties=False and all fields listed in required.")
