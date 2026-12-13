"""SemanticDecomposerV8: targeted taxonomy normalization from V7 adjudication.

This is an experimental, bounded LaTeX label-normalization layer. It does not
replace the operational parser and does not claim complete AST correctness.
"""
from __future__ import annotations
import re
from copy import deepcopy
from typing import Any
from decomposer_v7 import decompose as _decompose_v7, collect_types as _collect_v7


def decompose(latex: str) -> dict[str, Any]:
    ast = deepcopy(_decompose_v7(latex))
    ast.setdefault("metadata", {})["parser_version"] = "8.0-experimental-adjudication-normalization"
    ast["metadata"]["taxonomy_policy"] = "expression-only-v2"
    ast["metadata"]["limitations"] = "Label normalization layer; not a complete LaTeX grammar or fully validated semantic AST."
    return ast


def collect_types(ast: dict[str, Any]) -> set[str]:
    source = ast.get("value", "")
    labels = set(_collect_v7(ast))

    # Explicitly named operators/functions are Function under the agreed inventory.
    if re.search(r"\\operatorname\s*\{\s*[A-Za-z]+\s*\}", source):
        labels.add("Function")

    # Angle-bracket tuple delimiters are Group in this benchmark's taxonomy.
    if re.search(r"\\langle.*?\\rangle", source, re.S):
        labels.add("Group")

    # Evaluation-at notation is not an ordinary subscript.
    if re.search(r"\\right\s*\\?\|?\s*_\s*\{?[^}]+\}?", source):
        labels.discard("Subscript")

    # Big-product bounds are operator bounds, like summation and limit bounds.
    if re.search(r"\\prod\s*_(?:\{[^}]*\}|[^\s^]+)\s*\^(?:\{[^}]*\}|[^\s]+)", source):
        labels.discard("Superscript")

    # A bare vector-marked symbol is a Variable, not a Function. Preserve
    # Function where an explicit argument list follows the vector symbol.
    if re.search(r"\\vec\s*\{\s*[A-Za-z]\s*\}", source):
        explicit_vector_application = re.search(r"\\vec\s*\{\s*[A-Za-z]\s*\}\s*\(", source)
        if not explicit_vector_application:
            # Do not suppress other explicit named functions in the same expression.
            if not re.search(r"\\(?:sin|cos|tan|log|ln|sqrt|operatorname)\b", source):
                labels.discard("Function")

    # A bare differentiated symbol such as partial^3 f is Variable under the
    # expression-only policy unless it is explicitly applied to arguments.
    if re.search(r"\\partial(?:\s*\^\s*(?:\{[^}]+\}|\d+))?\s*f\b", source) and not re.search(r"\bf\s*\(", source):
        if not re.search(r"\\(?:sin|cos|tan|log|ln|sqrt|operatorname)\b", source):
            labels.discard("Function")

    # Numeric coefficient followed by a symbol and grouping parentheses is
    # implicit multiplication plus Group, not function application.
    if re.search(r"(?:^|[^A-Za-z])\d+\s*[A-Za-z]\s*\(", source):
        labels.discard("Function")
        labels.add("Group")

    # Parentheses used only as function-argument delimiters, script braces,
    # or matrix-environment delimiters are not independent Group labels.
    has_explicit_group = bool(
        re.search(r"\([^()]*[+\-*/][^()]*\)", source)
        or re.search(r"\\langle.*?\\rangle", source, re.S)
        or re.search(r"\\partial\s*\(", source)
        or re.search(r"\\left\s*\(", source)
        or re.search(r"\\frac\s*\{d\}\s*\{d[A-Za-z]\}\s*\(", source)
    )
    if not has_explicit_group and ("Group" in labels):
        labels.discard("Group")

    # Integral integrands in explicit parentheses are grouping, not function
    # application. Recover visible labels from the integrand's local content.
    integral_matches = list(re.finditer(r"\\(?:iint|iiint|oint|int)(?![A-Za-z])(?:(?!\\(?:iint|iiint|oint|int)).)*?\(([^()]*)\)", source, re.S))
    integral_matches = [
        match for match in integral_matches
        if not re.search(r"\\(?:sin|cos|tan|log|ln|exp)\s*\([^()]*\)$", match.group(0))
    ]
    if integral_matches:
        labels.add("Group")
        for match in integral_matches:
            body = match.group(1)
            if re.search(r"[+\-*/]", body):
                labels.add("Operator")
            number_body = re.sub(r"\^\s*(?:\{[^}]+\}|\d+)", "", body)
            number_body = re.sub(r"_\s*(?:\{[^}]+\}|\d+)", "", number_body)
            if re.search(r"\d+(?:\.\d+)?", number_body):
                labels.add("Number")
            if re.search(r"\^\s*(?:\{[^}]+\}|\d+)", body):
                labels.add("Superscript")
        # Remove false Function inferred from integrand parentheses unless a
        # separately explicit function/operator is present.
        if not re.search(r"\\(?:sin|cos|tan|log|ln|sqrt|operatorname)\b", source):
            labels.discard("Function")

    # Factorial is classified as Function in the supplied annotation rationale.
    if "!" in source:
        labels.add("Function")

    return labels
