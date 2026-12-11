import unittest
from battle_lab.reference_lineup import widget_audit,report,LEADERS
from battle_lab.hero_model import CATALOG
class LineupTests(unittest.TestCase):
    def test_roles(self):
        self.assertEqual([r[3] for r in widget_audit()],[False,True,True,True,True,True])
    def test_catalog(self):
        self.assertTrue(all(n in CATALOG for names in LEADERS for n in names))
        self.assertEqual(len(CATALOG["Wee & Woo"]["skills"]),3)
    def test_report(self):
        r=report()
        self.assertFalse(r["validated"])
        self.assertEqual(r["expedition_level"],5)
        self.assertTrue(r["both"]["omitted"][1])
