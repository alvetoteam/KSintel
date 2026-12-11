import unittest
from battle_lab.hero_model import CATALOG,compile_leaders,match_effects,round_effects
from battle_lab.adviser import profile, simulate, TYPES, STATS, JOINERS

class LeaderTests(unittest.TestCase):
    def entries(self):
        return [{"name":n,"levels":[5,5,5],"widget":5} for n in ("Triton","Ava","Yang")]
    def test_catalog(self):
        self.assertEqual(len(CATALOG),40)
        self.assertEqual(JOINERS["Ava"],{212:25})
    def test_scope_and_widget(self):
        a,omitted=compile_leaders(self.entries(),"attacker")
        b,_=compile_leaders(self.entries(),"defender")
        self.assertIn({113:20},match_effects(a,"infantry","cavalry"))
        self.assertIn({113:30},match_effects(a,"archer","cavalry"))
        self.assertIn({101:15},match_effects(a,"archer","cavalry"))
        self.assertIn({112:15},match_effects(b,"archer","cavalry"))
        self.assertFalse(omitted)
    def test_unknown_omitted(self):
        _,omitted=compile_leaders([{"name":n,"levels":[5,5,5]} for n in ("Lotte","Sophia","Theia")],"defender")
        self.assertEqual(len(omitted),4)
    def test_named_leaders(self):
        stats={t:{s:1000 for s in STATS} for t in TYPES}
        d={"counts":[5000,2000,3000],"tiers":["T10"]*3,"joiners":[],"leader_effects":{},"leaders":self.entries()}
        a=profile(d,stats,"attacker")
        b=profile(d,stats,"defender")
        self.assertEqual(len(a["leader_names"]),3)
        self.assertIn(simulate(a,b)["winner"],("attacker","defender","draw","unresolved"))
        with self.assertRaises(ValueError): profile({**d,"leader_effects":{101:25}},stats,"attacker")

    def test_sophia_rounds(self):
        class Fixed:
            def __init__(self,v): self.v=v
            def random(self): return self.v
        entries=[{"name":n,"levels":[5,5,5],"widget":0} for n in ("Charles","Sophia","Wee & Woo")]
        compiled,omitted=compile_leaders(entries,"defender")
        self.assertTrue(any("Terror" in v for v in omitted))
        arcane=tuple(r for r in compiled if r[-1]=="Sophia:Arcane Pact")
        self.assertEqual(round_effects(arcane,1,Fixed(.39)),((),.5))
        self.assertEqual(round_effects(arcane,1,Fixed(.40)),((),1.))
    def test_periodic(self):
        import random
        compiled,_=compile_leaders(self.entries(),"attacker")
        avalanche=tuple(r for r in compiled if r[-1]=="Yang:Avalanche")
        self.assertEqual(round_effects(avalanche,3,random.Random(0))[0],())
        self.assertEqual(match_effects(round_effects(avalanche,4,random.Random(0))[0],"infantry","cavalry"),[{103:100}])
        self.assertEqual(round_effects(avalanche,5,random.Random(0))[0],())
