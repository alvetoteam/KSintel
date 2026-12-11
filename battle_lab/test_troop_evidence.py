import unittest
from battle_lab.troop_evidence import audit,AGGREGATE
from battle_lab.layout import troop_cards
class TroopEvidenceTests(unittest.TestCase):
    def test_partial_groups(self):
        a,b=audit()
        self.assertEqual(a["accounted"],376582)
        self.assertEqual(b["accounted"],219828)
        self.assertEqual(a["unaccounted"],1024480)
        self.assertEqual(b["unaccounted"],804238)
        self.assertFalse(a["complete"])
        self.assertFalse(b["complete"])
        self.assertEqual(a["cards"][0]["display_level"],"10.8")
        self.assertEqual(a["cards"][0]["display_truegold"],7)
        self.assertTrue(all(g["truegold"]==8 for g in a["groups"]))
    def test_card_badge(self):
        items=[("Troop Power Comparison",(416,262,26)),("Stat Bonuses",(416,790,26)),
               ("Lv. 10.8",(102,680,18)),("650,333",(102,713,19)),("7",(142,604,15)),
               ("Lv. 10.4",(216,680,18)),("226,226",(216,713,19)),("7",(255,604,15))]
        c=troop_cards(items,832)
        self.assertEqual([(r["level"],r["count"],r["display_truegold"]) for r in c],[("10.8",650333,7),("10.4",226226,7)])
