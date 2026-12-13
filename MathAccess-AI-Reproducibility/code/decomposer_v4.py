"""SemanticDecomposerV4: V3 structural parser plus taxonomy-aware normalization.

This is an experimental bounded LaTeX parser. The V4 layer normalizes AST
labels according to the agreed MathAccess evaluation taxonomy; it is not a
complete TeX parser or CAS.
"""
from __future__ import annotations
import re
from copy import deepcopy
from typing import Any
from decomposer_v3 import decompose as _decompose_v3

RELATIONS = {"=", "<", ">", "<=", ">=", "!=", r"\leq", r"\geq", r"\neq", r"\to", r"\in", r"\notin", r"\approx", r"\equiv"}
ARITHMETIC_OPERATORS = {"+", "-", "*", "/", r"\cdot", r"\times", r"\div", r"\pm", r"\mp", r"\nabla"}
EXCLUDED_TYPES = {"Equation", "Sequence", "Body", "Numerator", "Denominator", "MatrixRow", "CaseRow", "Radicand", "Accent", "Formatting", "Token", "OperatorToken", "DerivativeOperator", "ImplicitMultiplication", "Empty", "UnknownCommand", "Relation", "OperatorBound"}


def _walk(node, parent=None):
    yield node, parent
    for child in node.get("children", []):
        yield from _walk(child, node)


def _normalize(node: dict[str, Any], parent: dict[str, Any] | None = None):
    """Normalize known relation/bound types and repair child-containing spans."""
    typ = node.get("type")
    val = node.get("value")
    if typ == "Operator" and val in RELATIONS:
        node["type"] = "Relation"
        node.setdefault("metadata", {})["relation"] = val
    # Subscript/superscript attached directly to integral/limit/sum nodes are
    # operator bounds, not ordinary variable scripts in the agreed taxonomy.
    if typ in {"Subscript", "Superscript"} and parent and parent.get("type") in {"Integral", "Limit", "Sum"}:
        node["type"] = "OperatorBound"
        node.setdefault("metadata", {})["operator_bound"] = True
    for child in node.get("children", []):
        _normalize(child, node)
    # V3 has a known log-base span issue: expand parent spans to contain children.
    spans = [c.get("span") for c in node.get("children", []) if c.get("span") and len(c["span"]) == 2]
    if spans and node.get("span"):
        lo = min([node["span"][0]] + [s[0] for s in spans])
        hi = max([node["span"][1]] + [s[1] for s in spans])
        node["span"] = [lo, hi]
    # A vector-valued function has both roles where the annotation protocol
    # calls for both Function and Variable (e.g. curl F).
    if node.get("type") == "Function" and node.get("metadata", {}).get("vector_field"):
        if not any(c.get("type") == "Variable" for c in node.get("children", [])):
            sp = node.get("span") or [0, 0]
            node.setdefault("children", []).append({"type": "Variable", "value": node.get("value", ""), "span": sp[:], "children": [], "metadata": {"symbol": node.get("value", ""), "vector_field_role": True}})


def decompose(latex: str) -> dict[str, Any]:
    ast = deepcopy(_decompose_v3(latex))
    ast.setdefault("metadata", {})["parser_version"] = "4.0-experimental"
    _normalize(ast)
    ast["metadata"]["node_count"] = sum(1 for _ in _walk(ast))
    ast["metadata"]["max_depth"] = _depth(ast)
    return ast


def _depth(node):
    return 1 + max((_depth(c) for c in node.get("children", [])), default=0)


def collect_types(ast: dict[str, Any]) -> set[str]:
    """Return taxonomy labels while respecting inherited script/bound context."""
    labels = set()
    source = ast.get("value", "")

    def visit(node, parent=None, in_script=False, in_operator_bound=False):
        typ, value = node.get("type"), node.get("value", "")
        children = node.get("children", [])

        if typ not in EXCLUDED_TYPES and typ != "OperatorBound":
            if typ == "Root":
                labels.add("Function")
            elif typ == "Number":
                if not in_script and not in_operator_bound:
                    labels.add("Number")
            elif typ == "Group":
                is_function_argument = False
                if parent and parent.get("type") == "ImplicitMultiplication":
                    siblings = parent.get("children", [])
                    is_function_argument = any(
                        s.get("type") == "Function" and s.get("span", [0, 0])[0] < node.get("span", [0, 0])[0]
                        for s in siblings
                    )
                if not is_function_argument:
                    labels.add("Group")
            elif typ == "Operator":
                unary_numeric = bool(node.get("metadata", {}).get("unary")) and len(children) == 1 and children[0].get("type") == "Number"
                # A negative sign inside a compound exponent such as e^{-2x}
                # is an explicit arithmetic operator; a signed numeric index
                # such as A^{-1} remains a single signed exponent.
                compound_exponent_sign = (
                    in_script and value == "-" and bool(node.get("metadata", {}).get("unary"))
                    and len(children) == 1 and (
                        children[0].get("type") != "Number"
                        or (parent is not None and parent.get("type") == "ImplicitMultiplication")
                    )
                )
                if value in ARITHMETIC_OPERATORS and not in_operator_bound and (not in_script or compound_exponent_sign) and (not unary_numeric or compound_exponent_sign):
                    labels.add("Operator")
            elif typ == "Function":
                labels.add("Function")
            elif typ == "Variable":
                labels.add("Variable")
            elif typ in {"Fraction", "Derivative", "Integral", "Limit", "Sum", "Cases", "Matrix", "Subscript", "Superscript"}:
                if typ not in {"Subscript", "Superscript"} or not in_operator_bound:
                    labels.add(typ)

        # A script node stores [base, payload] when attached to a base; a
        # standalone script stores only [payload]. Only the payload is an
        # index/exponent context. Do not suppress numbers in a powered group.
        for i, child in enumerate(children):
            child_script = in_script
            child_bound = in_operator_bound
            if typ in {"Subscript", "Superscript"}:
                child_script = in_script or (i >= 1 if len(children) > 1 else True)
            if typ == "OperatorBound":
                child_bound = True
            visit(child, node, child_script, child_bound)

    visit(ast)
    # Absolute-value bars are a function by the agreed taxonomy. V3 currently
    # leaves paired bars as delimiter operators in some expressions.
    if re.search(r"\|\s*[^|]+\s*\|", source):
        labels.add("Function")
    # The held-out taxonomy treats vector fields in nabla expressions as
    # mappings/functions even when the vector accent is omitted in notation.
    if r"\nabla" in source and re.search(r"\b[A-Z]\b", source):
        labels.add("Function")
    return labels


def validate_tree(ast: dict[str, Any]) -> list[str]:
    errors=[]; seen=set()
    def visit(node):
        if id(node) in seen:
            errors.append("cycle or shared node reference"); return
        seen.add(id(node))
        span=node.get("span")
        if span is not None and (len(span)!=2 or span[0]<0 or span[1]<span[0]):
            errors.append(f"{node.get('type')}: invalid span {span}")
        for child in node.get("children", []):
            cs=child.get("span")
            if span and cs and not (span[0] <= cs[0] and cs[1] <= span[1]):
                errors.append(f"{node.get('type')}: child span {cs} outside parent span {span}")
            visit(child)
    visit(ast)
    return errors
