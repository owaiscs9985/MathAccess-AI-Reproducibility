# SemanticDecomposerV8 — Independent 100-expression Evaluation

## Protocol and integrity

- Parser: SemanticDecomposerV8
- Frozen source commit: `5920c11`
- Taxonomy policy: `expression-only-v2`
- Expressions evaluated: 100
- IDs and LaTeX expressions: all 100 match the frozen prediction records.
- Independent labels: 100/100 complete.
- Reviewer rationales: 100/100 complete.
- Labels outside the agreed 13-label taxonomy: 0.
- Duplicate labels within an annotation: 0.
- Frozen prediction file SHA-256 matches the freeze manifest.
- The annotated workbook hash differs from the original blank corpus hash, as expected after annotations were entered; expression/ID correspondence was checked directly.
- AST span validation: 0 invalid, out-of-bounds, or parent-containment errors.

## Overall results

| Metric | Result |
|---|---:|
| Micro precision | 99.52% |
| Micro recall | 99.05% |
| Micro F1 | **99.29%** |
| Macro F1 (13 labels) | 99.28% |
| Exact label-set agreement | **94/100 (94.0%)** |
| TP / FP / FN | 417 / 2 / 4 |

## Per-label results

| Label | TP | FP | FN | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|---:|---:|---:|
| Cases | 10 | 0 | 0 | 100.00% | 100.00% | 100.00% | 10 |
| Derivative | 12 | 0 | 0 | 100.00% | 100.00% | 100.00% | 12 |
| Fraction | 31 | 0 | 0 | 100.00% | 100.00% | 100.00% | 31 |
| Function | 37 | 1 | 0 | 97.37% | 100.00% | 98.67% | 37 |
| Group | 22 | 0 | 3 | 100.00% | 88.00% | 93.62% | 25 |
| Integral | 10 | 0 | 0 | 100.00% | 100.00% | 100.00% | 10 |
| Limit | 10 | 0 | 0 | 100.00% | 100.00% | 100.00% | 10 |
| Matrix | 10 | 0 | 0 | 100.00% | 100.00% | 100.00% | 10 |
| Number | 52 | 1 | 0 | 98.11% | 100.00% | 99.05% | 52 |
| Operator | 73 | 0 | 1 | 100.00% | 98.65% | 99.32% | 74 |
| Subscript | 10 | 0 | 0 | 100.00% | 100.00% | 100.00% | 10 |
| Superscript | 43 | 0 | 0 | 100.00% | 100.00% | 100.00% | 43 |
| Variable | 97 | 0 | 0 | 100.00% | 100.00% | 100.00% | 97 |

## Expression-level disagreements

### Z-024 — powers_indices
- Expression: `(s^2)^3-t^4`
- Gold labels: Group, Operator, Superscript, Variable
- V8 labels: Operator, Superscript, Variable
- Difference: missing ['Group']; extra none
- Reviewer rationale: Group (s^2); exponent digits excluded.

### Z-030 — powers_indices
- Expression: `\sqrt[3]{x^5+y^2}`
- Gold labels: Function, Operator, Superscript, Variable
- V8 labels: Function, Number, Operator, Superscript, Variable
- Difference: missing none; extra ['Number']
- Reviewer rationale: Radical is Function; root index 3 and exponent digits not counted.

### Z-045 — derivatives
- Expression: `\left.\frac{dg}{ds}\right|_{s=2}`
- Gold labels: Derivative, Fraction, Variable
- V8 labels: Derivative, Fraction, Function, Variable
- Difference: missing none; extra ['Function']
- Reviewer rationale: Evaluation condition s=2 is not Subscript and not counted as Number; g is bare.

### Z-089 — piecewise
- Expression: `\sigma(x)=\begin{cases}\sin x,&x\in[0,\pi]\\0,&\text{otherwise}\end{cases}`
- Gold labels: Cases, Function, Group, Number, Variable
- V8 labels: Cases, Function, Number, Variable
- Difference: missing ['Group']; extra none
- Reviewer rationale: Interval [0,\pi] treated as bracketed tuple Group (ambiguous); constant 0 counted; \text{otherwise} not typed.

### Z-090 — piecewise
- Expression: `m(y)=\begin{cases}y^3,&y<1\\2y,&y\geq1\end{cases}`
- Gold labels: Cases, Function, Number, Operator, Superscript, Variable
- V8 labels: Cases, Function, Number, Superscript, Variable
- Difference: missing ['Operator']; extra none
- Reviewer rationale: Constants 2, 1 counted; exponent excluded.

### Z-091 — multivariable_vectors
- Expression: `\nabla f=(f_x,f_y,f_z)`
- Gold labels: Group, Operator, Subscript, Variable
- V8 labels: Operator, Subscript, Variable
- Difference: missing ['Group']; extra none
- Reviewer rationale: \nabla is Operator; tuple (f_x,f_y,f_z) is Group; f is bare Variable; subscripts x,y,z.

## Interpretation

V8 achieved 99.29% micro F1 and 94% exact label-set agreement on this newly annotated 100-expression set. The set was prepared independently of the earlier 30-, 50-, and 100-expression corpora, and V8 predictions were frozen before annotation. These results therefore provide the first independent evaluation of V8 in this workflow.

The remaining errors are concentrated in `Group`, `Operator`, and isolated false-positive classifications of `Number` and `Function`. The six disagreements should be reviewed for whether they represent parser defects or remaining annotation-policy edge cases.

These metrics evaluate expression-level presence/absence of taxonomy labels. They do not establish AST topology correctness, node multiplicity, mathematical equivalence, accessibility benefit, or learning outcomes. The zero span-error result is a structural sanity check, not proof that every AST is semantically correct.

## Release recommendation

Do not modify V8 and then report the same 100 expressions as an independent test of the modified version. Preserve this result as the independent V8 evaluation. Any changes prompted by these six cases should be developed as a new version and evaluated on a further untouched corpus, or reported transparently as post-test refinement.