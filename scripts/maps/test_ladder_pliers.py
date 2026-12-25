"""The ladder build's map pliers: rare, scaled by tier, and no effect on other map loot."""
import json
import unittest

import generate_maps as gen
import ladder_pliers
import maps_config as cfg

STUDIO = gen.studio()


@unittest.skipUnless(STUDIO is not None, 'not a Mod Studio project')
class LadderPliers(unittest.TestCase):
    def tiers(self, bank):
        """(tier, original cells, cells with the rule applied) per tier."""
        header, _ = STUDIO.read_table(bank)
        records = {sid: dict(zip(header, row)) for sid, row in STUDIO.read_records(bank)}
        for spec, rule in zip(cfg.TIERS, ladder_pliers.rules(STUDIO, bank), strict=True):
            old = records[rule['record']]
            self.assertEqual(old['Treasure Class'], f"RMap T{spec['tier']} Loot")
            for column, change in rule['changes'].items():
                self.assertEqual(old[column], change['expect'])
            yield spec['tier'], old, {**old, **{c: x['value'] for c, x in rule['changes'].items()}}

    @staticmethod
    def shares(cells):
        weights = {cells[f'Item{i}']: int(cells[f'Prob{i}']) for i in range(1, 11) if cells[f'Item{i}']}
        total = sum(weights.values()) + int(cells['NoDrop'] or 0)
        return {item: weight / total for item, weight in weights.items()}

    def test_rule_sets_and_profile_are_up_to_date(self):
        from studio_tables import dumps
        self.assertEqual(ladder_pliers.write(STUDIO, gen.REPO, dumps, check=True), [])

    def test_pliers_follow_the_tier_odds(self):
        for bank in ladder_pliers.BANKS:
            last = 0
            for tier, _, new in self.tiers(bank):
                shares = self.shares(new)
                self.assertEqual(shares['jwp'], shares['rup'])
                self.assertAlmostEqual(shares['jwp'] * ladder_pliers.odds(tier), 1, delta=0.01)
                self.assertGreater(shares['jwp'], last)
                self.assertLess(shares['jwp'], 1 / 30_000)
                last = shares['jwp']

    def test_other_map_loot_keeps_its_rate(self):
        for bank in ladder_pliers.BANKS:
            for _, old, new in self.tiers(bank):
                before, after = self.shares(old), self.shares(new)
                self.assertEqual(set(after) - set(before), set(ladder_pliers.PLIERS))
                for item, share in before.items():
                    self.assertAlmostEqual(after[item] / share, 1, delta=1e-4)

    def test_shared_tables_have_no_map_pliers(self):
        # Vendors still sell them outside the ladder.
        for bank in ladder_pliers.BANKS:
            for _, old, _ in self.tiers(bank):
                self.assertFalse(set(ladder_pliers.PLIERS) & set(self.shares(old)))


if __name__ == '__main__':
    unittest.main()
