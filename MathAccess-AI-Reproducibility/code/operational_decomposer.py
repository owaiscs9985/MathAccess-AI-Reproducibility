"""Operational adapter for SemanticDecomposerV8.

V8 supplies the navigable tree and expression-level taxonomy labels. This
adapter adds stable IDs and, where the V8 label normalizer emits a contextual
label without an exact tree node, adds a clearly marked span-backed overlay
node for the supported patterns. Overlay nodes are annotations, not claims of
full mathematical AST topology.
"""
from __future__ import annotations

import re
from typing import Any

from decomposer_v8 import decompose as decompose_v8, collect_types


def _walk_assign_ids(node: dict[str, Any], counter: list[int], depth: int = 1) -> tuple[int, int]:
    counter[0] += 1
    node["id"] = f"n{counter[0]}"
    node.setdefault("metadata", {})
    children = node.get("children", [])
    max_depth = depth
    for child in children:
        _, child_depth = _walk_assign_ids(child, counter, depth + 1)
        max_depth = max(max_depth, child_depth)
    return counter[0], max_depth


def _matching_brace(source: str, start: int) -> int | None:
    if start >= len(source) or source[start] != "{":
        return None
    depth = 0
    for i in range(start, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return i + 1
    return None


def _group_spans(source: str) -> list[tuple[int, int]]:
    spans = []
    stack = []
    for i, char in enumerate(source):
        if char == "(":
            stack.append(i)
        elif char == ")" and stack:
            start = stack.pop()
            body = source[start + 1:i]
            if not re.search(r"[+\-*/]|\\(?:cdot|times|div)", body):
                continue
            prefix = source[:start]
            trimmed = prefix.rstrip()
            # A variable followed by parentheses is only treated as a group
            # here when it is coefficient multiplication or an integral body.
            coefficient_variable = bool(re.search(r"\d\s*[A-Za-z]$", trimmed))
            integral_body = bool(re.search(r"\\(?:int|iint|iiint|oint)(?![A-Za-z]).*$", prefix))
            if coefficient_variable or integral_body:
                spans.append((start, i + 1))
    return spans


def _function_spans(source: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    # Radical commands, including indexed radicals.
    for match in re.finditer(r"\\sqrt(?:\[[^\]]*\])?\s*\{", source):
        end = _matching_brace(source, match.end() - 1)
        if end is not None:
            spans.append((match.start(), end))
    # Absolute-value notation. Pair delimiters from left to right.
    bars = [m.start() for m in re.finditer(r"(?<!\\)\|", source)]
    for i in range(0, len(bars) - 1, 2):
        spans.append((bars[i], bars[i + 1] + 1))
    # Named operators, represented by the operator-name token itself.
    for match in re.finditer(r"\\operatorname\s*\{[^{}]+\}", source):
        spans.append((match.start(), match.end()))
    # Factorial annotation spans the immediately preceding simple atom and '!'.
    for match in re.finditer(r"([A-Za-z0-9])!", source):
        spans.append((match.start(), match.end()))
    return sorted(set(spans))


def _add_overlay_nodes(ast: dict[str, Any], source: str, labels: list[str], counter: list[int]) -> None:
    candidates: list[tuple[str, int, int]] = []
    existing_types = set()
    stack = [ast]
    while stack:
        node = stack.pop()
        existing_types.add(node.get("type"))
        stack.extend(node.get("children", []))

    if "Group" in labels and "Group" not in existing_types:
        candidates.extend(("Group", start, end) for start, end in _group_spans(source))
    if "Function" in labels and "Function" not in existing_types:
        candidates.extend(("Function", start, end) for start, end in _function_spans(source))

    # Attach each overlay under the narrowest existing node that contains its
    # source span. The node is explicitly marked as a taxonomy overlay.
    for label, start, end in candidates:
        parents = []
        stack = [ast]
        while stack:
            node = stack.pop()
            span = node.get("span")
            if span and span[0] <= start and end <= span[1] and span != [start, end]:
                parents.append((span[1] - span[0], node))
            stack.extend(node.get("children", []))
        parent = min(parents, key=lambda item: item[0])[1] if parents else ast
        counter[0] += 1
        parent.setdefault("children", []).append({
            "type": label,
            "value": source[start:end],
            "span": [start, end],
            "id": f"n{counter[0]}",
            "children": [],
            "metadata": {
                "synthetic_taxonomy_overlay": True,
                "overlay_reason": "expression-level V8 label had no exact node in the parsed tree",
            },
        })


def _tree_stats(root: dict[str, Any]) -> tuple[int, int]:
    count = 0
    max_depth = 0
    stack = [(root, 1)]
    while stack:
        node, depth = stack.pop()
        count += 1
        max_depth = max(max_depth, depth)
        stack.extend((child, depth + 1) for child in node.get("children", []))
    return count, max_depth


class OperationalV8Decomposer:
    """V8 parser with stable IDs and navigable taxonomy annotations."""

    def __init__(self, use_llm: bool = False):
        if use_llm:
            raise ValueError("OperationalV8Decomposer is rule-based; use_llm must be False")
        self.use_llm = False

    def decompose(self, latex: str) -> dict[str, Any]:
        source = latex.strip()
        ast = decompose_v8(source)
        counter = [0]
        _walk_assign_ids(ast, counter)
        labels = sorted(collect_types(ast))
        _add_overlay_nodes(ast, source, labels, counter)

        node_ids_by_type: dict[str, list[str]] = {}
        stack = [ast]
        while stack:
            current = stack.pop()
            node_ids_by_type.setdefault(current.get("type", ""), []).append(current["id"])
            stack.extend(current.get("children", []))

        node_count, max_depth = _tree_stats(ast)
        ast["_source"] = source
        ast["_node_count"] = node_count
        ast["_max_depth"] = max_depth
        ast.setdefault("metadata", {}).update({
            "operational_adapter": "OperationalV8Decomposer-1.3-overlay",
            "navigation_ast_backend": "SemanticDecomposerV8",
            "taxonomy_backend": "SemanticDecomposerV8",
            "taxonomy_policy": "expression-only-v2",
            "taxonomy_labels": labels,
            "taxonomy_node_ids": {label: node_ids_by_type.get(label, []) for label in labels},
            "taxonomy_labels_without_exact_navigation_node": [
                label for label in labels if not node_ids_by_type.get(label)
            ],
            "taxonomy_overlay_node_ids": [
                node["id"] for node in self._flatten(ast)
                if node.get("metadata", {}).get("synthetic_taxonomy_overlay")
            ],
            "taxonomy_scope": "expression-level label presence; overlay nodes localize supported contextual patterns but do not validate complete AST topology",
        })
        return ast

    @staticmethod
    def _flatten(root: dict[str, Any]) -> list[dict[str, Any]]:
        result = []
        stack = [root]
        while stack:
            node = stack.pop()
            result.append(node)
            stack.extend(node.get("children", []))
        return result

    def to_json(self, ast: dict[str, Any], pretty: bool = True) -> str:
        import json
        return json.dumps(ast, indent=2 if pretty else None)
