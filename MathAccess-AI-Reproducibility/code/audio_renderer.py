"""
MathAccess-AI: Audio Renderer
Generates spatial audio, earcons, and pitch-modulated tones
to convey mathematical structure through sound.
"""

import os
import numpy as np
import sounddevice as sd
from scipy.io import wavfile
from utils import setup_logger, Timer

logger = setup_logger("audio_renderer")


class AudioRenderer:
    """
    Generates non-speech audio to represent equation structure.

    Three types of audio output:
    1. Spatial audio — left/right panning for equation sides
    2. Pitch-modulated tones — frequency shifts for superscripts/subscripts
    3. Earcons — distinct sound effects for each operator type
    """

    # Audio settings
    SAMPLE_RATE = 44100  # CD quality
    BASE_FREQ = 440.0     # A4 note — base pitch
    TONE_DURATION = 0.15  # seconds per tone
    EARCON_DURATION = 0.4 # seconds per earcon

    # Earcon definitions: each operator has a unique sound signature
    EARCONS = {
        "integral": "sweep_up",      # Rising tone
        "sum": "pulse",              # Rhythmic pulses
        "fraction": "two_tone",      # Two quick tones (num/den)
        "root": "hollow",            # Hollow tone for square root
        "limit": "boundary",         # Two boundary clicks
        "default": "click",          # Short click for unknown
    }

    def __init__(self, output_dir: str = "output"):
        """
        Initialize the audio renderer.

        Args:
            output_dir: Directory where WAV files will be saved
        """
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        logger.info(f"Audio Renderer initialized (sample rate: {self.SAMPLE_RATE}Hz)")

    # -----------------------------------------------------------------
    # PUBLIC API
    # -----------------------------------------------------------------

    def render_overview(self, ast: dict) -> str:
        """
        Generate a quick structural overview of the entire equation.
        Plays a sequence of tones — one per top-level element.

        Args:
            ast: The AST to sonify

        Returns:
            Path to the saved WAV file
        """
        logger.info("Generating structural overview audio...")

        with Timer("Audio overview"):
            samples = self._sonify_overview(ast)
            filepath = os.path.join(self.output_dir, "overview.wav")
            self._save_wav(samples, filepath)

        return filepath

    def render_node(self, ast: dict, target_node_id: str, focus_type: str = "highlight") -> str:
        """
        Generate audio for a specific AST node.

        Args:
            ast: The full AST
            target_node_id: Which node to sonify
            focus_type: "highlight" (quick cue) or "explain" (full sound)

        Returns:
            Path to the saved WAV file
        """
        from utils import find_node_by_id

        node = find_node_by_id(ast, target_node_id)
        if node is None:
            logger.warning(f"Node {target_node_id} not found in AST")
            return ""

        logger.info(f"Rendering audio for node: {node['type']} ({target_node_id})")

        with Timer("Audio node render"):
            if focus_type == "highlight":
                samples = self._sonify_quick_highlight(node)
            else:
                samples = self._sonify_node_detailed(node)

            filepath = os.path.join(self.output_dir, f"node_{target_node_id}.wav")
            self._save_wav(samples, filepath)

        return filepath

    def render_earcon(self, operator_type: str) -> str:
        """
        Generate an earcon for a specific operator type.

        Args:
            operator_type: One of "integral", "sum", "fraction", "root", "limit"

        Returns:
            Path to saved WAV file
        """
        logger.info(f"Generating earcon: {operator_type}")

        samples = self._generate_earcon(operator_type)
        filepath = os.path.join(self.output_dir, f"earcon_{operator_type}.wav")
        self._save_wav(samples, filepath)
        return filepath

    def play_file(self, filepath: str) -> None:
        """
        Play a saved WAV file through the system speakers.

        Args:
            filepath: Path to the .wav file
        """
        if not os.path.exists(filepath):
            logger.warning(f"File not found: {filepath}")
            return

        rate, data = wavfile.read(filepath)
        sd.play(data, rate)
        sd.wait()
        logger.info(f"Played: {filepath}")

    # -----------------------------------------------------------------
    # SONIFICATION METHODS
    # -----------------------------------------------------------------

    def _sonify_overview(self, ast: dict) -> np.ndarray:
        """
        Generate a sequence of tones — one per top-level child.
        Spatial position indicates left/right side of equation.
        """
        top_children = ast.get("children", [])
        if not top_children:
            return np.zeros(int(0.1 * self.SAMPLE_RATE))

        all_samples = []
        num_children = len(top_children)

        for i, child in enumerate(top_children):
            # Map position: left children → left channel, right → right
            pan = -0.5 + (i / max(num_children - 1, 1))  # -0.5 to 0.5

            # Choose frequency based on node type
            freq = self._frequency_for_node(child)

            # Generate a short tone
            tone = self._generate_tone(freq, self.TONE_DURATION, pan)
            all_samples.append(tone)

            # Small gap between tones
            gap = np.zeros((int(0.05 * self.SAMPLE_RATE), 2))
            all_samples.append(gap)

        return np.concatenate(all_samples)

    def _sonify_quick_highlight(self, node: dict) -> np.ndarray:
        """
        A quick earcon-like cue for navigation feedback.
        Tells the user "you are now at this node."
        """
        freq = self._frequency_for_node(node)

        # Two quick beeps at the node's frequency
        tone1 = self._generate_tone(freq, 0.08, pan=0.0)
        gap = np.zeros((int(0.05 * self.SAMPLE_RATE), 2))
        tone2 = self._generate_tone(freq * 1.2, 0.08, pan=0.0)  # Slightly higher

        return np.concatenate([tone1, gap, tone2])

    def _sonify_node_detailed(self, node: dict) -> np.ndarray:
        """
        A detailed sonification of a node, including earcons for operators
        and pitch-modulated tones for superscripts/subscripts.
        """
        samples_list = []
        node_type = node.get("type", "").lower()

        # 1. Earcon for the operator type
        earcon_type = self._get_earcon_type(node_type)
        earcon = self._generate_earcon(earcon_type)
        samples_list.append(earcon)
        samples_list.append(np.zeros((int(0.08 * self.SAMPLE_RATE), 2)))

        # 2. Pitch-modulated tone for the node itself
        base_freq = self._frequency_for_node(node)
        tone = self._generate_tone(base_freq, self.TONE_DURATION, pan=0.0)
        samples_list.append(tone)

        # 3. For superscript — add a rising tone
        if node_type == "superscript":
            samples_list.append(np.zeros((int(0.05 * self.SAMPLE_RATE), 2)))
            rising = self._generate_sweep(
                self.BASE_FREQ,
                self.BASE_FREQ * 1.5,
                self.TONE_DURATION
            )
            samples_list.append(rising)

        # 4. For subscript — add a falling tone
        if node_type == "subscript":
            samples_list.append(np.zeros((int(0.05 * self.SAMPLE_RATE), 2)))
            falling = self._generate_sweep(
                self.BASE_FREQ,
                self.BASE_FREQ * 0.7,
                self.TONE_DURATION
            )
            samples_list.append(falling)

        return np.concatenate(samples_list)

    # -----------------------------------------------------------------
    # TONE GENERATORS
    # -----------------------------------------------------------------

    def _generate_tone(self, freq: float, duration: float, pan: float = 0.0) -> np.ndarray:
        """
        Generate a stereo sine tone.

        Args:
            freq: Frequency in Hz
            duration: Length in seconds
            pan: Stereo position (-1.0 = left, 0.0 = center, 1.0 = right)

        Returns:
            Stereo numpy array of shape (num_samples, 2)
        """
        num_samples = int(duration * self.SAMPLE_RATE)
        t = np.linspace(0, duration, num_samples, endpoint=False)

        # Generate mono sine wave with fade envelope
        envelope = self._fade_envelope(num_samples)
        mono = np.sin(2 * np.pi * freq * t) * envelope

        # Apply stereo panning
        left_gain = max(0.0, 1.0 - pan) if pan >= 0 else 1.0
        right_gain = max(0.0, 1.0 + pan) if pan <= 0 else 1.0

        stereo = np.zeros((num_samples, 2))
        stereo[:, 0] = mono * left_gain   # Left channel
        stereo[:, 1] = mono * right_gain  # Right channel

        return stereo

    def _generate_sweep(self, start_freq: float, end_freq: float,
                        duration: float) -> np.ndarray:
        """
        Generate a frequency sweep (rising or falling tone).
        Used for integrals (rising) and descending pitch cues.
        """
        num_samples = int(duration * self.SAMPLE_RATE)
        t = np.linspace(0, duration, num_samples, endpoint=False)

        # Frequency changes linearly from start to end
        freq = np.linspace(start_freq, end_freq, num_samples)
        phase = 2 * np.pi * np.cumsum(freq) / self.SAMPLE_RATE

        envelope = self._fade_envelope(num_samples)
        mono = np.sin(phase) * envelope * 0.7

        stereo = np.zeros((num_samples, 2))
        stereo[:, 0] = mono
        stereo[:, 1] = mono

        return stereo

    def _generate_pulse(self, freq: float, duration: float, rate: float = 8.0) -> np.ndarray:
        """
        Generate a rhythmic pulse train.
        Used for summation earcon.
        """
        num_samples = int(duration * self.SAMPLE_RATE)
        t = np.linspace(0, duration, num_samples, endpoint=False)

        # Amplitude modulation at `rate` Hz
        modulator = 0.5 * (1 + np.sin(2 * np.pi * rate * t))
        mono = np.sin(2 * np.pi * freq * t) * modulator * 0.6

        stereo = np.zeros((num_samples, 2))
        stereo[:, 0] = mono
        stereo[:, 1] = mono

        return stereo

    def _generate_click(self, duration: float = 0.03) -> np.ndarray:
        """Generate a short click sound for default earcons."""
        num_samples = int(duration * self.SAMPLE_RATE)
        t = np.linspace(0, duration, num_samples, endpoint=False)

        # Very short noise burst
        noise = np.random.normal(0, 1, num_samples)
        envelope = np.exp(-t * 80)  # Fast decay
        mono = noise * envelope * 0.5

        stereo = np.zeros((num_samples, 2))
        stereo[:, 0] = mono
        stereo[:, 1] = mono

        return stereo

    def _generate_earcon(self, earcon_type: str) -> np.ndarray:
        """
        Generate a specific earcon based on operator type.

        Each earcon is a distinct, memorable sound.
        """
        if earcon_type == "sweep_up":
            # Rising sweep — suggests "accumulation" (integral)
            return self._generate_sweep(300, 800, self.EARCON_DURATION)

        elif earcon_type == "pulse":
            # Rhythmic pulse — suggests "repeated addition" (sum)
            return self._generate_pulse(500, self.EARCON_DURATION, rate=10)

        elif earcon_type == "two_tone":
            # Two distinct tones — suggests "top and bottom" (fraction)
            tone1 = self._generate_tone(523, 0.15, pan=-0.3)  # C5 (numerator)
            gap = np.zeros((int(0.04 * self.SAMPLE_RATE), 2))
            tone2 = self._generate_tone(392, 0.15, pan=0.3)   # G4 (denominator)
            return np.concatenate([tone1, gap, tone2])

        elif earcon_type == "hollow":
            # Hollow tone — suggests "containing something" (root)
            # Use a low frequency with harmonics
            tone = self._generate_tone(220, self.EARCON_DURATION * 0.7, pan=0.0)
            return tone

        elif earcon_type == "boundary":
            # Two boundary clicks — suggests "limits"
            click1 = self._generate_click(0.04)
            gap = np.zeros((int(0.15 * self.SAMPLE_RATE), 2))
            click2 = self._generate_click(0.04)
            return np.concatenate([click1, gap, click2])

        else:
            # Default click
            return self._generate_click()

    # -----------------------------------------------------------------
    # HELPERS
    # -----------------------------------------------------------------

    def _frequency_for_node(self, node: dict) -> float:
        """
        Assign a frequency based on node type.
        Higher frequencies for "higher" structures (exponents).
        Lower frequencies for "lower" structures (subscripts, denominators).
        """
        node_type = node.get("type", "").lower()

        freq_map = {
            "superscript": self.BASE_FREQ * 1.5,   # 660 Hz — high
            "exponent": self.BASE_FREQ * 1.8,      # 792 Hz — very high
            "numerator": self.BASE_FREQ * 1.2,     # 528 Hz — slightly high
            "base": self.BASE_FREQ,                 # 440 Hz — middle
            "variable": self.BASE_FREQ,             # 440 Hz
            "number": self.BASE_FREQ * 0.9,        # 396 Hz
            "operator": self.BASE_FREQ * 0.85,     # 374 Hz
            "denominator": self.BASE_FREQ * 0.75,   # 330 Hz — lower
            "subscript": self.BASE_FREQ * 0.6,      # 264 Hz — low
            "fraction": self.BASE_FREQ,             # 440 Hz
            "integral": self.BASE_FREQ * 1.1,       # 484 Hz
            "sum": self.BASE_FREQ * 1.05,           # 462 Hz
            "root": self.BASE_FREQ * 0.8,           # 352 Hz
        }
        return freq_map.get(node_type, self.BASE_FREQ)

    def _get_earcon_type(self, node_type: str) -> str:
        """Map node type to earcon type."""
        mapping = {
            "integral": "sweep_up",
            "sum": "pulse",
            "fraction": "two_tone",
            "root": "hollow",
            "limit": "boundary",
        }
        return mapping.get(node_type, "default")

    def _fade_envelope(self, num_samples: int, attack_pct: float = 0.1,
                       release_pct: float = 0.2) -> np.ndarray:
        """
        Create a fade-in/fade-out envelope to avoid clicks.
        Smooth start and end make tones sound natural.
        """
        envelope = np.ones(num_samples)
        attack = int(num_samples * attack_pct)
        release = int(num_samples * release_pct)

        # Fade in
        if attack > 0:
            envelope[:attack] = np.linspace(0, 1, attack)

        # Fade out
        if release > 0:
            envelope[-release:] = np.linspace(1, 0, release)

        return envelope

    def _save_wav(self, samples: np.ndarray, filepath: str) -> None:
        """
        Save audio samples as a stereo WAV file.

        Args:
            samples: Stereo numpy array (n, 2)
            filepath: Output path
        """
        # Convert float (-1 to 1) to int16 format
        samples_int16 = (samples * 32767).astype(np.int16)
        wavfile.write(filepath, self.SAMPLE_RATE, samples_int16)
        logger.info(f"Saved: {filepath} ({len(samples)/self.SAMPLE_RATE:.2f}s)")


