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
        self.assertIsNone(parse_reply('{"left":{"counts":[true,2,3]}}')["left"]["counts"])
