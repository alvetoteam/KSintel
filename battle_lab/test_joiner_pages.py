import json,unittest
from battle_lab import joiner_pages as j, ai_vision as v
def row(player,hero="Luna",**kw):
    return dict(player=player,first_portrait_visible=True,first_hero=hero,hero_level=80,**kw)
def page(rows,role="attacker"):
    return j.read_page({"page_type":"battle_details","participants":rows},role)
class JoinerPageTests(unittest.TestCase):
    def test_first_hero_only(self):
        p=page([row("[RAC] A",first_skill_level=5,second_hero="Triton",third_hero="Ava")])
        r=p["rows"][0]
        self.assertEqual(r["hero"],"Luna")
        self.assertIsNone(r["level"])
        self.assertIsNone(r["active"])
        self.assertIn("Driving Light",j.format_rows(j.collect([p],"attacker"))[0])
    def test_overlap_and_duplicate_heroes(self):
        a=page([row("A"),row("B")]);b=page([row("B"),row("C")])
        result=j.collect([a,b,page([row("D")],"defender")],"attacker","A")
        self.assertEqual([r["player"] for r in result["rows"]],["B","C"])
        self.assertIsNone(result["active"])
    def test_active_not_guessed(self):
        rows=[row(str(n),first_skill_level=5,skill_level_explicit=True,first_skill_active=True,active_marker_explicit=True) for n in range(4)]
        self.assertEqual(j.collect([page(rows)],"attacker")["active"],[{"name":"Luna","level":5}]*4)
        rows.append(row("4",first_skill_level=5,skill_level_explicit=True,first_skill_active=True,active_marker_explicit=True))
        self.assertIsNone(j.collect([page(rows)],"attacker")["active"])
    def test_role_conflict_and_collapsed(self):
        self.assertIsNotNone(j.read_page({"page_type":"battle_details","visible_role":"defender","participants":[row("A")]},"attacker")["issue"])
        self.assertIsNone(page([dict(row("A"),first_portrait_visible=False)])["rows"][0]["hero"])
        self.assertIsNotNone(j.read_page({"page_type":"overview"},"defender")["issue"])
    def test_parse_and_merge(self):
        raw=json.dumps({"page_type":"battle_details","participants":[row("A")],"left":{"leaders":[{"name":"Luna"}]}})
        p=v.parse_reply(raw,"participants_attacker")
        self.assertEqual(p["participant_page"]["role"],"attacker")
        self.assertEqual(p["left"]["leaders"],[])
        self.assertEqual(v.page_focus({"sections":["battle details"]},3),"participants")
        overview=v.parse_reply('{"left":{"role":"attacker"},"right":{"role":"defender"}}')
        self.assertEqual(v.merge([overview,p],"left")["participant_info"]["rows"][0]["hero"],"Luna")
        self.assertIsNone(v.merge([overview,p],"left")["joiners"])
        self.assertEqual(v.merge([overview,p],"right")["participant_info"]["rows"],[])
