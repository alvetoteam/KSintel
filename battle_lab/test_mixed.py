import unittest
from battle_lab.troop_model import factors, parse_groups, class_stats
from battle_lab.adviser import profile, simulate, joiner_effect, TYPES, STATS
from battle_lab.interpret import interpret, format_report

def box(text,x,y):
    return {"text":text,"box":[[x-5,y-5],[x+5,y-5],[x+5,y+5],[x-5,y+5]]}

class MixedTroopTests(unittest.TestCase):
    def test_tg_proc(self):
        self.assertGreater(factors("infantry","T10",8)[1],factors("infantry","T10",5)[1])
        self.assertAlmostEqual(factors("cavalry","T10",5)[0],1.15)
        self.assertAlmostEqual(factors("cavalry","T6",0)[2],0)
        self.assertAlmostEqual(factors("archer","T6",0)[0],1)
    def test_partial_skill(self):
        self.assertEqual(joiner_effect("Chenko@3"),{101:15})
    def test_groups(self):
        stats={t:{s:1000 for s in STATS} for t in TYPES}
        p=profile({"counts":[1000,1000,1000],"tiers":["T10"]*3,"joiners":[],"leader_effects":{},"groups":[{"type":t,"tier":"T10","truegold":8,"count":600} for t in TYPES]+[{"type":t,"tier":"T9","truegold":7,"count":400} for t in TYPES]},stats)
        with self.assertRaises(ValueError):simulate(p,p)
        self.assertEqual(simulate(p,p,mechanics=())["winner"],"draw")
        self.assertEqual(len(p["groups"][0]),2)
    def test_unknown_tier(self):
        with self.assertRaises(ValueError):
            parse_groups({"groups":[{"type":"infantry","tier":"T10.8","truegold":8,"count":1}]},[1,0,0],["T10"]*3)
    def test_layout(self):
        a=interpret([box("Battle Overview",400,10),box("Squad",400,40),box("1,401,062",180,40),box("1,024,066",600,40)])
        b=interpret([box("Troop Power Comparison",400,100),box("Lv. 10.8",100,220),box("650,333",100,240),box("Lv. 10.4",215,220),box("226,226",215,240),box("Lv. 10.7",330,220),box("524,503",330,240),box("Lv. 10.8",600,220),box("517,587",600,240),box("Lv. 10.4",725,220),box("506,479",725,240),box("Stat Bonuses",400,300)],800)
        result=format_report([a,b],2)
        self.assertIn("1,401,062 / 1,024,066",result)
        self.assertNotIn("650,333 Lv.10.8",result)
        self.assertIn("Card shares:",result)
        self.assertIn("Card total matches squad total",result)
