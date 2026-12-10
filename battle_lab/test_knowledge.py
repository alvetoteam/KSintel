import tempfile
import unittest
from pathlib import Path
import io
from PIL import Image
from battle_lab import knowledge_store as s

class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"test.sqlite"
    def test_scopes(self):
        s.add_note(1,"Saul","fixture correction","test evidence",self.db)
        self.assertIn("fixture correction",s.knowledge(1,"Saul",path=self.db))
        self.assertNotIn("fixture correction",s.knowledge(2,"Saul",path=self.db))
        s.save_battle(1,"fixture report",self.db)
        self.assertEqual(len(s.recent_battles(1,self.db)),1)
        self.assertEqual(s.recent_battles(2,self.db),[])
        s.record_usage(1,12,34,2,self.db)
        self.assertEqual(s.stats(1,self.db),(1,0,1,2,12,34))
    def test_portrait(self):
        im=Image.new("RGB",(64,64),"red")
        out=io.BytesIO(); im.save(out,"PNG")
        raw=out.getvalue()
        self.assertEqual(s.add_portrait(1,"Saul",raw,self.db),"Saul")
        self.assertEqual(s.match_portrait(1,raw,self.db),("Saul",0.,True))
        self.assertIsNone(s.match_portrait(2,raw,self.db))

    def test_eval(self):
        s.save_battle(1,"Baseline model: Attacker",self.db)
        digest=s.recent_battles(1,self.db)[0][0]
        self.assertEqual(s.evaluate(1,digest[:10],"attacker",self.db),"attacker")
        self.assertEqual(s.evaluation_stats(1,self.db),(1,1,1))
        with self.assertRaises(ValueError): s.evaluate(2,digest[:10],"attacker",self.db)
