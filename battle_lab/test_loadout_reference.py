import unittest
from battle_lab.loadout_reference import absolute_level,equipment_stats,hero_profile,coverage
class LoadoutTests(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(absolute_level("red",79),179)
        self.assertEqual(absolute_level("red",179),179)
        self.assertEqual(absolute_level("gold",79),79)
        self.assertIsNone(absolute_level("red",0))
        self.assertIsNone(absolute_level("purple",81))
    def test_red(self):
        p=equipment_stats("infantry","helmet","red",79,17,{ "gear":{} })
        self.assertEqual(p["absolute_level"],179)
        self.assertEqual(p["stats"]["attack"],20)
        self.assertEqual(p["stats"]["defense"],30)
        self.assertIsNone(p["power"])
        self.assertIsNone(equipment_stats("infantry","helmet","red",79,10,{"gear":{}}))
    def test_source_lookup(self):
        obj={"heroes":{},"gear":{"infantry:helmet:blue":{"levels":{"0":{"base_power":1375,"lethality":3}}}}}
        p=equipment_stats("infantry","helmet","blue",0,0,obj)
        self.assertEqual(p["power"],1375)
        self.assertEqual(p["stats"]["lethality"],3)
        self.assertIsNone(equipment_stats("infantry","helmet","blue",0,1,obj))
