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

    def test_progression_coverage(self):
        from battle_lab.troop_progression import ROWS,lookup,search_reference
        self.assertEqual(len(ROWS),30)
        self.assertEqual(sum(r["combat_base"] is not None for r in ROWS.values()),18)
        self.assertEqual(base_stats("archer","T11",6)["attack"],3008)
        self.assertEqual(lookup("infantry","T11",10)["display"]["power"],148)
        self.assertIsNone(lookup("infantry","T11",10)["combat_base"])
        self.assertEqual(next(s for s in lookup("infantry","T11",10)["skills"] if s["name"]=="Immortalists")["level"],2)
        self.assertTrue(search_reference("TG7 TG8 infantry T11"))
