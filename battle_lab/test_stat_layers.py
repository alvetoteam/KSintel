import unittest
from battle_lab.stat_layers import prepare,factors,uniform,apply_delta,TYPES,STATS
from battle_lab.adviser import profile,simulate
from battle_lab.replay_audit import LAYERS
from battle_lab.reference_lineup import reference_profiles
from battle_lab.validation import ACTUAL_REMAINING
from statistics import mean

class StatLayerTests(unittest.TestCase):
    def layers(self):
        territory=uniform()
        for t in TYPES:
            territory[t]["attack"]=territory[t]["defense"]=10
        return {"confirmed":True,"territory":territory,"active":[{"name":"consumable","own":uniform(20),"enemy_penalty":uniform(20)},{"name":"pet","own":uniform(10),"enemy_penalty":uniform()}]}
    def test_replay_no_double_count(self):
        stats=uniform(900)
        out,audit=prepare(stats)
        self.assertEqual(out,stats)
        out["infantry"]["attack"]=0
        self.assertEqual(stats["infantry"]["attack"],900)
        with self.assertRaises(ValueError):prepare(stats,passive_sources={})
    def test_reconstructed(self):
        sources={k:{"source":"synthetic fixture","confirmed":True,"stats":uniform(0)} for k in LAYERS}
        sources["governor_gear"]["stats"]["infantry"]["attack"]=525.9
        out,audit=prepare(None,"reconstructed",sources,self.layers())
        self.assertAlmostEqual(out["infantry"]["attack"],657.339)
        self.assertAlmostEqual(factors(self.layers())["infantry"]["health"],1.1)
        changed=apply_delta(out,"infantry",{"attack":4,"defense":0,"health":4,"lethality":0},self.layers())
        self.assertAlmostEqual(changed["infantry"]["attack"]-out["infantry"]["attack"],4.84)
        self.assertAlmostEqual(changed["infantry"]["health"]-out["infantry"]["health"],4.4)
        with self.assertRaises(ValueError):apply_delta(out,"infantry",dict.fromkeys(STATS,4),None)
        del sources["charms"]
        with self.assertRaises(ValueError):prepare(None,"reconstructed",sources,self.layers())
    def test_trace(self):
        p=reference_profiles()
        r=simulate(*p,trace_rounds=2)
        self.assertEqual(len(r["round_trace"]),2)
        self.assertEqual(r["remaining"],simulate(*p)["remaining"])
        for rnd in r["round_trace"]:
            self.assertTrue(all(h["from"]!="archer" for h in rnd["hits"] if h["side"]==1))
            self.assertTrue(all(h["to"]!="archer" for h in rnd["hits"] if h["side"]==0))
        runs=[simulate(*p,seed=s) for s in range(24)]
        print("LAYER_REPLAY",{"actual":ACTUAL_REMAINING,"mean":[round(mean(r["remaining"][i] for r in runs)) for i in (0,1)],"error":round(mean(abs(r["remaining"][0]-ACTUAL_REMAINING[0])/(1401062-ACTUAL_REMAINING[0])*100 for r in runs),2),"first_round":r["round_trace"][0]})
