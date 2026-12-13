"""
MathAccess-AI: User Model Manager
Maintains a dynamic profile for each user: preferences, knowledge, and cognitive state.
"""

import json
import os
from datetime import datetime
from utils import setup_logger, save_json, load_json

logger = setup_logger("user_model")


class UserModel:
    """
    Stores and manages a user's profile.

    The profile has three parts:
    1. Modality Preferences — how the user wants to receive information
       (audio style, tactile detail, verbal verbosity, pace)
    2. Knowledge Trace — what math concepts the user has mastered
    3. Cognitive State — estimated mental load and frustration level

    The model updates after every interaction, so the system adapts
    to each user over time.
    """

    # Math concepts organized hierarchically (each depends on the one before)
    CONCEPT_GRAPH = {
        "arithmetic": [],
        "fractions": ["arithmetic"],
        "exponents": ["arithmetic"],
        "algebra": ["fractions", "exponents"],
        "functions": ["algebra"],
        "trigonometry": ["functions"],
        "calculus": ["functions", "trigonometry"],
        "derivatives": ["calculus"],
        "chain_rule": ["derivatives"],
        "product_rule": ["derivatives"],
        "integrals": ["calculus"],
        "integration_by_parts": ["integrals"],
        "linear_algebra": ["algebra"],
        "matrices": ["linear_algebra"],
    }

    def __init__(self, user_id: str, data_dir: str = "data"):
        """
        Initialize or load a user profile.

        Args:
            user_id: Unique identifier for this user (e.g., "user_001")
            data_dir: Folder where user profiles are stored
        """
        self.user_id = user_id
        self.data_dir = data_dir
        self.profile_path = os.path.join(data_dir, f"{user_id}_profile.json")

        # Load existing profile or create new one
        if os.path.exists(self.profile_path):
            self.profile = load_json(self.profile_path)
            logger.info(f"Loaded existing profile for {user_id}")
        else:
            self.profile = self._create_default_profile()
            self.save()
            logger.info(f"Created new profile for {user_id}")

    # -----------------------------------------------------------------
    # PUBLIC API
    # -----------------------------------------------------------------

    def get_modality_preferences(self) -> dict:
        """Return the user's current modality preferences."""
        return self.profile["modality_preferences"]

    def get_knowledge_trace(self) -> dict:
        """Return the user's current knowledge trace for all concepts."""
        return self.profile["knowledge_trace"]

    def get_cognitive_state(self) -> dict:
        """Return estimated cognitive state."""
        return self.profile["cognitive_state"]

    def get_adaptation_settings(self, concept: str = None) -> dict:
        """Return the profile signals consumed by adaptive presentation.

        These are configuration inputs, not validated measures of learning
        ability or cognitive state.
        """
        prefs = self.get_modality_preferences()
        cog = self.get_cognitive_state()
        knowledge = self.get_knowledge(concept) if concept else None
        return {
            "preferred_modality": prefs.get("preferred_modality", "audio"),
            "verbosity": prefs.get("verbosity", "detailed"),
            "pace": prefs.get("pace", "patient"),
            "tactile_detail": prefs.get("tactile_detail", "high"),
            "cognitive_load": float(cog.get("cognitive_load", 0.3)),
            "frustration_level": float(cog.get("frustration_level", 0.0)),
            "knowledge_level": knowledge,
        }

    def get_knowledge(self, concept: str) -> float:
        """
        Get mastery level for a specific concept (0.0 = no knowledge, 1.0 = mastered).

        Args:
            concept: Math concept name (e.g., "derivatives", "fractions")

        Returns:
            Mastery probability between 0.0 and 1.0
        """
        return self.profile["knowledge_trace"].get(concept, 0.1)

    def update_after_interaction(self, query: str, intent: str,
                                  concept_used: str = None,
                                  user_asked_help: bool = False,
                                  response_time_ms: float = None) -> None:
        """
        Update the user model after each interaction turn.

        This is the main update method — called by the orchestrator after
        every user query and system response.

        Args:
            query: The user's natural language query
            intent: The Dialogue Manager's classified intent
            concept_used: Which math concept was involved (if any)
            user_asked_help: Whether the user explicitly asked for help
            response_time_ms: How long the user took to respond (hesitation = confusion)
        """
        self.profile["interaction_count"] += 1
        self.profile["last_active"] = datetime.now().isoformat()

        # 1. Update knowledge trace
        if concept_used and concept_used in self.CONCEPT_GRAPH:
            self._update_knowledge(concept_used, user_asked_help)

        # 2. Update cognitive state
        self._update_cognitive_state(query, user_asked_help, response_time_ms)

        # 3. Learn modality preferences from behavior
        self._infer_preferences(query)

        # Persist to disk
        self.save()

    def set_preference(self, key: str, value) -> None:
        """
        Explicitly set a modality preference.
        Used when the user directly states a preference:
        "speak slower", "less detail please"

        Args:
            key: Preference name (e.g., "verbosity", "pace")
            value: New value
        """
        if key in self.profile["modality_preferences"]:
            self.profile["modality_preferences"][key] = value
            logger.info(f"Preference updated: {key} = {value}")
            self.save()

    def set_knowledge(self, concept: str, level: float) -> None:
        """
        Manually set knowledge level for a concept.

        Args:
            concept: Concept name
            level: Mastery level (0.0 to 1.0)
        """
        self.profile["knowledge_trace"][concept] = max(0.0, min(1.0, level))
        self.save()

    def get_summary(self) -> str:
        """Return a human-readable summary of the user profile."""
        p = self.profile
        prefs = p["modality_preferences"]
        cog = p["cognitive_state"]

        # Find strongest and weakest concepts
        knowledge = p["knowledge_trace"]
        if knowledge:
            strongest = max(knowledge, key=knowledge.get)
            weakest = min(knowledge, key=knowledge.get)
        else:
            strongest = "N/A"
            weakest = "N/A"

        return (
            f"User: {self.user_id}\n"
            f"  Interactions: {p['interaction_count']}\n"
            f"  Preferences:\n"
            f"    Audio style: {prefs['audio_style']}\n"
            f"    Verbosity:   {prefs['verbosity']}\n"
            f"    Pace:        {prefs['pace']}\n"
            f"    Tactile:     {prefs['tactile_detail']}\n"
            f"  Knowledge:\n"
            f"    Strongest: {strongest} ({knowledge.get(strongest, 0):.2f})\n"
            f"    Weakest:   {weakest} ({knowledge.get(weakest, 0):.2f})\n"
            f"  Cognitive State:\n"
            f"    Load:       {cog['cognitive_load']}\n"
            f"    Frustration:{cog['frustration_level']}\n"
        )

    def save(self) -> None:
        """Save the profile to disk."""
        save_json(self.profile, self.profile_path)

    # -----------------------------------------------------------------
    # INTERNAL METHODS
    # -----------------------------------------------------------------

    def _create_default_profile(self) -> dict:
        """Create a fresh profile with default values."""
        return {
            "user_id": self.user_id,
            "created_at": datetime.now().isoformat(),
            "last_active": datetime.now().isoformat(),
            "interaction_count": 0,

            # Modality preferences
            "modality_preferences": {
                "audio_style": "earcon",      # "earcon", "pitch", "speech", "mixed"
                "verbosity": "detailed",       # "concise", "normal", "detailed"
                "pace": "patient",             # "fast", "normal", "patient"
                "tactile_detail": "high",      # "low", "medium", "high"
                "preferred_modality": "audio", # "audio", "tactile", "verbal"
            },

            # Knowledge trace (0.0 = no knowledge, 1.0 = mastered)
            "knowledge_trace": {
                "arithmetic": 0.8,
                "fractions": 0.6,
                "exponents": 0.5,
                "algebra": 0.5,
                "functions": 0.3,
                "trigonometry": 0.2,
                "calculus": 0.1,
                "derivatives": 0.1,
                "chain_rule": 0.0,
                "product_rule": 0.0,
                "integrals": 0.0,
                "integration_by_parts": 0.0,
                "linear_algebra": 0.1,
                "matrices": 0.1,
            },

            # Estimated cognitive state
            "cognitive_state": {
                "cognitive_load": 0.3,       # 0.0 (low) to 1.0 (high)
                "frustration_level": 0.0,     # 0.0 (calm) to 1.0 (frustrated)
                "attention_span": 0.8,        # 0.0 (fatigued) to 1.0 (focused)
            },

            # Recent interaction history (last 10 turns)
            "interaction_history": [],
        }

    def _update_knowledge(self, concept: str, asked_help: bool) -> None:
        """
        Update knowledge trace using a simple Bayesian-like rule.

        If the user needed help with a concept, their mastery slightly decreases.
        If they navigated or solved correctly, it slightly increases.

        Also updates dependent concepts (e.g., learning "fractions" helps "algebra").
        """
        current = self.profile["knowledge_trace"].get(concept, 0.1)

        if asked_help:
            # Decrease mastery (they're struggling)
            new_value = current * 0.9  # 10% decrease
        else:
            # Slight increase (they're engaging successfully)
            new_value = current + 0.05 * (1.0 - current)  # Move 5% toward 1.0

        new_value = max(0.0, min(1.0, new_value))
        self.profile["knowledge_trace"][concept] = new_value

        # Also boost dependent concepts slightly (transfer learning)
        for dep_concept, prerequisites in self.CONCEPT_GRAPH.items():
            if concept in prerequisites and not asked_help:
                dep_current = self.profile["knowledge_trace"].get(dep_concept, 0.1)
                dep_new = dep_current + 0.02 * (1.0 - dep_current)
                self.profile["knowledge_trace"][dep_concept] = max(0.0, min(1.0, dep_new))

    def _update_cognitive_state(self, query: str, asked_help: bool,
                                 response_time_ms: float) -> None:
        """
        Estimate cognitive load from user behavior.

        Signals of high cognitive load:
        - User asks for help explicitly
        - User took a long time to respond
        - Short, frustrated queries
        """
        cog = self.profile["cognitive_state"]

        # Signal 1: Help requests indicate confusion
        if asked_help:
            cog["cognitive_load"] = min(1.0, cog["cognitive_load"] + 0.1)
            cog["frustration_level"] = min(1.0, cog["frustration_level"] + 0.05)
        else:
            # Slowly decay load if no help needed
            cog["cognitive_load"] = max(0.0, cog["cognitive_load"] - 0.02)

        # Signal 2: Long response time = thinking hard
        if response_time_ms and response_time_ms > 10000:  # Over 10 seconds
            cog["cognitive_load"] = min(1.0, cog["cognitive_load"] + 0.1)

        # Signal 3: Keywords indicating confusion
        confusion_words = ["confused", "lost", "dont understand", "huh", "what", "again"]
        query_lower = query.lower()
        for word in confusion_words:
            if word in query_lower:
                cog["cognitive_load"] = min(1.0, cog["cognitive_load"] + 0.1)
                break

        # Signal 4: Keywords indicating frustration
        frustration_words = ["too fast", "too slow", "stop", "wait"]
        for word in frustration_words:
            if word in query_lower:
                cog["frustration_level"] = min(1.0, cog["frustration_level"] + 0.15)
                break

    def _infer_preferences(self, query: str) -> None:
        """
        Learn modality preferences from user behavior patterns.
        """
        prefs = self.profile["modality_preferences"]

        # Detect request for less detail
        if any(w in query.lower() for w in ["less detail", "shorter", "brief", "summarize"]):
            prefs["verbosity"] = "concise"

        # Detect request for more detail
        if any(w in query.lower() for w in ["more detail", "explain more", "elaborate"]):
            prefs["verbosity"] = "detailed"

        # Detect pace preference
        if any(w in query.lower() for w in ["slow down", "too fast", "slower"]):
            prefs["pace"] = "patient"

        # Detect modality preference
        if any(w in query.lower() for w in ["describe", "tell me", "explain", "say"]):
            prefs["preferred_modality"] = "verbal"
        if any(w in query.lower() for w in ["show", "highlight", "point to"]):
            prefs["preferred_modality"] = "tactile"

    def _add_to_history(self, query: str, intent: str) -> None:
        """Record an interaction in the history."""
        self.profile["interaction_history"].append({
            "timestamp": datetime.now().isoformat(),
            "query": query[:100],  # Truncate long queries
            "intent": intent,
        })
        # Keep only last 10
        if len(self.profile["interaction_history"]) > 10:
            self.profile["interaction_history"] = \
                self.profile["interaction_history"][-10:]


