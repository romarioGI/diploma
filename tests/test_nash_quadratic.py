"""Finite samples of an N₂ graph, including specialization on diagonals."""
from itertools import permutations
import unittest

import sympy as sp

from tarski.engine import substitute as replace_values
from tarski.nash import NoNashBranch, reconstruct_nash
from tarski.nash_quadratic import compatibility


def substitute(formula, env):
    return replace_values(formula, {x: sp.sympify(v) for x, v in env.items()})


class QuadraticTests(unittest.TestCase):
    def test_interpolation_and_repeated_nodes(self):
        x, y = sp.symbols("x y")
        self.assertIs(compatibility([]), True)
        self.assertIs(compatibility([(2, 1), (2, 0)]), False)
        q = compatibility([(0, 0), (1, 1), (2, 7), (x, y)])
        self.assertIs(substitute(q, {x: 2, y: 7}), True)
        self.assertIs(substitute(q, {x: 2, y: 8}), False)
        self.assertIs(substitute(q, {x: 3, y: 13}), False)
        self.assertIs(substitute(q, {x: 3, y: 14}), True)

    def test_four_nodes(self):
        for values, expected in [([1, 4, 7, 10], True), ([1, 1, 2, 7], True),
                                 ([-2, 0, 1, -3], True), ([0, 1, 2, 4], False),
                                 ([0, 1, 0, 2], False)]:
            for p in permutations(list(enumerate(values))):
                self.assertIs(compatibility(p), expected, p)

    def test_five_nodes_and_specializations(self):
        x, y = sp.symbols("x y")
        q = compatibility([(-2, 13), (-1, 7), (1, 7), (2, 13), (x, y)])
        for point, expected in [((0, 3), True), ((0, 5), True), ((0, -3), False),
                                ((1, 7), True), ((1, 8), False)]:
            self.assertIs(substitute(q, dict(zip((x, y), point))), expected)

    def test_against_reconstruction(self):
        # The independent reconstruction solves a 5x6 rational linear system.
        for data in [[5]*5, [3, 5, 7, 9, 11], [i*i for i in range(5)],
                     [13, 7, 3, 7, 13], [13, 7, -3, 7, 13],
                     [2, 1, 0, 1, 2], [1, 1, 1, 1, 2],
                     [sp.Rational(1, 2*i+1) for i in range(5)]]:
            samples = list(enumerate(data))
            try:
                reconstruct_nash(samples)
                expected = True
            except NoNashBranch:
                expected = False
            self.assertIs(compatibility(samples), expected, samples)
            self.assertIs(compatibility(reversed(samples)), expected, samples)

    def test_nonconstant_extra_pair_and_opposite_branch(self):
        x, y = sp.symbols("x y")
        for data, value in [([13, 7, 3, 7, 13], 7), ([i*i for i in range(5)], 1),
                            ([2*i+1 for i in range(5)], 3)]:
            q = compatibility([(x, y), *enumerate(data)])
            self.assertIs(substitute(q, {x: 1, y: value}), True)
            self.assertIs(substitute(q, {x: 1, y: -value}), False)
        q = compatibility([*enumerate([13, 7, 3, 7, 13]), (x, y)])
        # 40*(t-2)^2 + 9 = y², at the new node 5/3.
        self.assertIs(substitute(q, {x: sp.Rational(5, 3), y: sp.Rational(11, 3)}), True)
        self.assertIs(substitute(q, {x: sp.Rational(5, 3), y: -sp.Rational(11, 3)}), False)

    def test_symbolic_probes_and_singular_conics(self):
        probes = sp.symbols("p:5")
        q = compatibility(enumerate(probes))
        for values, ok in [([1]*5, True), ([0, 1, 4, 9, 16], True),
                           ([13, 7, 3, 7, 13], True), ([13, 7, -3, 7, 13], False),
                           ([1, 0, 0, 0, 0], False), ([2, 1, 0, 1, 2], False)]:
            self.assertIs(substitute(q, dict(zip(probes, values))), ok)
