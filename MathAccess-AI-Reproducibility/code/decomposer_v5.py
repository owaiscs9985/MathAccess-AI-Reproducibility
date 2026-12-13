"""SemanticDecomposerV5: conservative taxonomy correction over V4.

V5 retains the V4 syntax tree and normalization. Its only automatic taxonomy
change is to map summation nodes to the allowed Operator label rather than
exposing the non-taxonomy label ``Sum``. Ambiguous expression-specific cases
from the 50-expression review are intentionally not hard-coded here.
"""
from __future__ import annotations
from typing import Any
from decomposer_v4 import decompose as _decompose_v4, collect_types as _collect_v4


def decompose(latex: str) -> dict[str, Any]:
    ast = _decompose_v4(latex)
    ast.setdefault("metadata", {})["parser_version"] = "5.0-experimental"
    return ast


def collect_types(ast: dict[str, Any]) -> set[str]:
    labels = set(_collect_v4(ast))
    has_sum = any(node.get("type") == "Sum" for node, _ in _walk(ast))
    # The agreed label inventory has no Sum class. The annotation protocol
    # consistently treats the summation symbol as an explicit Operator.
    labels.discard("Sum")
    if has_sum:
        labels.add("Operator")
    return labels


def _walk(node: dict[str, Any], parent=None):
    yield node, parent
    for child in node.get("children", []):
        yield from _walk(child, node)
