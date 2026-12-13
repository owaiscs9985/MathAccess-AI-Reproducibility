"""Run the deterministic five-profile adaptive-vs-fixed configuration test."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))
from adaptation_comparison import run_comparison

out = ROOT / "results" / "adaptation_vs_fixed_v1.json"
out.parent.mkdir(parents=True, exist_ok=True)
result = run_comparison()
out.write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))
