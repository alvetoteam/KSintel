import unittest
from battle_lab.battle_effects import DATA,pet_value,fountain,report_audit,search_reference
from battle_lab.special_bonuses import read_panel
from battle_lab.test_special_bonuses import fixture
from battle_lab.battle_event import detect
class BattleEffectsTests(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(DATA["pets"]),9)
        self.assertEqual(len(DATA["pet_roster"]),14)
        self.assertEqual(pet_value("Ironclad War Bear",10)["value"],10)
        self.assertEqual(pet_value("Ironclad War Bear",10)["recipient"],"enemy")
        self.assertEqual(pet_value("Moose",7)["value"],5)
        self.assertEqual(fountain(10),{"deployment_capacity":4000,"defense":5,"attack":5,"health":5,"lethality":5})
        self.assertTrue(search_reference("Ironclad War Bear"))
        self.assertEqual(detect(["Flamedragon Tyrant"])["event"],"flamedragon")
    def test_directions(self):
        r=report_audit([{"special_bonuses":read_panel(fixture())}],"attacker")
        self.assertEqual(len(r["effects"]),22)
        a=next(x for x in r["effects"] if x["key"]=="enemy_attack" and x["owner"]=="attacker")
        self.assertEqual((a["recipient"],a["percent"]),("defender",-20))
        self.assertTrue(a["included_in_observed_stats"])
    def test_no_panel(self):
        self.assertEqual(report_audit([],"defender")["status"],"no_panel")
