import unittest
from battle_lab.combat_properties import master_effects,cards
class CombatPropertiesTests(unittest.TestCase):
    def test_scope(self):
        ref={"masters":[{"name":"cassia","affinity":{"70":"Squad HP +14.60%"},"skills":[{"slot":0,"scope":"all","name":"Horn","effects":{"deployment_capacity":[300]}},{"slot":3,"scope":"kvk_battle","name":"event","effects":{"attack":[30]}}]}]}
        a=master_effects("cassia",70,1,{3:1},"normal",ref)
        self.assertEqual(a["effects"],[{"source":"Horn","stat":"deployment_capacity","value":300,"scope":"all"}])
        self.assertEqual(len(master_effects("cassia",70,1,{3:1},"kvk_battle",ref)["effects"]),2)
        self.assertTrue(master_effects("cassia",70,None,{},"normal",ref)["missing"])
    def test_card(self):
        h='<div class="skill-card"><span class="badge">Expedition</span><strong class="skill-name">Example</strong><span class="skill-vals-label">Damage:</span><span class="skill-vals-display skill-scale">5% / 10%</span>'
        self.assertEqual(cards(h)[0]["values"][0]["values"],[5,10])
