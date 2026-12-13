"""
MathAccess-AI: Semantic Decomposer Agent
Converts LaTeX math expressions into navigable Abstract Semantic Trees (AST).
Supports rule-based parsing and LLM backend (Groq/Ollama).
"""

import json
import re
from utils import setup_logger, Timer, save_json, count_nodes, ast_depth

logger = setup_logger("decomposer")


class SemanticDecomposer:
    """Converts LaTeX math expressions into an Abstract Semantic Tree (AST)."""

    def __init__(self, use_llm: bool = False):
        self.use_llm = use_llm
        self.node_counter = 0
        if self.use_llm:
            self._load_llm()
        else:
            logger.info("Using rule-based parser (no LLM required)")

    # -----------------------------------------------------------------
    # PUBLIC API
    # -----------------------------------------------------------------

    def decompose(self, latex: str) -> dict:
        """Main entry point. Takes a LaTeX string and returns an AST."""
        logger.info(f"Decomposing: {latex}")
        self.node_counter = 0
        with Timer("Decomposition"):
            latex = latex.strip()
            if self.use_llm:
                ast = self._llm_decompose(latex)
            else:
                ast = self._rule_based_decompose(latex)
            ast["_source"] = latex
            ast["_node_count"] = count_nodes(ast)
            ast["_max_depth"] = ast_depth(ast)
        logger.info(f"AST built: {ast['_node_count']} nodes, depth {ast['_max_depth']}")
        return ast

    def to_json(self, ast: dict, pretty: bool = True) -> str:
        if pretty:
            return json.dumps(ast, indent=2)
        return json.dumps(ast)

    def save_ast(self, ast: dict, filepath: str) -> None:
        save_json(ast, filepath)
        logger.info(f"AST saved to {filepath}")

    # -----------------------------------------------------------------
    # RULE-BASED PARSER
    # -----------------------------------------------------------------

    def _rule_based_decompose(self, latex: str) -> dict:
        root = self._new_node("Equation", latex)
        self._parse_expression(latex, root)
        return root

    def _parse_expression(self, expr: str, parent: dict) -> None:
        """Recursively parse an expression string into AST nodes."""
        expr = expr.strip()
        if not expr:
            return

        # 1. Matrices
        if "\\begin{pmatrix}" in expr or "\\begin{bmatrix}" in expr:
            self._parse_matrix(expr, parent)
            return

        # 2. Integrals
        if "\\int" in expr:
            self._parse_integral(expr, parent)
            return

        # 3. Limits
        if "\\lim" in expr:
            self._parse_limit(expr, parent)
            return

        # 4. Cases (piecewise)
        if "\\begin{cases}" in expr:
            self._parse_cases(expr, parent)
            return

        # 5. Fractions
        if "\\frac" in expr:
            self._parse_fraction(expr, parent)
            return

        # 6. Addition at top level
        parts = self._split_at_top_level(expr, '+')
        if len(parts) > 1:
            self._parse_nary_operator(parts, '+', parent)
            return

        # 7. Subtraction at top level
        parts = self._split_at_top_level(expr, '-')
        if len(parts) > 1:
            if parts[0] == "":
                parts = ["-" + parts[1]] + parts[2:]
                if len(parts) == 1:
                    child = self._new_node("Number", parts[0])
                    parent["children"].append(child)
                    return
            self._parse_nary_operator(parts, '-', parent)
            return

        # 8. Superscripts
        if '^' in expr:
            self._parse_superscript(expr, parent)
            return

        # 9. Subscripts
        if '_' in expr:
            self._parse_subscript(expr, parent)
            return

        # 10. Bracketed groups
        if expr.startswith("\\left(") or expr.startswith("("):
            self._parse_bracketed(expr, parent)
            return

        # 11. Functions (sin, cos, ln, det, etc.)
        func_match = re.match(r'\\([a-zA-Z]+)\(', expr)
        if func_match:
            func_name = func_match.group(1)
            func_node = self._new_node("Function", func_name)
            func_node["metadata"]["function"] = func_name
            # Extract argument
            arg_match = re.search(r'\\([a-zA-Z]+)\((.+)\)', expr)
            if arg_match:
                self._parse_expression(arg_match.group(2), func_node)
            parent["children"].append(func_node)
            return

        # 12. Base case: simple term
        cleaned = expr.strip().rstrip("}").lstrip("{")
        if cleaned:
            node_type = self._classify_term(cleaned)
            child = self._new_node(node_type, cleaned)
            parent["children"].append(child)

    # -----------------------------------------------------------------
    # NEW PARSE METHODS FOR ADVANCED NOTATION
    # -----------------------------------------------------------------

    def _parse_matrix(self, expr: str, parent: dict) -> None:
        """Parse \begin{pmatrix}...\end{pmatrix} as Matrix."""
        matrix_node = self._new_node("Matrix", expr[:50])
        match = re.search(r'\\begin\{pmatrix\}(.+?)\\end\{pmatrix\}', expr, re.DOTALL)
        if not match:
            match = re.search(r'\\begin\{bmatrix\}(.+?)\\end\{bmatrix\}', expr, re.DOTALL)
        if match:
            content = match.group(1)
            rows = [r.strip() for r in content.split("\\\\") if r.strip()]
            matrix_node["metadata"]["rows"] = rows
            # Parse each row's cells
            for row in rows:
                cells = [c.strip() for c in row.split("&")]
                for cell in cells:
                    self._parse_expression(cell, matrix_node)
        parent["children"].append(matrix_node)

    def _parse_integral(self, expr: str, parent: dict) -> None:
        """Parse \int_{a}^{b} expression dx as Integral."""
        integral_node = self._new_node("Integral", expr[:50])
        
        # Extract limits
        lower_match = re.search(r'\\int_\{([^}]+)\}', expr)
        upper_match = re.search(r'\\int[^_]*\^\{([^}]+)\}', expr)
        if lower_match:
            integral_node["metadata"]["lower"] = lower_match.group(1)
        if upper_match:
            integral_node["metadata"]["upper"] = upper_match.group(1)
        
        # Parse the integrand (after \int and limits, before dx)
        after_int = re.sub(r'\\int(_\{[^}]+\})?(\^\{[^}]+\})?', '', expr, count=1)
        after_int = re.sub(r'\s*d[xX]\s*$', '', after_int.strip())
        if after_int:
            self._parse_expression(after_int, integral_node)
        
        parent["children"].append(integral_node)

    def _parse_limit(self, expr: str, parent: dict) -> None:
        """Parse \lim_{var \to value} expression as Limit."""
        limit_node = self._new_node("Limit", expr[:50])
        
        # Extract variable and approach value
        sub_match = re.search(r'\\lim_\{([^}]+)\}', expr)
        if sub_match:
            sub_content = sub_match.group(1)
            if "\\to" in sub_content:
                parts = sub_content.split("\\to")
                limit_node["metadata"]["variable"] = parts[0].strip()
                limit_node["metadata"]["approaches"] = parts[1].strip()
        
        # Parse the expression after \lim_{...}
        after_sub = re.sub(r'\\lim_\{[^}]+\}', '', expr, count=1)
        if after_sub.strip():
            self._parse_expression(after_sub.strip(), limit_node)
        
        parent["children"].append(limit_node)

    def _parse_cases(self, expr: str, parent: dict) -> None:
        """Parse \begin{cases}...\end{cases} as Cases."""
        cases_node = self._new_node("Cases", expr[:50])
        match = re.search(r'\\begin\{cases\}(.+?)\\end\{cases\}', expr, re.DOTALL)
        if match:
            content = match.group(1)
            branches = [b.strip() for b in content.split("\\\\") if b.strip()]
            cases_node["metadata"]["branches"] = len(branches)
            for branch in branches:
                # Split branch into expression and condition
                parts = re.split(r'&', branch)
                if len(parts) >= 1:
                    self._parse_expression(parts[0].strip(), cases_node)
        parent["children"].append(cases_node)

    # -----------------------------------------------------------------
    # EXISTING PARSE METHODS
    # -----------------------------------------------------------------

    def _split_at_top_level(self, expr: str, operator: str) -> list:
        parts = []
        current = ""
        depth = 0
        for char in expr:
            if char == '{':
                depth += 1
                current += char
            elif char == '}':
                depth -= 1
                current += char
            elif char == operator and depth == 0:
                if operator == '-' and current == "":
                    current += char
                else:
                    parts.append(current.strip())
                    current = ""
            else:
                current += char
        if current.strip():
            parts.append(current.strip())
        return parts

    def _parse_nary_operator(self, parts: list, op: str, parent: dict) -> None:
        if len(parts) == 1:
            self._parse_expression(parts[0], parent)
            return
        left = parts[0]
        right_parts = parts[1:]
        op_node = self._new_node("Operator", op)
        op_node["metadata"]["operator"] = op
        self._parse_expression(left, op_node)
        if len(right_parts) == 1:
            self._parse_expression(right_parts[0], op_node)
        else:
            self._parse_nary_operator(right_parts, op, op_node)
        parent["children"].append(op_node)

    def _parse_fraction(self, expr: str, parent: dict) -> None:
        frac_start = expr.index("\\frac")
        after_frac = expr[frac_start + 5:].strip()
        if after_frac.startswith("{"):
            num_end = self._find_matching_brace(after_frac, 0)
            numerator = after_frac[1:num_end]
            after_num = after_frac[num_end + 1:].strip()
        else:
            numerator = after_frac[0]
            after_num = after_frac[1:].strip()
        if after_num.startswith("{"):
            den_end = self._find_matching_brace(after_num, 0)
            denominator = after_num[1:den_end]
        else:
            denominator = after_num[0] if after_num else ""
        frac_node = self._new_node("Fraction", f"\\frac{{{numerator}}}{{{denominator}}}")
        num_node = self._new_node("Numerator", numerator)
        self._parse_expression(numerator, num_node)
        frac_node["children"].append(num_node)
        den_node = self._new_node("Denominator", denominator)
        self._parse_expression(denominator, den_node)
        frac_node["children"].append(den_node)
        parent["children"].append(frac_node)

    def _parse_superscript(self, expr: str, parent: dict) -> None:
        idx = expr.index('^')
        base = expr[:idx].strip()
        after = expr[idx + 1:].strip()
        if after.startswith('{'):
            end = self._find_matching_brace(after, 0)
            exponent = after[1:end]
        else:
            exponent = after[0]
        sup_node = self._new_node("Superscript", f"{base}^{{{exponent}}}")
        base_node = self._new_node("Base", base)
        exp_node = self._new_node("Exponent", exponent)
        sup_node["children"].append(base_node)
        sup_node["children"].append(exp_node)
        parent["children"].append(sup_node)

    def _parse_subscript(self, expr: str, parent: dict) -> None:
        idx = expr.index('_')
        base = expr[:idx].strip()
        after = expr[idx + 1:].strip()
        if after.startswith('{'):
            end = self._find_matching_brace(after, 0)
            sub = after[1:end]
        else:
            sub = after[0]
        sub_node = self._new_node("Subscript", f"{base}_{{{sub}}}")
        base_node = self._new_node("Base", base)
        sub_child = self._new_node("Subscript", sub)
        sub_node["children"].append(base_node)
        sub_node["children"].append(sub_child)
        parent["children"].append(sub_node)

    def _parse_bracketed(self, expr: str, parent: dict) -> None:
        if expr.startswith("\\left("):
            start = 6
        else:
            start = 1
        end = self._find_matching_brace(expr, start - 1)
        inner = expr[start:end]
        group_node = self._new_node("Group", f"({inner})")
        self._parse_expression(inner, group_node)
        parent["children"].append(group_node)

    # -----------------------------------------------------------------
    # HELPERS
    # -----------------------------------------------------------------

    def _new_node(self, node_type: str, value: str) -> dict:
        self.node_counter += 1
        node_id = f"n{self.node_counter}"
        return {
            "type": node_type, "id": node_id, "value": value,
            "children": [], "metadata": {}
        }

    def _classify_term(self, term: str) -> str:
        term = term.strip()
        if re.match(r'^-?\d+(\.\d+)?$', term):
            return "Number"
        if re.match(r'^[a-zA-Z]$', term):
            return "Variable"
        if term in ["+", "-", "*", "=", "<", ">"]:
            return "Operator"
        return "Expression"

    def _find_matching_brace(self, text: str, start: int) -> int:
        if start >= len(text) or text[start] != "{":
            return start
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    return i
        return len(text) - 1

    # -----------------------------------------------------------------
    # LLM-BASED DECOMPOSER
    # -----------------------------------------------------------------

    def _load_llm(self):
        """Enable LLM mode."""
        self.use_llm = True
        logger.info("LLM mode enabled")

    def _llm_decompose(self, latex: str) -> dict:
        """Use Ollama/Groq LLM to parse LaTeX into AST."""
        prompt = (
            "Convert this LaTeX to a JSON Abstract Semantic Tree.\n\n"
            "LaTeX: " + latex + "\n\n"
            "Output ONLY valid JSON.\n"
            "Node types: Fraction, Superscript, Subscript, Variable, Number, "
            "Operator, Integral, Sum, Limit, Root, Function, Matrix, Cases, "
            "Group, Numerator, Denominator, Base, Exponent, Derivative.\n"
            "Every node MUST have: type, id, value, children, metadata.\n\n"
            "Now convert: " + latex + "\n\nJSON:"
        )
        try:
            # Try Ollama first (local)
            import requests
            response = requests.post(
                "http://localhost:11434/api/generate",
                json={"model": "llama3.2:3b", "prompt": prompt, "stream": False},
                timeout=60
            )
            raw = response.json()["response"]
            json_match = re.search(r'\{.*\}', raw, re.DOTALL)
            if json_match:
                ast = json.loads(json_match.group())
                logger.info("LLM decomposition successful via Ollama")
                return ast
        except Exception as e:
            logger.warning(f"Ollama LLM failed: {e}")

        logger.info("Falling back to rule-based parser")
        return self._rule_based_decompose(latex)


# =====================================================================
# TEST
# =====================================================================
if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  MathAccess-AI: Semantic Decomposer Test")
    print("=" * 60 + "\n")

    d = SemanticDecomposer(use_llm=False)

    test_expressions = [
        "x^2 + 1",
        "\\frac{a}{b}",
        "\\int_0^1 x^2 dx",
        "\\lim_{x \\to 0} \\frac{\\sin x}{x}",
        "\\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix}",
        "f(x) = \\begin{cases} x^2 & x \\geq 0 \\\\ -x & x < 0 \\end{cases}",
    ]

    for expr in test_expressions:
        ast = d.decompose(expr)
        print(f"  {expr[:40]:40s} → {ast['_node_count']:2d} nodes")
        for child in ast.get("children", []):
            print(f"      └── {child['type']}")

    print("\n" + "=" * 60)
    print("  Test complete!")
    print("=" * 60 + "\n")