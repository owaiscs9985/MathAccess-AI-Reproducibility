"""
MathAccess-AI: Dialogue Manager Agent
Classifies user intent and decides the pedagogical strategy.
"""

import json
from utils import setup_logger, find_node_by_id, get_node_path

logger = setup_logger("dialogue_manager")


class DialogueManager:
    """
    The central decision-maker.

    Takes a user query, the AST, and the user model, then produces
    a directive that tells the system: what to do, where to focus,
    and how to present it.
    """

    # Keywords that signal each intent
    INTENT_KEYWORDS = {
        "EXPLAIN_NODE": [
            "explain", "what is", "tell me about", "describe",
            "what does", "meaning", "understand"
        ],
        "NAVIGATE_TO": [
            "go to", "move to", "focus on", "navigate", "jump to",
            "show me", "where is", "find", "numerator", "denominator",
            "exponent", "base", "inside", "left", "right"
        ],
        "NEXT_STEP": [
            "next step", "continue", "proceed", "what now",
            "solve", "simplify", "evaluate", "calculate", "compute"
        ],
        "OVERVIEW": [
            "overview", "summarize", "structure", "layout",
            "what is this", "top level", "big picture"
        ],
        "CLARIFY": [
            "repeat", "again", "what", "huh", "pardon",
            "didnt catch", "say again", "confused"
        ],
        "COMPARE": [
            "compare", "difference", "similar", "versus", "vs",
            "how does", "relate"
        ],
    }

    # Strategies based on user state
    STRATEGY_RULES = {
        # (cognitive_load, frustration) → strategy
        "low_stress": "audio_only",
        "normal": "audio_plus_verbal",
        "high_stress": "full_multimodal",
    }

    def __init__(self):
        logger.info("Dialogue Manager initialized")

    # -----------------------------------------------------------------
    # PUBLIC API
    # -----------------------------------------------------------------

    def decide(self, query: str, ast: dict, user_model) -> dict:
        """
        Main entry point. Takes a query and returns a pedagogical directive.

        Args:
            query: User's natural language query
            ast: The Abstract Semantic Tree of the current equation
            user_model: UserModel instance for personalization

        Returns:
            Directive dict with: intent, target_node_id, strategy, explanation

        Example:
            >>> dm = DialogueManager()
            >>> directive = dm.decide("explain the exponent", ast, user)
            >>> print(directive["intent"])
            'EXPLAIN_NODE'
        """
        query_lower = query.lower().strip()

        # Step 1: Classify the intent
        intent = self._classify_intent(query_lower)

        # Step 2: Find the target node in the AST
        target_node_id = self._find_target_node(query_lower, ast, intent)

        # Step 3: Choose the delivery strategy
        strategy = self._choose_strategy(user_model, intent)

        # Step 4: Build the directive
        target_node = find_node_by_id(ast, target_node_id)
        concept = self._concept_for_node(target_node)
        adaptation = user_model.get_adaptation_settings(concept) if hasattr(user_model, "get_adaptation_settings") else {}
        directive = {
            "intent": intent,
            "target_node_id": target_node_id,
            "strategy": strategy,
            "adaptation": adaptation,
            "reasoning": self._generate_reasoning(intent, target_node_id, strategy),
        }

        logger.info(f"Query: '{query}' → Intent: {intent}, "
                    f"Target: {target_node_id}, Strategy: {strategy}")
        return directive

    # -----------------------------------------------------------------
    # INTENT CLASSIFICATION
    # -----------------------------------------------------------------

    def _classify_intent(self, query: str) -> str:
        """
        Classify what the user wants to do.

        Uses keyword matching. Each intent has a set of trigger words.
        """
        scores = {}

        for intent, keywords in self.INTENT_KEYWORDS.items():
            score = 0
            weight = 2 if intent == "NEXT_STEP" else 1  # Give NEXT_STEP priority
            for kw in keywords:
                if kw in query:
                    score += (1 * weight)
            if score > 0:
                scores[intent] = score

        if not scores:
            # Default: assume they want explanation
            return "EXPLAIN_NODE"

        # Return the intent with the most keyword matches
        return max(scores, key=scores.get)

    # -----------------------------------------------------------------
    # TARGET NODE FINDING
    # -----------------------------------------------------------------

    def _find_target_node(self, query: str, ast: dict, intent: str) -> str:
        """
        Find which AST node the user is referring to.

        Uses keyword matching against node types and values.
        """
        # For OVERVIEW intent, always target the root
        if intent == "OVERVIEW":
            return ast.get("id", "root")

        # For NEXT_STEP, target the current focus area
        if intent == "NEXT_STEP":
            return ast.get("id", "root")

        # Search all nodes for matching keywords
        all_nodes = self._flatten_ast(ast)
        best_match = None
        best_score = 0

        for node in all_nodes:
            score = self._match_node_to_query(query, node)
            if score > best_score:
                best_score = score
                best_match = node

        if best_match:
            return best_match["id"]

        # Fallback: return root
        return ast.get("id", "root")

    def _match_node_to_query(self, query: str, node: dict) -> int:
        """
        Score how well a node matches the user's query.
        Higher score = better match.
        """
        score = 0
        node_type = node.get("type", "").lower()
        node_value = node.get("value", "").lower()

        # Direct match with node type
        if node_type in query:
            score += 10

        # Match with node value
        if node_value and node_value in query:
            score += 5

        # Specific type mappings
        type_keywords = {
            "fraction": ["fraction", "over", "divided"],
            "numerator": ["numerator", "top", "above"],
            "denominator": ["denominator", "bottom", "below"],
            "superscript": ["superscript", "exponent", "power", "raised"],
            "subscript": ["subscript", "index", "lower"],
            "base": ["base", "ground"],
            "integral": ["integral", "integration", "∫"],
            "sum": ["sum", "summation", "Σ"],
            "root": ["root", "square root", "√"],
            "operator": ["operator", "plus", "minus", "times"],
        }

        for node_type_key, keywords in type_keywords.items():
            if node_type_key in node_type:
                for kw in keywords:
                    if kw in query:
                        score += 8
                        break

        return score

    def _flatten_ast(self, ast: dict) -> list[dict]:
        """Get all nodes in the AST as a flat list."""
        nodes = [ast]
        for child in ast.get("children", []):
            nodes.extend(self._flatten_ast(child))
        return nodes

    # -----------------------------------------------------------------
    # STRATEGY SELECTION
    # -----------------------------------------------------------------

    def _choose_strategy(self, user_model, intent: str) -> str:
        """
        Choose the best delivery strategy based on user state and intent.

        Strategies:
        - "audio_only": Just a quick earcon or tone
        - "audio_plus_verbal": Audio cue + spoken explanation
        - "full_multimodal": Audio + tactile highlight + detailed verbal
        """
        cog = user_model.get_cognitive_state()
        prefs = user_model.get_modality_preferences()

        load = cog.get("cognitive_load", 0.3)
        frustration = cog.get("frustration_level", 0.0)
        preferred = prefs.get("preferred_modality", "audio")

        # High estimated load/frustration invokes the most supportive strategy.
        if load > 0.6 or frustration > 0.3:
            return "full_multimodal"

        # Navigation/overview emphasizes spatial or tactile orientation while
        # retaining the user's preferred primary channel where possible.
        if intent in ["NAVIGATE_TO", "OVERVIEW"]:
            if preferred == "verbal":
                return "verbal_plus_highlight"
            if preferred == "tactile":
                return "tactile_plus_audio"
            return "audio_plus_highlight"

        # For explanation tasks, respect the selected primary modality.
        if preferred == "verbal":
            return "verbal_only"
        if preferred == "tactile":
            return "tactile_plus_verbal"
        if intent in ["EXPLAIN_NODE", "COMPARE", "NEXT_STEP", "CLARIFY"]:
            return "audio_plus_verbal"
        return "audio_only"

    @staticmethod
    def _concept_for_node(node):
        if not node:
            return None
        node_type = str(node.get("type", "")).lower()
        mapping = {
            "fraction": "fractions", "numerator": "fractions", "denominator": "fractions",
            "superscript": "exponents", "exponent": "exponents", "base": "exponents",
            "function": "functions", "derivative": "derivatives", "integral": "integrals",
            "matrix": "matrices",
        }
        return mapping.get(node_type)

    # -----------------------------------------------------------------
    # HELPERS
    # -----------------------------------------------------------------

    def _generate_reasoning(self, intent: str, target: str, strategy: str) -> str:
        """Generate a human-readable explanation of the decision."""
        intent_reasons = {
            "EXPLAIN_NODE": "User wants detailed information about a specific part",
            "NAVIGATE_TO": "User wants to move focus to a different part",
            "NEXT_STEP": "User wants to advance problem-solving",
            "OVERVIEW": "User wants a structural summary",
            "CLARIFY": "User didn't understand the previous response",
            "COMPARE": "User wants to relate two parts of the expression",
        }
        return f"{intent_reasons.get(intent, 'Unknown intent')}. Using {strategy} strategy."

    def get_all_node_paths(self, ast: dict) -> dict:
        """
        Return a map of node IDs to their type paths.
        Useful for displaying navigation options.
        """
        paths = {}
        for node in self._flatten_ast(ast):
            path = get_node_path(ast, node["id"])
            paths[node["id"]] = " → ".join(path)
        return paths


