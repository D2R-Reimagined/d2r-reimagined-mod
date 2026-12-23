"""Data contract for the Season 2 Maps encounter. In-game cue and hit tests are separate."""
import json
import re
import unittest

import arenas
import boss_rooms
import generate_maps as gen
import warden_kits


class ForgeContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header = gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        cls.ids = {label: int(i) for label, i in re.findall(r'Forge(\w+)Skill = (\d+);', cls.header)}

    def test_manifest_matches_both_banks_and_ds1_anchors(self):
        block = self.header.split('ForgeArenas[] = {')[1].split('};')[0]
        entries = [tuple(map(int, cells.split(','))) for cells in re.findall(r'\{([\d, ]+)\}', block)]
        plans = gen.plan()
        expected = [i for i, p in enumerate(plans) if p['theme']['key'] == 'infernal']
        self.assertEqual([e[0] for e in entries], expected)
        self.assertEqual([plans[i]['tier'] for i in expected], list(range(1, 12)))
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            levels = gen.Table(bank / 'levels.txt')
            ai_rows = gen.native_bytes(bank / 'monai.txt').decode('utf-8-sig').splitlines()[1:]
            monsters = gen.Table(bank / 'monstats.txt')
            rows = [r for r in monsters.rows if r[0].lower() != 'expansion']
            self.assertEqual([i for i, r in enumerate(rows) if r[monsters.col('Skill7')] == 'rforge_pose'],
                             sorted(e[1] for e in entries))
            for index, mid, ai, cx, cy, x0, y0, x1, y1 in entries:
                plan = plans[index]
                self.assertEqual(rows[mid][0], f"rmap_{plan['item_code']}_boss")
                self.assertEqual(ai_rows[ai].split('\t')[0], rows[mid][monsters.col('AI')])
                level = levels.find(levels.col('Id'), str(plan['boss_id']))
                x, y = (5 * int(level[levels.col(field)]) for field in ('OffsetX', 'OffsetY'))
                ds1 = gen.REPO / 'data/global/tiles/Maps' / (plan['item_code'] + '_boss.ds1')
                objects = boss_rooms.objects(ds1.read_bytes())[1]
                self.assertEqual([(a + x, b + y) for kind, _, a, b, _ in objects if kind == 1], [(cx, cy)])
                self.assertEqual((x0, y0, x1, y1), (x + 45, y + 45, x + 84, y + 84))
                # The R16 outer ring fits inside a court with open N/S lanes.
                self.assertGreater(min(cx - x0, cy - y0, x1 - cx, y1 - cy), 16)
                obstacles = {(a + x - cx, b + y - cy) for kind, _, a, b, _ in objects
                             if kind == 2 and x0 <= a + x <= x1 and y0 <= b + y <= y1}
                self.assertEqual(obstacles, {(-10, 0), (10, 0)})
                self.assertTrue(all(t > arenas.INFERNAL['court'][1] for t in arenas.INFERNAL['portal']))

    def test_markers_and_pose_have_no_damage_or_collision(self):
        bindings = json.loads((gen.REPO / 'data/hd/missiles/missiles.json').read_text(encoding='utf-8-sig'))
        markers = (('Warning', 'firesmall', 8), ('Steam', 'icebreaksmoke', 7), ('Band', 'fireexplode', 7))
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            skills, missiles = (gen.Table(bank / f'{t}.txt') for t in ('skills', 'missiles'))
            self.assertEqual(skills.rows[self.ids['Bolt']][0], 'rmap_hellfire')
            for label, art, duration in markers:
                name = 'rforge_' + label.lower()
                skill = skills.rows[self.ids[label]]
                self.assertEqual(skill[0], name)
                self.assertEqual(skill[skills.col('srvmissilea')], name)
                self.assertEqual(skill[skills.col('cltmissilea')], name)
                row = missiles.find(0, name)
                self.assertEqual(row[missiles.col('Range')], str(duration))
                self.assertEqual(row[missiles.col('ClientSend')], '1')
                self.assertEqual(row[missiles.col('CelFile')], missiles.find(0, art)[missiles.col('CelFile')])
                self.assertEqual(bindings[name], bindings[warden_kits.hd_key(art)])
                for c in ('pSrvHitFunc', 'pSrvDmgFunc', 'Collision', 'CollideType', 'Vel', 'Skill',
                          'EType', 'EMin', 'EMax', 'SrcDamage', 'ExplosionMissile', 'HitSubMissile1'):
                    self.assertFalse(row[missiles.col(c)].strip('0'), (name, c))
            pose = skills.rows[self.ids['Pose']]
            self.assertEqual((pose[0], pose[skills.col('monanim')]), ('rforge_pose', 'S1'))
            for c in ('srvmissile', 'cltmissile', 'srvmissilea', 'srvdofunc', 'EType', 'SrcDam'):
                self.assertFalse(pose[skills.col(c)].strip('0'), c)
            impact = skills.rows[self.ids['Impact']]
            self.assertEqual([impact[skills.col(c)] for c in ('skill', 'srvdofunc', 'EType', 'Param2')],
                             ['rforge_impact', '21', 'fire', '0'])
            self.assertFalse(any(value for c, value in zip(skills.header, impact)
                                 if c.startswith(('srvmissile', 'cltmissile'))))
