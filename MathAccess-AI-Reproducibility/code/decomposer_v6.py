"""SemanticDecomposerV6: policy-confirmed conservative taxonomy release.

V6 freezes the user-approved expression-only annotation rule for derivative
component symbols: P and Q are Variables unless the supplied source context
explicitly defines them as functions or applies them to arguments.

The V5 taxonomy correction is retained (summation maps to Operator). V6 does
not add expression-specific heuristics for the other held-out disagreements.
"""
from __future__ import annotations
from typing import Any
from decomposer_v5 import decompose as _decompose_v5, collect_types as _collect_v5


def decompose(latex: str) -> dict[str, Any]:
    ast = _decompose_v5(latex)
    ast.setdefault("metadata", {})["parser_version"] = "6.0-policy-confirmed"
    ast["metadata"]["taxonomy_policy"] = "expression-only-v1"
    return ast


def collect_types(ast: dict[str, Any]) -> set[str]:
    return set(_collect_v5(ast))
