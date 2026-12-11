import unittest
from battle_lab.battle_optimizer import formations,optimize_report
from battle_lab.adviser import profile,TYPES,STATS
class OptimizerTests(unittest.TestCase):
    def p(self,counts):
        return profile({"counts":counts,"tiers":["T10"]*3,"joiners":[],"leader_effects":{}},{t:{s:1000 for s in STATS} for t in TYPES})
    def test_inventory(self):
        p=self.p([6000,4000,0])
        self.assertTrue(all(x[2]==0 for x in formations(p)))
        self.assertEqual(formations(p,(6000,4000,0)),[(6000,4000,0)])
        self.assertTrue(all(sum(x)==10000 for x in formations(p)))
    def test_both_sides(self):
        a,b=self.p([6000,4000,0]),self.p([6000,0,4000])
        r=optimize_report((a,b),inventories=(a["counts"],b["counts"]))
        self.assertFalse(r["validated"])
        self.assertEqual(set(r["sides"]),{"attacker","defender"})
        for s,p in zip(("attacker","defender"),(a,b)):
            q=r["sides"][s]["best_formation"]
            self.assertEqual(q["counts"],list(p["counts"]))
            self.assertTrue(q["inventory_confirmed"])
            self.assertEqual(q["result"]["runs"],24)
            self.assertEqual(q["extra_class_troops"],[0,0,0])
        self.assertEqual(a["counts"],(6000,4000,0))
