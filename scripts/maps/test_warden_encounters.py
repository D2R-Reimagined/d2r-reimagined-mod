"""Exercise emitted runtime bindings against the actual game-order rows in both banks."""
import json
import re
import unittest

import boss_rooms
import generate_maps as gen
import maps_config as cfg
import warden_encounters as encounters
import warden_kits


class WardenEncounters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header = gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        block = cls.header.split('WardenArenas[ThemeCount] = {')[1].split('};')[0]
        cls.bindings = []
        for record in re.findall(r'\{ ([^{}]+) \}', block):
            parts = record.split(', ')
            cls.bindings.append(tuple(p.split('::')[1] if p.startswith('WardenKind::') else int(p) for p in parts))

    def test_all_warden_rows(self):
        themes = gen.theme_plans()
        self.assertEqual(len(self.bindings), len(themes))
        ai_ids = sorted({b[2] for b in self.bindings})
        self.assertEqual(len(ai_ids), 7)
        self.assertEqual(list(map(int, self.header.split('WardenAiIds[] = {')[1].split('}')[0].split(','))), ai_ids)
        self.assertEqual(len({b[1] for b in self.bindings}), len(themes))
        modes = {'A1': 4, 'A2': 5, 'SC': 7, 'S1': 8, 'S2': 9, 'xx': 14}
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            extra = gen.Table(bank / 'monstats2.txt')
            sequences = gen.Table(bank / 'monseq.txt')
            missiles = gen.Table(bank / 'missiles.txt')
            hd = json.loads((gen.REPO / 'data/hd/missiles/missiles.json').read_text(encoding='utf-8-sig'))
            levels, monsters, uniques, skills = (gen.Table(bank / (t + '.txt')) for t in
                                                ('levels', 'monstats', 'superuniques', 'skills'))
            ai = gen.native_bytes(bank / 'monai.txt').decode('utf-8-sig').splitlines()[1:]
            rows = [r for r in monsters.rows if r[0].lower() != 'expansion']
            for i, (tp, record) in enumerate(zip(themes, self.bindings)):
                (idx, mid, ai_id, kind, cx, cy, left, top, right, bottom, impact, a, b, lo, hi,
                 slot, mode, pose, stance, second, second_mode, cast, warning, strike) = record
                key = tp['theme']['key']
                self.assertEqual((idx, kind), (i, key.capitalize()))
                boss = rows[mid]
                self.assertEqual(boss[0], f'rmap_{key}_boss')
                self.assertEqual(boss[monsters.col('AI')], ai[ai_id].split('\t')[0])
                self.assertEqual([rows[a][0], rows[b][0]], [boss[monsters.col(c)] for c in ('minion1', 'minion2')])
                unique = uniques.find(uniques.col('Superunique'), f'rmap_{key}_warden')
                self.assertEqual((lo, hi), tuple(int(unique[uniques.col(c)]) for c in ('MinGrp', 'MaxGrp')))
                self.assertEqual((lo, hi), boss_rooms.escort_count(tp))
                if kind == 'Travincal':
                    self.assertEqual([rows[k][monsters.col('BaseId')] for k in (a, b)], ['zealot1', 'baboon1'])
                if kind == 'Frozen':
                    self.assertEqual(rows[a][monsters.col('BaseId')], 'frozenhorror1')
                if kind == 'Frozen' and cfg.WARDEN_KIT_UNLOCK_TIER < 7:
                    self.assertEqual((slot, mode), (0, 0))
                else:
                    self.assertEqual(skills.rows[slot][0], boss[monsters.col('Skill1')])
                    self.assertEqual(mode, modes[boss[monsters.col('Sk1mode')]])
                body = extra.find(0, boss[monsters.col('MonStatsEx')])
                motion = 'S1'
                if key in encounters.SEQUENCES:
                    self.assertFalse(cast)
                    motion = 'seq_rw_' + key
                    self.assertEqual(body[extra.col('mSQ')], '1')
                    self.assertEqual(stance, 14)
                    self.assertEqual([skills.rows[pose][skills.col(k)] for k in ('anim', 'seqtrans', 'monanim')],
                                     ['SQ', 'SQ', 'xx'])
                    seq = [r for r in sequences.rows if r[0] == motion]
                    self.assertEqual(len(seq), 42)
                    for t, row in enumerate(seq):
                        self.assertEqual(row[1:5], ['A1', str(t * encounters.SEQUENCES[key] // 42), '', ''])
                else:
                    self.assertEqual(body[extra.col('mS1')], '1')
                    self.assertEqual(stance, modes['S1'])
                    self.assertEqual(body[extra.col('mSQ')], '1')
                    self.assertEqual([boss[monsters.col(k)] for k in ('Skill6', 'Sk6mode', 'Sk6lvl')],
                                     ['rwarden_cast_' + key, 'seq_rw_' + key, str(cfg.WARDEN_KIT_BASE_LEVEL)])
                    self.assertEqual(skills.rows[cast][0], boss[monsters.col('Skill6')])
                    self.assertEqual([skills.rows[cast][skills.col(k)] for k in ('anim', 'seqtrans', 'monanim')],
                                     ['SQ', 'SQ', 'xx'])
                    source, length = encounters.CASTS[key]
                    original = skills.find(0, source)
                    for col in ('srvdofunc', 'srvmissile', 'srvmissilea', 'cltdofunc', 'cltmissile', 'cltmissilea'):
                        self.assertEqual(skills.rows[cast][skills.col(col)], original[skills.col(col)])
                    seq = [r for r in sequences.rows if r[0] == 'seq_rw_' + key]
                    self.assertEqual(len(seq), 24)
                    for t, row in enumerate(seq):
                        self.assertEqual(row[1:5], ['A1', str(t * length // 24), '', '2' if t == 13 else ''])
                self.assertEqual((boss[monsters.col('Skill7')], boss[monsters.col('Sk7mode')]),
                                 (skills.rows[pose][0], motion))
                self.assertEqual(skills.rows[pose][skills.col('monanim')], encounters.MODES[stance])
                self.assertFalse(any(v for k, v in zip(skills.header, skills.rows[pose])
                                     if k.startswith(('srvmissile', 'cltmissile', 'srvdofunc', 'EType', 'SrcDam'))))
                if second:
                    self.assertEqual(skills.rows[second][0], boss[monsters.col('Skill2')])
                    self.assertEqual(second_mode, modes[boss[monsters.col('Sk2mode')]])
                    self.assertIn(skills.rows[second][0], ('rmap_rift_wave', 'rmap_judgment',
                                                           'rmap_static_spray', 'rmap_glacial_orb'))
                element = encounters.ENCOUNTERS[key][1]
                art = encounters.CUES.get(element, ('firesmall', 'fireexplode'))
                for marker, source, life in zip((warning, strike), art, ('8', '7')):
                    name = skills.rows[marker][0]
                    self.assertEqual(skills.rows[marker][skills.col('srvmissilea')], name)
                    self.assertEqual(hd[name], hd[warden_kits.hd_key(source)])
                    row = missiles.find(0, name)
                    self.assertEqual(row[missiles.col('Range')], life)
                    for field in ('pSrvHitFunc', 'pSrvDmgFunc', 'Collision', 'CollideType', 'Vel',
                                  'Skill', 'EType', 'EMin', 'EMax', 'SrcDamage', 'HitSubMissile1'):
                        self.assertFalse(row[missiles.col(field)].strip('0'), (name, field))
                level = levels.find(levels.col('Id'), str(tp['boss_id']))
                x, y = (5 * int(level[levels.col(c)]) for c in ('OffsetX', 'OffsetY'))
                local = cx - x, cy - y, left - x, top - y, right - x, bottom - y
                self.assertEqual(local, (62, 64, 20, 40, 109, 89) if kind == 'Catacombs'
                                 else (62, 62, 45, 45, 84, 84))
                ds1 = (gen.REPO / 'data/global/tiles/Maps' / f"{tp['item_code']}_boss.ds1").read_bytes()
                spawn, = [r[2:4] for r in boss_rooms.objects(ds1)[1] if r[0] == 1]
                self.assertEqual(spawn, (22, 64) if kind == 'Catacombs' else local[:2])
                self.assertTrue(local[2] <= spawn[0] <= local[4] and local[3] <= spawn[1] <= local[5])

    def test_impact_range_spans_every_court(self):
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            skills = gen.Table(bank / 'skills.txt')
            for record in self.bindings:
                left, top, right, bottom, impact = record[6:11]
                row = skills.rows[impact]
                self.assertEqual(row[skills.col('aurarangecalc')], 'par1')
                cast_range = int(row[skills.col('Param1')])
                self.assertEqual(cast_range, 160)
                self.assertGreaterEqual(cast_range ** 2, (right - left) ** 2 + (bottom - top) ** 2)

    def test_impact_and_action_skills(self):
        expected = {'Worldstone': 'physical', 'Desert': 'physical', 'Dunes': 'ltng', 'Travincal': 'ltng',
                    'Frozen': 'cold', 'Catacombs': 'pois'}
        action_ids = dict(re.findall(r'uint32_t (\w+Skill) = (\d+);', self.header))
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            skills = gen.Table(bank / 'skills.txt')
            for constant, name in [('KnightBurstSkill', 'rmap_ember_burst'), ('MatronMendSkill', 'ZakarumHeal'),
                                   ('MatronBlinkSkill', 'MonTeleport'), ('AbbotBoltSkill', 'rmap_blight_bolt')]:
                self.assertEqual(skills.rows[int(action_ids[constant])][0], name)
            self.assertEqual(int(action_ids['WardenLastSkill']), max(max(r[-2:]) for r in self.bindings))
            for kind, impact in {(r[3], r[10]) for r in self.bindings}:
                skill = dict(zip(skills.header, skills.rows[impact]))
                self.assertEqual((skill['srvdofunc'], skill['Param2']), ('21', '0'))
                self.assertFalse(any(v for c, v in skill.items() if c.startswith(('srvmissile', 'cltmissile'))))
                self.assertEqual(skill['EType'] or 'physical', expected.get(kind, 'fire'))
                if not skill['EType']:
                    self.assertTrue(int(skill['MaxDam']) >= int(skill['MinDam']) > 0)
                    self.assertFalse(skill['EMin'] or skill['EMax'])
                else:
                    self.assertTrue(int(skill['EMax']) >= int(skill['EMin']) > 0)
                    self.assertFalse(skill['MinDam'] or skill['MaxDam'])
                if kind == 'Catacombs':
                    self.assertEqual((skill['HitShift'], skill['ELen']), ('4', '50'))
                elif kind == 'Frozen':
                    self.assertEqual((skill['HitShift'], skill['ELen']), ('7', '25'))
                else:
                    self.assertEqual(skill['HitShift'], '8')
