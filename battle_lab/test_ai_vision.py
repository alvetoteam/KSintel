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
