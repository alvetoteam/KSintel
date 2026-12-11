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

    def test_gear_only_delta(self):
        from battle_lab.loadout_reference import gear_upgrade_delta,SLOTS
        hero={"type":"infantry","stars":{"5":{"attack":100,"defense":100}},"widget":None}
        tables={}
        for slot in SLOTS:
            stat="lethality" if slot in ("helmet","boots") else "health"
            tables["infantry:"+slot+":blue"]={"levels":{"0":{stat:3,"base_power":100},"1":{stat:4,"base_power":200}}}
        obj={"heroes":{"Test":hero},"gear":tables}
        before={"name":"Test","stars":5,"widget":0,"gear":{s:["blue",0,0] for s in SLOTS}}
        after={**before,"gear":{**before["gear"],"helmet":["blue",1,0]}}
        typ,delta=gear_upgrade_delta(before,after,obj)
        self.assertEqual(typ,"infantry")
        self.assertEqual(delta,{"attack":0.,"defense":0.,"health":0.,"lethality":1.})
        with self.assertRaises(ValueError): gear_upgrade_delta(before,{**after,"stars":4},obj)
