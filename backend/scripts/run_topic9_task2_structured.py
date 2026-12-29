"""Topic 9 Task 2: Structured output — response_format json_schema with strict: true."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.providers.openai_compat import OpenAICompatProvider
from app.structured.schemas import StrictIncidentReport, build_response_format

response_format = build_response_format(StrictIncidentReport, strict=True)
# Note: dummy placeholder passed ONLY in-memory to inspect request payload shape without network call
adapter = OpenAICompatProvider(
    api_base="https://api.openai.com/v1",
    api_key="env-placeholder-not-used",
    model="gpt-4o-mini",
)
payload = adapter.build_request_body(
    [{"role": "user", "content": "Checkout p95 latency spiked to 2s on eu-west."}],
    response_format,
)
print("=== Topic 9 Task 2: Structured Output (response_format strict=true) ===")
print(json.dumps(payload, indent=2))
assert payload["response_format"]["type"] == "json_schema"
assert payload["response_format"]["json_schema"]["strict"] is True
assert payload["response_format"]["json_schema"]["schema"]["additionalProperties"] is False
print("Verified: response_format uses json_schema with strict: true.")
