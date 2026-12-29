"""Task 5: 100-run deterministic benchmark exporting JSON metrics artifact."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.metrics_service import run_benchmark_100

out_file = Path(__file__).resolve().parents[2] / "artifacts" / "metrics_100_runs.json"
metrics = run_benchmark_100(output_path=out_file)
print("=== Task 5: 100-Run Metrics Benchmark ===")
print(f"Exported JSON artifact to: {out_file}")
print(json.dumps(metrics, indent=2))
