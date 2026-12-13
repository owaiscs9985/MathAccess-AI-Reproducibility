"""
MathAccess-AI: Verbal Scaffolder (AI-Powered via Ollama)
Uses local Mathstral-7B model via Ollama for natural language explanations.
"""

import os
import requests
from utils import setup_logger, find_node_by_id, Timer

logger = setup_logger("verbal_scaffolder")


class VerbalScaffolder:
    """Generates AI explanations using Ollama's local API."""

    def __init__(self, output_dir: str = "output"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        self.model_name = "mathstral:7b"
        self.ollama_url = "http://localhost:11434/api/generate"
        logger.info(f"Verbal Scaffolder initialized (Ollama: {self.model_name})")

    def explain_node(self, ast, target_node_id, user_model, intent="EXPLAIN_NODE"):
        node = find_node_by_id(ast, target_node_id)
        if node is None:
            return "I couldn't find that part of the equation."

        prefs = user_model.get_modality_preferences()
        verbosity = prefs.get("verbosity", "detailed")
        pace = prefs.get("pace", "patient")
        node_type = node.get("type", "unknown")
        node_to_concept = {
            "Fraction": "fractions", "Numerator": "fractions", "Denominator": "fractions",
            "Superscript": "exponents", "Exponent": "exponents", "Base": "exponents",
            "Function": "functions", "Derivative": "derivatives", "Integral": "integrals",
            "Matrix": "matrices",
        }
        concept = node_to_concept.get(node_type)
        knowledge = user_model.get_knowledge(concept) if concept else None
        knowledge_guidance = (
            "Assume limited prior familiarity; define prerequisite terms and explain the relation step by step."
            if knowledge is not None and knowledge < 0.35 else
            "Use a moderate explanation and briefly connect to prerequisite concepts."
            if knowledge is not None and knowledge < 0.7 else
            "Use a concise explanation and avoid over-explaining familiar concepts."
            if knowledge is not None else
            "Do not assume a particular mastery level."
        )

        equation_latex = ast.get("_source", "")
        node_value = node.get("value", "")

        prompt = f"""You are a math tutor for a blind student. Explain one specific part.

Equation: {equation_latex}
Part: {node_type} (value: {node_value})

Use non-visual language. Address the student as "you". Be specific to this equation.
Verbosity: {verbosity}
Speaking pace preference: {pace}
Estimated concept mastery (0-1): {knowledge if knowledge is not None else 'not available'}
Adapt the depth using this guidance: {knowledge_guidance}
Do not claim that the mastery estimate is a validated assessment."""

        return self._generate(prompt)

    def explain_step(self, ast, user_model, current_step="start"):
        equation = ast.get("_source", "")
        prefs = user_model.get_modality_preferences()
        verbosity = prefs.get("verbosity", "detailed")
        pace = prefs.get("pace", "patient")
        concept_map = {
            "fraction": "fractions", "numerator": "fractions", "denominator": "fractions",
            "superscript": "exponents", "exponent": "exponents", "base": "exponents",
            "function": "functions", "derivative": "derivatives", "integral": "integrals",
            "matrix": "matrices",
        }
        concept = concept_map.get(str(current_step).lower())
        knowledge = user_model.get_knowledge(concept) if concept else None
        if knowledge is not None and knowledge < 0.35:
            depth = "Define prerequisite ideas and explain the next step in small stages."
        elif knowledge is not None and knowledge < 0.7:
            depth = "Give a moderate explanation and connect the step to prior concepts."
        elif knowledge is not None:
            depth = "Be concise and focus on the new reasoning in this step."
        else:
            depth = "Do not assume a particular mastery level."
        prompt = f"""You are a math tutor for a blind student.
Problem: {equation}
Current mathematical focus: {current_step}
Give the NEXT step. Do NOT solve fully. Use non-visual language.
Verbosity: {verbosity}
Speaking pace preference: {pace}
Estimated concept mastery (0-1): {knowledge if knowledge is not None else 'not available'}
Adapt explanation depth: {depth}
Do not treat the mastery estimate as a validated assessment."""
        max_tokens = {"concise": 70, "normal": 100, "detailed": 150}.get(verbosity, 100)
        return self._generate(prompt, max_tokens=max_tokens)

    def _generate(self, prompt, max_tokens=250):
        try:
            response = requests.post(
                self.ollama_url,
                json={"model": self.model_name, "prompt": prompt, "stream": False, "options": {"temperature": 0.7}},
                timeout=120
            )
            return response.json()["response"].strip()
        except Exception as e:
            logger.warning(f"Ollama failed: {e}")
            return "Let me help you understand this step by step."