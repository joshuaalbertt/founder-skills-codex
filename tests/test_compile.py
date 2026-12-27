import json
from pathlib import Path
import tempfile
import unittest
from _load import load, example

plan = load("founder-plan", "compile")


class Compile(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.d = Path(self.temp.name)
        (self.d / "idea.md").write_text("# Example", encoding="utf-8")

    def numbers(self, **changes):
        s = json.loads(Path(example("founder-cfo", "example.json")).read_text(encoding="utf-8"))
        s.update(changes)
        (self.d / "numbers.json").write_text(json.dumps(s), encoding="utf-8")

    def panel(self, buys, currency="CAD"):
        d = self.d / "panel" / "trial"
        d.mkdir(parents=True, exist_ok=True)
        (d / "results.json").write_text(json.dumps({"buys": buys, "answered": 100, "dealt": 100,
            "source_type": "simulated", "run_id": "sample", "currency": currency}), encoding="utf-8")
        return d

    def test_no_numbers_is_incomplete(self):
        v, text = plan.compile_plan(self.d)
        self.assertEqual(v, "Incomplete")
        self.assertIn("Market validation: not established", text)

    def test_financial_status_not_changed_by_simulated_rate(self):
        self.numbers()
        for buys in (0, 40, 100):
            v, text = plan.compile_plan(self.d, self.panel(buys))
            self.assertEqual(v, "Projection passes checks")
            self.assertIn("not a conversion forecast", text)
            self.assertIn("93,926", text)

    def test_losing_money_needs_review(self):
        self.numbers(price=3)
        self.assertEqual(plan.verdict(self.d)[0], "Projection needs review")

    def test_capacity_includes_ramp(self):
        self.numbers(capacity_per_day=400, ramp_per_day=[500] * 12)
        self.assertEqual(plan.verdict(self.d)[0], "Projection needs review")

    def test_no_implicit_selection(self):
        self.numbers()
        self.panel(100)
        _, text = plan.compile_plan(self.d)
        self.assertIn("No panel run selected", text)
        self.assertNotIn("100 of 100", text)

    def test_stale_cfo_is_not_compiled(self):
        self.numbers()
        (self.d/"cfo.md").write_text("obsolete report",encoding="utf-8")
        _, text=plan.compile_plan(self.d)
        self.assertIn("WARNING: cfo.md",text)
        self.assertNotIn("obsolete report",text)

    def test_currency_mismatch(self):
        self.numbers()
        with self.assertRaises(ValueError):
            plan.compile_plan(self.d,self.panel(20,"IDR"))


if __name__ == "__main__":
    unittest.main()
