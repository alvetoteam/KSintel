import unittest
from battle_lab.formula_rules import multiplier,skill_families,damage,coverage,widget_reconciliation
from battle_lab.adviser import simulate
from battle_lab.reference_lineup import reference_profiles,LEADERS
from battle_lab.special_bonuses import read_panel
from battle_lab.test_special_bonuses import fixture
from math import ceil

class FormulaTests(unittest.TestCase):
    def test_canonical(self):
        self.assertEqual(ceil(damage(40233,78872,680,2557.9,1,1.26)),189)
    def test_both_directions(self):
        a={101:25,102:50,112:25,212:25}
        b={102:40,101:10,111:20,113:25,203:20}
        self.assertAlmostEqual(multiplier(a,b),1.25*1.5*1.25/(1.2*1.25*1.2))
        self.assertAlmostEqual(multiplier(b,a),1.4*1.1/1.25)
        self.assertAlmostEqual(skill_families(a,b)["opponent_damage_down"],1.2)
    def test_role_widgets(self):
        panel=read_panel(fixture())
        for side,role,col in ((0,"attacker","left"),(1,"defender","right")):
            leaders=[{"name":n,"levels":[5,5,5],"widget":5} for n in LEADERS[side]]
            out,audit=widget_reconciliation(leaders,role,panel,col)
            self.assertTrue(all(x["widget"]==0 for x in out))
            self.assertEqual(audit["expected"],{"lethality":30} if side==0 else {"health":15,"lethality":15,"attack":15})
            with self.assertRaises(ValueError):widget_reconciliation(leaders,role,None,col)
        bad={**panel,"rows":[r for r in panel["rows"] if r["key"]!="defender_attack"]}
        with self.assertRaises(ValueError):widget_reconciliation([{"name":n,"levels":[5,5,5],"widget":5} for n in LEADERS[1]],"defender",bad,"right")
    def test_defender_no_archers(self):
        a,b=reference_profiles()
        r=simulate(a,b,trace_rounds=1)
        hits=r["round_trace"][0]["hits"]
        self.assertTrue(all(h["from"]!="archer" for h in hits if h["side"]==1))
        attack=next(h for h in hits if h["side"]==0 and h["from"]=="infantry")
        defense=next(h for h in hits if h["side"]==1 and h["from"]=="infantry")
        self.assertGreaterEqual(attack["target_ops"][203],20) # Charles
        self.assertGreaterEqual(attack["target_ops"][111],20) # Iron Bodies
        self.assertGreaterEqual(defense["attacking_ops"][102],40) # Wee & Woo: Artillerymen + Chain Shelling
        self.assertGreaterEqual(defense["attacking_ops"][101],10)
        self.assertEqual(r["remaining"],simulate(a,b)["remaining"])
        print("DIRECTIONAL_FORMULA",{"attack":attack,"defense":defense,"coverage":coverage()})
    def test_coverage(self):
        c=coverage()
        self.assertEqual(c["heroes"],40)
        self.assertEqual(c["expedition_catalog"],108)
        self.assertEqual(c["expedition_mapped"],94)
        self.assertEqual(c["joiner_mapped"],36)
        self.assertEqual(c["troop_hidden_coefficients"],18)
