import unittest
from battle_lab.buff_impact import FLAGS,layer_factors,profiles,benchmark,select_joiners
from battle_lab.validation import hypothetical_profile

class BuffTests(unittest.TestCase):
    def test_original_stats(self):
        for i,p in enumerate(profiles()):
            self.assertEqual(p["stats"],hypothetical_profile(i)["stats"])
    def test_cancellation(self):
        base=layer_factors()
        self.assertAlmostEqual(base[0]["attack"],1)
        self.assertAlmostEqual(base[1]["attack"],1.15)
        off=layer_factors([f for f in FLAGS if f!="attacker_enemy_down"])
        self.assertAlmostEqual(off[1]["attack"],1.38)
        self.assertAlmostEqual(off[0]["attack"],1)
    def test_role(self):
        off=layer_factors([f for f in FLAGS if f!="attacker_role"])
        self.assertAlmostEqual(off[0]["lethality"],1.2*1.12)
        self.assertEqual(off[1],layer_factors()[1])
    def test_selection(self):
        e=[dict(name="Triton",order=1,level=2),dict(name="Gordon",order=2,level=5),dict(name="Hilde",order=3,level=5),dict(name="Amadeus",order=4,level=4),dict(name="Yeonwoo",order=5,level=5),dict(name="Triton",leader=True)]
        self.assertEqual(select_joiners(e),("Gordon@5","Hilde@5","Yeonwoo@5","Amadeus@4"))
        with self.assertRaises(ValueError): select_joiners([dict(name="Triton",order=1)])
    def test_benchmark(self):
        b=benchmark()
        self.assertEqual(b[0]["removed_delta"],[0,0])
        self.assertEqual(len(b),13)
