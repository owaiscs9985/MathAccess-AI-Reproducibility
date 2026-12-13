import os
import sys
import tempfile
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))

from operational_decomposer import OperationalV8Decomposer
from utils import find_node_by_id
from dialogue_manager import DialogueManager
from user_model import UserModel
from verbal_scaffolder import VerbalScaffolder
from unittest.mock import patch
from adaptation_comparison import run_comparison
from main import AUDIO_STRATEGIES, TACTILE_STRATEGIES, VERBAL_STRATEGIES, MathAccessAI


class OperationalV8IntegrationTests(unittest.TestCase):
    def test_adapter_adds_unique_navigation_ids_and_source_metadata(self):
        source = r"\frac{x^2+1}{x-3}"
        ast = OperationalV8Decomposer().decompose(source)
        ids = []
        stack = [ast]
        while stack:
            node = stack.pop()
            ids.append(node["id"])
            self.assertIn("type", node)
            self.assertIn("value", node)
            self.assertIn("children", node)
            self.assertIsInstance(node.get("span"), list)
            stack.extend(node["children"])
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ast["_source"], source)
        self.assertEqual(ast["_node_count"], len(ids))
        self.assertGreaterEqual(ast["_max_depth"], 2)
        self.assertIn("Fraction", ast["metadata"]["taxonomy_labels"])
        self.assertEqual(ast["metadata"]["taxonomy_backend"], "SemanticDecomposerV8")
        self.assertEqual(ast["metadata"]["navigation_ast_backend"], "SemanticDecomposerV8")
        self.assertIn("n2", ast["metadata"]["taxonomy_node_ids"]["Fraction"])
        self.assertIsNotNone(find_node_by_id(ast, "n2"))

    def test_taxonomy_overlay_nodes_localize_supported_contextual_labels(self):
        cases = [
            ("6x(2y-1)-9", "Group"),
            (r"\sqrt[3]{x^5+y^2}", "Function"),
            (r"\int_a^b (u^2-u+4)\,du", "Group"),
            (r"\iint_R (x-y)\,dA", "Group"),
            (r"\operatorname{tr}\begin{bmatrix}p&q\\r&s\end{bmatrix}", "Function"),
        ]
        parser = OperationalV8Decomposer()
        for expression, label in cases:
            with self.subTest(expression=expression):
                ast = parser.decompose(expression)
                self.assertIn(label, ast["metadata"]["taxonomy_labels"])
                self.assertNotIn(label, ast["metadata"]["taxonomy_labels_without_exact_navigation_node"])
                nodes = [n for n in parser._flatten(ast) if n.get("type") == label]
                self.assertTrue(nodes)
                for node in nodes:
                    if node.get("metadata", {}).get("synthetic_taxonomy_overlay"):
                        start, end = node["span"]
                        self.assertEqual(node["value"], expression[start:end])

    def test_dialogue_directive_contains_profile_adaptation_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            user = UserModel("test_profile", data_dir=tmp)
            user.set_preference("verbosity", "concise")
            user.set_preference("pace", "fast")
            user.set_preference("preferred_modality", "verbal")
            user.set_knowledge("fractions", 0.92)
            ast = OperationalV8Decomposer().decompose(r"\frac{x}{y}")
            directive = DialogueManager().decide("explain the fraction", ast, user)
            self.assertEqual(directive["strategy"], "verbal_only")
            self.assertEqual(directive["adaptation"]["verbosity"], "concise")
            self.assertEqual(directive["adaptation"]["pace"], "fast")
            self.assertAlmostEqual(directive["adaptation"]["knowledge_level"], 0.92)

    def test_verbal_scaffolder_uses_knowledge_verbosity_and_pace(self):
        with tempfile.TemporaryDirectory() as tmp:
            user = UserModel("verbal_profile", data_dir=tmp)
            user.set_preference("verbosity", "concise")
            user.set_preference("pace", "fast")
            user.set_knowledge("fractions", 0.2)
            ast = OperationalV8Decomposer().decompose(r"\frac{x}{y}")
            target = next(node["id"] for node in [ast] + ast["children"] if node.get("type") == "Fraction")
            scaffolder = VerbalScaffolder(output_dir=tmp)
            with patch.object(scaffolder, "_generate", return_value="ok") as generate:
                self.assertEqual(scaffolder.explain_node(ast, target, user), "ok")
                prompt = generate.call_args.args[0]
            self.assertIn("Verbosity: concise", prompt)
            self.assertIn("Speaking pace preference: fast", prompt)
            self.assertIn("Estimated concept mastery (0-1): 0.2", prompt)
            self.assertIn("limited prior familiarity", prompt)

    def test_next_step_prompt_uses_profile_settings_and_focus_knowledge(self):
        with tempfile.TemporaryDirectory() as tmp:
            user = UserModel("step_profile", data_dir=tmp)
            user.set_preference("verbosity", "detailed")
            user.set_preference("pace", "patient")
            user.set_knowledge("fractions", 0.2)
            ast = OperationalV8Decomposer().decompose(r"\frac{x}{y}")
            scaffolder = VerbalScaffolder(output_dir=tmp)
            with patch.object(scaffolder, "_generate", return_value="ok") as generate:
                self.assertEqual(scaffolder.explain_step(ast, user, current_step="Fraction"), "ok")
                prompt = generate.call_args.args[0]
            self.assertIn("Verbosity: detailed", prompt)
            self.assertIn("Speaking pace preference: patient", prompt)
            self.assertIn("Current mathematical focus: Fraction", prompt)
            self.assertIn("Define prerequisite ideas", prompt)

    def test_timing_instrumentation_records_sequential_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = MathAccessAI.__new__(MathAccessAI)
            app.timing_log = os.path.join(tmp, "timing.jsonl")
            result = app._run_timed_stage("unit_test_stage", lambda: "ok")
            self.assertEqual(result, "ok")
            with open(app.timing_log, encoding="utf-8") as handle:
                record = json.loads(handle.readline())
            self.assertEqual(record["stage"], "unit_test_stage")
            self.assertEqual(record["status"], "success")
            self.assertEqual(record["execution_model"], "sequential")
            self.assertGreaterEqual(record["elapsed_ms"], 0)

    def test_full_multimodal_strategy_dispatches_all_three_channels(self):
        self.assertIn("full_multimodal", AUDIO_STRATEGIES)
        self.assertIn("full_multimodal", TACTILE_STRATEGIES)
        self.assertIn("full_multimodal", VERBAL_STRATEGIES)

    def test_adaptive_software_comparison_outperforms_fixed_profile_matching(self):
        result = run_comparison()
        adaptive = result["adaptive"]["summary"]
        baseline = result["non_adaptive_fixed_baseline"]["summary"]
        self.assertEqual(adaptive["profile_configuration_matches"], 5)
        self.assertEqual(baseline["profile_configuration_matches"], 1)
        self.assertGreaterEqual(adaptive["distinct_strategies"], baseline["distinct_strategies"])
        self.assertIn("not a human-subject study", result["scope_note"])


if __name__ == "__main__":
    unittest.main()
