"""Topic 9 Task 5: 100-input fuzz test reporting parse success rate before and after repair."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.structured.fuzz import run_fuzz_benchmark_100

out_file = Path(__file__).resolve().parents[2] / "artifacts" / "topic9_fuzz_100_runs.json"
report = run_fuzz_benchmark_100(output_path=out_file, max_attempts=3, seed=42)
print("=== Topic 9 Task 5: 100-Input Fuzz Test (Before vs After Repair) ===")
print(f"Exported JSON artifact to: {out_file}")
print(json.dumps(report, indent=2))
