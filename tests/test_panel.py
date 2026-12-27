import json
import os
import shutil
import tempfile
import unittest

from _load import load, example

panel = load("founder-consumer", "panel")


def customer():
    with open(example("founder-consumer", "customer.example.json"), encoding="utf-8") as fh:
        return json.load(fh)


class Deal(unittest.TestCase):
    def test_same_seed_same_cards(self):
        self.assertEqual(panel.deal(customer(), 100, 7), panel.deal(customer(), 100, 7))
        self.assertNotEqual(panel.deal(customer(), 100, 7), panel.deal(customer(), 100, 8))

    def test_quotas_are_exact_and_names_unique(self):
        cards = panel.deal(customer(), 100, 3)
        segs = {}
        for c in cards:
            segs[c["segment"]] = segs.get(c["segment"], 0) + 1
        self.assertEqual(segs, {"Early-career professional": 45, "Mid-career professional": 40, "High earner": 15})
        self.assertEqual(len({c["name"] for c in cards}), 100)
        self.assertEqual(cards[0]["id"], "P001")
        self.assertEqual(cards[-1]["id"], "P100")
        for c in cards:
            seg = next(s for s in customer()["segments"] if s["name"] == c["segment"])
            self.assertTrue(seg["income"][0] - 500 <= c["income"] <= seg["income"][1] + 500)
            self.assertIn(c["objection"], customer()["objections"])

    def test_bad_profile_is_refused(self):
        c = customer()
        del c["objections"]
        with self.assertRaises(panel.PanelError):
            panel.deal(c)


class Flow(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        panel.init(self.d, example("founder-consumer", "customer.example.json"),
                   example("founder-consumer", "pitch.example.md"), n=20, seed=5)

    def tearDown(self):
        shutil.rmtree(self.d)

    def payload(self, pid, buys, code="price"):
        state, _ = panel.load_state(self.d)
        return {"id": pid, "run_id": state["run_id"], "buys": buys, "reason_code": code,
                "reason": "because " + pid, "objection": "cost",
                "purchases_first_month": 4 if buys else 0, "would_change_my_mind": "" if buys else "a lower price",
                "price_too_cheap": 2, "price_cheap": 3, "price_expensive": 6, "price_too_expensive": 9}

    def answer(self, pid, buys, code="price", **extra):
        a = self.payload(pid, buys, code)
        a.update(extra)
        with open(os.path.join(self.d, "answers", pid + ".json"), "w") as fh:
            json.dump(a, fh)

    def test_briefs_carry_the_card_and_the_pitch(self):
        waves = panel.write_briefs(self.d, wave=10)
        self.assertEqual([len(w) for w in waves], [10, 10])
        with open(waves[0][0][1], encoding="utf-8") as fh:
            brief = fh.read()
        self.assertIn("Moss Matcha Bar", brief)
        self.assertIn('"id": "P001"', brief)
        self.assertIn("Do not be agreeable", brief)

    def test_answered_buyers_get_no_new_brief(self):
        self.answer("P001", True, "quality")
        ids = [j[0] for w in panel.write_briefs(self.d) for j in w]
        self.assertNotIn("P001", ids)
        self.assertEqual(len(ids), 19)

    def test_check_and_tally(self):
        for i in range(1, 21):
            pid = "P%03d" % i
            self.answer(pid, i <= 8, "quality" if i <= 8 else ("price" if i <= 15 else "habit"))
        # one broken answer: wrong reason code
        self.answer("P020", False, "vibes")
        probs = dict(panel.check(self.d))
        self.assertEqual(list(probs), ["P020"])
        res = panel.tally(self.d)
        self.assertEqual((res["buys"], res["passes"], res["answered"]), (8, 11, 19))
        self.assertEqual(res["why_not"][0][0], "price")
        self.assertEqual(res["why_not"][0][1], 7)
        self.assertEqual(res["skipped"][0][0], "P020")
        self.assertAlmostEqual(res["purchases_first_month_per_buyer"],32/19)
        text = panel.results_md(res)
        self.assertIn("**8 buy · 11 pass**", text)
        self.assertIn("not customers", text)

    def test_save_valid_json_and_refuse_invalid_without_overwriting(self):
        reply = json.dumps(self.payload("P002", False))
        panel.save(self.d, "P002", reply)
        self.assertNotIn("P002", dict(panel.check(self.d)))
        with self.assertRaises(panel.PanelError):
            panel.save(self.d, "P002", reply)
        self.assertNotIn("P002", dict(panel.check(self.d)))
        for invalid in ('{}', '[]', 'not JSON', json.dumps(self.payload("P003", False) | {"buys": "maybe"})):
            with self.assertRaises(panel.PanelError):
                panel.save(self.d, "P003", invalid)
        self.assertEqual(dict(panel.check(self.d))["P003"], "missing")

    def test_retest_isolated_and_old_answer_rejected(self):
        old = self.payload("P001", True)
        panel.save(self.d, "P001", json.dumps(old))
        with self.assertRaises(panel.PanelError):
            panel.init(self.d, example("founder-consumer", "customer.example.json"),
                       example("founder-consumer", "pitch.example.md"), n=20, seed=5)
        with tempfile.TemporaryDirectory() as other:
            pitch = os.path.join(other, "new.md")
            with open(pitch, "w", encoding="utf-8") as fh:
                fh.write("Different offer")
            new = os.path.join(other, "new-run")
            panel.init(new, example("founder-consumer", "customer.example.json"), pitch, n=20, seed=5)
            self.assertEqual(panel.load_state(self.d)[1], panel.load_state(new)[1])
            self.assertEqual(len(panel.check(new)), 20)
            with self.assertRaises(panel.PanelError):
                panel.save(new, "P001", json.dumps(old))
            self.assertNotIn("P001", dict(panel.check(self.d)))

    def test_reject_nonfinite_price_and_inconsistent_answer(self):
        for field, value in [("price_cheap", float("inf")), ("purchases_first_month", 4), ("price_cheap", 10), ("run_id", "old-run")]:
            data = self.payload("P002", False)
            data[field] = value
            with self.assertRaises(panel.PanelError):
                panel.save(self.d, "P002", json.dumps(data))

    def test_missing_answers_do_not_count_as_no(self):
        panel.save(self.d,"P001",json.dumps(self.payload("P001",True)))
        res=panel.tally(self.d)
        self.assertEqual((res["answered"],res["dealt"],res["buys"]), (1,20,1))
        self.assertEqual(len(res["skipped"]),19)

    def test_tally_with_no_answers_refuses(self):
        with self.assertRaises(panel.PanelError):
            panel.tally(self.d)


if __name__ == "__main__":
    unittest.main()
