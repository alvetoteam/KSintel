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

    def test_pet_panel_from_img_0774(self):
        # Human-transcribed visible rows and approximate OCR geometry.
        rows=[("Defender Squads' Lethality","+0.0%","+15.0%"),
              ("Defender Squads' Health","+0.0%","+15.0%"),
              ("Rally Squads' Lethality","+22.5%","+0.0%"),
              ("Enemy Defense Penalty (Pet)","-4.0%","-0.0%"),
              ("Enemy Lethality Penalty (Pet)","-5.0%","-0.0%"),
              ("Enemy Health Penalty (Pet)","-5.0%","-0.0%"),
              ("Attack Bonus (Pet Skill)","+10.0%","+0.0%"),
              ("Defense Bonus (Pet Skill)","+8.0%","+0.0%"),
              ("Lethality Bonus (Pet Skill)","+10.0%","+0.0%"),
              ("Health Bonus (Pet Skill)","+7.0%","+0.0%")]
        items=fixture()[:2]
        for j,(label,a,b) in enumerate(rows):
            y=616+67.5*j
            items.extend([(label,(416,y,24)),(a,(125,y,24)),(b,(710,y,24))])
        items.extend([("Squads' Lethality",(416,1278,17)),("(From Turret)",(416,1303,17)),("+15.0%",(125,1291,24)),("+8.0%",(710,1291,24))])
        p=read_panel(items)
        self.assertEqual(len(p["rows"]),11)
        self.assertFalse(p["unread"])
        self.assertTrue(p["included_in_stat_bonuses"])
        e=effects_by_role(p,"attacker")
        pets=[x for x in e if x["source"]=="pet_skill" and x["active"]]
        self.assertEqual(len(pets),7)
        self.assertEqual({(x["recipient"],x["stat"]):x["percent"] for x in pets},
                         {("defender","defense"):-4,("defender","lethality"):-5,("defender","health"):-5,
                          ("attacker","attack"):10,("attacker","defense"):8,("attacker","lethality"):10,("attacker","health"):7})
        self.assertEqual(next(x for x in e if x["key"]=="rally_lethality" and x["active"])["percent"],22.5)
        self.assertEqual(next(x for x in p["rows"] if x["key"]=="turret_lethality")["right"],8)
        # An overlapping page can contain ordinary bonuses for the same stat.
        ordinary=read_panel(fixture())
        ordinary["rows"]=[r for r in ordinary["rows"] if r["key"] in ("squad_attack","enemy_defense")]
        merged=merge_panels([{"special_bonuses":p},{"special_bonuses":ordinary}])
        self.assertEqual(len(merged["rows"]),13)
        self.assertFalse(merged["conflicts"])
