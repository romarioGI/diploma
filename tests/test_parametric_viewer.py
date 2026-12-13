"""Parameter regimes in the CLI, browser and standalone reports."""
from html import escape
import re
from unittest import TestCase
from xml.etree import ElementTree

from tarski.application import calculate, demonstration
from tarski.web import html


class ParametricViewerTests(TestCase):
    def test_example_button_submits_a_live_query(self):
        start = html(live=True)
        button = re.search(r'<button [^>]*form="series-example"[^>]*>', start)
        self.assertIsNotNone(button)
        fields = re.search(r'<form id="series-example"[^>]*>(.*?)</form>', start, re.S)[1]
        params = dict(re.findall(r'name="(\w+)" value="([^"]*)"', fields))
        self.assertEqual(params["field"], "real")
        self.assertEqual(params["formula"], "exists x. sum_is(x,[0],[0,r],[1,-r],a)")
        data = calculate(params)
        locus, = data["loci"]
        self.assertEqual(locus["kind"], "parametric")
        self.assertIn("r", locus["variables"])
        self.assertTrue({"all", "two"} <= {case["kind"] for case in locus["cases"]})
        for page in [html(data), html(data, live=True, params=params)]:
            self.assertIn(escape(data["result"]), page)
            self.assertIn('<table class="regimes">', page)
            self.assertIn(escape(locus["description"]), page)
            self.assertEqual(page.count("<svg"), len(locus["cases"]))
        self.assertIn(locus["description"], demonstration(data))

    def test_power_and_paired_generators_do_not_shadow_a_parameter(self):
        for formula, labels in [
                ("power_sum(1,[1],[1,-z],a)", ["F(z_) =", "Степенной ряд в точке 1"]),
                ("power_converges(x,[1],[1,-z])", ["F(z_) =", "Степенной ряд в точке x"]),
                ("exists x. converges(x,[0],[0,z],[1,-z])", ["A(z_) =", "B(z_) ="])]:
            data = calculate(dict(formula=formula, field="real"))
            for output in (html(data), demonstration(data)):
                for label in labels:
                    self.assertIn(label, output)
                if formula.startswith("power"):
                    self.assertNotIn("θ =", output)

    def test_all_case_types_escape_the_exact_conditions(self):
        circles = {}
        for series in ("[0],[0,r],[1,-r]", "[0,r],[0],[1,-r]",
                       "[0,4*r],[5,-3*r],[5,-6*r,5*r^2]"):
            data = calculate(dict(formula=f"exists x. converges(x,{series})", field="real"))
            page = html(data)
            plain = demonstration(data)
            self.assertNotIn("<script", page)
            self.assertNotIn("<form", page)
            graphs = re.findall(r"<svg.*?</svg>", page, re.S)
            for case, graph in zip(data["loci"][0]["cases"], graphs, strict=True):
                for key in ("condition", "phases"):
                    self.assertIn(escape(case[key]), page)
                    self.assertIn(case[key], plain)
                circles[case["kind"]] = ElementTree.fromstring(graph).findall(".//circle")
        self.assertEqual(len(circles["two"]), 3)
        self.assertEqual(len(circles["empty"]), 1)
        self.assertNotEqual(circles["all"][0].get("stroke"), circles["empty"][0].get("stroke"))
        self.assertTrue(circles["formula"][0].get("stroke-dasharray"))

    def test_no_phases_are_invented_for_a_general_reduction(self):
        for q, label in [("[1,-1,-1]", "смешанных радиусах"), ("[1,-r,-1]", "Параметр ряда")]:
            data = calculate(dict(formula=f"converges(0,[0],[1],{q})", field="real"))
            for output in (html(data), demonstration(data)):
                self.assertIn(label, output)
                self.assertNotIn("<svg", output)
                self.assertNotIn("Фазы сходимости за период", output)
