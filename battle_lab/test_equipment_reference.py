import unittest
from battle_lab.equipment_reference import DATA,governor,charm,INFUSION,HERO_GEAR,HEROES,search_reference
from battle_lab.equipment import piece_values,read_piece
from battle_lab.loadout_reference import equipment_stats,hero_profile
class EquipmentReferenceTests(unittest.TestCase):
    def test_coverage(self):
        self.assertEqual(len(DATA["governor"]),186)
        self.assertEqual(len(DATA["charms"]),91)
        self.assertEqual(len(INFUSION),101)
        self.assertEqual(len(HERO_GEAR),282)
        self.assertEqual(len(HEROES),6)
        self.assertEqual(governor("gold t3",2,4)["attack"],94.49)
        self.assertEqual(governor("red t5",0,4)["attack"],152.4)
        self.assertEqual(charm(11,4)["health"],58.2)
        self.assertEqual(INFUSION[1]["multiplier"],1.015)
        self.assertEqual(INFUSION[100]["multiplier"],2.5)
    def test_piece(self):
        row=read_piece({"slot":"cloak","tier":"gold t3","stars":2,"partial_step":4})
        v=piece_values(row)
        self.assertEqual(float(v["attack"]),94.49)
        self.assertIsNone(v["gear_power"])
    def test_fallback(self):
        r=equipment_stats("infantry","helmet","gold",100,10,{"gear":{}})
        self.assertEqual(r["stats"]["lethality"],100.)
        p=hero_profile("Sophia",5,10,{s:["gold",100,10] for s in ("helmet","armor","gloves","boots")})
        self.assertTrue(p["complete"])
        self.assertEqual(p["troop_stats"]["attack"],540.43)
        self.assertEqual(p["troop_stats"]["health"],333.5)
        self.assertTrue(search_reference("governor red t5 0 star charm 11 Sophia widget"))
