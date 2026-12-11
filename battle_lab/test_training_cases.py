import unittest,tempfile
from pathlib import Path
from battle_lab.hero_grid import confirmed,NAMES
from battle_lab.preflight import check_report,format_check
from battle_lab.training_cases import save_case,recent_cases
class TrainingTests(unittest.TestCase):
    def test_selection(self):
        names={"attacker":["Luna"]*4,"defender":["Gordon"]*4}
        result=confirmed(names,{r:[5,4,3,2] for r in names})
        self.assertEqual(len(NAMES),40)
        self.assertEqual(result["attacker"][1]["level"],4)
        with self.assertRaises(ValueError):confirmed(names,{r:[5]*3 for r in names})
    def test_gate(self):
        audit=check_report([],[],None)
        self.assertFalse(audit["ready"])
        self.assertIn("NOT COMPLETE",format_check(audit))
        self.assertIn("Engine limitations",format_check(audit))
    def test_separate_actual(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"case.sqlite"
            ids=[(i,str(i)*64) for i in range(1,6)]
            pages=[{"page_index":1,"outcomes":{"Residents":[10,0]},"preview":["Victory"],"overview_outcome":"victory"}]
            audit={"ready":False}
            key=save_case(1,2,ids,pages,[],{},audit,p)
            self.assertEqual(save_case(1,2,ids,pages,[],{},audit,p),key)
            rows=recent_cases(1,2,p)
            self.assertEqual(len(rows),1)
            self.assertNotIn("outcomes",rows[0]["inputs"]["ocr"][0])
            self.assertNotIn("preview",rows[0]["inputs"]["ocr"][0])
            self.assertEqual(rows[0]["actual"]["outcomes"]["Residents"],[10,0])
            self.assertEqual(recent_cases(1,3,p),[])
            with self.assertRaises(ValueError):save_case(1,2,ids[:4],pages,[],{},audit,p)
