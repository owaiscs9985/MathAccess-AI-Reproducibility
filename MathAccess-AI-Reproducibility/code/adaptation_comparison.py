"""Deterministic adaptive vs fixed-profile software comparison.

This evaluates configuration compliance and strategy differentiation only.
It is not a human-subject study and does not measure learning outcomes.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from dialogue_manager import DialogueManager
from operational_decomposer import OperationalV8Decomposer
from user_model import UserModel

PROFILES = {
    "beginner": {"verbosity": "detailed", "pace": "patient", "preferred_modality": "audio", "fractions": 0.25, "cognitive_load": 0.25, "frustration_level": 0.05},
    "intermediate": {"verbosity": "normal", "pace": "normal", "preferred_modality": "verbal", "fractions": 0.55, "cognitive_load": 0.35, "frustration_level": 0.05},
    "expert": {"verbosity": "concise", "pace": "fast", "preferred_modality": "tactile", "fractions": 0.90, "cognitive_load": 0.25, "frustration_level": 0.0},
    "stressed_beginner": {"verbosity": "detailed", "pace": "patient", "preferred_modality": "audio", "fractions": 0.25, "cognitive_load": 0.85, "frustration_level": 0.45},
    "stressed_expert": {"verbosity": "concise", "pace": "fast", "preferred_modality": "tactile", "fractions": 0.90, "cognitive_load": 0.80, "frustration_level": 0.40},
}


def _make_user(user_id: str, profile: dict, data_dir: str) -> UserModel:
    user = UserModel(user_id, data_dir=data_dir)
    for key in ("verbosity", "pace", "preferred_modality"):
        user.set_preference(key, profile[key])
    user.set_knowledge("fractions", profile["fractions"])
    user.profile["cognitive_state"]["cognitive_load"] = profile["cognitive_load"]
    user.profile["cognitive_state"]["frustration_level"] = profile["frustration_level"]
    return user


def run_comparison() -> dict:
    parser = OperationalV8Decomposer()
    ast = parser.decompose(r"\frac{x^2+1}{x-3}")
    manager = DialogueManager()
    adaptive_rows = []
    baseline_rows = []

    with tempfile.TemporaryDirectory(prefix="mathaccess_adaptation_") as tmp:
        for name, profile in PROFILES.items():
            adaptive_user = _make_user(f"adaptive_{name}", profile, str(Path(tmp) / "adaptive"))
            adaptive = manager.decide("explain the fraction", ast, adaptive_user)
            settings = adaptive["adaptation"]
            exact_match = all(settings[k] == profile[k] for k in ("verbosity", "pace", "preferred_modality")) and abs(settings["knowledge_level"] - profile["fractions"]) < 1e-9
            adaptive_rows.append({
                "profile": name,
                "strategy": adaptive["strategy"],
                "verbosity": settings["verbosity"],
                "pace": settings["pace"],
                "preferred_modality": settings["preferred_modality"],
                "knowledge_level": settings["knowledge_level"],
                "profile_configuration_match": exact_match,
            })

            fixed = {"verbosity": "normal", "pace": "normal", "preferred_modality": "verbal", "fractions": 0.55, "cognitive_load": 0.30, "frustration_level": 0.0}
            baseline_user = _make_user(f"baseline_{name}", fixed, str(Path(tmp) / "baseline"))
            baseline = manager.decide("explain the fraction", ast, baseline_user)
            baseline_settings = baseline["adaptation"]
            baseline_rows.append({
                "profile": name,
                "strategy": baseline["strategy"],
                "verbosity": baseline_settings["verbosity"],
                "pace": baseline_settings["pace"],
                "preferred_modality": baseline_settings["preferred_modality"],
                "knowledge_level": baseline_settings["knowledge_level"],
                "profile_configuration_match": all(baseline_settings[k] == profile[k] for k in ("verbosity", "pace", "preferred_modality")) and abs(baseline_settings["knowledge_level"] - profile["fractions"]) < 1e-9,
            })

    def summarize(rows):
        return {
            "profile_configuration_matches": sum(r["profile_configuration_match"] for r in rows),
            "profile_configuration_match_rate": sum(r["profile_configuration_match"] for r in rows) / len(rows),
            "distinct_strategies": len({r["strategy"] for r in rows}),
            "strategy_counts": {strategy: sum(r["strategy"] == strategy for r in rows) for strategy in sorted({r["strategy"] for r in rows})},
        }

    return {
        "experiment": "adaptive_vs_fixed_configuration_software_comparison",
        "profiles": len(PROFILES),
        "task": "explain the fraction in a fixed expression",
        "adaptive": {"summary": summarize(adaptive_rows), "profile_results": adaptive_rows},
        "non_adaptive_fixed_baseline": {"summary": summarize(baseline_rows), "profile_results": baseline_rows},
        "scope_note": "Deterministic software configuration test only; not a human-subject study and not evidence of improved learning outcomes.",
    }


if __name__ == "__main__":
    result = run_comparison()
    print(json.dumps(result, indent=2))
