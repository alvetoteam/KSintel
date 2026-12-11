import unittest
from battle_lab.joiner_select import ordered_roles,manual_entries,selection,JoinerSelection
from battle_lab.ai_vision import ordered_focus,merge,parse_reply,format_vision

class JoinerSelectionTests(unittest.TestCase):
    def test_order(self):
        self.assertEqual(ordered_roles(9,"defender"),{6:"defender",7:"defender",8:"attacker",9:"attacker"})
        self.assertEqual(ordered_roles(9,"attacker")[9],"defender")
        with self.assertRaises(ValueError):ordered_roles(8,"attacker")
        self.assertEqual([ordered_focus(i) for i in range(1,6)],["overview","gear_heroes","masters","troops","special_bonuses"])
    def test_duplicate_heroes_not_players(self):
        rows=[{"hero":"Triton","player":str(n),"level":None} for n in range(4)]
        result=selection(rows,[0,1,2,3],[5]*4)
        self.assertEqual([x["name"] for x in result],["Triton"]*4)
        with self.assertRaises(ValueError):selection(rows,[0,0,1,2])
        with self.assertRaises(ValueError):selection(rows,[0,1,2,3],[5,5,5,6])
        self.assertIsNone(selection(rows,[0,1,2,3])[0]["level"])
    def test_manual_fallback(self):
        r=manual_entries("Luna@5, Gordon@4, Gordon@5, Triton@3")
        self.assertEqual([x["level"] for x in r],[5,4,5,3])
        with self.assertRaises(ValueError):manual_entries("Luna, Luna, Luna, Luna")
    def test_pass_to_merge(self):
        p=parse_reply('{"left":{"role":"defender"},"right":{"role":"attacker"}}')
        c={"attacker":manual_entries("Luna@5, Gordon@4, Gordon@5, Triton@3"),"defender":manual_entries("Lotte@5, Gordon@5, Gordon@5, Triton@5")}
        self.assertEqual(merge([p],"left",c)["joiners"],c["defender"])
        self.assertEqual(merge([p],"right",c)["joiners"],c["attacker"])
        self.assertIn("User-confirmed active Joiners",format_vision([p],[],[0,0],0,None,True,c))
