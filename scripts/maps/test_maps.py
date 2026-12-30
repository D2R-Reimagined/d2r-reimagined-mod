import unittest
import struct
import json
import re
import generate_maps as gen
import maps_config as cfg
import boss_rooms
import mobs
from mobs import _checks as mob_checks
import warden_kits


def profile_row_name(plan, population, slot):
    """Option B: one base monster set per theme plus 3 expansion replacements on
    the last slot; rewards are handled dynamically by ServerGame V16. A custom
    monster sits in the slot before the last."""
    key = plan['theme']['key']
    names = mobs.population_names(key)
    if population and slot == len(names) - 1:
        return f"rmap_v2_{key}_{population}"
    return names[slot]


def scripted(key, slots):
    """A theme kit's Skill slots after the encounter binding: every ordinary skill plays
    the Warden's cast sequence, and one spare slot holds the second big attack's pose."""
    from warden_encounters import KITS, POSE_SLOT, cast_sequence, clip_sequence
    cast = cast_sequence(key)
    for number, clip in filter(None, KITS[key]):
        if clip and key != 'desert':  # the Serpent's rows already name sequences
            slots[number] = (slots[number][0], clip_sequence(key, clip)[0], slots[number][2])
    assert POSE_SLOT.get(key, 5) not in slots
    return {**slots, POSE_SLOT.get(key, 5): ('rwart_pose', cast, '1')}