# =====================================================================
# TEST
# =====================================================================
if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  MathAccess-AI: User Model Test")
    print("=" * 60 + "\n")

    # Create a new user
    user = UserModel("test_user_001")
    print(user.get_summary())

    # Simulate interactions
    print("\n" + "─" * 50)
    print("Simulating user interactions...")
    print("─" * 50)

    # User asks for help with derivatives
    user.update_after_interaction(
        query="I don't understand the chain rule here",
        intent="EXPLAIN_NODE",
        concept_used="chain_rule",
        user_asked_help=True,
        response_time_ms=12000
    )
    print("\nAfter asking for help with chain rule:")
    print(f"  Chain rule knowledge: {user.get_knowledge('chain_rule'):.2f}")
    print(f"  Cognitive load: {user.get_cognitive_state()['cognitive_load']:.2f}")

    # User navigates confidently
    user.update_after_interaction(
        query="Go to the denominator",
        intent="NAVIGATE_TO",
        concept_used="fractions",
        user_asked_help=False,
        response_time_ms=2000
    )
    print("\nAfter confident navigation:")
    print(f"  Fractions knowledge: {user.get_knowledge('fractions'):.2f}")
    print(f"  Cognitive load: {user.get_cognitive_state()['cognitive_load']:.2f}")

    # User sets explicit preference
    user.set_preference("verbosity", "concise")
    user.set_preference("pace", "fast")

    print("\n" + "─" * 50)
    print("Final profile:")
    print("─" * 50)
    print(user.get_summary())

    print("=" * 60)
    print("  Test complete! Profile saved to data/test_user_001_profile.json")
    print("=" * 60 + "\n")
