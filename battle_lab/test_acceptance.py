import unittest
from battle_lab.skill_selection import meets_target
from battle_lab import combat_sources,combat_properties,loadout_reference
from pathlib import Path
class AcceptanceTests(unittest.TestCase):
    def test_target(self):
        r={"error":.9,"mean_bias_pct":.2,"side_errors":[.9,.2],"unresolved":0,"winner_agreement":1.}
        self.assertTrue(meets_target(r))
        self.assertFalse(meets_target({**r,"error":1.}))
        self.assertFalse(meets_target({**r,"side_errors":[.91,.1]}))
        self.assertFalse(meets_target({**r,"winner_agreement":.99}))
    def test_paths(self):
        for mod in (combat_sources,combat_properties,loadout_reference):
            self.assertEqual(mod.DEST.parent,Path(__file__).resolve().parent/"data")