class MappingContract(unittest.TestCase):
    def test_sandswept_uses_tomb_tileset_and_maze_preset_swaps(self):
        # Sandswept Tomb uses the Act 2 Tomb tileset (LevelType 17, template 56):
        # Prev (444-447, slot 0, lvlwarp 45) is the origin room, so arrival is
        # always on stairs up with no MazePresetSwaps, and Next (448-451, slot 4,
        # lvlwarp 46) carries the stairs down into the Warden's sanctum.
        import exterior
        header = gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        body = header.split('MazePresetSwaps[] {', 1)[1].split('};', 1)[0]
        swaps = {tuple(map(int, s.split(','))) for s in re.findall(r'\{([\d, ]+)\}', body)}
        presets = gen.Table(gen.EXCEL / 'lvlprest.txt')
        for p in self.plans:
            row = self.levels.find(self.levels.col('Id'), str(p['body_id']))
            if p['theme']['key'] == 'desert':
                self.assertEqual(row[self.levels.col('LevelType')], '17')
                self.assertLess(int(row[self.levels.col('Layer')]), cfg.AUTOMAP_LAYER_COUNT)
                for col in ('SizeX', 'SizeY', 'SizeX(N)', 'SizeY(N)', 'SizeX(H)', 'SizeY(H)'):
                    self.assertEqual(row[self.levels.col(col)], '200', col)
                self.assertEqual((row[self.levels.col('Vis0')], row[self.levels.col('Warp0')]), (str(p['body_id']), '45'))
                self.assertEqual((row[self.levels.col('Vis4')], row[self.levels.col('Warp4')]), (str(p['boss_id']), '46'))
                self.assertFalse(any(s[0] == p['body_id'] for s in swaps))
                for prev, nxt in ((444, 448), (445, 449), (446, 450), (447, 451)):
                    for def_id, slot in ((prev, 0), (nxt, 4)):
                        rel = presets.find(presets.col('Def'), str(def_id))[presets.col('File1')]
                        data = boss_rooms._stock(gen.Path('global/tiles') / rel).read_bytes()
                        self.assertEqual({s for _, _, s in exterior.warp_markers(data)}, {slot}, rel)
            elif p['theme']['key'] == 'frozen':
                # Frozen swaps its unlinked Next stairs (1022-1025) with warp-free Theme rooms (1030-1033).
                for nxt, theme_def in ((1022, 1030), (1023, 1031), (1024, 1032), (1025, 1033)):
                    self.assertIn((p['body_id'], 33, nxt, theme_def), swaps)
                    self.assertIn((p['body_id'], 33, theme_def, nxt), swaps)
                    rel = presets.find(presets.col('Def'), str(theme_def))[presets.col('File1')]
                    data = boss_rooms._stock(gen.Path('global/tiles') / rel).read_bytes()
                    self.assertEqual(list(exterior.warp_markers(data)), [], rel)
            elif p['theme']['key'] == 'travincal':
                import travincal_rooms as tr
                trav_swaps = [s for s in swaps if s[0] == p['body_id']]
                self.assertEqual(len(trav_swaps), tr.PRESET_COUNT)
                for offset in range(tr.PRESET_COUNT):
                    self.assertIn((p['body_id'], 22, tr.STOCK_ORDINARY_FIRST + offset,
                                   cfg.RESERVED_PREST_FIRST + offset), swaps)
            else:
                self.assertFalse(any(s[0] == p['body_id'] for s in swaps))

    def test_maze_merge_and_room_tuning(self):
        maze = gen.Table(gen.EXCEL / 'lvlmaze.txt')
        expected_merge = {
            'desert': '1000',
            'kurast': '1000',
            'catacombs': '1000',
            'frozen': '1000',
            'worldstone': '1000',
            'travincal': '1000',
            'infernal': '1000',
        }
        for p in self.plans:
            key = p['theme']['key']
            if key not in expected_merge:
                continue
            row = maze.find(maze.col('Level'), str(p['body_id']))
            self.assertEqual(row[maze.col('Merge')], expected_merge[key], key)
            if key == 'desert':
                for col in ('Rooms', 'Rooms(N)', 'Rooms(H)'):
                    self.assertEqual(row[maze.col(col)], '24', col)
                self.assertEqual((row[maze.col('SizeX')], row[maze.col('SizeY')]), ('16', '16'))
            if key == 'travincal':
                for col in ('Rooms', 'Rooms(N)', 'Rooms(H)'):
                    self.assertEqual(row[maze.col(col)], '18', col)
                self.assertEqual((row[maze.col('SizeX')], row[maze.col('SizeY')]), ('16', '16'))
            if key == 'kurast':
                self.assertEqual(row[maze.col('Rooms(H)')], '28')
                self.assertEqual((row[maze.col('SizeX')], row[maze.col('SizeY')]), ('12', '12'))
            if key == 'worldstone':
                self.assertEqual(row[maze.col('Rooms(H)')], '48')

    def test_kurast_uses_durance_tileset_and_exclusive_warps(self):
        import copy
        import exterior
        from unittest.mock import patch
        tp = next(p for p in self.plans if p['theme']['key'] == 'kurast')
        body_id, boss_id = str(tp['body_id']), str(tp['boss_id'])
        presets = gen.Table(gen.EXCEL / 'lvlprest.txt')

        expected_presets = {
            784: (3, body_id, '66'),  # Prev W -> self, Mephisto Up R
            785: (2, body_id, '65'),  # Prev E -> self, Mephisto Up L
            786: (3, body_id, '66'),  # Prev S -> self, Mephisto Up R
            787: (2, body_id, '65'),  # Prev N -> self, Mephisto Up L
            788: (1, boss_id, '68'),  # Next W -> arena, Mephisto Down R
            789: (0, boss_id, '67'),  # Next E -> arena, Mephisto Down L
            790: (1, boss_id, '68'),  # Next S -> arena, Mephisto Down R
            791: (0, boss_id, '67'),  # Next N -> arena, Mephisto Down L
        }
        for def_id, (expected_slot, _, _) in expected_presets.items():
            rel = presets.find(presets.col('Def'), str(def_id))[presets.col('File1')]
            data = boss_rooms._stock(gen.Path('global/tiles') / rel).read_bytes()
            self.assertEqual({s for _, _, s in exterior.warp_markers(data)}, {expected_slot},
                             f'lvlprest {def_id} ({rel})')

        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            levels = gen.Table(bank / 'levels.txt')
            maze = gen.Table(bank / 'lvlmaze.txt')
            body = levels.find(levels.col('Id'), body_id)
            boss = levels.find(levels.col('Id'), boss_id)
            stock100 = levels.find(levels.col('Id'), '100')
            stock101 = levels.find(levels.col('Id'), '101')

            self.assertEqual(body[levels.col('LevelType')], '22', bank)
            self.assertEqual(body[levels.col('DrlgType')], '1', bank)
            layer = int(body[levels.col('Layer')])
            self.assertGreaterEqual(layer, 0, bank)
            self.assertLess(layer, cfg.AUTOMAP_LAYER_COUNT, bank)
            self.assertEqual(layer, int(stock101[levels.col('Layer')]), bank)
            self.assertEqual(body[levels.col('Waypoint')], '255', bank)
            self.assertEqual((body[levels.col('QuestFlag')], body[levels.col('QuestFlagEx')]), ('', ''), bank)

            for def_id, (slot, dest_id, warp_id) in expected_presets.items():
                self.assertEqual(body[levels.col(f'Vis{slot}')], dest_id, f'{bank} def {def_id} Vis{slot}')
                self.assertEqual(body[levels.col(f'Warp{slot}')], warp_id, f'{bank} def {def_id} Warp{slot}')
                self.assertEqual(stock100[levels.col(f'Warp{slot}')], warp_id, f'stock 100 Warp{slot}')
                self.assertEqual(stock101[levels.col(f'Warp{slot}')], warp_id, f'stock 101 Warp{slot}')
            for slot in range(4, 8):
                self.assertEqual((body[levels.col(f'Vis{slot}')], body[levels.col(f'Warp{slot}')]), ('0', '-1'))
            self.assertEqual((boss[levels.col('Vis2')], boss[levels.col('Warp2')]), (body_id, '65'))

            mrow = maze.find(maze.col('Level'), body_id)
            for col in ('Rooms', 'Rooms(N)', 'Rooms(H)'):
                self.assertEqual(mrow[maze.col(col)], '28', f'{bank} {col}')
            self.assertEqual((mrow[maze.col('SizeX')], mrow[maze.col('SizeY')]), ('12', '12'), bank)
            self.assertEqual(mrow[maze.col('Merge')], '1000', bank)

        header = gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        self.assertIn(f'{{ {body_id}, {boss_id}, 2, 0, 2, 65, 67, 65 }}', header)
        layers_line = re.search(r'MapBaseAutomapLayers\[ThemeCount\]\[2\] = \{([^;]+)\};', header)[1]
        layers = re.findall(r'\{(\d+),(\d+)\}', layers_line)
        self.assertEqual(layers[tp['theme_index']], ('75', '76'))

        # Guard: accidental multiple body_exits without exclusive_exits must still fail.
        bad_plans = copy.deepcopy(self.plans)
        bad_kurast = next(p for p in bad_plans if p['theme']['key'] == 'kurast')
        bad_kurast['theme']['exclusive_exits'] = False
        templates = gen.Table(gen.EXCEL / 'levels.txt')
        with patch.object(gen, 'Table', return_value=templates):
            with self.assertRaises(SystemExit):
                gen.gen_levels(bad_plans)

    def test_map_populations_are_varied_and_fit_the_native_region(self):
        for key, codes in cfg.MAP_MONSTERS.items():
            self.assertGreaterEqual(len(codes), 6, key)
            self.assertLessEqual(len(codes), cfg.MAP_MONSTER_LIMIT, key)
            self.assertNotIn(codes[-1], cfg.EXPANSION_POPULATIONS, key)
        for p in self.plans:
            row = self.levels.find(self.levels.col('Id'), str(p['body_id']))
            self.assertEqual(int(row[self.levels.col('NumMon')]), len(mobs.population_names(p['theme']['key'])))
        self.assertIn('sandmaggot5', cfg.MAP_MONSTERS['desert'])
        maggot = self.monsters.find(self.monsters.col('Id'), 'rmap_desert_2')
        self.assertEqual(maggot[self.monsters.col('spawn')], 'maggotegg5')

    def test_map_populations_are_not_skewed_to_elites(self):
        # #1453: some themes were filled with Blood Lords and Death Lords.
        col = self.monsters.col
        lookup = {r[col('Id')]: r for r in self.monsters.rows}
        used = {c for codes in cfg.MAP_MONSTERS.values() for c in codes}
        self.assertFalse(cfg.MAP_TRASH & cfg.MAP_ELITES)
        self.assertLessEqual(cfg.MAP_TRASH | cfg.MAP_ELITES, used)
        lords = []
        for key, codes in cfg.MAP_MONSTERS.items():
            packs = elites = bodies = 0
            immune = dict.fromkeys(('Dm', 'Ma', 'Fi', 'Li', 'Co', 'Po'), 0)
            members = [(f'rmap_{key}_{i}', code, cfg.map_role(code)) for i, code in enumerate(codes)]
            creature = mobs.creature_of(key)
            if creature:
                members.append((creature.id, creature.BASE, creature.ROLE))
            for name, code, role in members:
                row = lookup[name]
                rarity, low, high = (int(row[col(c)]) for c in ('Rarity', 'MinGrp', 'MaxGrp'))
                spawn = creature.spawn if creature and name == creature.id else cfg.MAP_ROLES[role]
                self.assertEqual((rarity, low, high), spawn, f'{key} {code}')
                if int(row[col('MinHP(H)')]) >= round(330 * cfg.TIERS[0]['scale'] * 1.5):
                    self.assertEqual(role, 'elite', f'{key} {code}')
                packs += rarity
                bodies += rarity * (low + high) / 2
                elites += rarity * (low + high) / 2 * (role == 'elite')
                for res in immune:
                    if int(row[col(f'Res{res}(H)')] or 0) >= 95:
                        immune[res] += rarity * (low + high) / 2
            self.assertLessEqual(elites / bodies, 0.25, key)
            self.assertTrue(3.5 <= bodies / packs <= 4.6, f'{key}: average pack {bodies / packs:.2f}')
            for res, count in immune.items():
                self.assertLess(count / bodies, 0.5, f'{key}: {res} immunity')
            for ai in ('Vampire', 'BloodLord'):
                theme_lords = [c for c in codes if lookup[c][col('AI')] == ai]
                creature_lords = [name for name, *_ in members[len(codes):] if lookup[name][col('AI')] == ai]
                self.assertLessEqual(len(theme_lords + creature_lords), 1, key)
                lords += theme_lords
            for n, source in enumerate(cfg.EXPANSION_POPULATIONS):
                if source:
                    row = lookup[f'rmap_v2_{key}_{n}']
                    self.assertEqual(tuple(int(row[col(c)]) for c in ('Rarity', 'MinGrp', 'MaxGrp')),
                                     cfg.MAP_ROLES[cfg.EXPANSION_ROLE])
        self.assertEqual(len(lords), len(set(lords)))

    def test_map_layers_fit_native_automap_directory(self):
        # Live hang: native RVA 0xd5fe0 reads a fixed 0x190-byte directory,
        # then indexes it by Layer. Catacombs T1 layer 112 read stack garbage.
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            levels=gen.Table(bank / 'levels.txt')
            for p in self.plans:
                for role in ('body','boss'):
                    row=levels.find(levels.col('Id'),str(p[role+'_id']))
                    key='body_template' if role=='body' else 'arena_template'
                    template=levels.find(levels.col('Id'),str(p['theme'][key]))
                    layer=int(row[levels.col('Layer')])
                    self.assertGreaterEqual(layer,0)
                    self.assertLess(layer,100)
                    expected=template[levels.col('Layer')]
                    if role=='body' and p['theme'].get('body_level_overrides'):
                        expected=p['theme']['body_level_overrides'].get('Layer', expected)
                    spec=boss_rooms.arena_spec(p['theme'], p['tier'])
                    if role=='boss' and spec.startswith('custom:'):
                        import arenas
                        expected=arenas.LEVEL.get(spec[len('custom:'):],{}).get('Layer',expected)
                    self.assertEqual(layer,int(expected))

    def test_starter_events_own_population_rewards_and_interactive_objects(self):
        import starter_events
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            monsters, stats2, objects, uniques, tcs = [gen.Table(bank / (n + '.txt'))
                for n in ('monstats', 'monstats2', 'objects', 'superuniques', 'treasureclassex')]
            members = [r for r in monsters.rows if r[0].startswith('rmap_event_')]
            # Option B: 4 global (raider, guard, hoarder, merchant) + 3 per theme (wave, keeper, challenger).
            self.assertEqual(len(members), 3 * len(self.plans) + 4)
            # The Wandering Gambler: a talking NPC set up as labnpc (soft mod only),
            # standing still, unkillable, and no loot of its own. The native gamble
            # window needs his inventory and prices with his npc.txt row (Gheed's).
            merchant = monsters.find(monsters.col('Id'), 'rmap_event_merchant')
            for col, value in (('AI', 'Npc'), ('BaseId', 'rmap_event_merchant'), ('npc', '1'), ('interact', '1'),
                               ('killable', ''), ('inTown', '1'), ('Velocity', '0'), ('Align', '1'), ('inventory', '1')):
                self.assertEqual(merchant[monsters.col(col)], value, col)
            vendors = gen.Table(bank / 'npc.txt')
            gheed = vendors.find(vendors.col('npc'), 'gheed')
            price = vendors.find(vendors.col('npc'), 'rmap_event_merchant')
            self.assertEqual(price[1:], gheed[1:])
            self.assertGreater(int(merchant[monsters.col('MaxHP(H)')]), 0)
            self.assertFalse(any(merchant[monsters.col(c)] for c in monsters.header if c.startswith('TreasureClass')))
            for row in members:
                marker=stats2.find(stats2.col('Id'), row[monsters.col('MonStatsEx')])
                self.assertEqual(marker[stats2.col('revive')], '0')
                self.assertEqual(row[monsters.col('deathDmg')], '0')
                for diff in ('', '(N)', '(H)'):
                    self.assertEqual(int(row[monsters.col('Level'+diff)]), cfg.MAP_AREA_LEVEL)
                if row[0].startswith(('rmap_event_wave_', 'rmap_event_keeper_', 'rmap_event_guard', 'rmap_event_hoarder')):
                    for col in monsters.header:
                        if col.startswith('TreasureClass'): self.assertEqual(row[monsters.col(col)], '')
            for name in ('RMapEventSigil','RMapEventCache'):
                obj=objects.find(objects.col('Name'),name)
                self.assertEqual(obj[objects.col('OperateFn')],'6')
                self.assertEqual(obj[objects.col('InitFn')],'0')
                self.assertEqual(obj[objects.col('Lockable')],'0')
                self.assertEqual(obj[objects.col('Selectable2')],'1')
                # Golden quest-chest glow so the object is easy to spot.
                self.assertEqual(obj[objects.col('Overlay')],'1')
            self.assertEqual(len(objects.rows)-len(starter_events.native_rows(objects)),1)
            self.assertEqual(len(uniques.rows)-len(starter_events.native_rows(uniques)),1)
            # Header IDs must be compiled ordinals, never TXT line ordinals or hcIdx.
            native_objects=starter_events.native_rows(objects)
            header=gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
            def ids(name): return list(map(int,re.search(name+r'\[[^\]]*\] = \{([^}]+)',header)[1].split(',')))
            def scalar(name): return int(re.search(name+r' = (\d+);',header)[1])
            self.assertEqual([native_objects[i][objects.col('Name')] for i in ids('EventObjectIds')],
                             ['RMapEventSigil','RMapEventCache'])
            native_mons = [r[0] for r in monsters.rows if r[0].lower() != 'expansion']
            self.assertEqual(native_mons[scalar('EventRaiderId')], 'rmap_event_raider')
            self.assertEqual(native_mons[scalar('EventGuardId')], 'rmap_event_guard')
            self.assertEqual(native_mons[scalar('EventHoarderId')], 'rmap_event_hoarder')
            self.assertEqual(native_mons[scalar('EventMerchantId')], 'rmap_event_merchant')
            self.assertEqual([native_mons[i] for i in ids('EventWaveIds')],
                             [f"rmap_event_wave_{p['theme']['key']}" for p in self.plans])
            self.assertEqual([native_mons[i] for i in ids('EventKeeperIds')],
                             [f"rmap_event_keeper_{p['theme']['key']}" for p in self.plans])
            self.assertEqual([native_mons[i] for i in ids('ThemeChallengerMonsterIds')],
                             [f"rmap_event_chal_{p['theme']['key']}" for p in self.plans])
            native_uniques=starter_events.native_rows(uniques)
            self.assertEqual([native_uniques[i][uniques.col('Superunique')] for i in ids('ThemeChallengerSuperUniqueIds')],
                             [f"rmap_event_chal_{p['theme']['key']}" for p in self.plans])
            hc=[r[uniques.col('hcIdx')] for r in uniques.rows if r[uniques.col('hcIdx')]]
            self.assertEqual(len(hc),len(set(hc)))
            for p in self.plans:
                boss=uniques.find(uniques.col('Superunique'),f"rmap_event_chal_{p['theme']['key']}")
                for n in range(1,4): self.assertEqual(boss[uniques.col(f'Mod{n}')],'0')
            for tier in range(1, len(cfg.TIERS) + 1):
                for kind in ('Raiders','Challenger','Crafting','Equipment','Maps'):
                    tc=tcs.find(tcs.col('Treasure Class'),f'RMap Event {kind} {tier}')
                    self.assertEqual(tc[tcs.col('NoDrop')],'0')
                    self.assertLess(int(tc[tcs.col('Picks')]),0)
                tc=tcs.find(tcs.col('Treasure Class'),f'RMap Event Challenger {tier}')
                self.assertEqual(tc[tcs.col('Item2')], f'RMap Event Sustain {tier}')
                self.assertEqual(tc[tcs.col('Item3')],'RMap Currency')
                self.assertEqual(tc[tcs.col('Prob3')],'1')
                tc=tcs.find(tcs.col('Treasure Class'),f'RMap Event Raiders {tier}')
                self.assertEqual([tc[tcs.col(f'Item{i}')] for i in range(1,5)],
                                 [f'RMap T{tier} Loot',f'RMap Event Sustain {tier}','RMap Currency','jew'])
            # A nested treasure class only resolves if its row was parsed earlier
            # in the file; the loader otherwise asserts and leaves the slot empty.
            key=tcs.col('Treasure Class')
            defined=set()
            for row in tcs.rows:
                for i in range(1,11):
                    item=row[tcs.col(f'Item{i}')]
                    if item.startswith('RMap '): self.assertIn(item,defined,f"{row[key]} Item{i}")
                defined.add(row[key])

    # Hand monprop rows store skill ids as numbers. A row inserted ahead of
    # the rmap_ block moves every skill after it, so these drift silently:
    # Azmodan's phase death-skills and haste aura were written against
    # ace14354 and pointed at other azm_/rmap_ skills from 10-24 to 11-20.
    HAND_SKILL_LINKS = {
        'azmodan_prop1': {'1': 'azm_molt1', '3': 'rmap_warden_haste'},
        'azmodan_prop2': {'1': 'azm_molt2', '3': 'rmap_warden_haste'},
        'azmodan_prop3': {'3': 'rmap_warden_haste'},
        'councilauraprop': {'2': 'councilAura'},
        'demonauraprop': {'2': 'demonAura'},
        'demonspawners': {'1': 'labDiabloFreeze'},
        'magdhaswarm_monprop': {'3': 'labswarm'},
        'labdiablo_prop': {'4': 'labdiabloloot', '5': 'diabloAura'},
    }

    def test_hand_monprop_skill_ids_name_their_skills(self):
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            skills, props = gen.Table(bank / 'skills.txt'), gen.Table(bank / 'monprop.txt')
            names = [row[skills.col('skill')] for row in skills.rows]
            for prop_row, slots in self.HAND_SKILL_LINKS.items():
                row = props.find(props.col('Id'), prop_row)
                for slot, skill in slots.items():
                    pars = [row[props.col(f'par{slot}{d}')] for d in ('', ' (N)', ' (H)')
                            if row[props.col(f'prop{slot}{d}')]]
                    self.assertTrue(pars, f'{prop_row} slot {slot} is empty')
                    for par in pars:
                        self.assertEqual(names[int(par)], skill, f'{bank.name} {prop_row} par{slot}={par}')

    def test_catacombs_warden_casts_its_kit_from_the_summoner_slots(self):
        import catacombs
        kit = {catacombs.NOVA, catacombs.BOLT, catacombs.MIASMA}
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            monsters, skills, missiles, props = [gen.Table(bank / (name + '.txt'))
                for name in ('monstats', 'skills', 'missiles', 'monprop')]
            for name, dofunc, missile in ((catacombs.NOVA, '22', catacombs.NOVA),
                                          (catacombs.BOLT, '8', catacombs.BOLT),
                                          (catacombs.MIASMA, '28', catacombs.MIASMA_BALL)):
                skill = skills.find(skills.col('skill'), name)
                self.assertEqual(skill[skills.col('srvdofunc')], dofunc, name)
                self.assertEqual(skill[skills.col('srvmissilea')], missile, name)
                self.assertEqual((skill[skills.col('EType')], skill[skills.col('HitShift')]), ('pois', '4'), name)
                self.assertEqual(skill[skills.col('charclass')], '', name)
                self.assertEqual(skill[skills.col('EDmgSymPerCalc')], '', name)
            bolt = skills.find(skills.col('skill'), catacombs.BOLT)
            self.assertEqual(bolt[skills.col('calc1')], catacombs.BOLT_FAN_EXPR)
            self.assertEqual((bolt[skills.col('auralencalc')], bolt[skills.col('aurarangecalc')]), ('', ''))
            # Damage comes from the skill through each damaging missile's Skill column.
            for missile, skill in ((catacombs.NOVA, catacombs.NOVA), (catacombs.BOLT, catacombs.BOLT),
                                   (catacombs.MIASMA_CLOUD, catacombs.MIASMA)):
                self.assertEqual(missiles.find(missiles.col('Missile'), missile)[missiles.col('Skill')], skill)
            ball = missiles.find(missiles.col('Missile'), catacombs.MIASMA_BALL)
            self.assertEqual(ball[missiles.col('HitSubMissile1')], catacombs.MIASMA_CLOUD)
            self.assertEqual(missiles.find(missiles.col('Missile'), catacombs.NOVA)[missiles.col('Range')], '18')
            self.assertEqual(missiles.find(missiles.col('Missile'), 'poisonnova')[missiles.col('Range')], '30')
            for table, id_col in ((skills, '*Id'), (missiles, '*ID')):
                ids = [row[table.col(id_col)] for row in table.rows if row[table.col(id_col)].isdigit()]
                self.assertEqual(len(ids), len(set(ids)), f'duplicate {id_col} in {bank}')
            owners = []
            unlock = cfg.WARDEN_KIT_UNLOCK_TIER
            lvl = str(cfg.WARDEN_KIT_BASE_LEVEL)
            for row in monsters.rows:
                if not row[0].startswith('rmap_') or not row[0].endswith('_boss'):
                    continue
                uses = {i: (row[monsters.col(f'Skill{i}')], row[monsters.col(f'Sk{i}mode')], row[monsters.col(f'Sk{i}lvl')])
                        for i in range(1, 9) if row[monsters.col(f'Skill{i}')]}
                if row[0] != 'rmap_catacombs_boss':
                    self.assertFalse(kit & {u[0] for u in uses.values()}, row[0])
                    continue
                owners.append(row[0])
                nova_interval, miasma_interval, curse = catacombs.TIERS[unlock]
                expected = {7: ('rwarden_pose_sq', 'seq_rw_catacombs', '1'),
                            catacombs.BOLT_SLOT: (catacombs.BOLT, 'SC', lvl),
                            catacombs.NOVA_SLOT: (catacombs.NOVA, 'SC', lvl),
                            catacombs.DEATH_SLOT: (boss_rooms.BOSS_DEATH_SKILL, 'DT', '1')}
                if miasma_interval:
                    expected[catacombs.MIASMA_SLOT] = (catacombs.MIASMA, 'SC', lvl)
                if curse:
                    expected[catacombs.CURSE_SLOT] = (catacombs.CURSE, 'SC', str(curse))
                self.assertEqual(uses, scripted('catacombs', expected), row[0])
                # The Summoner AI reads Skill1-5; the death portal must sit outside them.
                self.assertGreater(catacombs.DEATH_SLOT, 5)
                self.assertEqual((row[monsters.col('AI')], row[monsters.col('BaseId')]), ('Summoner', 'unraveler1'))
                for diff in ('', '(N)', '(H)'):
                    self.assertEqual(row[monsters.col(f'aip4{diff}')], warden_kits.paced(str(nova_interval)))
                    self.assertEqual(row[monsters.col(f'aip5{diff}')], warden_kits.paced(str(miasma_interval or 0)))
                    self.assertEqual(row[monsters.col(f'aip2{diff}')], str(catacombs.CURSE_CHANCE if curse else 0))
                # No theme aura or proc; slot 6 is the shared haste aura.
                prop = props.find(props.col('Id'), row[0])
                for diff in ('', ' (N)', ' (H)'):
                    for slot in (cfg.WARDEN_AURA_SLOT, cfg.WARDEN_PROC_SLOT):
                        self.assertEqual(prop[props.col(f'prop{slot}{diff}')], '')
            self.assertEqual(owners, ['rmap_catacombs_boss'])

    def test_kit_warden_cast_and_melee_modes_have_action_frames(self):
        # A cast animation without an action frame never releases its skill
        # (0.5.3: MMS1HTH). Every mode a kit Warden casts or swings in needs one.
        import warden_kits
        monsters, stats2 = gen.Table(gen.EXCEL / 'monstats.txt'), gen.Table(gen.EXCEL / 'monstats2.txt')
        data = (gen.REPO / 'data/global/animdata.d2').read_bytes()
        offset, frames = 0, {}
        for _ in range(256):
            count = struct.unpack_from('<I', data, offset)[0]
            offset += 4
            for _ in range(count):
                name = data[offset:offset + 8].split(b'\0')[0].decode().upper()
                length = struct.unpack_from('<I', data, offset + 8)[0]
                frames[name] = [f for f in data[offset + 16:offset + 16 + length] if f]
                offset += 160
        self.assertEqual(offset, len(data))
        themes = {'catacombs', 'infernal', 'frozen', 'kurast', 'travincal', 'desert', 'worldstone', 'dunes', 'highlands', 'steppes'}
        self.assertEqual(len(themes), len(warden_kits.KITS))
        for name in [f'rmap_{key}_boss' for key in themes] + [c.id for c in mobs.creatures()]:
            row = monsters.find(monsters.col('Id'), name)
            token = row[monsters.col('Code')].upper()
            weapon = stats2.find(stats2.col('Id'), row[monsters.col('MonStatsEx')])[stats2.col('BaseW')].upper()
            # Sequences (seq_*) are the body's own stock animation chains.
            modes = {row[monsters.col(f'Sk{i}mode')] for i in range(1, 9) if row[monsters.col(f'Skill{i}')]}
            modes = {m for m in modes if m != 'DT' and not m.startswith('seq_')}
            if row[monsters.col('AI')] not in mobs.NO_MELEE:
                modes.add('A1')
            for mode in modes:
                self.assertTrue(frames.get(f'{token}{mode}{weapon}'), f'{token}{mode}{weapon} has no action frame')

    def test_map_monsters_fight_like_the_labyrinth(self):
        # 2026-10-12: map monsters and Wardens "derped out" on stock Hell AI.
        # Every population row engages from the Labyrinth's distance, carries
        # its AI profile and never moves slower than its archetype.
        lookup = {r[self.monsters.col('Id')]: r for r in self.monsters.rows}
        col = self.monsters.col
        archetypes = {c for codes in cfg.MAP_MONSTERS.values() for c in codes}
        archetypes |= {c for c in cfg.EXPANSION_POPULATIONS if c}
        # Exactly the AIs in use: a new archetype needs a deliberate profile.
        self.assertEqual(set(cfg.AI_PROFILES), {lookup[c][col('AI')] for c in archetypes})
        for p in self.plans:
            key = p['theme']['key']
            rows = [(f"rmap_{key}_{i}", source)
                    for i, source in enumerate(cfg.MAP_MONSTERS[key])]
            rows += [(f"rmap_v2_{key}_{n}", source)
                     for n, source in enumerate(cfg.EXPANSION_POPULATIONS) if source]
            rows.append((f"rmap_{key}_boss", cfg.warden_body(key)))
            for name, source in rows:
                row, stock = lookup[name], lookup[source]
                for diff in ('', '(N)', '(H)'):
                    self.assertEqual(row[col(f'aidist{diff}')], str(cfg.MAP_AIDIST), name)
                for stem in ('Velocity', 'Run'):
                    self.assertGreaterEqual(int(row[col(stem)]), int(stock[col(stem)] or 0), name)
                if name.endswith('_boss'):
                    continue  # the Warden kit owns its aip
                profile = cfg.AI_PROFILES[stock[col('AI')]]
                for stem, floor in zip(('Velocity', 'Run'), profile['speed']):
                    self.assertGreaterEqual(int(row[col(stem)]), floor, name)
                for i in range(1, 9):
                    expected = profile['aip'].get(i)
                    for diff in ('', '(N)', '(H)'):
                        self.assertEqual(row[col(f'aip{i}{diff}')],
                                         stock[col(f'aip{i}{diff}')] if expected is None else str(expected),
                                         f'{name} aip{i}{diff}')

    def test_kit_skills_draw_their_own_missiles(self):
        # The client draws the skill's cltmissile columns. The Highlands
        # volley kept its source's coldarrow there and fired fire damage that
        # looked like an ice multishot (2026-10-12). A kit skill whose damage
        # rides a map-owned missile must draw map-owned missiles too. The same
        # goes for the custom monsters' skills.
        skills = gen.Table(gen.EXCEL / 'skills.txt')
        col = skills.col
        server = ('srvmissile', 'srvmissilea', 'srvmissileb', 'srvmissilec')
        client = ('cltmissile', 'cltmissilea', 'cltmissileb', 'cltmissilec', 'cltmissiled')
        for row in skills.rows:
            tag = next((t for t in ('rmap_', mobs.TAG) if row[col('skill')].startswith(t)), None)
            if tag is None or not any(row[col(c)].startswith(tag) for c in server):
                continue
            drawn = [row[col(c)] for c in client if row[col(c)]]
            self.assertTrue(drawn, row[0])
            for name in drawn:
                self.assertTrue(name.startswith(tag), f'{row[0]} draws stock {name}')

    def test_every_warden_has_at_least_two_active_skills(self):
        # A one-spell Warden read as "normal attacks" in game (2026-10-12).
        col = self.monsters.col
        for p in self.plans:
            key = p['theme']['key']
            row = self.monsters.find(col('Id'), f'rmap_{key}_boss')
            skills = {row[col(f'Skill{i}')] for i in range(1, 9)
                      if row[col(f'Skill{i}')] and row[col(f'Sk{i}mode')] != 'DT'}
            self.assertGreaterEqual(len(skills), 2, key)

    def test_warden_skill_timers_stay_short(self):
        # The first kits waited 75-375 frames between casts, so Wardens spent
        # most of a fight walking. Labyrinth bosses wait 20-30. These are the
        # aip slots D2R's monai.txt documents as delays or intervals.
        col = self.monsters.col
        wardens = [r for r in self.monsters.rows
                   if r[col('Id')].startswith('rmap_') and r[col('Id')].endswith('_boss')]
        self.assertEqual(len(wardens), len(self.plans))
        for row in wardens:
            for i in warden_kits.TIMER_AIPS.get(row[col('AI')], ()):
                for diff in ('', '(N)', '(H)'):
                    self.assertLessEqual(int(row[col(f'aip{i}{diff}')] or 0), 100, f'{row[0]} aip{i}{diff}')

    def test_wardens_cast_at_labyrinth_rates(self):
        # 2026-10-14: "Wardens seem to not attack you when their spawns are
        # still alive". On the Vampire AI a cast takes aip2 x aip4; at 55 x 50
        # the Warden cast on about a quarter of its decisions and otherwise
        # walked into its own escort. Labyrinth bosses cast on nearly every
        # roll. These are the cast gates D2R's monai.txt documents per AI.
        col = self.monsters.col
        aip = lambda row, i: int(row[col(f'aip{i}(H)')] or 0)
        gates = {
            'Vampire': lambda r: aip(r, 2) * aip(r, 4) >= 85 * 100,
            'HighPriest': lambda r: aip(r, 5) >= 90 and aip(r, 7) >= 60 and aip(r, 1) <= 40,
            'ZakarumPriest': lambda r: aip(r, 1) <= 35,
            'PinHead': lambda r: aip(r, 5) + aip(r, 6) >= 80,
            'CorruptArcher': lambda r: aip(r, 2) >= 90,
            'Summoner': lambda r: aip(r, 1) == 100,
            # Casts on every ranged roll and backs away instead of walking in.
            'OblivionKnight': lambda r: aip(r, 5) == 100 and aip(r, 1) >= 10 and aip(r, 7) == 0,
        }
        for p in self.plans:
            row = self.monsters.find(col('Id'), f"rmap_{p['theme']['key']}_boss")
            self.assertIn(row[col('AI')], gates, row[0])
            self.assertTrue(gates[row[col('AI')]](row), f"{row[0]} {[aip(row, i) for i in range(1, 9)]}")

    def test_wardens_run_at_warden_pace(self):
        # "Still somewhat slow" (2026-10-12): on top of its kit every Warden
        # moves and decides WARDEN_PACE faster than the population row it is
        # built on.
        col = self.monsters.col
        lookup = {r[col('Id')]: r for r in self.monsters.rows}
        for p in self.plans:
            theme = p['theme']['key']
            boss = lookup[f'rmap_{theme}_boss']
            body = lookup[f"rmap_{theme}_{cfg.MAP_MONSTERS[theme].index(cfg.warden_body(theme))}"]
            for stem in ('Velocity', 'Run'):
                self.assertGreaterEqual(int(boss[col(stem)]), round(int(body[col(stem)]) * cfg.WARDEN_PACE), boss[0])
            for diff in ('', '(N)', '(H)'):
                self.assertLessEqual(int(boss[col(f'aidel{diff}')]),
                                     round(int(body[col(f'aidel{diff}')]) / cfg.WARDEN_PACE), boss[0])

    def test_infernal_warden_is_a_balrog_on_the_vampire_ai(self):
        import infernal
        unlock, lvl = cfg.WARDEN_KIT_UNLOCK_TIER, str(cfg.WARDEN_KIT_BASE_LEVEL)
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            monsters, skills, missiles = [gen.Table(bank / (n + '.txt')) for n in ('monstats', 'skills', 'missiles')]
            row = monsters.find(monsters.col('Id'), 'rmap_infernal_boss')
            self.assertEqual((row[monsters.col('AI')], row[monsters.col('Code')]), ('Vampire', 'DM'))
            spells, use_skill = infernal.TIERS[unlock]
            uses = {i: (row[monsters.col(f'Skill{i}')], row[monsters.col(f'Sk{i}mode')], row[monsters.col(f'Sk{i}lvl')])
                    for i in range(1, 9) if row[monsters.col(f'Skill{i}')]}
            expected = {infernal.SLOTS[s]: (s, 'S1', lvl) for s in spells}
            expected[infernal.REPEAT_SLOT] = (infernal.HELLFIRE, 'S1', lvl)
            expected[7] = ('rforge_pose', 'S1', '1')
            expected[infernal.DEATH_SLOT] = (boss_rooms.BOSS_DEATH_SKILL, 'DT', '1')
            self.assertEqual(uses, scripted('infernal', expected), row[0])
            self.assertEqual(infernal.DEATH_SLOT, 8)
            flags = sum(infernal.FLAGS[infernal.SLOTS[s]] for s in spells)
            self.assertEqual(row[monsters.col('aip5(H)')], str(flags))
            self.assertEqual(row[monsters.col('aip2(H)')], str(use_skill))
            self.assertEqual(row[monsters.col('minion2')],
                             f"rmap_infernal_{cfg.MAP_MONSTERS['infernal'].index('imp5')}")
            self.assertEqual(infernal.TIERS[1][0], (infernal.BRIMSTONE, infernal.HELLFIRE))
            self.assertEqual(skills.find(skills.col('skill'), infernal.HELLFIRE)[skills.col('srvmissile')], infernal.HELLFIRE_BOLT)
            magma = skills.find(skills.col('skill'), infernal.MAGMA)
            self.assertEqual((magma[skills.col('srvmissilea')], magma[skills.col('srvmissileb')]),
                             (infernal.MAGMA_MAKER, infernal.MAGMA_WALL))
            self.assertEqual(missiles.find(missiles.col('Missile'), infernal.MAGMA_MAKER)[missiles.col('SubMissile1')], infernal.MAGMA_WALL)
            brimstone = skills.find(skills.col('skill'), infernal.BRIMSTONE)
            self.assertEqual(brimstone[skills.col('srvmissilea')], infernal.BRIMSTONE_CENTER)
            center = missiles.find(missiles.col('Missile'), infernal.BRIMSTONE_CENTER)
            self.assertEqual((center[missiles.col('Skill')], center[missiles.col('HitSubMissile1')]),
                             (infernal.BRIMSTONE, infernal.BRIMSTONE_FIRE))
            for name in (infernal.HELLFIRE_BOLT, infernal.MAGMA_WALL, infernal.BRIMSTONE_FIRE):
                self.assertEqual(missiles.find(missiles.col('Missile'), name)[missiles.col('EType')], 'fire')

    def test_frozen_warden_is_a_dominus_on_the_zakarum_priest_ai(self):
        import frozen
        unlock, lvl = cfg.WARDEN_KIT_UNLOCK_TIER, str(cfg.WARDEN_KIT_BASE_LEVEL)
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            monsters, skills, missiles = [gen.Table(bank / (n + '.txt')) for n in ('monstats', 'skills', 'missiles')]
            row = monsters.find(monsters.col('Id'), 'rmap_frozen_boss')
            self.assertEqual((row[monsters.col('AI')], row[monsters.col('Code')]), ('ZakarumPriest', '0C'))
            blizzard, blink, mend = frozen.TIERS[unlock]
            uses = {i: (row[monsters.col(f'Skill{i}')], row[monsters.col(f'Sk{i}mode')], row[monsters.col(f'Sk{i}lvl')])
                    for i in range(1, 9) if row[monsters.col(f'Skill{i}')]}
            expected = {7: ('rwarden_pose_sq', 'seq_rw_frozen', '1'),
                        frozen.ORB_SLOT: (frozen.ORB, 'S2', lvl),
                        frozen.BLINK_SLOT: (frozen.BLINK, 'S2', '1'),
                        frozen.BLIZZARD_SLOT: (frozen.BLIZZARD if blizzard else frozen.ORB, 'S2', lvl),
                        frozen.DEATH_SLOT: (boss_rooms.BOSS_DEATH_SKILL, 'DT', '1')}
            if mend:
                expected[frozen.MEND_SLOT] = (frozen.MEND, 'S2', str(frozen.MEND_LEVEL))
            self.assertEqual(uses, scripted('frozen', expected), row[0])
            self.assertEqual(frozen.DEATH_SLOT, 8)
            self.assertEqual(row[monsters.col('aip5(H)')], warden_kits.paced(str(blink)))
            self.assertEqual(row[monsters.col('aip6(H)')], str(frozen.MEND_RANGE if mend else 0))
            self.assertEqual(row[monsters.col('El1Dur(H)')], '75')
            self.assertEqual([t for t in range(1, len(cfg.TIERS) + 1) if frozen.TIERS[t][2]], [7, 8, 9, 10, 11])
            orb = skills.find(skills.col('skill'), frozen.ORB)
            self.assertEqual((orb[skills.col('srvdofunc')], orb[skills.col('srvmissilea')], orb[skills.col('EType')]),
                             ('73', frozen.ORB_BALL, 'cold'))
            ball = missiles.find(missiles.col('Missile'), frozen.ORB_BALL)
            self.assertEqual((ball[missiles.col('SubMissile1')], ball[missiles.col('HitSubMissile1')]),
                             (frozen.ORB_BOLT, frozen.ORB_NOVA))
            for name in (frozen.ORB_BOLT, frozen.ORB_NOVA):
                self.assertEqual(missiles.find(missiles.col('Missile'), name)[missiles.col('Skill')], frozen.ORB)
            blizzard = skills.find(skills.col('skill'), frozen.BLIZZARD)
            self.assertEqual(blizzard[skills.col('srvmissilea')], frozen.BLIZZARD_CENTER)
            center = missiles.find(missiles.col('Missile'), frozen.BLIZZARD_CENTER)
            self.assertEqual(center[missiles.col('SubMissile1')], frozen.BLIZZARD_SHARD)
            self.assertEqual(missiles.find(missiles.col('Missile'), frozen.BLIZZARD_SHARD)[missiles.col('EType')], 'cold')

    def test_durance_warden_kites_and_drops_totems_without_healing(self):
        # 2026-10-14: "boss does no dmg, fire wall on ground does no dmg";
        # asked for totems and a Warden that teleports and keeps its distance.
        import durance
        unlock, lvl = cfg.WARDEN_KIT_UNLOCK_TIER, str(cfg.WARDEN_KIT_BASE_LEVEL)
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            monsters, skills, missiles = [gen.Table(bank / (n + '.txt')) for n in ('monstats', 'skills', 'missiles')]
            row = monsters.find(monsters.col('Id'), 'rmap_kurast_boss')
            self.assertEqual((row[monsters.col('AI')], row[monsters.col('Code')]), ('OblivionKnight', 'HP'))
            uses = {i: (row[monsters.col(f'Skill{i}')], row[monsters.col(f'Sk{i}mode')], row[monsters.col(f'Sk{i}lvl')])
                    for i in range(1, 9) if row[monsters.col(f'Skill{i}')]}
            self.assertEqual(uses, scripted('kurast', {
                7: ('rwarden_pose_s1', 'S1', '1'),
                durance.BOLT_SLOT: (durance.BOLT, 'S1', lvl),
                durance.DIVIDE_SLOT: (durance.DIVIDE, 'S1', lvl),
                durance.BLINK_SLOT: ('rwart_blink', 'S1', '1'),
                durance.SENTINEL_SLOT: (durance.SENTINEL, 'S1', lvl),
                durance.DEATH_SLOT: (boss_rooms.BOSS_DEATH_SKILL, 'DT', '1')}), row[0])
            self.assertEqual(row[monsters.col('aip3(H)')], warden_kits.paced(str(durance.TIERS[unlock])))
            self.assertEqual(row[monsters.col('aip1(H)')], str(durance.RUN_AWAY_RANGE))
            self.assertEqual(row[monsters.col('aip6(H)')], str(durance.BLINK_SHARE))
            # Nothing in the Warden's pack heals it any more.
            for minion in ('minion1', 'minion2'):
                escort = monsters.find(monsters.col('Id'), row[monsters.col(minion)])
                self.assertNotIn('ZakarumHeal', [escort[monsters.col(f'Skill{i}')] for i in range(1, 9)])
                self.assertNotEqual(escort[monsters.col('AI')], 'HighPriest')
            sentinel = skills.find(skills.col('skill'), durance.SENTINEL)
            self.assertEqual((sentinel[skills.col('summon')], sentinel[skills.col('sumskill1')], sentinel[skills.col('petmax')]),
                             ('hydra1', durance.SENTINEL_SHOT, durance.SENTINEL_MAX))
            self.assertEqual((sentinel[skills.col('charclass')], sentinel[skills.col('passivestat1')], sentinel[skills.col('sumskill2')]), ('', '', ''))
            self.assertEqual((sentinel[skills.col('HitShift')], sentinel[skills.col('Param1')]), ('8', str(durance.SENTINEL_FRAMES)))
            self.assertEqual(skills.find(skills.col('skill'), durance.SENTINEL_SHOT)[skills.col('srvmissile')], durance.SENTINEL_BOLT)
            self.assertEqual(missiles.find(missiles.col('Missile'), durance.SENTINEL_BOLT)[missiles.col('Skill')], durance.SENTINEL)
            bolt = skills.find(skills.col('skill'), durance.BOLT)
            self.assertEqual(bolt[skills.col('srvmissile')], durance.BOLT_MISSILE)
            self.assertEqual(missiles.find(missiles.col('Missile'), durance.BOLT_MISSILE)[missiles.col('EType')], 'fire')
            divide = skills.find(skills.col('skill'), durance.DIVIDE)
            self.assertEqual((divide[skills.col('srvmissilea')], divide[skills.col('srvmissileb')]), (durance.DIVIDE_MAKER, durance.DIVIDE_WALL))
            self.assertEqual(missiles.find(missiles.col('Missile'), durance.DIVIDE_MAKER)[missiles.col('SubMissile1')], durance.DIVIDE_WALL)
            wall = missiles.find(missiles.col('Missile'), durance.DIVIDE_WALL)
            self.assertEqual((wall[missiles.col('Range')], wall[missiles.col('EType')]), (str(durance.DIVIDE_FRAMES), 'fire'))
            self.assertEqual((wall[missiles.col('pSrvDmgFunc')], wall[missiles.col('Collision')]), ('3', '1'))

    def test_travincal_warden_is_a_lightning_commander(self):
        import travincal
        unlock, lvl = cfg.WARDEN_KIT_UNLOCK_TIER, str(cfg.WARDEN_KIT_BASE_LEVEL)
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            monsters, skills, missiles = [gen.Table(bank / (n + '.txt')) for n in ('monstats', 'skills', 'missiles')]
            row = monsters.find(monsters.col('Id'), 'rmap_travincal_boss')
            self.assertEqual((row[monsters.col('AI')], row[monsters.col('Code')]), ('HighPriest', 'HP'))
            wrath, wrath_chance, delay = travincal.TIERS[unlock]
            judgment = (travincal.JUDGMENT, 'S1', lvl)
            uses = {i: (row[monsters.col(f'Skill{i}')], row[monsters.col(f'Sk{i}mode')], row[monsters.col(f'Sk{i}lvl')])
                    for i in range(1, 9) if row[monsters.col(f'Skill{i}')]}
            self.assertEqual(uses, scripted('travincal', {
                7: ('rwarden_pose_s1', 'S1', '1'),
                travincal.WRATH_SLOT: (travincal.WRATH, 'S1', lvl) if wrath else judgment,
                travincal.JUDGMENT_SLOT: judgment,
                travincal.DEATH_SLOT: (boss_rooms.BOSS_DEATH_SKILL, 'DT', '1')}), row[0])
            self.assertEqual((row[monsters.col('aip3(H)')], row[monsters.col('aip4(H)')]), (warden_kits.paced(str(delay)), str(wrath_chance)))
            self.assertEqual(row[monsters.col('El1Type')], 'ltng')
            for minion in ('minion1', 'minion2'):
                escort = monsters.find(monsters.col('Id'), row[monsters.col(minion)])
                self.assertNotIn('ZakarumHeal', [escort[monsters.col(f'Skill{i}')] for i in range(1, 9)])
            judgment = skills.find(skills.col('skill'), travincal.JUDGMENT)
            self.assertEqual((judgment[skills.col('srvdofunc')], judgment[skills.col('srvmissilea')], judgment[skills.col('calc1')],
                              judgment[skills.col('charclass')]), ('26', travincal.JUDGMENT_BOLT, travincal.JUMPS, ''))
            self.assertEqual(missiles.find(missiles.col('Missile'), travincal.JUDGMENT_BOLT)[missiles.col('Skill')], travincal.JUDGMENT)
            wrath = skills.find(skills.col('skill'), travincal.WRATH)
            self.assertEqual((wrath[skills.col('srvdofunc')], wrath[skills.col('srvmissilea')]), ('80', travincal.WRATH_STRIKE))
            strike = missiles.find(missiles.col('Missile'), travincal.WRATH_STRIKE)
            self.assertEqual((strike[missiles.col('Skill')], strike[missiles.col('HitSubMissile1')], strike[missiles.col('Range')]),
                             (travincal.WRATH, travincal.WRATH_BOLT, str(travincal.WRATH_DELAY)))
            self.assertEqual(missiles.find(missiles.col('Missile'), travincal.WRATH_BOLT)[missiles.col('EType')], 'ltng')

    def test_sandswept_warden_is_a_claw_viper_on_the_vampire_ai(self):
        # A CorruptLancer Warden cast nothing live (tiers 1 and 5); the Vampire
        # AI is the one seen casting from a non-SC mode (Infernal).
        import sandswept
        unlock, lvl = cfg.WARDEN_KIT_UNLOCK_TIER, str(cfg.WARDEN_KIT_BASE_LEVEL)
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            monsters, skills, missiles = [gen.Table(bank / (n + '.txt')) for n in ('monstats', 'skills', 'missiles')]
            row = monsters.find(monsters.col('Id'), 'rmap_desert_boss')
            self.assertEqual((row[monsters.col('AI')], row[monsters.col('Code')]), ('Vampire', 'SD'))
            rush, use_skill = sandswept.TIERS[unlock]
            sandstorm = (sandswept.SANDSTORM, 'seq_rw_desert_cast', lvl)
            uses = {i: (row[monsters.col(f'Skill{i}')], row[monsters.col(f'Sk{i}mode')], row[monsters.col(f'Sk{i}lvl')])
                    for i in range(1, 9) if row[monsters.col(f'Skill{i}')]}
            self.assertEqual(uses, scripted('desert', {
                7: ('rwarden_pose_sq', 'seq_rw_desert', '1'),
                sandswept.SANDSTORM_SLOT: sandstorm, sandswept.REPEAT_SLOT: sandstorm,
                sandswept.SPARE_SLOT: (sandswept.FAN, 'seq_rw_desert_cast', lvl),
                sandswept.RUSH_SLOT: ('SerpentCharge', 'seq_serpentcharge', lvl) if rush else sandstorm,
                sandswept.DEATH_SLOT: (boss_rooms.BOSS_DEATH_SKILL, 'DT', '1')}), row[0])
            self.assertEqual(row[monsters.col('aip5(H)')], str(1 | (2 if rush else 0)))
            self.assertEqual(row[monsters.col('aip2(H)')], str(use_skill))
            self.assertEqual([row[monsters.col(c)] for c in ('aidel', 'aidel(N)', 'aidel(H)')], [str(round(sandswept.AI_DELAY / cfg.WARDEN_PACE))] * 3)
            self.assertEqual([t for t in range(1, len(cfg.TIERS) + 1) if sandswept.TIERS[t][0]], list(range(1, len(cfg.TIERS) + 1)))
            storm = skills.find(skills.col('skill'), sandswept.SANDSTORM)
            self.assertEqual((storm[skills.col('srvdofunc')], storm[skills.col('srvmissilea')], storm[skills.col('calc1')]),
                             ('118', sandswept.SANDSTORM_DEVIL, sandswept.DEVILS))
            self.assertEqual([storm[skills.col(c)] for c in ('anim', 'seqtrans', 'monanim', 'seqnum')], ['SQ', 'SQ', 'xx', ''])
            sequences = gen.Table(bank / 'monseq.txt')
            cast = [r for r in sequences.rows if r[0] == sandswept.CAST]
            self.assertEqual([r[1:5] for r in cast],
                             [['A1', str(t * 14 // 24), '', '2' if t == 13 else ''] for t in range(24)])
            devil = missiles.find(missiles.col('Missile'), sandswept.SANDSTORM_DEVIL)
            self.assertEqual((devil[missiles.col('Skill')], devil[missiles.col('Vel')]), (sandswept.SANDSTORM, str(sandswept.DEVIL_SPEED)))
            fan = dict(zip(skills.header, skills.find(skills.col('skill'), sandswept.FAN)))
            self.assertEqual([fan[c] for c in ('srvdofunc', 'srvmissilea', 'calc1', 'anim', 'monanim', 'charclass', 'EType', 'EMin')],
                             ['8', sandswept.FAN_SPEAR, sandswept.SPEARS, 'SQ', 'xx', '', '', ''])
            self.assertEqual([fan[c] for c in ('MinDam', 'MaxDam', 'HitShift')], [storm[skills.col(c)] for c in ('MinDam', 'MaxDam', 'HitShift')])
            spear = dict(zip(missiles.header, missiles.find(missiles.col('Missile'), sandswept.FAN_SPEAR)))
            self.assertEqual((spear['Skill'], spear['SrcDamage'], spear['Vel']), (sandswept.FAN, '', str(sandswept.SPEAR_SPEED)))

    def test_worldstone_warden_is_a_hell_bovine_on_the_pinhead_ai(self):
        import worldstone
        unlock, lvl = cfg.WARDEN_KIT_UNLOCK_TIER, str(cfg.WARDEN_KIT_BASE_LEVEL)
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            monsters, skills, missiles = [gen.Table(bank / (n + '.txt')) for n in ('monstats', 'skills', 'missiles')]
            row = monsters.find(monsters.col('Id'), 'rmap_worldstone_boss')
            self.assertEqual((row[monsters.col('AI')], row[monsters.col('Code')]), ('PinHead', 'EC'))
            wave, slam_chance, wave_chance = worldstone.TIERS[unlock]
            slam = (worldstone.SLAM, 'A2', lvl)
            uses = {i: (row[monsters.col(f'Skill{i}')], row[monsters.col(f'Sk{i}mode')], row[monsters.col(f'Sk{i}lvl')])
                    for i in range(1, 9) if row[monsters.col(f'Skill{i}')]}
            self.assertEqual(uses, scripted('worldstone', {
                7: ('rwarden_pose_sq', 'seq_rw_worldstone', '1'),
                worldstone.SLAM_SLOT: slam,
                worldstone.WAVE_SLOT: (worldstone.WAVE, 'A1', lvl) if wave else slam,
                worldstone.DEATH_SLOT: (boss_rooms.BOSS_DEATH_SKILL, 'DT', '1')}), row[0])
            self.assertEqual((row[monsters.col('aip5(H)')], row[monsters.col('aip6(H)')]), (str(slam_chance), str(wave_chance)))
            self.assertNotEqual(row[monsters.col('El1Type')], 'stun')
            self.assertEqual([t for t in range(1, len(cfg.TIERS) + 1) if worldstone.TIERS[t][0]], list(range(1, len(cfg.TIERS) + 1)))
            slam = skills.find(skills.col('skill'), worldstone.SLAM)
            self.assertEqual((slam[skills.col('srvdofunc')], slam[skills.col('MinDam')]), ('134', str(worldstone.SLAM_DAMAGE['min'])))
            wave = skills.find(skills.col('skill'), worldstone.WAVE)
            self.assertEqual((wave[skills.col('srvdofunc')], wave[skills.col('srvmissilea')], wave[skills.col('calc1')]),
                             ('8', worldstone.WAVE_MISSILE, worldstone.WAVES))
            missile = missiles.find(missiles.col('Missile'), worldstone.WAVE_MISSILE)
            self.assertEqual((missile[missiles.col('Skill')], missile[missiles.col('Vel')]), (worldstone.WAVE, str(worldstone.WAVE_SPEED)))

    def test_dunes_warden_is_a_lightning_scarab_on_the_vampire_ai(self):
        import dunes
        unlock, lvl = cfg.WARDEN_KIT_UNLOCK_TIER, str(cfg.WARDEN_KIT_BASE_LEVEL)
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            monsters, skills, missiles = [gen.Table(bank / (n + '.txt')) for n in ('monstats', 'skills', 'missiles')]
            row = monsters.find(monsters.col('Id'), 'rmap_dunes_boss')
            self.assertEqual((row[monsters.col('AI')], row[monsters.col('Code')]), ('Vampire', 'SC'))
            spells, use_skill = dunes.TIERS[unlock]
            uses = {i: (row[monsters.col(f'Skill{i}')], row[monsters.col(f'Sk{i}mode')], row[monsters.col(f'Sk{i}lvl')])
                    for i in range(1, 9) if row[monsters.col(f'Skill{i}')]}
            expected = {slot: (dunes.SUNFALL, 'A2', lvl) for slot in (*dunes.SLOTS.values(), dunes.REPEAT_SLOT)}
            expected.update({dunes.SLOTS[s]: (s, 'A2', lvl) for s in spells})
            expected[7] = ('rwarden_pose_sq', 'seq_rw_dunes', '1')
            expected[dunes.DEATH_SLOT] = (boss_rooms.BOSS_DEATH_SKILL, 'DT', '1')
            self.assertEqual(uses, scripted('dunes', expected), row[0])
            self.assertEqual(row[monsters.col('aip5(H)')], str(sum(dunes.FLAGS[dunes.SLOTS[s]] for s in spells)))
            self.assertEqual(row[monsters.col('aip2(H)')], str(use_skill))
            ball = missiles.find(missiles.col('Missile'), dunes.SUNFALL_BALL)
            self.assertEqual(ball[missiles.col('HitSubMissile1')], dunes.SUNFALL_BOLT)
            for missile, skill in ((dunes.SUNFALL_BOLT, dunes.SUNFALL), (dunes.SPRAY_BOLT, dunes.SPRAY), (dunes.PULSE_RING, dunes.PULSE)):
                self.assertEqual(missiles.find(missiles.col('Missile'), missile)[missiles.col('Skill')], skill)
            for skill in (dunes.SUNFALL, dunes.SPRAY, dunes.PULSE):
                self.assertEqual(skills.find(skills.col('skill'), skill)[skills.col('EType')], 'ltng')

    def test_highlands_warden_is_a_corrupt_archer_with_volleys(self):
        import highlands
        unlock, lvl = cfg.WARDEN_KIT_UNLOCK_TIER, str(cfg.WARDEN_KIT_BASE_LEVEL)
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            monsters, skills, missiles = [gen.Table(bank / (n + '.txt')) for n in ('monstats', 'skills', 'missiles')]
            row = monsters.find(monsters.col('Id'), 'rmap_highlands_boss')
            self.assertEqual((row[monsters.col('AI')], row[monsters.col('Code')]), ('CorruptArcher', 'CR'))
            rain, immolation_chance, rain_chance = highlands.TIERS[unlock]
            volley = (highlands.VOLLEY, 'A1', lvl)
            uses = {i: (row[monsters.col(f'Skill{i}')], row[monsters.col(f'Sk{i}mode')], row[monsters.col(f'Sk{i}lvl')])
                    for i in range(1, 9) if row[monsters.col(f'Skill{i}')]}
            self.assertEqual(uses, scripted('highlands', {
                7: ('rwarden_pose_sq', 'seq_rw_highlands', '1'),
                highlands.VOLLEY_SLOT: volley,
                highlands.IMMOLATION_SLOT: (highlands.IMMOLATION, 'A1', lvl),
                highlands.RAIN_SLOT: (highlands.RAIN, 'A1', lvl) if rain else volley,
                highlands.DEATH_SLOT: (boss_rooms.BOSS_DEATH_SKILL, 'DT', '1')}), row[0])
            self.assertEqual((row[monsters.col('aip6(H)')], row[monsters.col('aip7(H)')]),
                             (str(immolation_chance), str(rain_chance)))
            self.assertEqual(rain_chance > 0, rain)
            self.assertNotEqual(row[monsters.col('El1Type')], 'stun')
            for minion in ('minion1', 'minion2'):
                escort = monsters.find(monsters.col('Id'), row[monsters.col(minion)])
                self.assertNotEqual(escort[monsters.col('AI')], 'CorruptArcher')
            skill = lambda name: skills.find(skills.col('skill'), name)
            missile = lambda name: missiles.find(missiles.col('Missile'), name)
            row = skill(highlands.VOLLEY)
            self.assertEqual((row[skills.col('srvdofunc')], row[skills.col('srvmissilea')], row[skills.col('EType')],
                              row[skills.col('calc1')]), ('8', highlands.VOLLEY_ARROW, 'fire', highlands.VOLLEY_ARROWS))
            self.assertEqual(missile(highlands.VOLLEY_ARROW)[missiles.col('Skill')], highlands.VOLLEY)
            row = skill(highlands.IMMOLATION)
            self.assertEqual((row[skills.col('srvstfunc')], row[skills.col('srvmissile')], row[skills.col('EType')],
                              row[skills.col('EDmgSymPerCalc')], row[skills.col('charclass')]),
                             ('4', highlands.IMMOLATION_ARROW, 'fire', '', ''))
            arrow, center = missile(highlands.IMMOLATION_ARROW), missile(highlands.IMMOLATION_CENTER)
            self.assertEqual((arrow[missiles.col('Skill')], arrow[missiles.col('HitSubMissile1')]),
                             (highlands.IMMOLATION, highlands.IMMOLATION_CENTER))
            self.assertEqual((center[missiles.col('Skill')], center[missiles.col('HitSubMissile1')]),
                             (highlands.IMMOLATION, highlands.IMMOLATION_FIRE))
            row = skill(highlands.RAIN)
            self.assertEqual((row[skills.col('srvdofunc')], row[skills.col('aurastate')], row[skills.col('srvmissilea')],
                              row[skills.col('auralencalc')], row[skills.col('Param1')]),
                             ('124', 'armageddon', highlands.RAIN_CONTROL, 'par1', str(highlands.RAIN_FRAMES)))
            self.assertEqual((row[skills.col('DmgSymPerCalc')], row[skills.col('EDmgSymPerCalc')], row[skills.col('EType')]),
                             ('', '', 'fire'))
            control = missile(highlands.RAIN_CONTROL)
            self.assertEqual((control[missiles.col('Skill')], control[missiles.col('HitSubMissile1')]),
                             (highlands.RAIN, highlands.RAIN_FIRE))
            for burn in (highlands.IMMOLATION_FIRE, highlands.RAIN_FIRE):
                self.assertEqual(missile(burn)[missiles.col('EDmgSymPerCalc')], '', burn)

    def test_steppes_warden_is_an_abyss_knight_on_the_vampire_ai(self):
        import steppes
        unlock, lvl = cfg.WARDEN_KIT_UNLOCK_TIER, str(cfg.WARDEN_KIT_BASE_LEVEL)
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            monsters, skills, missiles = [gen.Table(bank / (n + '.txt')) for n in ('monstats', 'skills', 'missiles')]
            row = monsters.find(monsters.col('Id'), 'rmap_steppes_boss')
            self.assertEqual((row[monsters.col('AI')], row[monsters.col('Code')]), ('Vampire', 'UM'))
            curse, use_skill = steppes.TIERS[unlock]
            skull = (steppes.SKULL, 'S1', lvl)
            uses = {i: (row[monsters.col(f'Skill{i}')], row[monsters.col(f'Sk{i}mode')], row[monsters.col(f'Sk{i}lvl')])
                    for i in range(1, 9) if row[monsters.col(f'Skill{i}')]}
            self.assertEqual(uses, scripted('steppes', {
                7: ('rwarden_pose_s1', 'S1', '1'),
                steppes.SKULL_SLOT: skull, steppes.SPIRIT_SLOT: (steppes.SPIRIT, 'S1', lvl),
                steppes.CURSE_SLOT: (steppes.CURSE, 'S1', str(min(cfg.WARDEN_KIT_BASE_LEVEL, steppes.CURSE_MAX_LEVEL))) if curse else skull,
                steppes.REPEAT_SLOT: skull,
                steppes.DEATH_SLOT: (boss_rooms.BOSS_DEATH_SKILL, 'DT', '1')}), row[0])
            self.assertEqual((row[monsters.col('aip2(H)')], row[monsters.col('aip5(H)')]),
                             (str(use_skill), str(3 | (4 if curse else 0))))
            self.assertNotEqual(row[monsters.col('Code')], 'DM')
            self.assertEqual([t for t in range(1, len(cfg.TIERS) + 1) if steppes.TIERS[t][0]], list(range(3, len(cfg.TIERS) + 1)))
            skull = skills.find(skills.col('skill'), steppes.SKULL)
            self.assertEqual((skull[skills.col('srvdofunc')], skull[skills.col('srvmissilea')]), ('148', steppes.SKULL_MISSILE))
            spirit = missiles.find(missiles.col('Missile'), steppes.SPIRIT_MISSILE)
            self.assertEqual((spirit[missiles.col('EType')], spirit[missiles.col('Vel')]), ('fire', str(steppes.SPIRIT_SPEED)))
            self.assertEqual(missiles.find(missiles.col('Missile'), steppes.SKULL_MISSILE)[missiles.col('EType')], 'fire')
            curse = skills.find(skills.col('skill'), steppes.CURSE)
            self.assertEqual((curse[skills.col('srvdofunc')], curse[skills.col('charclass')], curse[skills.col('monanim')]),
                             ('30', '', 'xx'))

    def test_kit_missiles_never_hit_their_own_side(self):
        # CollideFriend = 1 lets a missile hit the caster and its allies (D2R
        # data guide); the stock catapult charged bolts set it. A ring that buffs
        # allies, like Shout's, needs it.
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            missiles = gen.Table(bank / 'missiles.txt')
            for row in missiles.rows:
                if row[missiles.col('Missile')].startswith(('rmap_', mobs.TAG)):
                    buffs = row[missiles.col('pSrvHitFunc')] == mob_checks.BUFFS
                    self.assertIn(row[missiles.col('CollideFriend')], ('1',) if buffs else ('', '0'), row[missiles.col('Missile')])

    def test_warden_haste_is_a_self_aura_on_monster_speed_stats(self):
        skills = gen.Table(gen.EXCEL / 'skills.txt')
        haste = skills.find(skills.col('skill'), cfg.WARDEN_HASTE_SKILL)
        self.assertEqual({(haste[skills.col(f'aurastat{i}')], haste[skills.col(f'aurastatcalc{i}')]) for i in (1, 2)},
                         {('attackrate', str(cfg.WARDEN_HASTE_PERCENT)), ('other_animrate', str(cfg.WARDEN_HASTE_PERCENT))})
        self.assertEqual(haste[skills.col('aurarangecalc')], '1')
        self.assertEqual(haste[skills.col('charclass')], '')
        # Appended after the plugin-visible aura skills, so their IDs never move.
        clones = [int(skills.find(skills.col('skill'), c)[skills.col('*Id')]) for c in cfg.MONSTER_AURA_CLONES.values()]
        self.assertGreater(int(haste[skills.col('*Id')]), max(clones))

    def test_generated_missiles_have_hd_bindings(self):
        # D2R draws a missile only through hd/missiles/missiles.json.
        bindings = json.loads((gen.REPO / 'data/hd/missiles/missiles.json').read_text(encoding='utf-8-sig'))
        missiles = gen.Table(gen.EXCEL / 'missiles.txt')
        generated = [r[missiles.col('Missile')] for r in missiles.rows if r[missiles.col('Missile')].startswith(('rmap_', mobs.TAG))]
        self.assertTrue(generated)
        for name in generated:
            self.assertIn(name, bindings)

    def test_runtime_monster_ids_use_compiled_order_not_text_line_numbers(self):
        header = gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        # Expansion is a TXT section marker, not a native monster record.
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            table = gen.Table(bank / 'monstats.txt')
            names = [row[0] for row in table.rows if row[0].lower() != 'expansion']
            self.assertEqual(len(table.rows) - len(names), 1)
            count = int(re.search(r'TreasureMonsterTableCount = (\d+)', header)[1])
            # Counted before the custom monsters, which follow every other row.
            self.assertEqual(count, sum(not n.startswith(mobs.TAG) for n in names))
            wardens = list(map(int, re.search(r'ThemeWardenMonsterIds\[[^\]]*\] = \{([^}]+)', header)[1].split(',')))
            self.assertEqual([names[i] for i in wardens], [f"rmap_{p['theme']['key']}_boss" for p in self.plans])
            ids = list(map(int, re.search(r'TreasureMonsterIds\[[^\]]*\] = \{([^}]+)', header)[1].split(',')))
            self.assertEqual([names[i] for i in ids],
                             [f"rmap_treasure_{s['key']}" for s in cfg.TREASURE_MONSTERS])
            body = header.split('PopulationProfiles[ThemeCount][PopulationVariantCount][PopulationSlotCapacity] = {', 1)[1].split('};', 1)[0]
            groups = re.findall(r'\{ ([\d, ]+) \}', body)
            expected = []
            for plan in self.plans:
                for population in range(len(cfg.EXPANSION_POPULATIONS)):
                    expected.append([profile_row_name(plan, population, slot)
                        for slot in range(len(mobs.population_names(plan['theme']['key'])))])
            self.assertEqual([[names[int(i)] for i in group.split(',')] for group in groups], expected)

    def test_treasure_monsters_are_isolated_single_carriers(self):
        models = json.loads((gen.REPO / 'data/hd/character/monsters.json').read_text())
        names = {e['Key']: e['enUS'] for e in gen.load_strings('monsters.json')}
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            monsters, stats2, levels = [gen.Table(bank / (n + '.txt'))
                                        for n in ('monstats', 'monstats2', 'levels')]
            carriers = [r for r in monsters.rows if r[monsters.col('Id')].startswith('rmap_treasure_')]
            self.assertEqual(len(carriers), len(cfg.TREASURE_MONSTERS))
            for spec in cfg.TREASURE_MONSTERS:
                name = f"rmap_treasure_{spec['key']}"
                row = monsters.find(monsters.col('Id'), name)
                marker = stats2.find(stats2.col('Id'), name)
                self.assertEqual(models[name], models[spec['source']])
                self.assertEqual(names[row[monsters.col('NameStr')]], spec['name'])
                for field in ('spawn', 'minion1', 'minion2', 'SplEndDeath', 'MonProp'):
                    self.assertFalse(row[monsters.col(field)])
                for i in range(1, 9):
                    self.assertFalse(row[monsters.col(f'Skill{i}')])
                for field in ('MinGrp', 'MaxGrp', 'CannotHerald', 'CannotDesecrate'):
                    self.assertEqual(row[monsters.col(field)], '1')
                for field in ('Rarity', 'DamageRegen', 'deathDmg'):
                    self.assertEqual(row[monsters.col(field)], '0')
                for field in ('corpseSel', 'revive'):
                    self.assertEqual(marker[stats2.col(field)], '0')
                self.assertEqual(marker[stats2.col('automapCel')], '')
                for diff in ('', '(N)', '(H)'):
                    self.assertEqual(int(row[monsters.col('Level' + diff)]), cfg.MAP_AREA_LEVEL)
                    for res in ('Dm', 'Ma', 'Fi', 'Li', 'Co', 'Po'):
                        self.assertLessEqual(int(row[monsters.col('Res' + res + diff)]), 75)
                for field in monsters.header:
                    if field.startswith('TreasureClass'):
                        self.assertEqual(row[monsters.col(field)], 'RMap Treasure ' + spec['key'])
                self.assertFalse(any(name in level for level in levels.rows))
                self.assertFalse(any(r[monsters.col(field)] == name for r in monsters.rows
                                     for field in ('spawn', 'minion1', 'minion2')))

    def test_treasure_payout_is_six_direct_items_with_no_sustain(self):
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            table = gen.Table(bank / 'treasureclassex.txt')
            for spec in cfg.TREASURE_MONSTERS:
                row = table.find(table.col('Treasure Class'), 'RMap Treasure ' + spec['key'])
                self.assertEqual(int(row[table.col('Picks')]), -6)
                self.assertEqual(row[table.col('NoDrop')], '0')
                self.assertEqual(row[table.col('Item1')], spec['item'])
                self.assertEqual(row[table.col('Prob1')], '6')
                self.assertEqual(row[table.col('Rare')], str(spec['rare']))
                for field in ('group', 'level', 'Unique', 'Set'):
                    self.assertFalse(row[table.col(field)])
                for i in range(2, 11):
                    self.assertFalse(row[table.col(f'Item{i}')])
                self.assertFalse(any(row[table.col('Treasure Class')] == other[table.col(f'Item{i}')]
                                     for other in table.rows for i in range(1, 11)))

    def test_orb_thief_rolls_tiered_pool_in_both_banks(self):
        spec = next(s for s in cfg.TREASURE_MONSTERS if s['key'] == 'orb')
        weights = dict(spec['pool'])
        common = [weights[n] for n in ('Corruption Orb', 'Infusion Orb', 'Socket Orb')]
        rare = [weights[n] for n in ('Assemblage Orb', 'Conversion Orb')]
        very_rare = [weights[n] for n in ('Shadow Orb', 'Renewal Orb')]
        self.assertGreater(min(common), max(rare))
        self.assertGreater(min(rare), max(very_rare))
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            table = gen.Table(bank / 'treasureclassex.txt')
            names = [row[table.col('Treasure Class')] for row in table.rows]
            pool = table.find(table.col('Treasure Class'), spec['item'])
            self.assertEqual(pool[table.col('Picks')], '1')
            self.assertEqual(pool[table.col('NoDrop')], '0')
            self.assertEqual([(pool[table.col(f'Item{i}')], int(pool[table.col(f'Prob{i}')]))
                              for i in range(1, len(spec['pool']) + 1)], spec['pool'])
            # Nested classes only resolve if their rows were parsed earlier.
            self.assertLess(names.index(spec['item']), names.index('RMap Treasure orb'))
            for orb in weights:
                self.assertLess(names.index(orb), names.index(spec['item']))

    def test_map_quality_matches_rare_capable_misc_items(self):
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            types = gen.Table(bank / 'itemtypes.txt')
            maps = types.find(types.col('Code'), gen.MAP_ITEM_TYPE)
            self.assertEqual(maps[types.col('Normal')], '0')
            self.assertEqual(maps[types.col('Magic')], '1')
            for reference in ('ring', 'amul'):
                working = types.find(types.col('Code'), reference)
                for field in ('Magic', 'Rare', 'Normal'):
                    self.assertEqual(maps[types.col(field)], working[types.col(field)])
            self.assertEqual(maps[types.col('Rare')], '1')
            self.assertEqual(maps[types.col('VarInvGfx')], '0')
            for slot in range(1, 7):
                self.assertFalse(maps[types.col(f'InvGfx{slot}')])
            currency = types.find(types.col('Code'), gen.MAP_CURRENCY_TYPE)
            self.assertEqual(currency[types.col('Normal')], '1')
            self.assertEqual(currency[types.col('Rare')], '0')
            misc = gen.Table(bank / 'misc.txt')
            for p in self.item_plans:
                item = misc.find(misc.col('code'), p['item_code'])
                self.assertFalse(item[misc.col('auto prefix')])

    def test_every_map_has_valid_tier_sprites_and_ground_binding(self):
        entries = json.loads((gen.REPO / 'data/hd/items/items.json').read_text())
        lookup = {code: value for entry in entries for code, value in entry.items()}
        for p in self.item_plans:
            asset = f"map/map_t{p['tier']}"
            for code in cfg.plan_item_codes(p):
                self.assertEqual(lookup[code]['asset'], asset)
            ground = gen.REPO / f'data/hd/items/misc/{asset}.json'
            self.assertTrue(json.loads(ground.read_text())['dependencies']['models'])
            for size, suffix in ((98, ''), (49, '.lowend')):
                sprite = gen.REPO / f'data/hd/global/ui/items/misc/{asset}{suffix}.sprite'
                data = sprite.read_bytes()
                self.assertEqual(struct.unpack('<4sHH8I', data[:40]),
                                 (b'SpA1', 31, size, size, size, 0, 1, 0, 0, size*size*4, 4))
                self.assertEqual(len(data), 40+size*size*4)
                alpha = data[43::4]
                self.assertEqual((min(alpha), max(alpha)), (0, 255))

    def test_currency_has_dedicated_hd_sprite_and_ground_binding(self):
        entries = json.loads((gen.REPO / 'data/hd/items/items.json').read_text())
        lookup = {code: value for entry in entries for code, value in entry.items()}
        itemtypes = gen.Table(gen.EXCEL / 'itemtypes.txt')
        currency = itemtypes.find(itemtypes.col('Code'), 'mcur')
        variants = int(currency[itemtypes.col('VarInvGfx')])
        self.assertEqual(variants, 3)
        for cur in cfg.CURRENCY:
            asset = cur['asset']
            self.assertEqual(lookup[cur['code']]['asset'], asset)
            ground = gen.REPO / f'data/hd/items/misc/{asset}.json'
            definition = json.loads(ground.read_text())
            self.assertTrue(definition['dependencies']['models'])
            # Runtime requests numbered variants 1..VarInvGfx. Keep the
            # unnumbered fallback and make every variant visually identical.
            for variant in ('', *(str(i) for i in range(1, variants + 1))):
                for size, suffix in ((98, ''), (49, '.lowend')):
                    sprite = gen.REPO / f'data/hd/global/ui/items/misc/{asset}{variant}{suffix}.sprite'
                    data = sprite.read_bytes()
                    fallback = gen.REPO / f'data/hd/global/ui/items/misc/{asset}{suffix}.sprite'
                    self.assertEqual(data, fallback.read_bytes())
                    # The trailing size/stride words are optional; both forms load.
                    self.assertEqual(struct.unpack('<4sHH6I', data[:32]),
                                     (b'SpA1', 31, size, size, size, 0, 1, 0, 0))
                    self.assertEqual(len(data), 40+size*size*4)
                    # Supplied art can peak just short of full opacity.
                    alpha = data[43::4]
                    self.assertEqual(min(alpha), 0)
                    self.assertGreaterEqual(max(alpha), 250)

    def test_relics_and_hoarder_have_valid_tables_sprites_and_header_exports(self):
        entries = json.loads((gen.REPO / 'data/hd/items/items.json').read_text())
        lookup = {code: value for entry in entries for code, value in entry.items()}
        itemtypes = gen.Table(gen.EXCEL / 'itemtypes.txt')
        mrel = itemtypes.find(itemtypes.col('Code'), 'mrel')
        self.assertEqual(mrel[itemtypes.col('Equiv1')], 'mcur')
        self.assertEqual(mrel[itemtypes.col('VarInvGfx')], '0')
        misc = gen.Table(gen.EXCEL / 'misc.txt')
        self.assertEqual(len(cfg.RELICS), 7)
        for rel in cfg.RELICS:
            row = misc.find(misc.col('code'), rel['code'])
            self.assertEqual(row[misc.col('type')], 'mrel')
            self.assertEqual(row[misc.col('AdvancedStashStackable')], '1')
            self.assertEqual(row[misc.col('spelldescstr')], cfg.RELIC_DESC_KEY)
            asset = rel['asset']
            self.assertEqual(lookup[rel['code']]['asset'], asset)
            ground = gen.REPO / f'data/hd/items/misc/{asset}.json'
            self.assertTrue(json.loads(ground.read_text())['dependencies']['models'])
            for size, suffix in ((98, ''), (49, '.lowend')):
                sprite = gen.REPO / f'data/hd/global/ui/items/misc/{asset}{suffix}.sprite'
                data = sprite.read_bytes()
                self.assertEqual(struct.unpack('<4sHH6I', data[:32]),
                                 (b'SpA1', 31, size, size, size, 0, 1, 0, 0))
                self.assertEqual(len(data), 40 + size * size * 4)
                alpha = data[43::4]
                self.assertEqual(min(alpha), 0)
                self.assertGreaterEqual(max(alpha), 250)
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            tcs = gen.Table(bank / 'treasureclassex.txt')
            for spec in cfg.TIERS:
                tier = spec['tier']
                tc = tcs.find(tcs.col('Treasure Class'), f'RMap T{tier} Relics')
                expected = [r['code'] for r in cfg.RELICS if tier >= r['min_tier']]
                actual = [tc[tcs.col(f'Item{i}')] for i in range(1, len(expected) + 1)]
                self.assertEqual(actual, expected)
                self.assertEqual(tc[tcs.col('noAlwaysSpawn')], '1')
        header = gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        hoarder_id = int(re.search(r'EventHoarderId = (\d+);', header)[1])
        native_mons = gen.monster_indices(self.monsters)
        self.assertEqual(native_mons['rmap_event_hoarder'], hoarder_id)
        mrow = self.monsters.find(self.monsters.col('Id'), 'rmap_event_hoarder')
        self.assertEqual(mrow[self.monsters.col('TreasureClass(H)')], '')
        self.assertEqual(int(re.search(r'RelicCount = (\d+);', header)[1]), len(cfg.RELICS))

    def test_native_rare_quality_pool_does_not_grant_carried_stats(self):
        for kind in ('prefix', 'suffix'):
            table = gen.Table(gen.EXCEL / f'magic{kind}.txt')
            row = table.find(table.col('name'), f'{cfg.AFFIX_TAG}_quality_{kind}')
            for field in ('spawnable', 'rare', 'frequency'):
                self.assertEqual(row[table.col(field)], '1')
            self.assertEqual(row[table.col('itype1')], 'mapi')
            for slot in range(1, 4):
                self.assertFalse(row[table.col(f'mod{slot}code')])

    def test_every_generated_monster_has_its_source_hd_model(self):
        models = json.loads((gen.REPO / 'data/hd/character/monsters.json').read_text(encoding='utf-8-sig'))
        for row in self.monsters.rows:
            name = row[self.monsters.col('Id')]
            if name.startswith(('rmap_', mobs.TAG)):
                self.assertIn(name, models)
                self.assertTrue(models[name])
        for p in self.plans:
            key = p['theme']['key']
            sources = cfg.MAP_MONSTERS[key]
            for i, source in enumerate(sources):
                self.assertEqual(models[f"rmap_{key}_{i}"], models[source])
            warden = models[f"rmap_{key}_boss"]
            self.assertEqual(warden, 'warden_' + key)
            folder = gen.REPO / 'data/hd/character/enemy' / warden
            self.assertTrue(folder.with_suffix('.json').is_file())
            self.assertTrue((folder / (warden + '_state_machine.json')).is_file())
        self.assertEqual(models['rmap_desert_0'], models['clawviper5'])

    @classmethod
    def setUpClass(cls):
        cls.plans = gen.theme_plans()
        cls.item_plans = gen.item_plans()
        cls.levels = gen.Table(gen.EXCEL / "levels.txt")
        cls.monsters = gen.Table(gen.EXCEL / "monstats.txt")
        cls.props = gen.Table(gen.EXCEL / "monprop.txt")
        cls.uniques = gen.Table(gen.EXCEL / "superuniques.txt")

    def test_map_level_flags_override_campaign_templates(self):
        from unittest.mock import patch
        templates = gen.Table(gen.EXCEL / 'levels.txt')
        source_ids = {str(p['theme'][key]) for p in self.plans
                      for key in ('body_template', 'arena_template')}
        for row in templates.rows:
            if row[templates.col('Id')] in source_ids:
                row[templates.col('Teleport')] = '2'
                row[templates.col('MonWndr')] = '1'
        with patch.object(gen, 'Table', return_value=templates):
            generated = gen.gen_levels(self.plans)
        for p in self.plans:
            for role in ('body_id', 'boss_id'):
                row = generated.find(generated.col('Id'), str(p[role]))
                self.assertEqual(row[generated.col('Teleport')], '1', row[0])
                self.assertEqual(row[generated.col('MonWndr')], '0', row[0])
        # Only map copies receive the override; borrowed campaign rows stay intact.
        for lid in source_ids:
            row = generated.find(generated.col('Id'), lid)
            self.assertEqual(row[generated.col('Teleport')], '2', lid)
            self.assertEqual(row[generated.col('MonWndr')], '1', lid)

    def test_map_level_flags_in_both_generated_banks(self):
        active_ids = {str(p[key]) for p in self.plans for key in ('body_id', 'boss_id')}
        reserved_ids = {str(i) for i in range(cfg.RESERVED_LEVEL_FIRST, cfg.RESERVED_LEVEL_FIRST + cfg.RESERVED_LEVEL_COUNT)}
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            levels = gen.Table(bank / 'levels.txt')
            maps = [row for row in levels.rows
                    if row[levels.col('Name')].startswith(cfg.ROW_TAG)]
            self.assertEqual({row[levels.col('Id')] for row in maps}, active_ids | reserved_ids)
            for row in maps:
                if row[levels.col('Id')] in active_ids:
                    self.assertEqual(row[levels.col('Teleport')], '1', f'{bank}: {row[0]}')
                    self.assertEqual(row[levels.col('MonWndr')], '0', f'{bank}: {row[0]}')
                else:
                    self.assertEqual(row[levels.col('DrlgType')], '0', f'{bank}: {row[0]}')
                    self.assertEqual(row[levels.col('LevelName')], 'RMapReserved', f'{bank}: {row[0]}')
                    self.assertIn(row[levels.col('NumMon')], ('', '0'), f'{bank}: {row[0]}')
            # Azmodan, Cydaea, and Season 2 Pinnacle Arenas stay pinned at 286..291, and T7-T11 band is gone.
            self.assertEqual(levels.find(levels.col('Id'), '286')[0], 'Azmodan Core of Arreat')
            self.assertEqual(levels.find(levels.col('Id'), '287')[0], 'Cydaea Silken Sanctum')
            self.assertEqual(max(int(r[levels.col('Id')]) for r in levels.rows if r[levels.col('Id')].isdigit()), 291)

    def test_static_level_names_omit_hardcoded_tier(self):
        names = {e['Key']: e['enUS'] for e in gen.load_strings('levels.json')}
        self.assertEqual(names['RMapReserved'], 'Reserved')
        for p in self.plans:
            self.assertEqual(names[p['body_key']], f"{p['theme']['name']} Map")
            self.assertEqual(names[p['boss_key']], f"{p['theme']['name']} Sanctum")
            self.assertNotIn('Tier', names[p['body_key']])
            self.assertNotIn('Tier', names[p['boss_key']])

    def test_area_levels_cover_bodies_bosses_and_all_monster_variants(self):
        expected = str(cfg.MAP_AREA_LEVEL)
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            levels, monsters = gen.Table(bank / 'levels.txt'), gen.Table(bank / 'monstats.txt')
            for p in self.plans:
                for lid in (p['body_id'], p['boss_id']):
                    row = levels.find(levels.col('Id'), str(lid))
                    for col in ('MonLvl', 'MonLvl(N)', 'MonLvl(H)',
                                'MonLvlEx', 'MonLvlEx(N)', 'MonLvlEx(H)'):
                        self.assertEqual(row[levels.col(col)], expected)
                population = [row for row in monsters.rows
                              if row[0].startswith(f"rmap_{p['theme']['key']}_")]
                self.assertTrue(population)
                for row in population:
                    for diff in ('', '(N)', '(H)'):
                        self.assertEqual(row[monsters.col('Level' + diff)], expected, row[0])
            for row in monsters.rows:
                if row[0].startswith('rmap_treasure_'):
                    for diff in ('', '(N)', '(H)'):
                        self.assertEqual(row[monsters.col('Level' + diff)], expected)

    def test_every_map_level_owns_its_act_5_rectangle(self):
        # Overlapping levels let a T1 arena's Warden show up in the T5 arena.
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            levels = gen.Table(bank / 'levels.txt')
            gen.check_world_layout(levels)
            for p in self.plans:
                for lid, arena in ((p['body_id'], False), (p['boss_id'], True)):
                    row = levels.find(levels.col('Id'), str(lid))
                    ox, oy = int(row[levels.col('OffsetX')]), int(row[levels.col('OffsetY')])
                    self.assertEqual((ox, oy), gen.world_offset(p, arena))
                    self.assertTrue(4300 <= oy <= 4700, f'{row[0]} OffsetY={oy}')

    def test_maps_have_independent_combat_population_and_persistent_kills(self):
        for p in self.plans:
            level = self.levels.find(self.levels.col("Id"), str(p["body_id"]))
            self.assertEqual(level[self.levels.col("SaveMonsters")], "1")
            self.assertEqual(int(level[self.levels.col("MonLvlEx(H)")]), cfg.MAP_AREA_LEVEL)
            creature = mobs.creature_of(p['theme']['key'])
            for i in range(1, int(level[self.levels.col("NumMon")]) + 1):
                name = level[self.levels.col(f"nmon{i}")]
                self.assertTrue(name.startswith(f"rmap_{p['theme']['key']}_") or creature and name == creature.id)
                mon = self.monsters.find(self.monsters.col("Id"), name)
                self.assertEqual(mon[self.monsters.col("MonProp")], "")
                self.assertEqual(mon[self.monsters.col("TreasureClass(H)")], "RMap T1 Normal")
                self.assertTrue(any(int(mon[self.monsters.col(r + '(H)')] or 0) < 100
                                    for r in ('ResDm', 'ResMa', 'ResFi', 'ResLi', 'ResCo', 'ResPo')))

    def test_only_late_hell_population_gets_entry_wrappers(self):
        found = set()
        for row in self.levels.rows:
            for name, value in zip(self.levels.header, row):
                if value.startswith('rmap_e_'):
                    found.add(row[self.levels.col('Id')])
                    self.assertTrue(name.startswith(('nmon', 'umon')))
        self.assertEqual(found, {'118', '119', '128', '129', '130', '131'})
        for row in self.monsters.rows:
            if row[0].startswith('rmap_e_'):
                for col in ('TreasureClass', 'TreasureClass(N)'):
                    self.assertFalse(row[self.monsters.col(col)].startswith('RMap'))

    def test_map_drop_flags_protect_rolls_and_raw_items_after_regeneration(self):
        import endgame
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            path = bank / 'treasureclassex.txt'
            table = gen.Table(path)
            entry = table.find(table.col('Treasure Class'), 'RMap Entry')
            for field, value in {'noAlwaysSpawn': '1', 'Picks': '1', 'NoDrop': '249',
                                 'Item1': 'RMap Tier 1', 'Prob1': '1'}.items():
                self.assertEqual(entry[table.col(field)], value, f'{bank}: {field}')
            # Exercise the production TC generator without writing other map
            # assets. Preserve the campaign wrapper names and original TCs.
            wrappers = [(row[table.col('Treasure Class')], row[table.col('Item1')])
                        for row in table.rows
                        if row[table.col('Treasure Class')].startswith('RMap Entry ')]
            self.assertTrue(wrappers)
            flag = table.col('noAlwaysSpawn')
            key = table.col('Treasure Class')
            for name in ('RMap Tier 1', 'RMap Currency', 'RMap Bonus Gilded',
                         'RMap T1 Gilded Bonus', 'RMap Event Crafting 1'):
                self.assertEqual(table.find(key, name)[flag], '1', f'{bank}: {name}')
            for tier in range(1, len(cfg.TIERS) + 1):
                for name in (f'RMap T{tier} Sustain', f'RMap Event Sustain {tier}'):
                    row = table.find(key, name)
                    self.assertEqual(row[flag], '1', f'{bank}: {name}')
                    self.assertGreater(int(row[table.col('NoDrop')]), 0)
            for name in ('RMap T1 Loot', 'RMap T1 Normal',
                         'RMap T1 Boss', wrappers[0][0]):
                self.assertEqual(table.find(key, name)[flag], '', f'{bank}: {name}')
            regenerated = endgame.treasure_classes(gen, self.item_plans, path,
                                                   {'entry_classes': wrappers})
            self.assertEqual(regenerated.to_bytes(), gen.native_bytes(path))

    def test_recipes_are_hell_only_and_corrupted_tier_cannot_be_upgraded(self):
        table = gen.Table(gen.EXCEL / 'cubemain.txt')
        recipes = [dict(zip(table.header, row)) for row in table.rows if row[0].startswith('rmap ')]
        corrupted_codes = {cfg.map_item_code(t['key'], cfg.CORRUPTED_TIER) for t in cfg.THEMES}
        # Option B: activation and mrl rerolls are handled natively by d2rl-maps.
        self.assertEqual(sum(r['description'].startswith('rmap activate') for r in recipes), 0)
        self.assertEqual(sum(r['description'].startswith('rmap reroll') for r in recipes), 0)
        self.assertEqual(len(recipes), 490)
        for r in recipes:
            self.assertEqual(r['min diff'], '2')
            self.assertNotIn('test', r['description'])
            if r['description'].startswith('rmap upgrade'):
                self.assertNotIn(r['output'].strip('"').split(',')[0], corrupted_codes)

    def test_upgrade_and_corrupt_keep_map_quality(self):
        table = gen.Table(gen.EXCEL / 'cubemain.txt')
        recipes = [dict(zip(table.header, row)) for row in table.rows
                   if row[0].startswith(('rmap upgrade', 'rmap corrupt'))]
        upgradable_codes = sum(len(cfg.plan_item_codes(p)) for p in self.item_plans
                               if p['tier'] < cfg.CORRUPTED_TIER)  # T1-T9 upgrade, T10 corrupts
        self.assertEqual(len(recipes), len(gen.MAP_QUALITIES) * upgradable_codes)
        for r in recipes:
            code, quality = r['input 1'].strip('"').split(',')
            self.assertIn(quality, gen.MAP_QUALITIES)
            self.assertEqual(r['output'].strip('"').split(',')[1], quality)

    def test_infusion_turns_magic_maps_rare(self):
        table = gen.Table(gen.EXCEL / 'cubemain.txt')
        recipes = [dict(zip(table.header, row)) for row in table.rows if row[0].startswith('rmap infuse')]
        total_codes = sum(len(cfg.plan_item_codes(p)) for p in self.item_plans)
        self.assertEqual(len(recipes), total_codes)  # legacy + V2 input for T1-T6, V2-only for T7-T11
        for p in self.item_plans:
            for code in cfg.plan_item_codes(p):
                matches = [r for r in recipes if r['input 1'] == f'"{code},mag"']
                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0]['input 2'], 'ooi')
                self.assertEqual(matches[0]['output'], f'"{cfg.expansion_code(p["item_code"])},rar"')

    def test_expansion_items_preserve_all_codes_and_models_without_cube_activation(self):
        table = gen.Table(gen.EXCEL / 'cubemain.txt')
        recipes = [dict(zip(table.header, row)) for row in table.rows if row[0].startswith('rmap ')]
        misc = gen.Table(gen.EXCEL / 'misc.txt')
        items = {r[misc.col('code')] for r in misc.rows}
        entries = json.loads((gen.REPO / 'data/hd/items/items.json').read_text())
        models = {code: value for entry in entries for code, value in entry.items()}
        for p in self.item_plans:
            for code in cfg.plan_item_codes(p):
                self.assertIn(code, items)
                self.assertEqual(models[code]['asset'], f"map/map_t{p['tier']}")
                self.assertEqual([r for r in recipes if r['input 1'] == code and r['numinputs'] == '1'], [])
                for quality in gen.MAP_QUALITIES:
                    self.assertEqual([r for r in recipes if r['input 1'] == f'"{code},{quality}"'
                                      and r['input 2'] == 'mrl'], [])

    def test_population_profiles_preserve_native_slots_stats_and_models(self):
        monsters = self.monsters
        lookup = {r[monsters.col('Id')]: r for r in monsters.rows}
        models = json.loads((gen.REPO / 'data/hd/character/monsters.json').read_text())
        for p in self.plans:
            native = cfg.MAP_MONSTERS[p['theme']['key']]
            for population, replacement in enumerate(cfg.EXPANSION_POPULATIONS):
                for slot, source in enumerate(native):
                    name = f"rmap_{p['theme']['key']}_{slot}"
                    if replacement and slot == len(native) - 1:
                        source, name = replacement, f"rmap_v2_{p['theme']['key']}_{population}"
                    row = lookup[name]
                    self.assertEqual(models[name], models[source])
                    self.assertEqual(row[monsters.col('AI')], lookup[source][monsters.col('AI')])
                    self.assertEqual(row[monsters.col('MonProp')], '')
                    for diff in ('', '(N)', '(H)'):
                        self.assertEqual(row[monsters.col('TreasureClass' + diff)], 'RMap T1 Normal')
                        self.assertEqual(row[monsters.col('TreasureClassUnique' + diff)], 'RMap T1 Elite')
                        for res in ('Dm', 'Ma', 'Fi', 'Li', 'Co', 'Po'):
                            self.assertEqual(row[monsters.col('Res' + res + diff)], lookup[source][monsters.col('Res' + res + '(H)')])
                    # No new death-mode skill, resurrection, or offspring;
                    # sand maggots keep only their own native egg laying.
                    self.assertEqual(row[monsters.col('spawn')],
                                     lookup[source][monsters.col('spawn')] if source in cfg.MAP_KEEP_SPAWN else '')
                    for index in range(1, 9):
                        self.assertNotEqual(row[monsters.col(f'Sk{index}mode')], 'DT')

    def test_expansion_rewards_have_tier_chains_and_no_per_map_elite_tcs(self):
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            table = gen.Table(bank / 'treasureclassex.txt')
            classes = {r[0]: dict(zip(table.header, r)) for r in table.rows}
            # Option B deletes all 110 per-map RMap <code> Elite rows.
            for p in self.item_plans:
                self.assertNotIn(f"RMap {p['item_code']} Elite", classes)
            for name in ('RMap Bonus Gilded', 'RMap Bonus Artificer'):
                self.assertIn(name, classes)
                self.assertEqual(classes[name]['Picks'], '1')
            for tier in range(1, len(cfg.TIERS) + 1):
                boss = classes[f'RMap T{tier} Boss']
                self.assertEqual(boss['Picks'], '-6')
                self.assertEqual(boss['Item2'], f'RMap Tier {min(tier, cfg.MAX_DROP_TIER)}')
                elite = classes[f'RMap T{tier} Elite']
                self.assertEqual(elite['Picks'], '-4')
                self.assertEqual((elite['Item1'], elite['Prob1']), (f'RMap T{tier} Loot', '3'))
                self.assertEqual((elite['Item2'], elite['Prob2']), (f'RMap T{tier} Sustain', '1'))
                for reward in ('Gilded', 'Artificer'):
                    bonus = classes[f'RMap T{tier} {reward} Bonus']
                    self.assertEqual(bonus['Picks'], '1')
                    self.assertGreater(int(bonus['NoDrop']), 0)
                    self.assertFalse(any('Sustain' in bonus[f'Item{i}'] or f'Tier {cfg.CORRUPTED_TIER}' in bonus[f'Item{i}'] for i in range(1, 11)))
                if tier <= cfg.MAX_DROP_TIER:
                    drops = classes[f'RMap Tier {tier}']
                    self.assertEqual([drops[f'Item{i}'] for i in range(1, len(cfg.THEMES) + 1)],
                                     [cfg.expansion_code(p['item_code']) for p in self.item_plans if p['tier'] == tier])

    def test_map_rewards_never_name_vanilla_gems(self):
        # Reimagined replaces the stock gems (spawnable=0) with its own; every
        # map gem must come from the mod's "Gem" TC.
        vanilla = {f'g{q}{c}' for q in 'cfslzp' for c in 'vybgrw'} | {'skc', 'skf', 'sku', 'skl', 'skz'}
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            table = gen.Table(bank / 'treasureclassex.txt')
            for r in table.rows:
                row = dict(zip(table.header, r))
                if row['Treasure Class'].startswith('RMap '):
                    items = {row[f'Item{i}'] for i in range(1, 11)}
                    self.assertFalse(items & vanilla, row['Treasure Class'])

    def test_expansion_catalog_excludes_fortified_and_on_death_effects(self):
        self.assertEqual([a['key'] for a in cfg.EXPANSION_AFFIXES],
                         ['bovine', 'coven', 'legion', 'frenzy', 'fire_pact', 'cold_pact', 'light_pact', 'gilded', 'artificer'])
        for a in cfg.EXPANSION_AFFIXES:
            self.assertNotIn('death-skill', [p[0] for p in a.get('monster_props', [])])
            if a['kind'] == 'reward':
                self.assertEqual(a['strength'], 0)

    def test_auras_exist_in_every_difficulty(self):
        skills = gen.Table(gen.EXCEL / 'skills.txt')
        names = {r[skills.col('skill')] for r in skills.rows}
        for a in cfg.AFFIX_PREFIXES + cfg.AFFIX_SUFFIXES:
            if a['kind'] == 'player':
                self.assertIn('rmap_' + a['key'], names)
        # Option B: monprop holds only the 10 theme Warden static kit rows (no rmap_fortune MF rows).
        rmap_props = [r for r in self.props.rows if r[self.props.col('Id')].startswith('rmap_')]
        self.assertEqual([r[self.props.col('Id')] for r in rmap_props],
                         [f"rmap_{p['theme']['key']}_boss" for p in self.plans])
        fortune_id = skills.find(skills.col('skill'), 'rmap_fortune')[skills.col('*Id')]
        for row in rmap_props:
            for diff in ('', ' (N)', ' (H)'):
                for slot in range(1, 7):
                    self.assertNotEqual(row[self.props.col(f'par{slot}{diff}')], fortune_id)

    def test_monster_auras_are_clones_on_their_own_states(self):
        # A player's own Conviction/Might/Fanaticism must not share a state
        # with the map monster's copy, or it replaces the monster's stat list.
        header = gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        affix_skills = [int(x) for x in header.split('AffixSkills[] = { ')[1].split(' }')[0].split(', ')]
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            skills, states = gen.Table(bank / 'skills.txt'), gen.Table(bank / 'states.txt')
            state_names = [r[states.col('state')] for r in states.rows]
            self.assertEqual([r[states.col('*ID')] for r in states.rows],
                             [str(i) for i in range(len(states.rows))])
            for source_name, key in cfg.MONSTER_AURA_CLONES.items():
                source = skills.find(skills.col('skill'), source_name)
                clone = skills.find(skills.col('skill'), key)
                self.assertEqual(clone[skills.col('*Id')], str(skills.rows.index(clone)))
                self.assertEqual(clone[skills.col('charclass')], '')
                self.assertEqual(source[skills.col('maxlvl')], '20')
                self.assertEqual(clone[skills.col('maxlvl')], '25')
                for col in ('aurastate', 'auratargetstate'):
                    self.assertTrue(clone[skills.col(col)].startswith(key))
                    self.assertEqual(state_names.count(clone[skills.col(col)]), 1)
                    original = states.find(states.col('state'), source[skills.col(col)])
                    copied = states.find(states.col('state'), clone[skills.col(col)])
                    for c, heading in enumerate(states.header):
                        if heading not in ('state', '*ID'):
                            self.assertEqual(copied[c], original[c], f'{key} {col} {heading}')
                for c, heading in enumerate(skills.header):
                    if heading not in ('skill', '*Id', 'charclass', 'reqskill1', 'reqskill2',
                                       'reqskill3', 'aurastate', 'auratargetstate', 'maxlvl'):
                        self.assertEqual(clone[c], source[c], f'{key} {heading}')
        for affix, skill in zip(cfg.all_affixes(), affix_skills):
            if affix['kind'] == 'aura':
                self.assertEqual(skills.rows[skill][skills.col('skill')],
                                 cfg.MONSTER_AURA_CLONES[affix['aura_skill']])
        for kit in cfg.WARDENS.values():
            if kit['aura']:
                self.assertNotIn(cfg.monster_aura(kit['aura'][0]), cfg.MONSTER_AURA_CLONES)

    def test_bodies_and_arenas_are_linked_through_their_tileset_warps(self):
        c_id = self.levels.col('Id')
        vis = [self.levels.col(f'Vis{i}') for i in range(8)]
        warp = [self.levels.col(f'Warp{i}') for i in range(8)]
        for p in self.plans:
            theme = p['theme']
            body = self.levels.find(c_id, str(p['body_id']))
            boss = self.levels.find(c_id, str(p['boss_id']))
            template = self.levels.find(c_id, str(theme['body_template']))
            arena = self.levels.find(c_id, str(theme['arena_template']))
            for col in ('LevelType', 'Pal', 'DrlgType'):
                expected = template[self.levels.col(col)]
                if col == 'LevelType' and theme.get('body_level_type'):
                    expected = str(theme['body_level_type'])
                self.assertEqual(body[self.levels.col(col)], expected)
                spec = boss_rooms.arena_spec(theme, p['tier'])
                overrides = {}
                if spec.startswith('custom:'):
                    import arenas
                    overrides = arenas.LEVEL.get(spec[len('custom:'):], {})
                self.assertEqual(boss[self.levels.col(col)], overrides.get(col, arena[self.levels.col(col)]))
            self.assertEqual(body[self.levels.col('DrlgType')], '3' if theme.get('initializer') else '1')
            self.assertEqual(boss[self.levels.col('DrlgType')], '2')
            # Both levels are Act 5 so the Harrogath portal and any town portal
            # taken inside stay in one act, whatever tileset is borrowed.
            self.assertEqual(body[self.levels.col('Act')], '4')
            self.assertEqual(boss[self.levels.col('Act')], '4')
            exits = {(i, int(body[warp[i]])) for i in range(8) if body[vis[i]] == str(p['boss_id'])}
            self.assertEqual(exits, set(theme['body_exits']))
            # One way in per return warp: a second simultaneous exit into the
            # one-return arena crashed the client on hover (Frozen Depths,
            # 2026-10-06). Orientation-exclusive tilesets (exclusive_exits=True)
            # link multiple Vis slots that never spawn simultaneously.
            if theme.get('exclusive_exits'):
                self.assertGreaterEqual(len(exits), 1)
            else:
                self.assertEqual(len(exits), 1)
            # The entry stairs are a live warp that points at the body itself:
            # that is what makes the portal land there instead of at the
            # arena stairs. Nothing else may link out of the body.
            entries = {(i, int(body[warp[i]])) for i in range(8) if body[vis[i]] == str(p['body_id'])}
            expected_entries = set(theme.get('body_entries', [tuple(theme['body_entry'])] if theme.get('body_entry') is not None else []))
            self.assertEqual(entries, expected_entries)
            if not expected_entries:
                self.assertEqual(body[self.levels.col('Position')], '1')
            self.assertFalse(any(body[vis[i]] not in ('0', str(p['boss_id']), str(p['body_id']))
                                 for i in range(8)))
            self.assertTrue(all(body[warp[i]] == '-1' for i in range(8) if body[vis[i]] == '0'))
            returns = {(i, int(boss[warp[i]])) for i in range(8) if boss[vis[i]] != '0'}
            self.assertEqual(returns, {tuple(theme['arena_return'])})
            self.assertEqual(boss[vis[theme['arena_return'][0]]], str(p['body_id']))

    def test_themes_use_distinct_tilesets(self):
        # Corrupted Durance (stock 12x12 indoor Durance maze) and Fallen Travincal
        # (custom 16x16 sunlit Zakarum courtyard kit) both live in (DrlgType 1,
        # LevelType 22), distinguished by custom_maze_rooms so no two themes share
        # the same stock room pool.
        c_id = self.levels.col('Id')
        c_drlg = self.levels.col('DrlgType')
        c_type = self.levels.col('LevelType')
        types = [(self.levels.find(c_id, str(t['body_template']))[c_drlg],
                  str(t.get('body_level_type') or
                      self.levels.find(c_id, str(t['body_template']))[c_type]),
                  t.get('custom_maze_rooms', ''))
                 for t in cfg.THEMES]
        self.assertEqual(len(set(types)), len(types))

    def test_each_arena_ships_its_hd_preset(self):
        presets = gen.Table(gen.EXCEL / 'lvlprest.txt')
        for p in self.plans:
            preset = presets.find(presets.col('LevelId'), str(p['boss_id']))
            self.assertEqual(preset[presets.col('Files')], '1')
            ds1 = preset[presets.col('File1')]
            self.assertEqual(ds1, f"Maps/{p['item_code']}_boss.ds1")
            hd = gen.REPO / 'data/hd/env/preset/maps' / f"{p['item_code']}_boss.json"
            scene = json.loads(hd.read_text(encoding='utf-8-sig'))
            self.assertEqual(scene['type'], 'Preset')
            _, source_hd = boss_rooms.arena_bytes(gen.REPO, p['theme'], p['tier'])
            self.assertEqual(hd.read_bytes(), source_hd)
        # Redundant T2-T11 boss room files must stay deleted.
        self.assertEqual([f.name for f in (gen.REPO / 'data/global/tiles/Maps').glob('*_boss.ds1')
                          if re.fullmatch(r'[my][a-z][2-9ab]_boss\.ds1', f.name)], [])
        self.assertEqual([f.name for f in (gen.REPO / 'data/hd/env/preset/maps').glob('*_boss.json')
                          if re.fullmatch(r'[my][a-z][2-9ab]_boss\.json', f.name)], [])

    def test_each_boss_room_has_exactly_one_matching_warden(self):
        places = gen.Table(gen.EXCEL / 'monpreset.txt')
        act5 = [r[places.col('Place')] for r in places.rows if r[places.col('Act')] == '5']
        self.assertEqual(act5[118], 'azmodan')
        self.assertTrue(all(act5[i] == 'place_nothing' for i in range(68, 118)))
        for p in self.plans:
            key = p['theme']['key']
            data = (gen.REPO / 'data/global/tiles/Maps' / (p['item_code'] + '_boss.ds1')).read_bytes()
            offset, rows, w, h = boss_rooms.objects(data)
            mons = [r for r in rows if r[0] == 1]
            self.assertEqual(len(mons), 1)
            self.assertEqual(struct.unpack_from('<I', data, 12)[0], 4)
            self.assertEqual(act5[mons[0][1]], 'rmap_' + key + '_warden')
            unique = self.uniques.find(self.uniques.col('Superunique'), act5[mons[0][1]])
            self.assertEqual(unique[self.uniques.col('Class')], 'rmap_' + key + '_boss')
            self.assertEqual(unique[self.uniques.col('TC(H)')], 'RMap T1 Boss')
            mon = self.monsters.find(self.monsters.col('Id'), unique[self.uniques.col('Class')])
            self.assertEqual(mon[self.monsters.col('TreasureClass(H)')], 'RMap T1 Boss')

    def test_arena_objects_resolve_in_the_act5_namespace_without_hub_furniture(self):
        objpreset = gen.Table(gen.EXCEL / 'objpreset.txt')
        act5 = {r[objpreset.col('Index')]: r[objpreset.col('ObjectClass')]
                for r in objpreset.rows if r[objpreset.col('Act')] == '5'}
        for p in self.plans:
            source_data, _ = boss_rooms.arena_bytes(gen.REPO, p['theme'], p['tier'])
            source_act = struct.unpack_from('<I', source_data, 12)[0] + 1
            native = {r[objpreset.col('Index')]: r[objpreset.col('ObjectClass')]
                      for r in objpreset.rows if r[objpreset.col('Act')] == str(source_act)}
            _, source_rows, _, _ = boss_rooms.objects(source_data)
            expected = sorted(native[str(r[1])] for r in source_rows
                              if r[0] == 2 and native[str(r[1])] not in boss_rooms.ARENA_EXCLUDED_OBJECTS)
            data = (gen.REPO / 'data/global/tiles/Maps' / (p['item_code'] + '_boss.ds1')).read_bytes()
            _, rows, _, _ = boss_rooms.objects(data)
            # Every kept object is the same class as in the source room, now
            # resolved through Act 5 (the namespace the clone header selects).
            self.assertEqual(sorted(act5[str(r[1])] for r in rows if r[0] == 2), expected, p['item_code'])
            self.assertNotIn('Bank', {act5[str(r[1])] for r in rows if r[0] == 2})
        self.assertEqual(gen.Table(gen.EXCEL / 'base' / 'objpreset.txt').to_bytes(), objpreset.to_bytes())

    def test_custom_arenas_agree_between_room_scene_and_level(self):
        import exterior
        custom = [p for p in self.plans
                  if boss_rooms.arena_spec(p['theme'], p['tier']).startswith('custom:')]
        self.assertEqual({p['theme']['key'] for p in custom}, {'desert', 'frozen', 'worldstone', 'catacombs', 'steppes', 'infernal', 'kurast', 'travincal', 'dunes', 'highlands'})
        presets = gen.Table(gen.EXCEL / 'lvlprest.txt')
        for p in custom:
            ds1, hd = boss_rooms.arena_bytes(gen.REPO, p['theme'], p['tier'])
            width, height = struct.unpack_from('<2I', ds1, 4)
            level = self.levels.find(self.levels.col('Id'), str(p['boss_id']))
            for diff in ('', '(N)', '(H)'):
                self.assertEqual(level[self.levels.col('SizeX' + diff)], str(width))
                self.assertEqual(level[self.levels.col('SizeY' + diff)], str(height))
            preset = presets.find(presets.col('LevelId'), str(p['boss_id']))
            self.assertIn((preset[presets.col('SizeX')], preset[presets.col('SizeY')]),
                          (('0', '0'), (str(width), str(height))))
            # One return warp (a portal tile, or the two tiles of a stairway),
            # on the slot the level links back to the body.
            warps = list(exterior.warp_markers(ds1))
            self.assertIn(len(warps), (1, 2))
            self.assertEqual({slot for _, _, slot in warps}, {p['theme']['arena_return'][0]})
            # The Warden's placeholder and the arrival tile stand on floor.
            cells_x, _, _, floors, _ = exterior.layer_info(ds1)
            floor = lambda x, y: struct.unpack_from('<I', ds1, floors + 4 * (y * cells_x + x))[0]
            _, rows, _, _ = boss_rooms.objects(ds1)
            (warden,) = [r for r in rows if r[0] == 1]
            for x, y in ((warden[2] // 5, warden[3] // 5), warps[0][:2]):
                self.assertEqual(floor(x, y) & 0xff, 0xc2)
            # The HD scene covers the room, stays inside it and loads what it uses.
            scene = json.loads(hd)
            self.assertEqual(scene['biomeFilename'], {'desert': 'data/hd/env/biome/act2_tomb.json',
                                                      'frozen': 'data/hd/env/biome/expansion_icecave.json',
                                                      'worldstone': 'data/hd/env/biome/expansion_baallair.json',
                                                      'catacombs': 'data/hd/env/biome/act1_catacombs.json',
                                                      'steppes': 'data/hd/env/biome/act4_mesa.json',
                                                      'infernal': 'data/hd/env/biome/act4_lava.json',
                                                      'kurast': 'data/hd/env/biome/act3_travincal.json',
                                                      'travincal': 'data/hd/env/biome/act3_travincal_outdoors.json',
                                                      'dunes': 'data/hd/env/biome/act2_outdoors.json',
                                                      'highlands': 'data/hd/env/biome/act1_outdoors.json'}
                             [p['theme']['key']])
            ids = [e['id'] for e in scene['entities']]
            self.assertEqual(len(ids), len(set(ids)))
            scale = next(c for c in scene['terrain']['components'] if 'scale' in c)['scale']
            self.assertAlmostEqual(scale['x'] * 170, (width + 1) * 10)
            self.assertAlmostEqual(scale['z'] * 170, (height + 1) * 10)
            deps = {d['path'].lower() for kind in ('models', 'particles') for d in scene['dependencies'][kind]}
            for entity in scene['entities']:
                for comp in entity['components']:
                    if 'position' in comp:
                        self.assertTrue(0 <= comp['position']['x'] <= (width + 1) * 10, entity['name'])
                        self.assertTrue(0 <= comp['position']['z'] <= (height + 1) * 10, entity['name'])
                    paths = [comp.get('filename')] + [v['filename'] for v in comp.get('variations', [])]
                    for path in filter(None, paths):
                        if path.endswith(('.model', '.particles')):
                            self.assertIn(path.lower(), deps, entity['name'])
                    if comp['type'] == 'PrefabPlacementDefinitionComponent':
                        self.assertTrue((boss_rooms.STOCK_CACHE / comp['prefab'][len('data/'):]).exists(),
                                        comp['prefab'])

    def test_no_map_monster_leaves_an_automap_trail(self):
        # D2R stamps an automapCel at every spot the unit is drawn.
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            stats2 = gen.Table(bank / 'monstats2.txt')
            marked = [r[stats2.col('Id')] for r in stats2.rows
                      if r[stats2.col('Id')].startswith('rmap_') and r[stats2.col('automapCel')]]
            self.assertEqual(marked, [])

    def test_every_warden_has_its_own_stats_row_and_death_portal(self):
        stats2 = gen.Table(gen.EXCEL / 'monstats2.txt')
        skills = gen.Table(gen.EXCEL / 'skills.txt')
        skills.find(skills.col('skill'), boss_rooms.BOSS_DEATH_SKILL)
        for p in self.plans:
            key = p['theme']['key']
            name = 'rmap_' + key + '_boss'
            mon = self.monsters.find(self.monsters.col('Id'), name)
            self.assertEqual(mon[self.monsters.col('MonStatsEx')], name)
            marker = stats2.find(stats2.col('Id'), name)
            # An automapCel is stamped wherever the unit goes: a moving Warden leaves a trail.
            self.assertEqual(marker[stats2.col('automapCel')], '')
            death = [(mon[self.monsters.col(f'Sk{i}mode')], mon[self.monsters.col(f'Sk{i}lvl')])
                     for i in range(1, 9) if mon[self.monsters.col(f'Skill{i}')] == boss_rooms.BOSS_DEATH_SKILL]
            self.assertEqual(death, [('DT', '1')], name)
            # Ordinary map monsters must not inherit either.
            body = self.monsters.find(self.monsters.col('Id'), 'rmap_' + key + '_0')
            self.assertNotEqual(body[self.monsters.col('MonStatsEx')], name)
            self.assertNotIn(boss_rooms.BOSS_DEATH_SKILL,
                             [body[self.monsters.col(f'Skill{i}')] for i in range(1, 9)])

    def test_every_warden_carries_its_theme_kit(self):
        props = gen.Table(gen.EXCEL / 'monprop.txt')
        skills = gen.Table(gen.EXCEL / 'skills.txt')
        sid = lambda name: skills.find(skills.col('skill'), name)[skills.col('*Id')]
        header = gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        warden_rows = [int(x) for x in header.split('ThemeWardenMonProps[ThemeCount] = { ')[1].split(' }')[0].split(', ')]
        base_scale = cfg.TIERS[0]['scale']
        for p, prop_index in zip(self.plans, warden_rows):
            key = p['theme']['key']
            kit = cfg.WARDENS[key]
            mon = self.monsters.find(self.monsters.col('Id'), f'rmap_{key}_boss')
            self.assertEqual(mon[self.monsters.col('MonProp')], f'rmap_{key}_boss')
            prop = props.rows[prop_index]
            self.assertEqual(prop[props.col('Id')], f'rmap_{key}_boss')
            for diff in ('', ' (N)', ' (H)'):
                # Option B: slots 1-3 are completely free (no rmap_fortune MF aura),
                # 4 is the Warden aura, 5 the attack proc and 6 the haste aura.
                for slot in (1, 2, 3):
                    self.assertEqual(prop[props.col(f'prop{slot}{diff}')], '')
                slot = cfg.WARDEN_PROC_SLOT
                if key == 'steppes':
                    import steppes
                    self.assertIsNone(kit['on_attack'])
                    self.assertEqual((prop[props.col(f'prop{slot}{diff}')], prop[props.col(f'par{slot}{diff}')],
                                      prop[props.col(f'min{slot}{diff}')], prop[props.col(f'max{slot}{diff}')]),
                                     ('att-skill', sid(steppes.BURST), str(steppes.BURST_CHANCE[1]), '1'))
                elif kit['on_attack'] is None:
                    self.assertEqual(prop[props.col(f'prop{slot}{diff}')], '')
                else:
                    skill, chance, level = kit['on_attack']
                    self.assertEqual(prop[props.col(f'prop{slot}{diff}')], 'att-skill')
                    self.assertEqual(prop[props.col(f'par{slot}{diff}')], sid(skill))
                    self.assertEqual(prop[props.col(f'min{slot}{diff}')], str(chance))
                    self.assertEqual(prop[props.col(f'max{slot}{diff}')], str(level))
                slot = cfg.WARDEN_HASTE_SLOT
                self.assertEqual((prop[props.col(f'prop{slot}{diff}')], prop[props.col(f'par{slot}{diff}')]),
                                 ('aura', sid(cfg.WARDEN_HASTE_SKILL)))
                free = [s for s in range(1, 7) if prop[props.col(f'chance{s}{diff}')] in ('', '0')]
                self.assertGreaterEqual(len(free), 3, f'rmap_{key}_boss')
                if kit['aura']:
                    skill, level = kit['aura']
                    slot = cfg.WARDEN_AURA_SLOT
                    self.assertEqual(prop[props.col(f'prop{slot}{diff}')], 'aura')
                    self.assertEqual(prop[props.col(f'par{slot}{diff}')], sid(cfg.monster_aura(skill)))
                    self.assertEqual(prop[props.col(f'max{slot}{diff}')], str(level))
                else:
                    self.assertEqual(prop[props.col(f'prop{cfg.WARDEN_AURA_SLOT}{diff}')], '')
            self.assertEqual(mon[self.monsters.col('DamageRegen')], str(cfg.WARDEN_DAMAGE_REGEN))
            self.assertEqual(int(mon[self.monsters.col('MinHP(H)')]),
                             round(cfg.WARDEN_HP_RATIO[0] * 1.5 * base_scale * cfg.WARDEN_HP_MULTIPLIER))
            archetypes = cfg.MAP_MONSTERS[key]
            archetype = self.monsters.find(self.monsters.col('Id'),
                f"rmap_{key}_{archetypes.index(cfg.warden_body(key))}")
            for stem in ('A1MinD(H)', 'A1MaxD(H)', 'A2MinD(H)', 'A2MaxD(H)'):
                base = archetype[self.monsters.col(stem)]
                expected = str(round(int(base) * cfg.WARDEN_DAMAGE_MULTIPLIER)) if base else ''
                self.assertEqual(mon[self.monsters.col(stem)], expected)
            accuracy = cfg.WARDEN_ACCURACY_BASE
            for stem in ('A1TH', 'A2TH', 'S1TH'):
                for diff in ('', '(N)', '(H)'):
                    base = archetype[self.monsters.col(stem + diff)]
                    expected = str(round(int(base) * accuracy)) if base else ''
                    self.assertEqual(mon[self.monsters.col(stem + diff)], expected, f'{key} {stem}{diff}')
            if kit['melee'] and kit['melee'][1]:
                self.assertEqual(mon[self.monsters.col('El1MinD(H)')],
                                 str(round(kit['melee'][1] * cfg.WARDEN_DAMAGE_MULTIPLIER)))
            self.assertNotIn(kit['aura'][0] if kit['aura'] else None,
                             [mon[self.monsters.col(f'Skill{i}')] for i in range(1, 9)])
            first, second, lo, hi = kit['escort']
            self.assertEqual(mon[self.monsters.col('minion1')], f'rmap_{key}_{archetypes.index(first)}')
            self.assertEqual(mon[self.monsters.col('minion2')], f'rmap_{key}_{archetypes.index(second)}')
            self.assertEqual((mon[self.monsters.col('MinGrp')], mon[self.monsters.col('MaxGrp')]), (str(lo), str(hi)))
            unique = self.uniques.find(self.uniques.col('Superunique'), f'rmap_{key}_warden')
            self.assertEqual((unique[self.uniques.col('MinGrp')], unique[self.uniques.col('MaxGrp')]), (str(lo), str(hi)))
            self.assertEqual(unique[self.uniques.col('Name')], mon[self.monsters.col('NameStr')])
            self.assertEqual(unique[self.uniques.col('AutoPos')], '0')
            for minion in ('minion1', 'minion2'):
                self.monsters.find(self.monsters.col('Id'), mon[self.monsters.col(minion)])
            if kit['melee']:
                self.assertEqual(mon[self.monsters.col('El1Type')], kit['melee'][0])
                self.assertEqual(mon[self.monsters.col('El1Pct(H)')], '100')
            for res in ('Dm', 'Ma', 'Fi', 'Li', 'Co', 'Po'):
                self.assertLessEqual(int(mon[self.monsters.col(f'Res{res}(H)')] or 0), cfg.WARDEN_RESIST_CAP)
            # Ordinary map monsters must not inherit any of it.
            body = self.monsters.find(self.monsters.col('Id'), f'rmap_{key}_0')
            self.assertEqual(body[self.monsters.col('MonProp')], '')
            self.assertEqual(body[self.monsters.col('minion1')], '')

    def test_rewards_sustain_and_increase_in_both_banks(self):
        for path in (gen.EXCEL / 'treasureclassex.txt', gen.EXCEL / 'base/treasureclassex.txt'):
            table = gen.Table(path)
            rows = {r[0]: dict(zip(table.header, r)) for r in table.rows}
            last = 1
            for tier in range(1, len(cfg.TIERS) + 1):
                loot = rows[f'RMap T{tier} Loot']
                drop_wt = sum(int(loot[f'Prob{i}']) for i in range(1, 11) if loot[f'Prob{i}'])
                chance = drop_wt / (drop_wt + int(loot['NoDrop']))
                self.assertGreater(chance, last if tier > 1 else 0.45)
                last = chance
                boss = rows[f'RMap T{tier} Boss']
                self.assertEqual(boss['Picks'], '-6')
                self.assertEqual(boss['Item2'], f'RMap Tier {min(tier, cfg.MAX_DROP_TIER)}')
                self.assertEqual(boss['Item3'], 'RMap Currency')
            for name, row in rows.items():
                if name.startswith('RMap '):
                    self.assertFalse(row['group'])
                    self.assertFalse(any(row[f'Item{i}'].startswith(f'RMap Tier {cfg.CORRUPTED_TIER}') for i in range(1, 11)))


if __name__ == '__main__':
    unittest.main()
