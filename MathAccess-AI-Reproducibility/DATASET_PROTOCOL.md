# Independent V8 Evaluation Dataset

The file `data/v8_independent_100.csv` contains 100 LaTeX expressions, their broad
categories, and independently assigned expression-level taxonomy labels. The
labels were recorded without exposing parser predictions or ASTs to the annotator.

The taxonomy contains: Variable, Number, Operator, Function, Fraction, Derivative,
Superscript, Subscript, Group, Matrix, Cases, Limit, and Integral.

Policy highlights:
- Implicit multiplication is not an Operator.
- A symbol is Function only for explicit function application or clear named-function notation.
- Function-argument delimiters and script braces are not independently Group labels.
- Numeric script payloads and operator bounds are not automatically Number labels.
- Evaluation-bar conditions are not ordinary Subscript labels.
- Duplicate labels are collapsed at the expression level.

The evaluation measures presence/absence of taxonomy labels per expression. It does
not assess node multiplicity, complete AST topology, mathematical equivalence,
accessibility outcomes, or learning outcomes. See `results/MathAccess_V8_Heldout100_Independent_Evaluation_Report.md`
for the detailed reported results and disagreement analysis.
