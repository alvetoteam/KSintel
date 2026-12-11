import unittest
from battle_lab.equipment_audit import audit,charm_bounds
from battle_lab.equipment import collect
from decimal import Decimal as D
class EquipmentAuditTests(unittest.TestCase):
    def test_steps(self):
        self.assertEqual(charm_bounds(5,4),(D(29),D(29)))
        self.assertEqual(charm_bounds(11,None),(D(55),D("58.2")))
        self.assertEqual(charm_bounds(21,3),(D("97.4"),D("97.4")))
        self.assertEqual(charm_bounds(22,None),(D(99),D(99)))
        with self.assertRaises(ValueError):charm_bounds(22,1)
    def test_partial(self):
        row={"slot":"cloak","charms":[5,11,22],"charm_steps":[4,None,0]}
        self.assertEqual(collect([row])[0]["charm_steps"],[4,None,0])
        r=audit([row],[])
        self.assertEqual(r["known_reference_subtotals"]["infantry"]["health"],183)
        self.assertEqual(r["known_reference_subtotals"]["infantry"]["lethality"],183)
        self.assertEqual(r["unread_charm_substep_max_extra"]["infantry"],3.2)
        self.assertTrue(r["missing"])
    def test_empty(self):
        r=audit([],[])
        self.assertTrue(r["missing"])
        self.assertIsNone(r["observed_minus_subtotal"])
