import unittest
from battle_lab.tg_audit import audit,base_stats,pair_matrix
from battle_lab.reference_lineup import reference_profiles
from battle_lab.validation import ACTUAL_REMAINING
class TGTests(unittest.TestCase):
    def test_stats(self):
        self.assertEqual(base_stats("infantry","T10",7)["attack"],658)
        self.assertEqual(base_stats("infantry","T10",8)["health"],2072)
        self.assertGreater(pair_matrix(attack_tg=8,defend_tg=7)[1][2],pair_matrix()[1][2])
        with self.assertRaises(ValueError):base_stats("infantry","T10",9)
    def test_reference(self):
        r=audit(reference_profiles(),ACTUAL_REMAINING)
        self.assertFalse(r["validated"])
        print("TG_AUDIT",r)
