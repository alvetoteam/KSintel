import unittest
from battle_lab.battle_event import detect,merge_events
class BattleEventTests(unittest.TestCase):
    def test_event(self):
        self.assertEqual(detect(["Kingdom of Power Battle Phase"])["event"],"kvk_battle")
        self.assertEqual(detect(["Swordland Showdown"])["event"],"swordland")
        self.assertIsNone(detect(["Kingdom of Power","Castle","597,597","Olander"])["event"])
    def test_conflict(self):
        result=merge_events([{"battle_event":detect(["Bear Hunt"])},{"battle_event":detect(["Swordland Showdown"])}])
        self.assertIsNone(result["event"])
        self.assertTrue(result["conflict"])
