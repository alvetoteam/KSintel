import json
import os
import unittest
from unittest.mock import patch
from battle_lab.ai_vision import configuration,parse_reply,format_vision,merge,automatic_profile,VisionError

class VisionTests(unittest.TestCase):
    def test_env(self):
        with patch.dict(os.environ,{"OPENAI_BASE_URL":"https://bot-hosting.net/api/ai/v1","OPENAI_API_KEY":"test","BOTHOSTING_AI_MODEL":"test-model"},clear=True):
            self.assertEqual(configuration(),("test","test-model"))
            os.environ["BATTLE_AI_ENABLED"]="OFF"
            self.assertIsNone(configuration())
        with patch.dict(os.environ,{"OPENAI_BASE_URL":"https://example.org","OPENAI_API_KEY":"test","BOTHOSTING_AI_MODEL":"test-model"},clear=True):
            self.assertIsNone(configuration())
    def test_no_guessed_levels(self):
        p=parse_reply(json.dumps({"left":{"counts":[1,2,3],"joiners":[{"name":"Saul"}],"groups":[{"type":"infantry","tier":None,"count":1}]},"winner":"left"}))
        self.assertIsNone(p["left"]["joiners"][0]["level"])
        self.assertIsNone(p["left"]["groups"][0]["tier"])
        self.assertIn("Automatic simulation withheld",format_vision([p],[],[10,20],1,None))
        self.assertIn("30 total",format_vision([p],[],[10,20],1,None))
    def test_conflict(self):
        a=parse_reply('{"left":{"role":"attacker","counts":[1,2,3]}}')
        b=parse_reply('{"left":{"role":"defender","counts":[1,2,4]}}')
        self.assertIsNone(merge([a,b],"left")["role"])
        self.assertIsNone(merge([a,b],"left")["counts"])
        with self.assertRaises(ValueError): automatic_profile([a,b],[])
    def test_malformed(self):
        with self.assertRaises(VisionError): parse_reply("not JSON")
        with self.assertRaises(VisionError): parse_reply("[]")
        self.assertEqual(parse_reply('{"left":{"counts":[true,2,3]}}')["left"]["counts"],[None,2,3])

    def test_zero_and_partial_counts(self):
        from battle_lab.ai_vision import verified_counts, troop_counts
        p=parse_reply('{"left":{"counts":[517587,506479,0]}}')
        self.assertEqual(verified_counts(p["left"],1024066,[(517587,"10.8"),(506479,"10.4")]),[517587,506479,0])
        p=parse_reply('{"left":{"counts":[650333,226226,null]}}')
        self.assertEqual(troop_counts(p["left"],1401062),([650333,226226,524503],True))
        with self.assertRaises(ValueError):
            verified_counts(p["left"],1401062,[(650333,"10.8"),(226226,"10.4")])
    def test_wrapped_json(self):
        self.assertEqual(parse_reply('Result: {"winner":"left"}')["winner"],"left")
        with self.assertRaises(VisionError): parse_reply('{"winner":"left"')
    def test_cache_scope(self):
        from battle_lab.ai_vision import remember,cached
        with patch.dict(os.environ,{"OPENAI_BASE_URL":"https://bot-hosting.net/api/ai/v1","OPENAI_API_KEY":"test","BOTHOSTING_AI_MODEL":"test-model"},clear=True):
            p=parse_reply('{"winner":"left"}')
            remember((1,2),b"x",p)
            self.assertEqual(cached((1,2),b"x"),p)
            self.assertIsNone(cached((1,3),b"x"))

    def test_ratios_and_no_subpanel_counts(self):
        from battle_lab.ai_vision import counts_from_ratio,ratio_values
        self.assertEqual(counts_from_ratio(1401062,[60,20,20]),[840637,280213,280212])
        self.assertIsNone(counts_from_ratio(1401062,[60,20,None]))
        self.assertIsNone(ratio_values([60,20,30]))
        p=parse_reply('{"left":{"counts":[59087,21187,42911]}}')
        out=format_vision([p],[],[10,20],1,None)
        self.assertNotIn("59,087",out)
        self.assertIn("Formation percentages not reliably identified",out)
    def test_equipment(self):
        from battle_lab.equipment import piece_values,read_piece,tables
        gear,charm=tables()
        self.assertEqual((len(gear),len(charm)-1),(58,22))
        p=piece_values(read_piece({"slot":"cloak","tier":"Red T2","stars":0,"charms":[12,12,12]}))
        self.assertEqual(str(p["attack"]),"117.50")
        self.assertEqual(p["health"],177)
        self.assertIsNone(piece_values(read_piece({"slot":"cloak","tier":"T2","stars":0}))["attack"])

    def test_hero_comparison(self):
        from battle_lab.ai_vision import page_focus
        from battle_lab.hero_comparison import read_hero,format_heroes,collect
        self.assertEqual(page_focus({"sections":["governor gear","hero comparison"]},2),"gear_heroes")
        r=read_hero({"type":"infantry","name":"Triton","hero_level":80,"stars":5,"widget_level":10,"gear":{"helmet":["red",100,17],"gloves":["red",100,20],"armor":["red",100,20],"boots":["red",100,17]}})
        self.assertEqual(r["widget_level"],10)
        self.assertEqual(r["gear"]["helmet"],["red",100,17])
        self.assertIsNone(r["skills"])
        out=" ".join(format_heroes([r]))
        self.assertIn("Command of Power Lv.?",out)
        self.assertIn("Widget +10",out)
        self.assertIn("Helmet (Lethality) red +100 Lv.17",out)
        self.assertIsNone(read_hero({"type":"archer","name":"Triton"})["name"])
        self.assertIsNone(collect([r,dict(r,widget_level=9)])[0]["widget_level"])
        p=parse_reply(json.dumps({"left":{"hero_comparison":[r]}}))
        self.assertEqual(p["left"]["hero_comparison"][0]["hero_level"],80)
        self.assertIn("Hero Comparison"," ".join(format_vision([p],[],[0,0],1,None).splitlines()))

    def test_gear_math(self):
        from battle_lab.gear_math import hero_primary_bonus,imbuement_bonus,infusion_multiplier,widget_skill_level,governor_set
        from decimal import Decimal
        self.assertEqual(hero_primary_bonus("red",100,20),300)
        self.assertEqual(hero_primary_bonus("gold",100,10),100)
        self.assertIsNone(hero_primary_bonus("red",100,None))
        self.assertEqual(widget_skill_level(9),4)
        self.assertEqual(widget_skill_level(10),5)
        self.assertEqual(imbuement_bonus("helmet",100),{"attack":Decimal(70),"defense":Decimal(30)})
        self.assertIsNone(imbuement_bonus("helmet",None))
        self.assertEqual(infusion_multiplier(50),Decimal("1.75"))
        slots=("cloak","breeches","hood","charmstone","ring","staff")
        self.assertEqual(governor_set([{"slot":s,"tier":"Red T2","stars":0} for s in slots]),{"attack":Decimal("16.5"),"defense":Decimal("16.5")})

    def test_governor_partial_evidence(self):
        from battle_lab.equipment import read_piece,piece_values,collect
        from decimal import Decimal
        r=read_piece({"slot":"ring","tier":"Mythic T3","stars":0,"partial_step":1,"strength_level":77})
        self.assertEqual(r["tier"],"gold t3")
        self.assertEqual(r["strength_level"],77)
        v=piece_values(r)
        self.assertEqual(v["attack"],Decimal("87.89"))
        self.assertEqual(v["gear_power"],2109360)
        self.assertEqual(piece_values(dict(r,partial_step=2))["attack"],Decimal("88.4"))
        self.assertIsNone(piece_values(dict(r,partial_step=2))["gear_power"])
        self.assertIsNone(collect([r,dict(r,partial_step=2)])[0]["partial_step"])
