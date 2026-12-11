import unittest
from battle_lab.adviser import profile,simulate,TYPES,STATS
from battle_lab.troop_strength import strength_ledger
from battle_lab.reference_lineup import reference_profiles
class StrengthTests(unittest.TestCase):
    def p(self,tg,n=(1000,1000,0)):
        return profile({"counts":list(n),"tiers":["T10"]*3,"truegold":[tg]*3,"joiners":[],"leader_effects":{}},{t:{s:0 for s in STATS} for t in TYPES})
    def test_first(self):
        a,b=self.p(7),self.p(8)
        r=simulate(a,b)
        self.assertTrue(r["strength_first"])
        self.assertEqual(r["troop_strength"][0]["display_power"],208000)
        self.assertEqual(r["troop_strength"][1]["display_power"],220000)
        self.assertEqual(len(r["troop_strength"][1]["classes"]),2)
        self.assertEqual(r["troop_strength"][1]["classes"][0]["weighted_base"]["attack"],691)
        self.assertEqual(simulate(a,a)["winner"],"draw")
        self.assertFalse(simulate(a,b,mechanics=())["strength_first"])
    def test_missing(self):
        with self.assertRaisesRegex(ValueError,"Missing hidden base coefficients"):simulate(self.p(9),self.p(8))
    def test_reference(self):
        p=reference_profiles()
        r=simulate(*p)
        self.assertTrue(r["strength_first"])
        self.assertEqual(r["class_remaining"][1][2],0)
        print("STRENGTH_FIRST",r)

    def test_grade_skill_isolation(self):
        from battle_lab.troop_model import active,active_skill_rows,class_stats
        from battle_lab.troop_progression import ROWS
        for kind in TYPES:
            for tg in range(6,11):
                self.assertEqual(active(kind,"T10",tg),active(kind,"T11",tg))
                for tier in ("T10","T11"):
                    expected=ROWS[kind,tier,tg]["skills"]
                    self.assertEqual(expected,[{"name":name,"level":r["level"],"effect":r["effect"]} for name,r in active_skill_rows(kind,tier,tg).items()])
        for kind,name in zip(TYPES,("Immortalists","Warding Impaler","Truegold Wind")):
            self.assertNotIn(name,active(kind,"T11",7))
            self.assertEqual(active_skill_rows(kind,"T11",8)[name]["level"],1)
            self.assertEqual(active_skill_rows(kind,"T10",9)[name]["level"],1)
            self.assertEqual(active_skill_rows(kind,"T11",10)[name]["level"],2)
        bonus={s:0 for s in STATS}
        a=class_stats("infantry",(("T10",7,500),),bonus,tg_base=True)
        b=class_stats("infantry",(("T11",8,500),),bonus,tg_base=True)
        mixed=class_stats("infantry",(("T10",7,500),("T11",8,500)),bonus,tg_base=True)
        self.assertAlmostEqual(mixed[0],(a[0]+b[0])/2)
        self.assertAlmostEqual(mixed[1],2/(1/a[1]+1/b[1]))
        self.assertEqual(strength_ledger(reference_profiles()[0])["composition_status"],"hypothetical_T10_T11_mix_and_uniform_TG_not_exact_report")
