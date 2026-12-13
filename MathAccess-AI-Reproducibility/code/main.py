"""
MathAccess-AI: Main Orchestrator
Complete interactive system for accessible mathematical learning.
"""

import os
import sys
import subprocess
import json
import time
from datetime import datetime, timezone
from utils import setup_logger, find_node_by_id, Timer
from math_input import MathInputConverter
from operational_decomposer import OperationalV8Decomposer

logger = setup_logger("main")

AUDIO_STRATEGIES = {"audio_only", "audio_plus_verbal", "audio_plus_highlight", "tactile_plus_audio", "full_multimodal"}
TACTILE_STRATEGIES = {"audio_plus_highlight", "tactile_plus_audio", "tactile_plus_verbal", "verbal_plus_highlight", "full_multimodal"}
VERBAL_STRATEGIES = {"audio_plus_verbal", "verbal_only", "tactile_plus_verbal", "verbal_plus_highlight", "full_multimodal"}


class MathAccessAI:
    """The complete MathAccess-AI system."""

    def __init__(self, user_id: str = "default_user"):
        logger.info("=" * 50)
        logger.info("  MathAccess-AI Starting...")
        logger.info("=" * 50)

        from dialogue_manager import DialogueManager
        from audio_renderer import AudioRenderer
        from tactile_simulator import TactileSimulator
        from verbal_scaffolder import VerbalScaffolder
        from user_model import UserModel

        self.decomposer = OperationalV8Decomposer(use_llm=False)
        self.dialogue = DialogueManager()
        self.audio = AudioRenderer()
        self.tactile = TactileSimulator()
        self.verbal = VerbalScaffolder()
        self.user_model = UserModel(user_id)
        self.math_input = MathInputConverter(use_ai=False)

        self.current_ast = None
        self.current_latex = None
        self.current_focus = None
        self.running = False
        self.timing_log = os.path.join("output", "pipeline_timing.jsonl")
        os.makedirs(os.path.dirname(self.timing_log), exist_ok=True)

        logger.info("All modules loaded. Ready. Operational parser: V8 adapter.")

    def _run_timed_stage(self, stage_name, function, *args, **kwargs):
        """Run one sequential pipeline stage and append measured timestamps."""
        started_at = datetime.now(timezone.utc).isoformat()
        start = time.perf_counter()
        status = "success"
        try:
            return function(*args, **kwargs)
        except Exception:
            status = "error"
            raise
        finally:
            ended_at = datetime.now(timezone.utc).isoformat()
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            record = {
                "stage": stage_name,
                "started_at_utc": started_at,
                "ended_at_utc": ended_at,
                "elapsed_ms": round(elapsed_ms, 3),
                "status": status,
                "execution_model": "sequential",
            }
            with open(self.timing_log, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record) + "\n")
            logger.info("Pipeline stage %s: %.3f ms (%s)", stage_name, elapsed_ms, status)

    @staticmethod
    def _speak_with_profile(text, user_model):
        import pyttsx3
        pace = user_model.get_modality_preferences().get("pace", "patient")
        engine = pyttsx3.init()
        base_rate = engine.getProperty("rate")
        rate = {"patient": int(base_rate * 0.82), "normal": base_rate, "fast": int(base_rate * 1.18)}.get(pace, base_rate)
        engine.setProperty("rate", rate)
        engine.say(text[:500])
        engine.runAndWait()
        engine.stop()

    @staticmethod
    def _open_file(filepath: str) -> None:
        """Open a generated file with the platform's default application."""
        try:
            if os.name == "nt":
                os.startfile(filepath)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", filepath])
            else:
                subprocess.Popen(["xdg-open", filepath])
        except (OSError, AttributeError) as exc:
            logger.warning("Could not open generated file %s: %s", filepath, exc)

    def start(self):
        self.running = True

        print("\n" + "=" * 60)
        print("  MathAccess-AI")
        print("  Adaptive Multimodal Math Accessibility System")
        print("=" * 60)
        print("\nType a math expression to begin (or 'quit' to exit).")
        print("You can use natural language or LaTeX.")
        print("Examples: x squared plus 1 over x minus 3")
        print("          x^2 + 1")
        print("          \\frac{a}{b}\n")

        while self.running:
            try:
                user_input = input(">>> ").strip()
                if not user_input:
                    continue
                if user_input.lower() in ["quit", "exit", "q"]:
                    self._quit()
                    break
                if user_input.lower() == "help":
                    self._show_help()
                    continue
                if user_input.lower() == "profile":
                    print(self.user_model.get_summary())
                    continue
                if self.current_ast is None:
                    self._load_equation(user_input)
                else:
                    self._process_query(user_input)
            except KeyboardInterrupt:
                self._quit()
                break
            except Exception as e:
                logger.error(f"Error: {e}")
                print(f"Something went wrong. Try again.")

    def _load_equation(self, user_input: str):
        original = user_input

        # Convert natural language to LaTeX if needed
        has_backslash = "\\" in user_input
        has_caret = "^" in user_input
        has_underscore = "_" in user_input

        if not has_backslash and not has_caret and not has_underscore:
            user_input = self.math_input.convert(user_input)
            print(f"\nConverted: \"{original}\"")
            print(f"  -> LaTeX: {user_input}")

        print(f"\nProcessing: {user_input}")
        print("-" * 50)

        with Timer("Full pipeline"):
            self.current_latex = user_input
            self.current_ast = self._run_timed_stage("parse_v8", self.decomposer.decompose, user_input)
            self.current_focus = self.current_ast["id"]

            audio_file = self._run_timed_stage("audio_render_overview", self.audio.render_overview, self.current_ast)
            print(f"Audio overview: {audio_file}")
            self._run_timed_stage("audio_playback_overview", self.audio.play_file, audio_file)

            tactile_file = self._run_timed_stage(
                "tactile_render_overview", self.tactile.render_equation_overview,
                self.current_ast, user_input
            )
            print(f"Tactile view: {tactile_file}")
            self._run_timed_stage("tactile_open_request_overview", self._open_file, tactile_file)

        print(f"\nEquation loaded. {self.current_ast['_node_count']} nodes identified.")
        print("Type 'help' for commands, 'profile' to see preferences.\n")

    def _process_query(self, query: str):
        print(f"\nProcessing: \"{query}\"")
        print("-" * 50)

        directive = self.dialogue.decide(query, self.current_ast, self.user_model)
        intent = directive["intent"]
        target_id = directive["target_node_id"]
        strategy = directive["strategy"]

        print(f"Intent: {intent}")
        print(f"Target: {target_id}")
        print(f"Strategy: {strategy}")

        target_node = find_node_by_id(self.current_ast, target_id)
        if target_node:
            print(f"Node type: {target_node.get('type', '?')}")

        if strategy in AUDIO_STRATEGIES:
            audio_file = self._run_timed_stage(
                "audio_render_node", self.audio.render_node,
                self.current_ast, target_id, focus_type="highlight"
            )
            if audio_file:
                print(f"Audio cue: {audio_file}")
                self._run_timed_stage("audio_playback_node", self.audio.play_file, audio_file)

        if strategy in TACTILE_STRATEGIES:
            tactile_file = self._run_timed_stage(
                "tactile_render_focus", self.tactile.render_focused_node,
                self.current_ast, self.current_latex, target_id
            )
            print(f"Tactile focus: {tactile_file}")
            self._run_timed_stage("tactile_open_request_focus", self._open_file, tactile_file)

        if strategy in VERBAL_STRATEGIES:
            print("Generating AI explanation...")
            if intent == "NEXT_STEP":
                explanation = self._run_timed_stage(
                    "verbal_generation_step", self.verbal.explain_step,
                    self.current_ast, self.user_model,
                    current_step=target_node.get("type", "unknown") if target_node else "unknown"
                )
            else:
                explanation = self._run_timed_stage(
                    "verbal_generation_node", self.verbal.explain_node,
                    self.current_ast, target_id, self.user_model, intent
                )
            print(f"\n{explanation}")
            # Speak the explanation aloud using the user's configured pace.
            self._run_timed_stage("speech_playback", self._speak_with_profile, explanation, self.user_model)

        asked_help = any(w in query.lower() for w in
                         ["explain", "help", "what", "how", "confused"])
        concept = self.dialogue._concept_for_node(target_node)
        self.user_model.update_after_interaction(
            query=query, intent=intent, concept_used=concept,
            user_asked_help=asked_help
        )

        self.current_focus = target_id
        if target_node:
            print(f"\n[Focus now at: {target_id} ({target_node.get('type', '?')})]")

    def _show_help(self):
        print("""
Commands:
  explain <part>    - Get AI explanation
  go to <part>      - Navigate to a specific node
  focus on <part>   - Same as go to
  next step         - Step-by-step guidance
  overview          - Full equation summary
  profile           - Show your user profile
  help              - Show this menu
  quit / exit       - End session

Examples:
  explain the exponent
  go to the denominator
  what is the next step?
  tell me about the fraction
""")

    def _quit(self):
        self.user_model.save()
        print("\n" + "=" * 60)
        print("  Session ended. Profile saved.")
        print("=" * 60 + "\n")
        self.running = False


def run_demo():
    print("\n" + "=" * 60)
    print("  MathAccess-AI: Automated Demo")
    print("=" * 60 + "\n")

    system = MathAccessAI(user_id="demo_user")

    # Test with natural language
    print("Testing natural language input: 'x squared plus 1 over x minus 3'")
    system._load_equation("x squared plus 1 over x minus 3")

    queries = [
        "explain the exponent",
        "go to the denominator",
        "what is the next step?",
        "tell me about the fraction",
    ]

    for q in queries:
        print(f"\n{'─' * 50}")
        print(f"Demo Query: {q}")
        print(f"{'─' * 50}")
        system._process_query(q)

    system.user_model.save()
    print("\n" + "=" * 60)
    print("  Demo complete!")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--demo":
        run_demo()
    else:
        system = MathAccessAI(user_id="interactive_user")
        system.start()
