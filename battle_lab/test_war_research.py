import unittest
from battle_lab.war_research import audit,maximum,capacity_values
from battle_lab.combat_sources import load,research_total
class WarResearchTests(unittest.TestCase):
    def test_snapshot(self):
        obj=load()
        self.assertEqual(len(obj["research"]["war_advanced"]),92)
        self.assertEqual(sum(len(r["levels"]) for r in obj["research"]["war_advanced"]),1010)
        self.assertEqual(research_total("war_advanced","Auric Mauls I",7),21)
        self.assertIsNone(research_total("alliance","Infantry Attack I",4))  # Source cell is blank, not a verified 4%.
        for t,stats in maximum("war_advanced")["stats"].items():
            self.assertEqual(set(stats.values()),{210.})
        self.assertEqual(maximum("war_basic")["stats"]["infantry"],{"attack":40.,"defense":40.,"health":25.,"lethality":25.})
    def test_capacity_and_partial(self):
        r=audit({"war_advanced":{"Auric Mauls I":7,"Truegold Provisions I":3}},("war_advanced",))
        self.assertEqual(r["stats"]["infantry"]["attack"],21)
        self.assertEqual(r["capacity"]["deployment"],3000)
        self.assertFalse(r["complete"])
        self.assertEqual(r["stats"]["cavalry"]["attack"],0)
        self.assertTrue(r["missing"])
        self.assertEqual(maximum("war_advanced")["capacity"],{"rally":200000,"deployment":60000})
        self.assertEqual(maximum("war_basic")["capacity"],{"rally":100500,"deployment":3000})
