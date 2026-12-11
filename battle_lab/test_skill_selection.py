import unittest
from battle_lab.skill_selection import select
from battle_lab.hypothesis import audit
from battle_lab.reference_lineup import reference_profiles
from battle_lab.validation import ACTUAL_REMAINING
class SkillSelectionTests(unittest.TestCase):
    def row(self,error,bias,kind="enable_skill",sides=None,agreement=1.):
        return {"label":kind,"error":error,"mean_bias_pct":bias,"side_errors":sides or [error,0],"action":{"kind":kind},"unresolved":0,"winner_agreement":agreement}
    def test_auto_select(self):
        base=self.row(12,10,"baseline")
        candidate=self.row(3,.5)
        s=select(base,[candidate,self.row(1,0,"omit_skill")])
        self.assertTrue(s["adopted"])
        self.assertEqual(s["selected"],candidate)
        self.assertFalse(s["confirmed"])
        self.assertFalse(select(base,[candidate],False)["adopted"])
    def test_reject(self):
        base=self.row(12,10,"baseline")
        for c in [self.row(3,6),self.row(11.95,.5),self.row(3,1,sides=[2,4]),self.row(2,1,agreement=.5)]:
            self.assertFalse(select(base,[c])["adopted"])
    def test_reference(self):
        r=audit(reference_profiles(),ACTUAL_REMAINING)
        self.assertFalse(r["selection"]["adopted"])
        self.assertEqual(r["selection"]["selected"],r["baseline"])
        print("AUTO_SKILL_SELECTION",r["selection"])
