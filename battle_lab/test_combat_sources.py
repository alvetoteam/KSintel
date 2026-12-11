import unittest
from battle_lab.combat_sources import mode_and_totals,research_total,research_page
class CombatSourcesTests(unittest.TestCase):
    def test_incremental(self):
        self.assertEqual(mode_and_totals("Infantry Attack +3% to +9%",[{"effect":"+3%"}]*3),("incremental",[3.,6.,9.]))
    def test_cumulative(self):
        self.assertEqual(mode_and_totals("Health +1% to +3%",[{"effect":"+1%"},{"effect":"+2%"},{"effect":"+3%"}]),("cumulative",[1.,2.,3.]))
    def test_no_guess(self):
        self.assertEqual(mode_and_totals("Attack +1% to +3%",[{"effect":"+1%"},{"effect":"—"},{"effect":"+3%"}]),("unknown",None))
        self.assertIsNone(research_total("academy","unknown",1,{}))
    def test_html(self):
        h='<details class="ally-tech"><summary><strong>Example</strong> Max Level 2 <span class="ally-effect">Health +1% to +2%</span></summary><table><tr><th>Lv</th><th>Effect</th></tr><tr><td>1</td><td>+1%</td></tr><tr><td>2</td><td>+2%</td></tr></table></details>'
        r=research_page("academy",h)
        self.assertEqual(research_total("academy","Example",2,{"research":{"academy":r}}),2)
