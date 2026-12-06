import unittest
from battle_lab.report import Report,Side,compare

class ReportTests(unittest.TestCase):
    def test_scout_missing_attacker(self):
        r=compare(Report("scout",defender=Side(name="Target")))
        self.assertIsNone(r["prediction"])
        self.assertTrue(r["missing"])

    def test_observed_not_causal(self):
        r=compare(Report("battle",Side(bonuses_percent={"infantry.attack":500}),Side(bonuses_percent={"infantry.attack":650}),"defender"))
        self.assertEqual(r["observed_differences"][0]["attacker_minus_defender_pp"],-150)
        self.assertEqual(r["observed_winner"],"defender")
        self.assertIsNone(r["prediction"])

if __name__=="__main__":
    unittest.main()
