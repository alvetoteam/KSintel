import json
import math
import unittest
from pathlib import Path
from battle_lab.adviser import JOINERS, skillmod, effects

DATA=Path(__file__).parent/"data"
def load(name):
    return json.loads((DATA/name).read_text(encoding="utf-8"))

class ReferenceTests(unittest.TestCase):
    def test_troop_rows(self):
        rows=load("troop_truegold_reference.json")["rows"]
        self.assertEqual(len(rows),66)
        self.assertEqual(len({(r["type"],r["tier"],r["truegold"]) for r in rows}),66)
        self.assertEqual(next(r["defense"] for r in rows if (r["type"],r["tier"],r["truegold"])==("infantry",11,8)),25)
    def test_roster(self):
        heroes=load("hero_roster_reference.json")["heroes"]
        self.assertEqual(len(heroes),40)
        self.assertEqual(len({h["name"] for h in heroes}),40)
    def test_joiners(self):
        self.assertEqual(len(JOINERS),15)
        self.assertEqual(JOINERS["Howard"],{111:20})
        self.assertAlmostEqual(skillmod(effects([JOINERS["Chenko"]]*2+[JOINERS["Amane"]]*2),{}),2.25)
    def test_community_reference_arithmetic(self):
        r=load("combat_rules_reference.json")["community"]["regression"]
        self.assertEqual(math.ceil(math.sqrt(r["squad"]*r["army_min"])*r["attack_per_troop"]/r["defense_per_troop"]*r["skillmod"]/100),r["expected_kills"])
    def test_troop_skills(self):
        self.assertEqual(len(load("troop_skills_reference.json")["rows"]),18)
