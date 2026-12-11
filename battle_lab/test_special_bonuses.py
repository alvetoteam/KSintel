import unittest
from battle_lab.special_bonuses import read_panel,merge_panels,effects_by_role
from battle_lab.interpret import interpret,format_report

def fixture():
    rows=[("Squads' Attack Bonus","+20.0%","+20.0%"),
          ("Squads' Defense Bonus","+20.0%","+20.0%"),
          ("Squads' Lethality Bonus","+20.0%","+20.0%"),
          ("Squads' Health Bonus","+20.0%","+20.0%"),
          ("Enemy Squads' Attack","-20.0%","-20.0%"),
          ("Enemy Squads' Defense","-20.0%","-20.0%"),
          ("Defender Squads' Attack","+0.0%","+15.0%"),
          ("Defender Squads' Lethality","+0.0%","+15.0%"),
          ("Defender Squads' Health","+0.0%","+15.0%"),
          ("Rally Squads' Lethality","+30.0%","+0.0%"),
          ("Squads' Lethality (From Turret)","+12.0%","+12.0%")]
    items=[("Notes on Special Bonuses",(416,460,35)),
           ("Stats Bonuses include the following Special Bonuses:",(416,570,24))]
    for j,(name,a,b) in enumerate(rows):
        y=635+67*j
        items.extend([(name,(416,y,24)),(a,(125,y,24)),(b,(710,y,24))])
    return items

class SpecialBonusesTests(unittest.TestCase):
    def test_report_fixture(self):
        p=read_panel(fixture())
        self.assertTrue(p["included_in_stat_bonuses"])
        self.assertEqual(len(p["rows"]),11)
        e=effects_by_role(p,"attacker")
        enemy=next(x for x in e if x["key"]=="enemy_attack" and x["owner"]=="attacker")
        self.assertEqual((enemy["recipient"],enemy["stat"],enemy["percent"]),("defender","attack",-20))
        self.assertEqual(next(x for x in e if x["key"]=="rally_lethality" and x["owner"]=="attacker")["percent"],30)
        self.assertFalse(next(x for x in e if x["key"]=="defender_health" and x["owner"]=="attacker")["active"])
    def test_nonmax_and_zero(self):
        items=fixture()
        items[3]=("+7.5%",items[3][1])
        items[4]=("+0.0%",items[4][1])
        p=read_panel(items)
        self.assertEqual((p["rows"][0]["left"],p["rows"][0]["right"]),(7.5,0.))
    def test_missing_not_zero(self):
        p=read_panel(fixture()[:-1])
        self.assertNotIn("turret_lethality",[x["key"] for x in p["rows"]])
        self.assertTrue(p["unread"])
        self.assertIsNone(read_panel(fixture()[2:]))
    def test_conflicts(self):
        a=read_panel(fixture());b=read_panel(fixture())
        b["rows"][0]["left"]=10
        p=merge_panels([{"special_bonuses":a},{"special_bonuses":b}])
        self.assertIn("squad_attack",p["conflicts"])
        self.assertNotIn("squad_attack",[r["key"] for r in p["rows"]])
    def test_integration(self):
        boxes=[{"text":t,"box":[[x-10,y-h/2],[x+10,y-h/2],[x+10,y+h/2],[x-10,y+h/2]]} for t,(x,y,h) in fixture()]
        p=interpret(boxes,832)
        self.assertEqual(len(p["special_bonuses"]["rows"]),11)
        self.assertIn("Rally Lethality: +30% / +0%",format_report([p],1))
