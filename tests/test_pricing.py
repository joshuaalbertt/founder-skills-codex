import csv
from pathlib import Path
import json
import tempfile
import unittest

from _load import load

vw = load("founder-pricing", "van_westendorp")


def rows(n=40):
    out = []
    for i in range(n):
        k = i / float(n - 1)
        out.append((2.5 + k, 4.0 + k, 6.0 + 1.5 * k, 7.5 + 2 * k))
    return out


class Pricing(unittest.TestCase):
    def test_points_are_ordered_and_inside_the_answers(self):
        res = vw.analyse(rows())
        p = res["points"]
        for k in ("PMC", "PME", "OPP", "IPP"):
            self.assertIsNotNone(p[k], k)
            self.assertTrue(2.5 <= p[k] <= 9.5, (k, p[k]))
        self.assertLess(p["PMC"], p["PME"])
        self.assertLessEqual(p["PMC"], p["OPP"])
        self.assertLessEqual(p["OPP"], p["PME"])

    def test_out_of_order_and_incomplete_rows_are_dropped(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = str(Path(temp.name) / "p.csv")
        with open(path, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(vw.KEYS)
            for r in rows(10):
                w.writerow(r)
            w.writerow((9, 4, 6, 8))       # too cheap above a bargain: out of order
            w.writerow((3, "", 6, 8))      # incomplete
        got, dropped = vw.read(path)
        self.assertEqual((len(got), dropped), (10, 2))

    def test_decimal_formats_and_grouping(self):
        for decimal, inputs in [
            ("dot", ["12.50", "$1,250.50", "1,250,000", "1250000"]),
            ("comma", ["12,50", "1.250,50", "1.250.000", "1250000"]),
        ]:
            with self.subTest(decimal=decimal):
                self.assertEqual([vw._f(v, decimal) for v in inputs], [12.5, 1250.5, 1250000, 1250000])
        self.assertEqual(vw._f("1.250"), 1.25)
        self.assertEqual(vw._f("1.250", "comma"), 1250)
        self.assertEqual(vw._f("1,250"), 1250)
        self.assertEqual(vw._f("1,250", "comma"), 1.25)
        self.assertEqual(vw._f("  $ .5 "), 0.5)
        self.assertEqual(vw._f("1e3"), 1000)

    def test_malformed_prices_fail_instead_of_rescaling(self):
        for decimal, invalid in [
            ("dot", ["12,50", "1.250,50", "1,25,000", "1,,250", "1.2.3", "1,250.5,0"]),
            ("comma", ["12.50", "1,250.50", "1.25.000", "1..250", "1,2,3", "1.250,5.0"]),
        ]:
            for value in invalid + ["0", "-3", "NaN", "Inf", "1e16", "1e-999", "1$2", "1 250", True]:
                with self.subTest(decimal=decimal, value=value), self.assertRaises(vw.PricingError):
                    vw._f(value, decimal)

    def test_panel_numbers_are_independent_of_csv_format(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "results.json"
            panel = {"run_id": "sample", "source_type": "simulated",
                     "price_rows": [[1.25, 12.50, 1250.50, 2000]]}
            path.write_text(json.dumps(panel), encoding="utf-8")
            self.assertEqual(vw.read(str(path), "comma"), ([(1.25, 12.5, 1250.5, 2000)], 0))

    def test_too_few_answers_is_refused(self):
        with self.assertRaises(vw.PricingError):
            vw.analyse(rows(4))

    def test_report_places_the_price(self):
        res = vw.analyse(rows())
        self.assertIn("**inside** the acceptable range", vw.report(res, 0, price=6.5))
        self.assertIn("**above** the acceptable range", vw.report(res, 0, price=40))


if __name__ == "__main__":
    unittest.main()
