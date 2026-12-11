import unittest
from battle_lab.hero_model import CATALOG,compile_leaders
from battle_lab.adviser import ALL_JOINER_DATA,joiner_effect,active_joiner_effects,JOINERS
class HeroCoverageTests(unittest.TestCase):
    def test_all_roster_skills(self):
        self.assertEqual(len(CATALOG),40)
        self.assertEqual(sum(len(h["skills"]) for h in CATALOG.values()),108)
        self.assertEqual(sum(bool(h["widget"]) for h in CATALOG.values()),28)
        self.assertEqual(len(ALL_JOINER_DATA),40)
        for r in ALL_JOINER_DATA:
            self.assertEqual(r["skill"],CATALOG[r["name"]]["skills"][0]["name"])
    def test_luna_first_only(self):
        self.assertEqual(joiner_effect("Luna@5"),{102:25})
        self.assertEqual(joiner_effect("Luna@2"),{102:10})
        c,omitted=compile_leaders([{"name":"Diego","levels":[5,5,5],"widget":0},{"name":"Liz","levels":[5,5,5],"widget":0},{"name":"Luna","levels":[5,5,5],"widget":5}],"attacker")
        self.assertFalse(omitted)
        self.assertIn((202,50,None,(),100,1,2,'Luna:Woodland Vengeance'),c)
        self.assertIn((103,50,'own',('archer',),100,1,1,'Luna:Arrowflash'),c)
    def test_noncombat_and_chance(self):
        self.assertEqual(joiner_effect("Diana"),{})
        self.assertEqual(len(active_joiner_effects(["Marlin","Marlin"])),1)
        self.assertEqual(len(active_joiner_effects(["Chenko","Chenko"])),2)
        self.assertNotIn("Theia",JOINERS)