# =====================================================================
# TEST
# =====================================================================
if __name__ == "__main__":
    from decomposer import SemanticDecomposer

    print("\n" + "=" * 60)
    print("  MathAccess-AI: Audio Renderer Test")
    print("=" * 60 + "\n")

    renderer = AudioRenderer()
    decomposer = SemanticDecomposer(use_llm=False)

    # --- Test 1: Generate earcons for all operators ---
    print("Generating earcons...")
    earcons = ["sweep_up", "pulse", "two_tone", "hollow", "boundary"]
    for e in earcons:
        filepath = renderer.render_earcon(e)
        print(f"  {e}: {filepath}")

    # --- Test 2: Sonify an equation overview ---
    latex = "\\frac{x^2 + 1}{x - 3}"
    print(f"\nGenerating overview for: {latex}")
    ast = decomposer.decompose(latex)
    overview_file = renderer.render_overview(ast)
    print(f"  Overview saved: {overview_file}")

    # --- Test 3: Sonify specific nodes ---
    test_nodes = [
        ("n7", "highlight"),   # Exponent
        ("n3", "highlight"),   # Numerator
        ("n9", "highlight"),   # Denominator
    ]
    print("\nGenerating node audio...")
    for node_id, focus in test_nodes:
        filepath = renderer.render_node(ast, node_id, focus)
        if filepath:
            print(f"  Node {node_id}: {filepath}")

    # --- Test 4: Play one file to verify ---
    print("\n" + "─" * 50)
    print("Playing overview audio...")
    renderer.play_file(overview_file)

    print("\n" + "=" * 60)
    print(f"  All audio files saved to: {renderer.output_dir}/")
    print("  Test complete!")
    print("=" * 60 + "\n")
