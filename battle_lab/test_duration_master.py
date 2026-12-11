import unittest
from battle_lab.duration_skills import resolve,leader_specs,joiner_specs
from battle_lab.master_combat import audit,RULES
from battle_lab.adviser import simulate,profile,TYPES,STATS
from battle_lab.reference_lineup import reference_profiles
class DurationMasterTests(unittest.TestCase):
    def test_duration(self):
        s=leader_specs([{"name":"Jaeger","levels":[5,5,5]}],"defender")
        self.assertEqual(len(s),2)
        state={}
        self.assertEqual(len(resolve(s,1,state,lambda k:0,True)),2)
        self.assertEqual(len(resolve(s,2,state,lambda k:1,True)),2)
        self.assertEqual(len(resolve(s,3,state,lambda k:1,True)),1)
        self.assertEqual(len(resolve(s,4,state,lambda k:1,True)),0)
        t=s[:1]
        a={};b={}
        for turn in (1,2):
            resolve(t,turn,a,lambda k:0,True)
            resolve(t,turn,b,lambda k:0,False)
        self.assertEqual(len(resolve(t,4,a,lambda k:1,True)),1)
        self.assertEqual(len(resolve(t,4,b,lambda k:1,False)),0)
    def test_scoped_joiner(self):
        s=joiner_specs(["Alcar@5","Alcar@3","Theia@5","Theia@5"])
        self.assertEqual(len(s),3)
        self.assertEqual(s[0][6],("infantry","archer"))
        self.assertEqual(s[0][2],70)
        self.assertFalse(resolve(s[:1],4,{},lambda k:0,True))
        self.assertTrue(resolve(s[:1],5,{},lambda k:0,True))
    def test_event(self):
        e=[{"master":"Olander","skill":"Battlefield Insight","level":11},
           {"master":"Guinevere","skill":"Holy Sword Domain","level":11},
           {"master":"Cassia","skill":"Horn of Valor","level":11}]
        a=audit(e,"kvk_battle",confirmed=True)
        self.assertTrue(a["rows"][0]["eligible"])
        self.assertFalse(a["rows"][1]["eligible"])
        self.assertEqual(a["rows"][2]["reference_values"]["deployment"],10000)
        self.assertIsNone(audit(e,"swordland",confirmed=True)["rows"][1]["eligible"])
        self.assertTrue(audit(e,"swordland",confirmed=True,near_holy_sword=True)["rows"][1]["eligible"])
        self.assertIsNone(audit(e,None)["rows"][0]["eligible"])
        self.assertEqual(len(RULES),16)
    def test_reference_unchanged(self):
        a,b=reference_profiles()
        r=simulate(a,b,mechanics=("keyed_rolls","tg_base","duration_refresh"))
        self.assertEqual(r["remaining"],simulate(a,b)["remaining"])
        b={**b,"duration_specs":leader_specs([{"name":"Jaeger","levels":[5,5,5]}],"defender")}
        x=simulate(a,b,mechanics=("keyed_rolls","tg_base","duration_refresh"),trace_rounds=10)
        self.assertEqual(x["duration_policy"],"duration_refresh")
        b={**b,"joiners":("Alcar@5",)}
        with self.assertRaises(ValueError):simulate(a,b)
        self.assertEqual(simulate(a,b,mechanics=("keyed_rolls","tg_base","duration_refresh"))["duration_policy"],"duration_refresh")
