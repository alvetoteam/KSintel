import unittest
from battle_lab.hypothesis import audit,SEEDS
from battle_lab.reference_lineup import reference_profiles
from battle_lab.validation import ACTUAL_REMAINING
from battle_lab.adviser import simulate

class HypothesisTests(unittest.TestCase):
    def test_reference(self):
        p=reference_profiles()
        before=simulate(*p)
        r=audit(p,ACTUAL_REMAINING)
        self.assertFalse(r["confirmed"])
        self.assertEqual(r["seeds"],list(SEEDS))
        self.assertEqual(before,simulate(*p))
        for row in r["candidates"]:
            self.assertEqual(row["status"],"hypothesis_only")
        if r["baseline"]["error"]>r["threshold_pct"]:
            self.assertEqual(sum("Sophia Terror" in row["label"] for row in r["candidates"]),3)
        print("REFERENCE_HYPOTHESIS",r)
    def test_no_sophia(self):
        p=reference_profiles(False)
        with self.assertRaises(ValueError):
            simulate(*p,terror_hypothesis=(1,.25))
