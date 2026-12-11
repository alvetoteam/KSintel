import unittest,math
from battle_lab.adviser import simulate,keyed_roll,damage_deaths
from battle_lab.troop_model import factors
from battle_lab.mechanics_audit import audit
from battle_lab.reference_lineup import reference_profiles
from battle_lab.validation import ACTUAL_REMAINING

class MechanicsTests(unittest.TestCase):
    def test_reference_arithmetic(self):
        self.assertEqual(damage_deaths(math.sqrt(40233*78872)*680/2557.9*1.26/100),189)
    def test_roll_independent(self):
        a=keyed_roll(1,0,2,"Yang:Ambush")
        keyed_roll(1,0,2,"Yang:Ice Zone")
        self.assertEqual(a,keyed_roll(1,0,2,"Yang:Ambush"))
    def test_troop_proc(self):
        self.assertEqual(factors("cavalry","T10",5,lambda key:0.)[0],2.)
        self.assertEqual(factors("cavalry","T10",5,lambda key:.99)[0],1.)
    def test_audit(self):
        p=reference_profiles()
        r=audit(p,ACTUAL_REMAINING)
        self.assertFalse(r["validated"])
        self.assertEqual(len(r["scenarios"]),8)
        self.assertEqual(len(r["seeds"]),24)
        print("MECHANICS_AUDIT",r)
