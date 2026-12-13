# MathAccess-AI

**An adaptive multimodal framework for accessible mathematical learning.**

This repository contains the current prototype implementation and the evaluation
artifacts needed to reproduce the software-level results reported for the framework.
The operational application uses a rule-based V8 parser adapter; Mathstral-7B is
used separately for local verbal explanation generation and for a distinct parser
benchmark. The optional Groq pathway converts natural-language input to LaTeX and
is disabled by default.

## Repository contents

```text
code/       Operational application, parser versions and evaluation modules
 data/      Independent V8 evaluation CSV and comparison benchmark corpus
 scripts/   Reproducible evaluation entry points
 results/   Reported metrics and generated evaluation outputs
 tests/     Parser and operational integration regression tests
```

## Environment

- Python 3.10 or later
- For the full interactive prototype: install `requirements.txt`.
- For the Mathstral benchmark only: install Ollama and pull `mathstral:7b`.
- The optional Groq natural-language-to-LaTeX pathway requires `requirements-optional.txt`
  and a user-supplied API key. Never commit secrets or `.env` files.

Install the dependencies:

```bash
python -m venv .venv
# Activate the environment, then:
python -m pip install -r requirements.txt
```

## Reproduce the independent V8 parser evaluation

From the repository root:

```bash
python scripts/evaluate_v8_independent.py
```

This evaluates the 100-expression CSV against `SemanticDecomposerV8` and writes
`results/independent_v8_metrics.json`. The reported evaluation is expression-level
taxonomy-label presence/absence, not a test of full AST topology or mathematical
equivalence. The frozen V8 parser must not be modified and then evaluated on the
same 100 expressions as if they were still an untouched test set.

## Reproduce the five-profile adaptation comparison

```bash
python scripts/run_adaptation_comparison.py
```

This is a deterministic software configuration comparison over five simulated
profiles. It is not a human-participant study and does not measure comprehension,
learning gains, or educational outcomes.

## Run regression tests

```bash
python -m compileall -q code tests scripts
PYTHONPATH=code python -m unittest discover -s tests -v
```

## Run the interactive prototype

```bash
python code/main.py
```

The application uses local rule-based expression decomposition, local audio/tactile
rendering components, and Ollama-backed verbal explanation generation. Hardware
playback and operating-system integrations depend on the local machine. Actual
end-to-end hardware timing and tactile display-onset measurements are not provided
by the included mocked smoke tests.

## Optional Mathstral-7B parser benchmark

Install and start Ollama, then run:

```bash
ollama pull mathstral:7b
ollama serve
python code/llm_full_metrics.py
```

This is a separate comparison on `data/comparison_corpus.json`; it is not the
independent V8 parser evaluation. The benchmark makes local inference requests and
may take several minutes. The reported result file is included in `results/`.

## Interpretation and limitations

- Parser metrics quantify expression-level taxonomy-label agreement only.
- The navigable tree and marked overlay nodes do not establish complete AST topology.
- Adaptation results characterize deterministic configuration selection for simulated profiles.
- The prototype's multimodal execution is sequential.
- The repository does not contain a human-participant study or learning-outcome evidence.
- No independently measured end-to-end latency claim should be inferred from the
  illustrative component estimates previously used during development.

## Data availability

The independent 100-expression evaluation data, comparison corpus, code, and
software-level result files are included in this repository. A public repository URL
will be added to the manuscript's Data Availability statement after publication of
this repository has been completed and verified.
