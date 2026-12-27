import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from _load import ROOT, example

ROOT = Path(ROOT)


class WorkflowCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.f = self.d / "founder"
        self.f.mkdir()

    def run_cli(self, path, *args, stdin=None, expected=0):
        reply = subprocess.run([sys.executable, str(ROOT/path), *map(str,args)], cwd=self.d, text=True,
                               input=stdin, capture_output=True, timeout=15)
        self.assertEqual(reply.returncode, expected, reply.stdout+"\n"+reply.stderr)
        return reply.stdout

    def test_survey_cli_preserves_price_scale_and_rejects_bad_fields(self):
        survey = self.f / "survey.csv"
        report = self.f / "pricing-curve.md"
        args = ["skills/founder-pricing/van_westendorp.py", "founder/survey.csv",
                "--source-type", "survey", "--currency", "IDR"]
        with survey.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["too_cheap", "cheap", "expensive", "too_expensive"])
            writer.writerows([["12,50", "1.250,50", "2.500", "5.000"]] * 5)
        self.run_cli(*args, "--out", report, expected=2)
        self.assertFalse(report.exists())
        result = json.loads(self.run_cli(*args, "--decimal", "comma", "--json"))
        self.assertEqual(result["median"], {"too_cheap": 12.5, "cheap": 1250.5,
                                            "expensive": 2500, "too_expensive": 5000})
        self.run_cli(*args, "--decimal", "comma", "--price", "1.250,50", "--out", report)
        self.assertIn("Your current price, IDR 1250.50", report.read_text(encoding="utf-8"))
        self.run_cli(*args, "--decimal", "comma", "--price", "1.25,50", expected=2)
        with survey.open("a", encoding="utf-8") as fh:
            fh.write("12,50,100,200,300\n")
        self.run_cli(*args, "--decimal", "comma", expected=2)

    def test_all_four_cli_tools_with_fictional_fixture(self):
        customer = json.loads(Path(example("founder-consumer", "customer.example.json")).read_text(encoding="utf-8"))
        customer.update(currency="IDR", business="Example repair subscription")
        (self.f/"customer.json").write_text(json.dumps(customer),encoding="utf-8")
        (self.f/"pitch.md").write_text("A repair subscription. IDR 100000 per month.",encoding="utf-8")
        (self.f/"idea.md").write_text("# Example repair subscription",encoding="utf-8")
        run = self.f/"panel"/"trial"
        panel = "skills/founder-consumer/panel.py"
        self.run_cli(panel,"--dir",run,"init","--customer","founder/customer.json","--pitch","founder/pitch.md","--n",6,"--seed",11)
        self.run_cli(panel,"--dir",run,"prompts")
        state = json.loads((run/"panel.json").read_text(encoding="utf-8"))
        for i in range(1,7):
            buyer = f"P{i:03d}"
            data = dict(id=buyer,run_id=state["run_id"],buys=i%2==0,reason_code="price",reason="fixture",
                        objection="fixture",would_change_my_mind="",purchases_first_month=1 if i%2==0 else 0,
                        price_too_cheap=20000+i*1000,price_cheap=50000+i*1000,price_expensive=110000+i*2000,
                        price_too_expensive=190000+i*3000)
            self.run_cli(panel,"--dir",run,"save",buyer,stdin=json.dumps(data))
        self.run_cli(panel,"--dir",run,"check")
        self.run_cli(panel,"--dir",run,"tally")
        report=json.loads((run/"results.json").read_text(encoding="utf-8"))
        self.assertEqual((report["answered"],report["buys"]), (6,3))
        price="skills/founder-pricing/van_westendorp.py"
        self.run_cli(price,run/"results.json","--currency","IDR","--source-type","simulated","--out","founder/pricing-curve.md")
        self.run_cli(price,run/"results.json","--currency","USD","--source-type","simulated",expected=2)
        numbers=dict(business="Example repair subscription",unit="client-month",currency="IDR",price=100000,
                     variable=[{"label":"service","cost":40000}],fixed_monthly=[{"label":"overhead","cost":1200000}],
                     startup=[{"label":"setup","cost":1000000}],plan_per_day=50/30,ramp_per_day=[50/30]*12)
        (self.f/"numbers.json").write_text(json.dumps(numbers),encoding="utf-8")
        self.run_cli("skills/founder-cfo/unit_economics.py","founder/numbers.json","--out","founder/cfo.md")
        self.run_cli("skills/founder-plan/compile.py","--dir","founder","--panel-dir",run)
        result=(self.f/"business-plan.md").read_text(encoding="utf-8")
        self.assertIn("Projection passes checks",result)
        self.assertIn("3 of 6 respondents",result)
        self.assertIn("IDR",result)
        self.assertIn("After the 1,000,000 startup spend",result)
        self.assertNotIn("WARNING: cfo.md",result)


if __name__ == "__main__":
    unittest.main()
