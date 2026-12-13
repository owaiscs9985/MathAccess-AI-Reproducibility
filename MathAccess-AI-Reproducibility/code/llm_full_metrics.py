import json
import requests
import re
import time
from pathlib import Path
import sys

CODE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE_DIR))
from project_paths import CORPUS_PATH, RESULTS_DIR

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "mathstral:7b"

def ask_ollama(latex):
    prompt = f"""Analyze this LaTeX: {latex}

List ONLY the types that are ACTUALLY PRESENT. Do NOT guess or list types that MIGHT appear.

Available types: Fraction, Numerator, Denominator, Superscript, Subscript, Base, Exponent, Integral, Limit, Derivative, Matrix, Cases, Function, Variable, Number, Operator, Group, Expression.

Rules:
- A plain letter like x is ONLY Variable (not Superscript, not Subscript)
- A plain number like 3 is ONLY Number
- Superscript means a RAISED power like x^2
- Subscript means a LOWERED index like x_i
- Only list Base/Exponent when there is an actual superscript
- Only list Fraction when there is a \\frac command
- Only list Integral when there is a \\int command
- Only list Limit when there is a \\lim command
- Only list Matrix when there is a \\begin{{pmatrix}} or \\begin{{bmatrix}}

Answer with ONLY a comma-separated list. Example: Fraction, Variable, Number"""

    try:
        response = requests.post(
            OLLAMA_URL,
            json={"model": MODEL_NAME, "prompt": prompt, "stream": False, "options": {"temperature": 0}},
            timeout=120
        )
        result = response.json()["response"].strip()
        return result
    except Exception as e:
        return f"ERROR: {str(e)[:50]}"

def extract_types_from_reply(reply):
    known_types = ["Fraction", "Numerator", "Denominator", "Superscript", "Subscript", 
                   "Base", "Exponent", "Integral", "Limit", "Derivative", "Matrix", 
                   "Cases", "Function", "Variable", "Number", "Operator", "Group", "Expression"]
    
    cleaned = re.sub(r'\d+\.\s*', '', reply)
    cleaned = cleaned.replace('.', ' ').replace('\n', ' ')
    
    found = []
    for t in known_types:
        if t in cleaned:
            found.append(t)
    return found

with CORPUS_PATH.open("r", encoding="utf-8") as f:
    corpus = json.load(f)

all_categories = list(corpus["categories"].keys())
results = {}

for cat_name in all_categories:
    cat_data = corpus["categories"][cat_name]
    tp = 0
    fn = 0
    fp = 0
    print(f"\n=== {cat_name} ===")
    
    for i, expr in enumerate(cat_data["expressions"], 1):
        latex = expr["latex"]
        expected = expr["expected_types"]
        ollama_reply = ask_ollama(latex)
        found_types = extract_types_from_reply(ollama_reply)
        
        for et in expected:
            if et in found_types:
                tp += 1
            else:
                fn += 1
        
        exclude = {"Numerator", "Denominator", "Base", "Exponent", "Group", "Expression"}
        for ft in found_types:
            if ft not in expected and ft not in exclude:
                fp += 1
        
        print(f"[{i:2d}/{len(cat_data['expressions'])}] {latex[:35]:35s} -> Found: {found_types}")
        time.sleep(0.5)
    
    precision = tp / (tp + fp) * 100 if (tp + fp) > 0 else 100
    recall = tp / (tp + fn) * 100 if (tp + fn) > 0 else 0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0
    
    results[cat_name] = {
        "precision": round(precision, 1),
        "recall": round(recall, 1),
        "f1": round(f1, 1),
        "tp": tp,
        "fp": fp,
        "fn": fn
    }
    
    print(f"{cat_name}: P={precision:.1f}% R={recall:.1f}% F1={f1:.1f}%")

output_path = RESULTS_DIR / "llm_mathstral_full_metrics_final.json"
with output_path.open("w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)

print("\n=== SUMMARY ===")
for cat, data in results.items():
    print(f"{cat:25s} | P: {data['precision']:5.1f}% | R: {data['recall']:5.1f}% | F1: {data['f1']:5.1f}%")
print(f"Saved to {output_path}")