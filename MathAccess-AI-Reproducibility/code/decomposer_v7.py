"""SemanticDecomposerV7: conservative expression-only taxonomy normalization.

V7 is an experimental layer over V6. It corrects a narrow class of false
function-application decisions where a parser-attached parenthesis follows a
symbol used as a variable/index/region (m(...), k(...), D(...) in the reviewed
patterns). It does not claim a general LaTeX grammar or complete integral AST.
"""
from __future__ import annotations
import re
from copy import deepcopy
from typing import Any
from decomposer_v6 import decompose as _decompose_v6, collect_types as _collect_v6

# These are context-bound roles in the reviewed expression-only patterns,
# not a global ban on these letters being functions in other contexts.
_CONTEXT_VARIABLE_PATTERNS = (
    re.compile(r"(?:^|[^A-Za-z])\d+\s*m\s*\("),
    re.compile(r"\\sum(?:_[^\s{}]+|_\{[^}]*\})?(?:\^\{[^}]*\})?\s*k\s*\("),
    re.compile(r"\\iint\s*_\{?D\}?\s*\("),
)


def _walk(node):
    yield node
    for child in node.get("children", []):
        yield from _walk(child)


def decompose(latex: str) -> dict[str, Any]:
    ast = deepcopy(_decompose_v6(latex))
    matched = any(p.search(latex) for p in _CONTEXT_VARIABLE_PATTERNS)
    if matched:
        for node in _walk(ast):
            if node.get("type") == "Function" and node.get("value") in {"m", "k", "D"}:
                node["type"] = "Variable"
                node.setdefault("metadata", {}).pop("function", None)
                node["metadata"]["contextual_role"] = "variable_expression_only_v1"
    ast.setdefault("metadata", {})["parser_version"] = "7.0-experimental-policy-normalization"
    ast["metadata"]["taxonomy_policy"] = "expression-only-v1"
    ast["metadata"]["normalization_note"] = (
        "contextual variable/group label normalization applied"
        if matched else "no contextual normalization applied"
    )
    return ast


def collect_types(ast: dict[str, Any]) -> set[str]:
    labels = set(_collect_v6(ast))
    source = ast.get("value", "")
    # Parentheses following the contextually variable symbols above are
    # mathematical grouping, not evidence of function application.
    if any(p.search(source) for p in _CONTEXT_VARIABLE_PATTERNS):
        labels.add("Variable")
        labels.add("Group")
    # A vector-valued function's following argument tuple is function
    # notation, not an independent Group under the confirmed policy.
    if re.search(r"\\vec\s*\{\s*[A-Za-z]\s*\}\s*\(", source):
        labels.discard("Group")
    # The bounded parser can retain the +/− node under the integral's Group
    # while its collector suppresses that nested node. Recover the explicit
    # arithmetic label for a parenthesized double-integral integrand.
    m = re.search(r"\\iint\s*_\{?[^}\s]+\}?\s*\(([^()]*)\)", source)
    if m and re.search(r"[+\-]", m.group(1)):
        labels.add("Operator")
    return labels
