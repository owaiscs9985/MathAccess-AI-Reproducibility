"""
MathAccess-AI: Natural Language Math Input
Converts plain text math descriptions to LaTeX.
"""

import re
from utils import setup_logger

logger = setup_logger("math_input")


class MathInputConverter:
    """
    Converts natural language math descriptions to LaTeX.

    Examples:
        "x squared plus 1 over x minus 3"  ->  \\frac{x^2 + 1}{x - 3}
        "a over b"                          ->  \\frac{a}{b}
        "square root of x plus 5"           ->  \\sqrt{x + 5}
    """

    def __init__(self, use_ai: bool = False, api_key: str = None):
        self.use_ai = use_ai
        self.api_key = api_key
        logger.info(f"Math Input Converter ready (AI mode: {use_ai})")

    def convert(self, text: str) -> str:
        """Convert natural language math to LaTeX."""
        text = text.strip().lower()

        # Try AI if enabled
        if self.use_ai and self.api_key:
            try:
                return self._ai_convert(text)
            except Exception as e:
                logger.warning(f"AI conversion failed: {e}")

        # Rule-based conversion
        return self._rule_convert(text)

    def _rule_convert(self, text: str) -> str:
        """Rule-based conversion of common math phrases to LaTeX."""
        # Handle fractions: "X over Y"
        text = self._convert_fractions(text)
        # Handle powers
        text = self._convert_powers(text)
        # Handle roots
        text = self._convert_roots(text)
        # Handle operators
        text = self._convert_operators(text)
        # Clean up
        text = text.replace("  ", " ").strip()
        return text

    def _convert_fractions(self, text: str) -> str:
        """Convert 'X over Y' to \\frac{X}{Y}."""
        pattern = r'(.+?)\s+over\s+(.+)'
        match = re.search(pattern, text)
        if match:
            numerator = match.group(1).strip()
            denominator = match.group(2).strip()
            numerator = self._rule_convert(numerator)
            denominator = self._rule_convert(denominator)
            return f"\\frac{{{numerator}}}{{{denominator}}}"
        return text

    def _convert_powers(self, text: str) -> str:
        """Convert power expressions to LaTeX superscripts."""
        text = re.sub(r'(\w+)\s+squared', r'\1^2', text)
        text = re.sub(r'(\w+)\s+cubed', r'\1^3', text)
        text = re.sub(r'(\w+)\s+to\s+the\s+power\s+of\s+(\w+)', r'\1^{\2}', text)
        text = re.sub(r'(\w+)\s+to\s+the\s+(\w+)', r'\1^{\2}', text)
        return text

    def _convert_roots(self, text: str) -> str:
        """Convert 'square root of X' to \\sqrt{X}."""
        pattern = r'square root of (.+)'
        match = re.search(pattern, text)
        if match:
            inner = match.group(1).strip()
            inner = self._rule_convert(inner)
            text = text.replace(match.group(0), f"\\sqrt{{{inner}}}")
        return text

    def _convert_operators(self, text: str) -> str:
        """Convert word operators to symbols."""
        text = re.sub(r'\bplus\b', '+', text)
        text = re.sub(r'\bminus\b', '-', text)
        text = re.sub(r'\btimes\b', '*', text)
        return text

    def _ai_convert(self, text: str) -> str:
        """Use Groq AI to convert complex natural language to LaTeX."""
        from groq import Groq
        client = Groq(api_key=self.api_key)
        prompt = f"""Convert this natural language math to LaTeX. Return ONLY the LaTeX.
Examples:
"x squared plus 1 over x minus 3" -> \\frac{{x^2 + 1}}{{x - 3}}
Now convert: {text}
LaTeX:"""
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=100,
            temperature=0.1,
        )
        return response.choices[0].message.content.strip()


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("  Math Input Converter Test")
    print("=" * 60 + "\n")

    converter = MathInputConverter(use_ai=False)

    tests = [
        "x squared plus 1 over x minus 3",
        "a over b",
        "x squared plus 3x minus 2",
        "square root of x plus 5",
    ]

    for t in tests:
        latex = converter.convert(t)
        print(f"  Input:  {t}")
        print(f"  Output: {latex}")
        print()
