import unittest
from battle_lab.adviser import profile,simulate,TYPES,STATS
from battle_lab.troop_strength import strength_ledger
from battle_lab.reference_lineup import reference_profiles
class StrengthTests(unittest.TestCase):
    def p(self,tg,n=(1000,1000,0)):
        return profile({"counts":list(n),"tiers":["T10"]*3,"truegold":[tg]*3,"joiners":[],"leader_effects":{}},{t:{s:0 for s in STATS} for t in TYPES})
    def test_first(self):
        a,b=self.p(7),self.p(8)
        r=simulate(a,b)
        self.assertTrue(r["strength_first"])
        self.assertEqual(r["troop_strength"][0]["display_power"],208000)
        self.assertEqual(r["troop_strength"][1]["display_power"],220000)
        self.assertEqual(len(r["troop_strength"][1]["classes"]),2)
        self.assertEqual(r["troop_strength"][1]["classes"][0]["weighted_base"]["attack"],691)
        self.assertEqual(simulate(a,a)["winner"],"draw")
        self.assertFalse(simulate(a,b,mechanics=())["strength_first"])
    def test_missing(self):
        with self.assertRaisesRegex(ValueError,"Missing hidden base coefficients"):simulate(self.p(9),self.p(8))
    def test_reference(self):
        p=reference_profiles()
        r=simulate(*p)
        self.assertTrue(r["strength_first"])
        self.assertEqual(r["class_remaining"][1][2],0)
        print("STRENGTH_FIRST",r)
