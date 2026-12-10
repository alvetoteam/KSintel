import unittest
from battle_lab.interpret import interpret, format_report
from battle_lab.layout import reconcile

def box(text,x,y,h=20):
    return {"text":text,"box":[[x-10,y-h/2],[x+10,y-h/2],[x+10,y+h/2],[x-10,y+h/2]]}

class ReportLayoutTests(unittest.TestCase):
    def test_overview_banner(self):
        page=interpret([box("Battle Overview",416,450),box("VICTORY!",420,570),box("Squad",416,840),box("1,401,062",195,840),box("1,024,066",630,840)],832)
        self.assertIn("Left / report owner",format_report([page],1))
        self.assertNotIn("Attacker victory",format_report([page],1))
    def test_defeat(self):
        page=interpret([box("Battle Overview",416,450),box("DEFEAT!",420,570),box("Squad",416,840),box("100",195,840),box("200",630,840)],832)
        self.assertIn("Right / opponent",format_report([page],1))
    def test_reconcile_duplicate_scroll(self):
        a=interpret([box("Battle Overview",416,450),box("VICTORY!",420,570),box("Squad",416,840),box("1,401,062",195,840),box("1,024,066",630,840)],832)
        def compare(wrong=False,shift=0):
            rows=[box("Troop Power Comparison",416,260+shift),box("Stat Bonuses",416,790+shift)]
            for x,l,n in [(101,"10.8","650,333"),(215,"10.4","226,226"),(330,"10.7","524,503"),(616,"10.8","517,587"),(730,"10.4","506,479" if not wrong else "506,478")]:
                rows += [box("Lv. "+l,x,680+shift),box(n,x,712+shift)]
            return interpret(rows,832)
        b=compare(); c=compare(True,300)
        total,chosen=reconcile([a,b,c])
        self.assertEqual(total,(1401062,1024066))
        self.assertTrue(chosen["right"][1])
        self.assertEqual(chosen["right"][0][-1][0],506479)
        out=format_report([a,b,c],3)
        self.assertIn("36.8% more troops",out)
        self.assertIn("Card total matches squad total",out)
        self.assertNotIn("conflicting readings",out)
    def test_conflict_no_totals(self):
        a={"troop_cards":[{"side":"left","x":.1,"count":10,"level":"10.8"}]}
        b={"troop_cards":[{"side":"left","x":.1,"count":11,"level":"10.8"}]}
        self.assertEqual(reconcile([a,b])[1]["left"],(None,False))

    def test_only_page_one_total(self):
        a={"page_index":1,"squads":(1401062,1024066),"is_overview":True}
        b={"page_index":2,"squads":(123218,108496),"is_overview":True}
        self.assertEqual(reconcile([a,b])[0],(1401062,1024066))
        self.assertIsNone(reconcile([b])[0])