# =====================================================================
# TEST
# =====================================================================
if __name__ == "__main__":
    from decomposer import SemanticDecomposer
    from user_model import UserModel

    print("\n" + "=" * 60)
    print("  MathAccess-AI: Dialogue Manager Test")
    print("=" * 60 + "\n")

    # Setup
    decomposer = SemanticDecomposer(use_llm=False)
    manager = DialogueManager()
    user = UserModel("test_user_dm")

    # Load a math expression
    latex = "\\frac{x^2 + 1}{x - 3}"
    ast = decomposer.decompose(latex)

    print(f"Expression: {latex}")
    print(f"AST nodes: {ast['_node_count']}\n")

    # Show all navigable nodes
    print("Navigable nodes:")
    for node_id, path in manager.get_all_node_paths(ast).items():
        print(f"  {node_id}: {path}")

    # Test queries
    test_queries = [
        "explain the numerator",
        "focus on the exponent",
        "what is the next step?",
        "give me an overview",
        "go to the denominator",
        "tell me about the fraction",
    ]

    print("\n" + "─" * 50)
    print("Testing queries:")
    print("─" * 50)

    for q in test_queries:
        directive = manager.decide(q, ast, user)
        print(f"\nQuery:    '{q}'")
        print(f"Intent:   {directive['intent']}")
        print(f"Target:   {directive['target_node_id']}")
        print(f"Strategy: {directive['strategy']}")

    print("\n" + "=" * 60)
    print("  Test complete!")
    print("=" * 60 + "\n")
