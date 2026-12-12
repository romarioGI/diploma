"""Grammar, scope, exact arithmetic and explicit rejection of non-polynomials."""
import unittest

import sympy as sp

from tarski.syntax import Atom, Logic, Quantifier, parse, parse_term, pretty, render


class SyntaxTests(unittest.TestCase):
    def test_original_console_spellings(self):
        forms = [
            r"(\exists x_1)(\forall a)a*x_1^2^2+b*x_1+c=0 \land c\over 2>0",
            "(∃x_1)(∀a)a*x_1^4+b*x_1+c=0&c/2>0",
            "exists x_1. forall a. a*x_1^4+b*x_1+c=0 and c/2>0",
        ]
        for text in forms:
            self.assertEqual(parse(text), parse(forms[0]))
        self.assertEqual(parse(r"(\forall x)(y<0 \to x^2>y)"),
                         parse("∀x (y < 0 → x^2 > y)"))
        self.assertEqual(parse(r"\lnot x=y \lor \true"), parse("¬x=y ∨ ⊤"))

    def test_scope_and_shadowing(self):
        x = sp.Symbol("x")
        zero = Atom(x, "=")
        positive = Atom(x, ">")
        self.assertEqual(parse("∃x x=0 or (∀x. x>0)"),
                         Quantifier("exists", x, Logic("or", (
                             zero, Quantifier("forall", x, positive)))))
        self.assertEqual(parse("(exists x. x=0) or x>0"),
                         Logic("or", (Quantifier("exists", x, zero), positive)))
        self.assertEqual(parse("not exists x. x=0 and x>0"),
                         Logic("not", (Quantifier("exists", x,
                                                  Logic("and", (zero, positive))),)))

    def test_logic_precedence(self):
        self.assertEqual(
            parse("not x<=0 and x!=y or true -> y<0 -> x>0 <-> false"),
            parse("(((not (x≤0)) ∧ (x≠y)) ∨ true) → ((y<0) → (x>0)) ↔ ⊥"),
        )
        self.assertEqual(parse("true -> false -> true"),
                         Logic("->", (True, Logic("->", (False, True)))))
        self.assertEqual(parse("true & false && true"),
                         Logic("and", (True, False, True)))
        self.assertEqual(parse("!a>=b | c<d"), parse("not (a>=b) or c<d"))

    def test_polynomial_arithmetic(self):
        x = sp.Symbol("x")
        self.assertEqual(parse_term("-x^2^3"), -(x**8))
        self.assertEqual(parse_term("(-x)^2"), x**2)
        self.assertEqual(parse_term("x^0 + (x-1)*(x+1)"), x**2)
        self.assertEqual(parse_term("3/4/2 - -2*x"), 2*x + sp.Rational(3, 8))
        self.assertEqual(parse_term("0.1000000000000000001 - 1/10"), sp.Rational(1, 10**19))
        self.assertEqual(parse("(x+1)^2/3 > x*(x+2)/3"), Atom(sp.Rational(1, 3), ">"))
        self.assertEqual(parse_term("I + E + pi"), sum(map(sp.Symbol, ["I", "E", "pi"])))

    def test_round_trip(self):
        for text in ["((x+1)*(x-1))^3 = -2/3", "∀x. ∃y. y>x",
                     "not (forall x. x=0 or not y>x) and (y>z or a=b)",
                     "(true -> false) -> (true -> false)",
                     "(x<y <-> y>x) <-> false", "true or (false or true)",
                     "((a=0 or b<1) and z=0) or (a>0 and z=1)", "α_2·β ≥ 0"]:
            with self.subTest(text=text):
                tree = parse(text)
                self.assertEqual(parse(render(tree)), tree)
        poly = parse_term("x^2 + x/2 - 3/7")
        self.assertEqual(parse_term(pretty(poly)), poly)

    def test_invalid_input(self):
        for text in ["", "x", "0", "x<y<z", "x=0 xyz", "x<0)", "x\x00=0",
                     "(x=0", "exists 1. true", "(forall x)", "∃", "∀x. y=",
                     "x<true", "x and y", "x*(y=0)=0", "not 1", "2x=0",
                     "x/y=0", "x/(x-x)=0", "1/0=1", "x^-2=1", "x^y=1",
                     "x^(1/2)=1", "sin(x)=0", "__import__('os')", "x.__class__=0"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(text)
        for text in ["x=0", "false", "exists x. x=0", "x^", "x y"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_term(text)

    def test_reject_large_expansions_before_computing(self):
        for text in ["x^10000000", "(x^100)^100", "(x+y+z+t)^100",
                     "2^2^1000", "9"*3601]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_term(text)
