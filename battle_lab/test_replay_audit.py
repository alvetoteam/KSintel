import unittest
from battle_lab.replay_audit import *
class ReplayAuditTests(unittest.TestCase):
    def test_unknown_not_zero(self):
        x=player_ledger({})
        self.assertEqual(x["known_passive"],zero_stats())
        self.assertFalse(x["complete"])
        self.assertEqual(set(x["missing"]),set(LAYERS))
    def test_evidence(self):
        stats={t:{s:2 for s in STATS} for t in TYPES}
        x=player_ledger({"hero_base":{"source":"test fixture","confirmed":True,"stats":stats}})
        self.assertEqual(x["known_passive"]["infantry"]["attack"],2)
        self.assertFalse(x["complete"])
    def test_reconcile(self):
        m={"id":"p1","initial":100,"groups":[{"type":"infantry","tier":"T10","truegold":7,"count":100}]}
        self.assertTrue(reconcile_members([m],100)["complete"])
        self.assertEqual(reconcile_members([m],200)["unaccounted"],100)
        with self.assertRaises(ValueError):reconcile_members([m,m],200)
        with self.assertRaises(ValueError):reconcile_members([dict(m,initial=101)],200)
    def test_buffs(self):
        self.assertEqual(check_buffs([{"type":"squad_attack","percent":20}]),{"squad_attack":20})
        with self.assertRaises(ValueError):check_buffs([{"type":"squad_attack","percent":21}])
        with self.assertRaises(ValueError):check_buffs([{"type":"squad_attack","percent":10}]*2)
    def test_reference(self):
        r=reference_audit()
        self.assertEqual(r["recommendation_status"],"WITHHELD")
        self.assertEqual(r["legacy_comparison"][0]["difference"],112766)
        self.assertEqual(r["comparison"],reference_audit()["comparison"])
        self.assertEqual(compare([100,100],[100,0],[100,0])[0]["removed_error_pct"],None)
