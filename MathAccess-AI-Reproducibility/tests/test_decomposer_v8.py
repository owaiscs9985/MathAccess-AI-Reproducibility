import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'code'))
from decomposer_v8 import decompose, collect_types

class TestV8AdjudicationNormalization(unittest.TestCase):
    def labels(self, expr):
        return collect_types(decompose(expr))

    def test_numeric_coefficient_parentheses_are_group_not_function(self):
        x = self.labels(r'4p(2q-7)+9')
        self.assertIn('Group', x); self.assertNotIn('Function', x)

    def test_angle_bracket_tuple_is_group(self):
        self.assertIn('Group', self.labels(r'\vec{H}(x,y)=\langle x-y,xy\rangle'))

    def test_evaluation_bar_is_not_subscript(self):
        self.assertNotIn('Subscript', self.labels(r'\left.\frac{dy}{dx}\right|_{x=3}'))

    def test_product_upper_bound_not_superscript_label(self):
        self.assertNotIn('Superscript', self.labels(r'\prod_{i=2}^{n}(1+r_i)'))

    def test_named_operatorname_is_function(self):
        self.assertIn('Function', self.labels(r'\operatorname{tr}\begin{pmatrix}u&v\\w&z\end{pmatrix}'))

    def test_factorial_is_function_per_annotation_policy(self):
        self.assertIn('Function', self.labels(r'\frac{n!}{(n-k)!k!}'))

    def test_bare_vector_symbol_is_not_function(self):
        x = self.labels(r'\vec{a}\times(\vec{b}-\vec{c})')
        self.assertIn('Variable', x); self.assertNotIn('Function', x)

    def test_explicit_vector_function_remains_function(self):
        self.assertIn('Function', self.labels(r'\vec{G}(r,s,t)=\langle rs,st,tr\rangle'))

    def test_integral_parenthesized_integrand_labels(self):
        x = self.labels(r'\int_1^b (t^4+3t)\,dt')
        for label in ('Group','Integral','Number','Operator','Superscript','Variable'):
            self.assertIn(label, x)
        self.assertNotIn('Function', x)

    def test_partial_derivative_bare_f_is_variable(self):
        x = self.labels(r'\frac{\partial^3 f}{\partial x^2\partial y}')
        self.assertIn('Variable', x); self.assertNotIn('Function', x)

    def test_left_right_parentheses_are_grouping(self):
        self.assertIn('Group', self.labels(r'\frac{d}{ds}\left(q(s)\sin\varphi(s)\right)'))

    def test_derivative_parenthesized_product_is_group(self):
        self.assertIn('Group', self.labels(r'\frac{d}{dt}(e^{3t}\sin t)'))

    def test_function_argument_inside_integral_is_not_group(self):
        self.assertNotIn('Group', self.labels(r'\int_0^{2\pi} \cos(3\theta)\,d\theta'))

    def test_metadata(self):
        meta = decompose('x+y')['metadata']
        self.assertEqual(meta['parser_version'], '8.0-experimental-adjudication-normalization')
        self.assertEqual(meta['taxonomy_policy'], 'expression-only-v2')

if __name__ == '__main__': unittest.main()
