"""Exercise emitted runtime bindings against the actual game-order rows in both banks."""
import json
import re
import unittest

import boss_rooms
import generate_maps as gen
import maps_config as cfg
import warden_art
import warden_encounters as encounters


class WardenEncounters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header = gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        block = cls.header.split('WardenArenas[ThemeCount] = {')[1].split('};')[0]
        cls.bindings = []
        for line in filter(None, map(str.strip, block.splitlines())):
            head, kit, poses = re.fullmatch(r'\{ (.+?), \{ (\{.+?\}) \}, \{ (\{.+?\}) \} \},', line).groups()
            fields = [p.split('::')[1] if p.startswith('WardenKind::') else int(p) for p in head.split(', ')]
            slots = [[tuple(map(int, m)) for m in re.findall(r'\{ (\d+), (\d+), (\d+) \}', group)]
                     for group in (kit, poses)]
            cls.bindings.append((*fields, *slots))

    def test_all_warden_rows(self):
        themes = gen.theme_plans()
        self.assertEqual(len(self.bindings), len(themes))
        ai_ids = sorted({b[2] for b in self.bindings})
        self.assertEqual(len(ai_ids), 7)
        self.assertEqual(list(map(int, self.header.split('WardenAiIds[] = {')[1].split('}')[0].split(','))), ai_ids)
        self.assertEqual(len({b[1] for b in self.bindings}), len(themes))
        sweeps = int(re.search(r'WardenSweeps = (0x[0-9a-f]+);', self.header)[1], 16)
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
                 kit, poses) = record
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
                body = extra.find(0, boss[monsters.col('MonStatsEx')])
                self.assertEqual(body[extra.col('mSQ')], '1')
                self.assertEqual(sweeps >> list(encounters.ENCOUNTERS).index(key) & 1, body[extra.col('mA2')] == '1', key)
                self.check_kit(key, kit, boss, monsters, skills)
                self.check_poses(key, poses, boss, monsters, skills)
                self.check_sequences(key, sequences)
                level = levels.find(levels.col('Id'), str(tp['boss_id']))
                x, y = (5 * int(level[levels.col(c)]) for c in ('OffsetX', 'OffsetY'))
                local = cx - x, cy - y, left - x, top - y, right - x, bottom - y
                self.assertEqual(local, (62, 64, 20, 40, 109, 89) if kind == 'Catacombs'
                                 else (62, 62, 45, 45, 84, 84))
                ds1 = (gen.REPO / 'data/global/tiles/Maps' / f"{tp['item_code']}_boss.ds1").read_bytes()
                spawn, = [r[2:4] for r in boss_rooms.objects(ds1)[1] if r[0] == 1]
                self.assertEqual(spawn, (22, 64) if kind == 'Catacombs' else local[:2])
                self.assertTrue(local[2] <= spawn[0] <= local[4] and local[3] <= spawn[1] <= local[5])

    def check_kit(self, key, kit, boss, monsters, skills):
        self.assertEqual(len(kit), 4)
        names = []
        for slot, move in zip(kit, (*encounters.KITS[key], None, None)):
            if not move:
                self.assertEqual(slot, (0, 0, 0))
                continue
            skill, number, mode = slot
            name, motion = (boss[monsters.col(f'S{c}')] for c in (f'kill{number}', f'k{number}mode'))
            self.assertEqual((number, skills.rows[skill][0]), (move[0], name))
            self.assertEqual(mode, encounters.mode_id(motion))
            names.append(name)
            if motion.startswith('seq_'):  # or the engine would play the skill's own mode instead
                self.assertEqual([skills.rows[skill][skills.col(k)] for k in ('anim', 'monanim')], ['SQ', 'xx'], name)
            else:
                self.assertIsNone(move[1], name)
        self.assertGreaterEqual(len(set(names)), 2)
        self.assertEqual(len(set(names)), len(names))

    def check_poses(self, key, poses, boss, monsters, skills):
        self.assertEqual(len(poses), 2)
        self.assertNotEqual(poses[0][1], poses[1][1])
        signature = poses[key in encounters.ARENA_FIRST]
        self.assertEqual(signature[1], 7)
        self.assertEqual(signature[2], encounters.MODES.index('xx' if key in encounters.SEQUENCES else 'S1'))
        for skill, number, mode in poses:
            row = skills.rows[skill]
            self.assertEqual(row[0], boss[monsters.col(f'Skill{number}')])
            self.assertEqual(mode, encounters.mode_id(boss[monsters.col(f'Sk{number}mode')]))
            self.assertEqual(row[skills.col('monanim')], encounters.MODES[mode])
            self.assertFalse(any(v for k, v in zip(skills.header, row)
                                 if k.startswith(('srvmissile', 'cltmissile', 'srvdofunc', 'EType', 'SrcDam'))))

    def check_sequences(self, key, table):
        rows = lambda name: [r[1:5] for r in table.rows if r[0] == name]
        if key in encounters.SEQUENCES:
            length = encounters.SEQUENCES[key]
            self.assertEqual(rows('seq_rw_' + key), [['A1', str(t * length // 42), '', ''] for t in range(42)])
        else:
            length = encounters.CASTS[key][1]
        expected = {encounters.cast_sequence(key): (16, 9) if key == 'catacombs' else (24, 13)}
        if key in ('worldstone', 'dunes'):
            expected[f'seq_rw_{key}_off'] = (19, 8) if key == 'worldstone' else (14, 10)
        for name, (ticks, release) in expected.items():
            self.assertEqual(rows(name), [['A1', str(t * length // ticks), '', '2' if t == release else '']
                                          for t in range(ticks)], name)

    def test_effects(self):
        """Every in-world effect is a bare picture: placed or flown by the plugin, harmless, and bound in HD."""
        block = self.header.split('WardenArts[] = {')[1].split('};')[0]
        pairs = [tuple(map(int, m)) for m in re.findall(r'\{ (\d+), (\d+) \},(?! //)', block)]
        starts = list(map(int, self.header.split('WardenArtStart[] = { ')[1].split(' }')[0].split(',')))
        found = [(key, art) for key in warden_art.KEYS for art in warden_art.arts(key)]
        self.assertEqual(len(pairs), len(found))
        self.assertEqual(starts, [sum(k in warden_art.KEYS[:n] for k, _ in found) for n in range(11)])
        hd = json.loads((gen.REPO / 'data/hd/missiles/missiles.json').read_text(encoding='utf-8-sig'))
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            skills, missiles = (gen.Table(bank / (t + '.txt')) for t in ('skills', 'missiles'))
            for (skill, missile), (key, art) in zip(pairs, found):
                name = warden_art.missile(key, art)
                self.assertEqual(skills.rows[skill][0], name)
                self.assertEqual(skills.rows[skill][skills.col('srvmissilea')], name)
                row = missiles.rows[missile]
                self.assertEqual(row[0], name)
                self.assertEqual(row[missiles.col('Range')], str(art.frames))
                self.assertEqual(row[missiles.col('Vel')] or '0', str(art.vel))
                for field in ('pSrvHitFunc', 'pSrvDmgFunc', 'Collision', 'CollideType', 'CollideKill', 'Accel',
                              'Skill', 'EType', 'EMin', 'EMax', 'SrcDamage', 'HitSubMissile1'):
                    self.assertFalse(row[missiles.col(field)].strip('0'), (name, field))
                unit = hd[name]
                self.assertTrue((gen.REPO / f'data/hd/missiles/{unit}.json').is_file(), unit)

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
            for constant, name in [('KnightBurstSkill', 'rmap_ember_burst'), ('MatronMendSkill', 'rwart_mend'),
                                   ('MatronBlinkSkill', 'MonTeleport'), ('HierarchBlinkSkill', 'rwart_blink'), ('AbbotBoltSkill', 'rmap_blight_bolt')]:
                self.assertEqual(skills.rows[int(action_ids[constant])][0], name)
            self.assertTrue(skills.rows[int(action_ids['WardenLastSkill'])][0].startswith('rwart_'))
            # Only the custom monsters' skills follow, at the end of the table.
            self.assertEqual(int(action_ids['WardenLastSkill']),
                             max(i for i, r in enumerate(skills.rows) if r[0].startswith('rwart_')))
            self.assertEqual(skills.rows[int(action_ids['MatronMendSkill'])][skills.col('ItemEffect')], '1')
            for kind, impact in {(r[3], r[10]) for r in self.bindings}:
                skill = dict(zip(skills.header, skills.rows[impact]))
                self.assertEqual((skill['srvdofunc'], skill['Param2']), ('21', '0'))
                # Blank makes the engine assert and refuse the server cast.
                self.assertEqual((skill['ItemEffect'], skill['ItemTarget'], skill['ItemCheckStart']), ('1', '', ''))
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
