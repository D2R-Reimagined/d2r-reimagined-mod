"""Regression checks for the #1413 analysis, including synthetic trial pairs."""
import tempfile
import unittest
from pathlib import Path

from blade_sentinel import contact, crossings, mana, mean_flat, single, table
from blade_trials import create, read_pairs, summary


class BladeTests(unittest.TestCase):
    def test_physical_pierce(self):
        skills = table("skills")
        blade = single(skills, "skill", "Blade Sentinel")
        mastery = single(skills, "skill", "Claw Mastery")
        gear = single(table("properties"), "code", "pierce-dmg")
        self.assertEqual(mastery["passiveitype"], "h2h")
        self.assertEqual(mastery["passivestat4"], "passive_dmg_pierce")
        self.assertEqual(gear["stat1"], mastery["passivestat4"])
        self.assertEqual(blade["passivestat13"], gear["stat1"])
        self.assertEqual(blade["passivecalc13"], "stat('passive_dmg_pierce'.accr)")
        self.assertEqual(list(blade.values()).count("passive_dmg_pierce"), 1)
        self.assertEqual(blade["passivestat2"], "item_pierce_damage_immunity")

    def test_rank_boundaries(self):
        skills = table("skills")
        blade = single(skills, "skill", "Blade Sentinel")
        fury = single(skills, "skill", "Blade Fury")
        expected = {1: 8.5, 8: 29.5, 16: 61.5, 22: 91.5, 28: 145.5, 29: 162.5, 40: 349.5}
        for level, value in expected.items():
            self.assertEqual(mean_flat(blade, level), value)
        self.assertEqual(contact(blade, 25, 50, 37.5), 748.5)
        self.assertEqual(contact(fury, 25, 50, 37.5), 469.125)
        self.assertEqual(mana(blade, 25), 6)
        self.assertEqual(mana(fury, 25), 11)
        bolt = single(skills, "skill", "Lightning Sentry")
        self.assertEqual(mean_flat(bolt, 25, elemental=True), 143.5)

    def test_midpoint(self):
        self.assertEqual(crossings(16, 15, 16), [8, 24, 40, 56, 72])
        self.assertEqual(crossings(16, 18, 16), [7, 34, 60])
        self.assertEqual(crossings(24, 18, 15), [10, 30, 50, 70])
        self.assertEqual(crossings(18, 18, 15, 25), [8, 23])
        self.assertEqual(crossings(18, 18, 16, 25), [8])

    def test_trials(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "example.csv"
            create(path, 2)
            with self.assertRaises(FileExistsError):
                create(path, 2)
            with self.assertRaises(ValueError):
                read_pairs(path)
            path.write_text("pair,order,control,trial,notes\n1,AB,10,9,\n2,BA,20,18,\n")
            self.assertEqual(summary(read_pairs(path), False)["median paired improvement (%)"], 10)
        result = summary([(0, 0), (0, 1), (1, 2)], True)
        self.assertIsNone(result["median paired improvement (%)"])
        self.assertEqual(result["ties"], 1)
        self.assertEqual(result["wins"], 2)
        result = summary([(10, 9)] * 16 + [(9, 10)] * 4, False)
        self.assertAlmostEqual(result["two-sided sign p (excluding ties)"], 0.01181793)


if __name__ == "__main__":
    unittest.main()
