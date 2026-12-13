import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from unittest.mock import patch

from sympy import Float, Rational, simplify, sqrt

from tarski.nash import NoNashBranch, main, reconstruct_nash, t


# Points on u² = 1 + r² from the triples (3,4,5) and (5,12,13).
HYPERBOLA = [(0, 1), (Rational(3, 4), Rational(5, 4)), (-Rational(3, 4), Rational(5, 4)),
             (Rational(4, 3), Rational(5, 3)), (-Rational(4, 3), Rational(5, 3)),
             (Rational(5, 12), Rational(13, 12))]


class NashTests(unittest.TestCase):
    def test_four_ambiguous_nodes_and_two_fifth_values(self):
        points = [(-2, 13), (-1, 7), (1, 7), (2, 13)]
        for value, expected in [(3, sqrt(40*t**2 + 9)), (5, 2*t**2 + 5)]:
            for r, u in points:
                self.assertEqual(expected.subs(t, r), u)
            self.assertEqual(reconstruct_nash(points + [(0, value)]), expected)
        with self.assertRaisesRegex(ValueError, "пяти") as error:
            reconstruct_nash(points)
        self.assertNotIsInstance(error.exception, NoNashBranch)

    def test_affine_and_constant(self):
        for f in (Rational(0), Rational(7, 2), 1 - 2*t/3):
            samples = ((i, f.subs(t, i)) for i in range(-4, 5))
            self.assertEqual(reconstruct_nash(samples), f)

    def test_quadratic_with_close_nodes(self):
        nodes = [1 + Fraction(i, 10**35) for i in range(7)]
        points = [(r, (r - 1)**2 / 3) for r in nodes]
        self.assertEqual(reconstruct_nash(points), ((t - 1)**2 / 3).expand())
        r, u = points[-1]
        with self.assertRaisesRegex(NoNashBranch, "Ранг матрицы равен 6"):
            reconstruct_nash(points[:-1] + [(r, u + Fraction(1, 10**100))])

    def test_pythagorean_triples_both_branches(self):
        for sign in (-1, 1):
            for n in (5, 6):
                points = [(r, sign*u) for r, u in HYPERBOLA[:n]]
                self.assertEqual(reconstruct_nash(reversed(points)), sign*sqrt(t**2 + 1))

    def test_shifted_root_sign_is_relative_to_midline(self):
        for sign in (-1, 1):
            points = [(r + 2, 3*r - 1 + sign*u*Rational(1, 2)) for r, u in HYPERBOLA]
            expected = 3*(t - 2) - 1 + sign*sqrt((t - 2)**2 + 1)/2
            self.assertEqual(simplify(reconstruct_nash(points) - expected), 0)

    def test_extra_point_on_opposite_branch(self):
        r, u = HYPERBOLA[-1]
        with self.assertRaisesRegex(NoNashBranch, "разные знаки"):
            reconstruct_nash(HYPERBOLA[:-1] + [(r, -u)])

    def test_two_parallel_lines(self):
        with self.assertRaisesRegex(NoNashBranch, "разные знаки"):
            reconstruct_nash([(r, 1 if r < 3 else -1) for r in range(5)])

    def test_absolute_value_with_and_without_vertex(self):
        for nodes in [range(-2, 3), (-3, -2, -1, 1, 2)]:
            with self.assertRaisesRegex(NoNashBranch, "квадрат линейной"):
                reconstruct_nash([(r, abs(r)) for r in nodes])

    def test_pole_outside_sample_interval(self):
        with self.assertRaisesRegex(NoNashBranch, "полюс при t = 1/2"):
            reconstruct_nash([(i, Fraction(1, 2*i - 1)) for i in range(1, 7)])

    def test_negative_discriminant_away_from_samples(self):
        with self.assertRaisesRegex(NoNashBranch, "не ограничен снизу"):
            reconstruct_nash([(i*i, i) for i in range(5)])
        with self.assertRaisesRegex(NoNashBranch, "не ограничен снизу"):
            reconstruct_nash([(Fraction(r, 5), Fraction(u, 5))
                              for r, u in ((0, 5), (3, 4), (-3, 4), (4, 3), (-4, 3))])
        # t² - 1 has a negative minimum even though all samples lie to the right of 1.
        with self.assertRaisesRegex(NoNashBranch, "дискриминант равен -4"):
            reconstruct_nash([((r + 1/r)/2, (r - 1/r)/2) for r in map(Rational, range(2, 7))])

    def test_rank_four_without_a_common_line(self):
        with self.assertRaisesRegex(NoNashBranch, "Ранг матрицы равен 4"):
            reconstruct_nash([(0, 1), (1, 1), (2, 1), (3, 1), (4, 2)])

    def test_bad_input_is_not_a_mathematical_refusal(self):
        for bad in [(0, 1), (0, 2), (1, 0.1), (1, True), (1, sqrt(2)), (Float(1), 2),
                    ("1", 2), (1,), (1, 2, 3), (1, None), {1, 2}, 12]:
            with self.subTest(bad=bad), self.assertRaises(ValueError) as error:
                reconstruct_nash(HYPERBOLA + [bad])
            self.assertNotIsInstance(error.exception, NoNashBranch)

    def test_command_line_and_stdin(self):
        def run(args, stdin=""):
            out, err = io.StringIO(), io.StringIO()
            with patch("sys.stdin", io.StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
                code = main(args)
            return code, out.getvalue(), err.getvalue()

        self.assertEqual(run("-2,13 -1,7 1,7 2,13 0,3".split()), (0, "f(t) = sqrt(40*t**2 + 9)\n", ""))
        self.assertEqual(run([], "0,1\n3/4,5/4 -3/4,5/4 -4/3,5/3 4/3,5/3"),
                         (0, "f(t) = sqrt(t**2 + 1)\n", ""))
        code, out, err = run(["0,2 1,1 2,0 3,1 4,2"])
        self.assertEqual((code, err), (1, ""))
        self.assertIn("квадрат линейной", out)
        for token in ["2", "2,3/0", "2,1.5", "2,1,3", "2,sqrt(4)", "2,1+1", "2,1/2/3", "2,1e9"]:
            code, out, err = run(["0,0 1,1 3,3 4,4", token])
            self.assertEqual((code, out), (2, ""))
            self.assertIn("Ошибка ввода", err)
