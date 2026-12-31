"""Table contracts for the 20-point cap and its hard-point breakpoints."""
import unittest
from collections import Counter

from blade_sentinel import table


class SkillCaps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.players = {s["skill"]: s for s in table("skills") if s.get("charclass")}
        cls.descriptions = {d["skilldesc"]: d for d in table("skilldesc") if d.get("skilldesc")}

    def test_player_caps(self):
        counts = Counter(s["charclass"] for s in self.players.values())
        self.assertEqual(counts, dict.fromkeys("ama sor nec pal bar dru ass war".split(), 30))
        for name, skill in self.players.items():
            self.assertEqual(skill["maxlvl"], "20", name)

    def test_lightning_bolt_unlocks_and_tooltips(self):
        skill = self.players["Lightning Bolt"]
        desc = self.descriptions[skill["skilldesc"]]
        self.assertEqual(skill["Param1"], "1")
        self.assertEqual(skill["calc1"],
                         "par1+(skill('Lightning Fury'.blvl)>=par2)+(skill('Charged Strike'.blvl)>=par2)")
        for line, name in ((5, "Lightning Fury"), (6, "Charged Strike")):
            synergy = self.players[name]
            self.assertEqual(skill["Param2"], synergy["maxlvl"])
            self.assertEqual(desc[f"dsc3calcb{line}"], "par2")
            self.assertEqual(desc[f"dsc3textb{line}"].lower(),
                             self.descriptions[synergy["skilldesc"]]["str name"].lower())

    def test_shapeshift_charge_progression(self):
        for name in ("Feral Rage", "Maul"):
            skill = self.players[name]
            self.assertEqual(skill["calc2"], "min(par8+blvl*2/par7,10)")
            self.assertEqual(self.descriptions[skill["skilldesc"]]["dsc2calca2"], "clc2")
            base, interval = int(skill["Param8"]), int(skill["Param7"])
            charges = [min(base + rank * 2 // interval, 10) for rank in range(1, 26)]
            self.assertEqual(charges[0], 2)
            self.assertEqual([rank for rank in range(2, 26) if charges[rank-1] > charges[rank-2]],
                             [3, 5, 8, 10, 13, 15, 18, 20])
            self.assertEqual(charges[19:], [10] * 6)

    def test_ice_barrage_count_radius_and_preview(self):
        skill = self.players["Ice Barrage"]
        desc = self.descriptions[skill["skilldesc"]]
        self.assertEqual((skill["Param1"], skill["Param2"]), ("1", "5"))
        self.assertEqual(skill["prgcalc1"], "min(par1+blvl/par2,5)")
        self.assertEqual(skill["aurarangecalc"], skill["prgcalc1"] + "/2+2")
        preview = "(blvl + ((lvl > skill('Ice Barrage'.lvl)) ? 1 : 0))"
        self.assertEqual(desc["desccalca4"], skill["prgcalc1"].replace("blvl", preview))
        self.assertEqual(desc["dsc3calcb4"], "par2")

    def test_firestorm_maker_range(self):
        maker, = [m for m in table("missiles") if m.get("Missile") == self.players["Firestorm"]["srvmissilea"]]
        self.assertEqual(maker["Range"], "20 + min(skill('Firestorm'.blvl)*5/4,25)")
