import unittest
from battle_lab.validation import classify_no_losses,verify_observed,hypothetical_profile,benchmark,COUNTS,TOTALS,ACTUAL_INJURED,ACTUAL_LIGHT,ACTUAL_REMAINING

class ValidationTests(unittest.TestCase):
    def test_rows(self):
        v=verify_observed()
        self.assertEqual(v,{"participants":4,"reconciled":4,"row_matches":10,"rows":10})
        self.assertEqual(classify_no_losses(27104),(9487,17617))
        self.assertEqual(classify_no_losses(0),(0,0))
    def test_overview(self):
        self.assertEqual(tuple(sum(c) for c in COUNTS),TOTALS)
        self.assertEqual(tuple(i+l+r for i,l,r in zip(ACTUAL_INJURED,ACTUAL_LIGHT,ACTUAL_REMAINING)),TOTALS)
    def test_hypothesis(self):
        p=hypothetical_profile(0)
        self.assertEqual(tuple(sum(g[2] for g in gs) for gs in p["groups"]),COUNTS[0])
        result=benchmark()
        self.assertFalse(result["validated"])
        self.assertEqual(len(result["scenarios"]),3)
