"""Reproduce the expression-level V8 metrics on the independent 100-expression set.

The parser source is intentionally not modified by this evaluation script.
Metrics concern taxonomy-label presence/absence only; they do not measure AST
correctness, mathematical equivalence, accessibility outcomes, or learning.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))
from decomposer_v8 import decompose, collect_types  # noqa: E402

DATA = ROOT / "data" / "v8_independent_100.csv"
OUT = ROOT / "results" / "independent_v8_metrics.json"


def main() -> dict:
    per_label = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    details = []
    total_tp = total_fp = total_fn = exact = 0
    with DATA.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        gold = {x.strip() for x in row["gold_labels"].split(",") if x.strip()}
        predicted = set(collect_types(decompose(row["latex"])))
        tp, fp, fn = gold & predicted, predicted - gold, gold - predicted
        total_tp += len(tp); total_fp += len(fp); total_fn += len(fn)
        exact += gold == predicted
        for label in gold | predicted:
            if label in tp:
                per_label[label]["tp"] += 1
            elif label in fp:
                per_label[label]["fp"] += 1
            else:
                per_label[label]["fn"] += 1
        details.append({
            "expression_id": row["expression_id"],
            "category": row["category"],
            "gold_labels": sorted(gold),
            "predicted_labels": sorted(predicted),
            "missing_labels": sorted(fn),
            "extra_labels": sorted(fp),
        })

    precision = total_tp / (total_tp + total_fp) if total_tp + total_fp else 0.0
    recall = total_tp / (total_tp + total_fn) if total_tp + total_fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    labels = {}
    for label, counts in sorted(per_label.items()):
        tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        labels[label] = {
            **counts,
            "precision": p,
            "recall": r,
            "f1": 2 * p * r / (p + r) if p + r else 0.0,
            "support": tp + fn,
        }
    macro_f1 = sum(v["f1"] for v in labels.values()) / len(labels) if labels else 0.0
    report = {
        "parser": "SemanticDecomposerV8",
        "taxonomy_policy": "expression-only-v2",
        "evaluation_scope": "expression-level taxonomy label presence/absence",
        "n_expressions": len(rows),
        "tp": total_tp, "fp": total_fp, "fn": total_fn,
        "micro_precision": precision,
        "micro_recall": recall,
        "micro_f1": f1,
        "macro_f1": macro_f1,
        "exact_label_set_matches": exact,
        "exact_label_set_agreement": exact / len(rows) if rows else 0.0,
        "per_label": labels,
        "expression_details": details,
        "limitations": [
            "Does not establish complete AST topology correctness.",
            "Does not assess mathematical equivalence.",
            "Does not measure accessibility benefits or learning outcomes.",
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in (
        "n_expressions", "tp", "fp", "fn", "micro_precision",
        "micro_recall", "micro_f1", "macro_f1",
        "exact_label_set_matches", "exact_label_set_agreement"
    )}, indent=2))
    return report


if __name__ == "__main__":
    main()
