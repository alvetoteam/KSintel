import unittest
from battle_lab.adviser import effects, skillmod, observed_stats, profile, simulate, optimize, JOINERS, TYPES, STATS

class AdviserTests(unittest.TestCase):
    def setUp(self):
        self.stats={t:{s:1000 for s in STATS} for t in TYPES}
    def p(self,n):
        return profile({"counts":n,"tiers":["T10"]*3,"joiners":[],"leader_effects":{}},self.stats)
    def test_stack(self):
        a=effects([JOINERS["Chenko"]]*4)
        b=effects([JOINERS["Chenko"]]*2+[JOINERS["Amane"]]*2)
        self.assertAlmostEqual(skillmod(a,{}),2)
        self.assertAlmostEqual(skillmod(b,{}),2.25)
    def test_symmetry(self):
        a=self.p([5000,2000,3000])
        self.assertEqual(simulate(a,a)["winner"],"draw")
    def test_missing_stats(self):
        with self.assertRaises(ValueError): observed_stats([])
    def test_unknown_tier(self):
        with self.assertRaises(ValueError):
            profile({"counts":[1,1,1],"tiers":["TG8"]*3,"joiners":[],"leader_effects":{}},self.stats)
    def test_optimize(self):
        a=self.p([5000,2000,3000]); b=self.p([5000,5000,0])
        q,r=optimize(a,b,0,["Chenko","Amane","Saul","Hilde"])
        self.assertEqual(sum(q["counts"]),10000)
        self.assertLessEqual(len(q["joiners"]),4)
        self.assertIn(r["winner"],("attacker","defender","draw","unresolved"))
