import unittest
from battle_lab.interpret import interpret,format_report

def box(text,x,y):
    return {"text":text,"box":[[x-5,y-5],[x+5,y-5],[x+5,y+5],[x-5,y+5]]}

class TestReportPages(unittest.TestCase):
    def test_four_pages(self):
        pages=[interpret([box("Battle Report",50,10),box("Attacker Victory",50,30)]),
               interpret([box("Infantry Attack",50,50),box("500%",10,50),box("700%",90,50)]),
               interpret([box("Petra",10,10)]),interpret([box("Chenko",10,10)])]
        out=format_report(pages,4)
        self.assertIn("4/4",out)
        self.assertIn("Attacker victory",out)
        self.assertIn("500% / 700%",out)
        self.assertIn("Petra",out)
    def test_ambiguous(self):
        self.assertIn("Not reliably identified",format_report([interpret([box("Victory",1,1)])],1))
    def test_mixed(self):
        self.assertIn("Not reliably identified",format_report([interpret([box("Attacker Victory",1,1)]),interpret([box("Scout Report",1,1)])],2))
