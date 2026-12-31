"""The custom map monsters: the generator's contract, then every creature in the tables.

The first class builds the example from mobs/README.md in memory, so it runs with no
creature in the folder. The others skip until there is something to check."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import types
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import generate_maps as gen
import maps_config as cfg
import mobs
from mobs import Brain, Sequence, _checks

README = (mobs.FOLDER / 'README.md').read_text(encoding='utf-8')
EXAMPLE = re.search(r'```python\n(.*?)```', README, re.S)[1]
LOD_INDEX = _checks.LOD_INDEX + '.bin'


def example(key='example', **changes):
    module = types.ModuleType('mobs.' + key)
    exec(EXAMPLE, module.__dict__)
    module.__dict__.update(changes)
    return mobs.Creature(key, module)


class Built:
    """Everything one generator run would write."""

    def __init__(self, *creatures):
        themes, items = gen.theme_plans(), gen.item_plans()
        with mobs.only(*creatures):
            tables, self.strings, self.assets, runtime = gen.build(themes, items)
            self.header = gen.gen_plugin_header(themes, items, gen.DEFAULT_PLUGIN_HEADER, runtime, write=False)
        self.tables = {t.path.stem: t for t in tables if t.path.parent == gen.EXCEL}
        self.profiles = runtime['population_profiles']
        self.hd = json.loads(self.assets[gen.REPO / 'data/hd/missiles/missiles.json'])

    def bytes(self):
        return ({name: t.to_bytes() for name, t in self.tables.items()}, self.strings, self.assets, self.header)


class Generator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.creature = example()
        cls.ten = [example('example' + 'abcdefghij'[i], THEME=t['key']) for i, t in enumerate(cfg.THEMES)]
        cls.none, cls.one, cls.all = Built(), Built(cls.creature), Built(*cls.ten)

    def header_changes(self, built):
        old, new = (b.header.splitlines() for b in (self.none, built))
        self.assertEqual(len(old), len(new))
        return [(a, b) for a, b in zip(old, new) if a != b]

    def problems(self, built, creature):
        """Each build takes seconds, so these tests share theirs."""
        self.assertEqual(creature.problems, [])
        with mobs.only(creature):
            return (_checks.row_problems(creature, built.tables, built.hd)
                    + _checks.theme_problems(creature.THEME, built.tables)
                    + _checks.name_problems(creature, built.strings['monsters.json']))

    def test_the_readme_example_passes_every_check(self):
        self.assertEqual(self.problems(self.one, self.creature), [])
        other = example(AI='Vampire')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mobs.dry_run(other), [])

    def test_older_rows_never_move(self):
        for built, count in ((self.one, 1), (self.all, 10)):
            for name in _checks.ORDERED + ('monseq',):
                before, after = self.none.tables[name].rows, built.tables[name].rows
                # Rows authored after the shipped block must stay after it,
                # even when a test substitutes a different number of creatures.
                shipped = gen.Table(gen.EXCEL / (name + '.txt')).rows
                start = next((i for i,r in enumerate(shipped) if _checks.is_mob(r[0])), len(before))
                end = start + len(after) - len(before)
                self.assertEqual(after[:start], before[:start], name)
                self.assertTrue(all(_checks.is_mob(r[0]) for r in after[start:end]), name)
                self.assertEqual(after[end:], before[start:], name)
            self.assertEqual(len(built.tables['monstats'].rows) - len(self.none.tables['monstats'].rows), count)

    def test_only_the_population_lines_of_the_header_change(self):
        changes = self.header_changes(self.one)
        self.assertEqual(len(changes), 2)
        self.assertIn('PopulationSlots', changes[0][0])
        changes = self.header_changes(self.all)
        self.assertEqual(len(changes), 11)
        self.assertIn('PopulationSlots', changes[0][0])
        body = self.none.header.split('PopulationProfiles[ThemeCount]')[1].split('};')[0]
        self.assertTrue(all(old in body for old, _ in changes[1:]))

    def test_the_creature_is_second_to_last_in_every_population(self):
        ids = gen.monster_indices(self.all.tables['monstats'])
        for creature, before, after in zip(self.ten, self.none.profiles, self.all.profiles):
            self.assertEqual(len(after), len(cfg.EXPANSION_POPULATIONS))
            for old, new in zip(before, after):
                self.assertEqual(new, old[:-1] + [ids[creature.id]] + old[-1:])

    def test_a_second_run_gives_the_same_bytes(self):
        # Feed the first run's tables back in, as if they had been written.
        first, original = self.one, gen.native_bytes
        written = {t.path: t.to_bytes() for t in first.tables.values()}
        gen.native_bytes = lambda path: (written.get(path) or written.get(path.parent.parent / path.name)
                                         or original(path))
        try:
            self.assertEqual(Built(self.creature).bytes(), first.bytes())
            # Without the creature its rows are gone again.
            self.assertEqual(Built().bytes(), self.none.bytes())
            # A row added by hand after the block stays after it.
            table = first.tables['skills']
            late = list(table.rows[-1])
            late[0] = 'added_by_hand'
            written[table.path] = table.to_bytes() + ('\t'.join(late) + '\r\n').encode()
            rows = [r[0] for r in Built(self.creature).tables['skills'].rows]
            self.assertEqual(rows, [r[0] for r in table.rows] + ['added_by_hand'])
            self.assertIn('rmob_example_stamp', rows[:-1])
        finally:
            gen.native_bytes = original

    def test_tables_keep_their_mob_rows_outside_a_run(self):
        self.assertFalse(gen.Table.generating)
        self.assertIsNone(gen.Table(gen.EXCEL / 'skills.txt').mob_next)

    def test_names_are_blank_in_the_soft_build_only(self):
        entry = next(e for e in self.one.strings['monsters.json'] if e['Key'] == 'RMapMobExample')
        self.assertEqual({entry[lang] for lang in gen.LANGS}, {'Ember Ram'})
        self.assertTrue(gen.generated_string('monsters.json', 'RMapMobExample', set()))
        old = {e['Key']: e['id'] for e in self.none.strings['monsters.json']}
        new = {e['Key']: e['id'] for e in self.one.strings['monsters.json']}
        self.assertEqual({k: new[k] for k in old}, old)

    def test_ai_numbers_come_from_the_module_alone(self):
        col = self.one.tables['monstats'].col
        row = self.one.tables['monstats'].find(0, 'rmob_example')
        for diff in ('', '(N)', '(H)'):
            self.assertEqual([row[col(f'aip{i}{diff}')] for i in range(1, 9)],
                             ['90', '10', '100', '8', '40', '0', '', ''])
        self.assertEqual((row[col('Velocity')], row[col('Run')]), ('8', '10'))
        self.assertEqual(row[col('MinHP(H)')], str(round(200 * cfg.TIERS[0]['scale'] * 1.5)))

    def test_movement_sequences_states_and_stock_effects(self):
        def build(kit):
            state = kit.state('slowed', 'surge', {})
            self.assertEqual(state, 'rmob_example_surge')
            kit.skill('SerpentCharge', 'stamp', {})
        events = {2: 1, 6: 1, 10: 1, 23: 1}
        creature = example(build=build, SEQUENCES={'signature': Sequence(events, movement=True)}, AI='ClawViper',
                           BRAINS={'ClawViper': Brain({1: 55}, {1: ('@stamp', 'signature')}, 13)})

        def careless(kit):
            kit.missile('storm_pulse', 'ring', {})
            kit.skill('Storm Pulse', 'stamp', {'srvmissilea': '@ring'})
        wrong = example('wrong', build=careless, THEME='steppes')

        built = Built(creature, wrong)
        self.assertEqual(self.problems(built, creature), [])
        problems = '\n'.join(self.problems(built, wrong))
        self.assertIn('draws the stock missile storm_pulse', problems)
        self.assertIn('takes its damage from the stock skill Storm Pulse', problems)
        states, skills = built.tables['states'], built.tables['skills']
        # Campaign tint states follow the generated block. Verify the actual
        # insertion point and that the whole bank still has contiguous IDs.
        self.assertEqual(states.last[:2], ['rmob_example_surge', str(states.next_index - 1)])
        self.assertEqual([r[1] for r in states.rows], [str(i) for i in range(len(states.rows))])
        source, clone = (skills.find(0, n) for n in ('SerpentCharge', 'rmob_example_stamp'))
        for column in ('anim', 'seqtrans', 'monanim', 'seqnum', 'range'):
            self.assertEqual(clone[skills.col(column)], source[skills.col(column)])

    def test_mistakes_are_reported(self):
        link = self.creature.LINK
        slots = {1: ('@stamp', 'signature'), 2: ('@stamp', 'signature')}
        timing = dict(link.clips, attack1=18)

        def brain(ai, aips, held):
            return dict(AI=ai, BRAINS={ai: Brain(aips, held, 13)})
        for expected, changes in {
                'several events': dict(SEQUENCES={'signature': Sequence({3: 2, 23: 2})}),
                'must name one of its event ticks': dict(SEQUENCES={'signature': Sequence({20: 2})}),
                '`later` included': dict(SEQUENCES={'signature': Sequence({23: 2}, later=3)}),
                'a lead is (clip, rows)': dict(SEQUENCES={'signature': Sequence({23: 2}, lead=('run', 0))}),
                'frames belong to event ticks': dict(SEQUENCES={'signature': Sequence({23: 2}, frames={21: 5})}),
                'with a free tick before': dict(SEQUENCES={'signature': Sequence(
                    {22: 2, 23: 2}, reason='a fan', frames={22: 5, 23: 8})}),
                'GMA12HS in AnimData': dict(LINK=mobs.Link(link.body, link.code, link.weapon, timing,
                                                           link.contacts, link.bones)),
                'Skill slot 2': dict(BRAINS={'PinHead': Brain({}, {1: slots[1]}, 13)}),
                'not on the list of AIs': dict(AI='Mummy', BRAINS={'Mummy': Brain({}, slots, 13)}),
                'neither a clip': dict(BRAINS={'PinHead': Brain({}, {**slots, 2: ('@stamp', 'DT')}, 13)}),
                'At 0 it only ever walks': brain('CorruptArcher', {2: 45, 5: 0}, dict.fromkeys((1, 2, 3), slots[1])),
                'slot 4 is only for a curse': brain('OblivionKnight', {4: 30}, {
                    **dict.fromkeys((1, 3, 6), slots[1]), 4: ('@other', 'signature')}),
                'aip4 is 0': brain('OblivionKnight', {}, {**dict.fromkeys((1, 3, 4), slots[1]), 6: ('@other', 'signature')}),
                'only for an ally': brain('HighPriest', {2: 100}, slots),
                'range in subtiles': brain('Megademon', {1: 60}, {1: slots[1]}),
                'smallest and largest pack': dict(PACK=(3, 2)),
                'one immunity': dict(RESIST=dict.fromkeys(mobs.RESISTANCES, 100)),
                'the generator owns aip1': dict(CELLS={'aip1': 5}),
                'needs until=': dict(ART={'mark': None}, effects=lambda burst: {
                    'signature': [burst(2, 'rmob/example_mark', 'root')]}),
                'cast has 11 timeline events': dict(effects=lambda burst: {'cast': [burst(2, 'x', 'root')] * 11}),
                'signature has 11 timeline': dict(effects=lambda burst: {'signature': [burst(2, 'x', 'root')] * 9},
                                                 SOUNDS={'signature': {2: 'x', 3: 'x'}}),
                'the clips were made for (8, 9)': dict(LINK=replace(link, velocity=(8, 9))),
                'ends before tick 50': dict(effects=lambda burst: {'signature': [burst(2, 'x', 'root', until=50)]}),
                "SOUNDS['cast']": dict(SOUNDS={'cast': {24: 'x'}}),
                "uses bone 'tail'": dict(effects=lambda burst: {'cast': [burst(2, 'x', 'tail')]}),
                'missing BASE': None}.items():
            with self.subTest(expected):
                if changes is None:
                    module = types.ModuleType('broken')
                    module.__dict__.update({k: v for k, v in self.creature.module.__dict__.items() if k != 'BASE'})
                    creature = mobs.Creature('broken', module)
                else:
                    creature = example(**changes)
                self.assertTrue(any(expected in p for p in creature.problems), creature.problems)

    def test_nine_events_with_an_end_and_a_sound(self):
        creature = example(SOUNDS={'signature': {5: ('x', 60)}}, effects=lambda burst: {
            'signature': [burst(t, 'x', 'root', until=t + 5) for t in range(0, 32, 4)]})
        self.assertEqual(creature.problems, [])
        self.assertIn('signature has 9 timeline events, more than 8', creature.notes())
        *steps, sound = creature.events()['signature']
        self.assertEqual({(round(e['duration'] * 25), *[p['value'] for p in e['eventParams'] if p['parameterName']
                          in ('hardKillOnTimeout', 'attachToDeadBody')]) for e in steps}, {(5, True, False)})
        self.assertEqual(sound['type'], 'PlaySoundById')
        self.assertIn(60, [p['value'] for p in sound['eventParams']])

    def test_a_fan_a_lead_and_a_late_contact(self):
        fan = example(SEQUENCES={'signature': Sequence({19: 2, 21: 2, 23: 2}, reason='three lines',
                                                       frames={19: 5, 21: 8, 23: 11})})
        lead = example('lead', THEME='steppes', SEQUENCES={'signature': Sequence(
            {0: 1, 2: 1, 4: 1, 6 + 23: 1}, movement=True, lead=('run', 6))})
        late = example('late', THEME='kurast', SEQUENCES={'signature': Sequence({10: 1}, later=13)})
        self.assertEqual(fan.problems + lead.problems + late.problems, [])
        built = Built(fan, lead, late)
        rows = {c.key: [r for r in built.tables['monseq'].rows if r[0] == c.sequence('signature')]
                for c in (fan, lead, late)}
        self.assertEqual([len(rows[k]) for k in ('example', 'lead', 'late')], [42, 48, 42])
        # Andariel's spray fires for every frame from the row before to the event's row: one each here.
        frames = [int(r[2]) for r in rows['example']]
        self.assertEqual([list(range(frames[t - 1] + 1, frames[t] + 1)) for t in (19, 21, 23)], [[5], [8], [11]])
        self.assertEqual([t for t, r in enumerate(rows['lead']) if r[4]], [0, 2, 4, 29])
        self.assertEqual([r[1] for r in rows['lead']], ['WL'] * 6 + ['A2'] * 42)
        self.assertEqual([t for t, r in enumerate(rows['late']) if r[4]], [10])

    def test_effects_that_outlive_their_clip(self):
        from mobs import _art
        lasting, endless = (types.SimpleNamespace(lasts=n) for n in (60, None))
        for how, attached in ((dict(outlives=True), True), (dict(dropped=True), False)):
            def effects(burst):
                return {'signature': [burst(2, 'rmob/example_mark', 'root', **how)]}
            with self.subTest(how):
                creature = example(ART={'mark': lasting}, effects=effects)
                self.assertEqual(creature.problems, [])
                event, = creature.events()['signature']
                values = {p['parameterName']: p['value'] for p in event['eventParams']}
                self.assertEqual((values['attachToEntity'], values['attachToDeadBody'], event['duration']),
                                 (attached, False, 0))
                self.assertTrue(any('needs lasts=' in p for p in example(ART={'mark': endless}, effects=effects).problems))
        with self.assertRaises(ValueError):
            mobs._burst(2, 'x', 'root', until=9, dropped=True)

    def test_a_sound_without_a_file_is_reported(self):
        silent, real = (example(SOUNDS={'signature': {23: name}}) for name in ('siegebeast_stomp_1', 'siege_beast_stomp_hd3'))
        self.assertIn('SOUNDS: siegebeast_stomp_1 has no audio file', _checks.effect_problems(silent))
        self.assertEqual([p for p in _checks.effect_problems(real) if p.startswith('SOUNDS')], [])

    def test_a_painted_picture_of_any_shape(self):
        from mobs import _art
        from warden_fx import particles
        if not particles.BASE_DATA.is_dir():
            self.skipTest('the extracted game is not here')
        for solid in (True, False):
            for cards in ((), (_art.flat((-4, 4), (-2, 2)), _art.upright((0, 0, 1), 8, 3)), _art.disc(6, sectors=8)):
                art = _art.Picture(reach=4, paint=lambda np, u, v: (np.ones_like(u), np.ones_like(u)), cards=cards,
                                   when=lambda np, tick, u: 1 + 0 * tick, ramp=((0, '000000'), (1, 'FFFFFF')), solid=solid)
                with self.subTest(solid=solid, cards=len(cards)), patch.object(_art.Donor, 'setting', autospec=True) as setting:
                    self.assertTrue(_art.picture(art, 'data/hd/vfx/textures/rmob/x'))
                    self.assertEqual(('AlphaMask.AlphaOnly', True) in [c.args[2:] for c in setting.call_args_list], solid)

    def test_stock_effects_and_layers(self):
        from mobs import _art
        from warden_fx import particles
        if not particles.BASE_DATA.is_dir():
            self.skipTest('the extracted game is not here')
        sand = 'env/act2/tomb/fx_act2tomb_sand_pinpoint'
        art = {'grit': _art.Stock(sand, paths={'T_FX_Noise_Dots': 'slab:b'}, edits=(
                   {'op': 'curve', 'layer': 'Sand', 'name': '__sampler_1', 'values': [1, .5, 0]},)),
               'slab': _art.Picture(reach=2, paint=lambda np, u, v: (_art.noise(np, (u + 1) / 2, (v + 1) / 2), 1 + 0 * u),
                                    when=lambda np, tick, u: 1 + 0 * tick, ramp=((0, '000000'), (1, 'FFFFFF')), flow=(0, -.5)),
               'front': _art.Layers((('slab',), ('grit', (0, .5, -1), True, .5), (sand, (0, 1, 0))), flies=True)}
        out = _art.build(example(ART=art))
        unit = json.loads(out[Path('hd/missiles/rmob_example_front.json')])
        effects = [{c['type']: c for c in e['components']} for e in unit['entities']][1:]
        self.assertEqual([(e['VfxDefinitionComponent']['filename'].rsplit('/', 1)[1], e['VfxDefinitionComponent']['hardKillOnDestroy'],
                           e['TransformDefinitionComponent']['position']['y']) for e in effects],
                         [('example_slab.particles', True, 0), ('example_grit.particles', False, .5),
                          (sand.rsplit('/', 1)[1] + '.particles', True, 1)])
        self.assertEqual([e['TransformDefinitionComponent']['scale']['x'] for e in effects], [1, .5, 1])
        self.assertEqual(len({e['id'] for e in unit['entities']}), 4)
        self.assertEqual(len({c['name'] for e in unit['entities'] for c in e['components']}), sum(len(e['components']) for e in unit['entities']))
        self.assertIn({'path': 'data/hd/vfx/textures/rmob/example_slab_b.texture'}, unit['dependencies']['textures'])
        self.assertIn(b'example_slab_b', out[Path('hd/vfx/particles/rmob/example_grit.particles')])
        with self.assertRaisesRegex(ValueError, 'has no T_FX_nothing'):
            _art.build(example(ART={'x': _art.Stock(sand, colors={'T_FX_nothing': '000000 FFFFFF'})}))
        with self.assertRaisesRegex(ValueError, 'matched nothing'):
            _art.build(example(ART={'x': _art.Stock(sand, edits=({'op': 'const', 'layer': 'Sand', 'from': [77], 'to': [1]},))}))

    def test_a_missile_starts_at_its_joint(self):
        event, = example(RELEASES={'signature': 'skull'}, effects=lambda burst: {}).events()['signature']
        self.assertEqual((event['type'], round(event['eventTimestamp'] * 25)), ('AnimationReleasePoint', 22))
        self.assertEqual(event['eventParams'][0]['value'], 'skull')
        self.assertTrue(example(RELEASES={'signature': 'tail'}).problems)
        self.assertTrue(example(RELEASES={'walk': 'skull'}).problems)

    def test_dark_parts_of_a_floor_picture_are_solid(self):
        from mobs import _art
        from warden_fx import particles
        if not particles.BASE_DATA.is_dir():
            self.skipTest('the extracted game is not here')
        solid = {}
        for art in (_art.Count(7.5, (10, 20)), _art.Tooth(1.5, 15), _art.Arc(4.4, 16), _art.Blade(9)):
            with patch.object(_art.Donor, 'setting', autospec=True) as setting:
                _art.picture(art, 'data/hd/vfx/textures/rmob/x')
            solid[type(art).__name__] = ('AlphaMask.AlphaOnly', True) in [c.args[2:] for c in setting.call_args_list]
        # A Blade hides and shows its pieces through their brightness instead.
        self.assertEqual(solid, {'Count': True, 'Tooth': True, 'Arc': True, 'Blade': False})

    def test_a_mesh_that_changes_its_size_keeps_the_rest_of_the_index(self):
        with patch('sys.path', [os.environ.get('D2RR_MODELS') or 'C:/dev/d2r/d2rr-models', *sys.path]):
            try:
                import d2rr.lod_desc
                from mobs import _art
            except ImportError as e:
                self.skipTest(str(e))
        name, small, large = 'data/hd/vfx/meshes/rmob/test.model', (-1, -1, -1, 1, 1, 1), (-2, -2, -2, 2, 2, 2)
        with TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / 'hd').mkdir()
            for end in ('.bin', '.json'):
                file = f'{_art.MODEL_INDEX}{end}'
                (data / file).write_bytes((mobs.REPO / 'data' / file).read_bytes())
            read = (data / f'{_art.MODEL_INDEX}.bin').read_bytes
            self.assertEqual(_art.register(data, {name: small}), [name])
            first = read()
            self.assertEqual(_art.register(data, {name: large}, check=True), [name])
            self.assertEqual(read(), first)
            self.assertEqual(_art.register(data, {name: large}), [name])
            self.assertEqual(_art.register(data, {name: large}), [])
            self.assertNotEqual(read(), first)
            _art.register(data, {name: small})
            self.assertEqual(read(), first)

    def test_a_copied_link_table_is_read(self):
        clips = {c: dict(frames=n, hit=self.creature.LINK.contacts.get(c)) for c, n in self.creature.LINK.clips.items()}
        table = dict(code='GM', weapon='2hs', scale=.9, clips=clips, bones=['root', 'skull'], velocity=[8, 10])
        with TemporaryDirectory() as folder, patch.object(mobs, 'LINKS', Path(folder)):
            for points in ({}, {'points': {'signature': {'23': [.5, 0, 1]}}}):
                (Path(folder) / 'example.json').write_text(json.dumps(table | points))
                link = mobs.Link.read('example', body='goatman5')
                self.assertEqual(replace(link, points={}),
                                 replace(self.creature.LINK, scale=.9, velocity=(8, 10)))
                self.assertEqual(link.points, {'signature': {23: (.5, 0, 1)}} if points else {})

    def test_effects_keep_their_true_size_at_any_unit_scale(self):
        from mobs import _art
        from warden_fx import particles
        if not particles.BASE_DATA.is_dir():
            self.skipTest('the extracted game is not here')
        circle, crack = _art.Count(7.5, beats=(3,)), _art.Crack(4.)
        for scale in (.7, .9, 1., 1.25, 1.6):
            creature = example(LINK=replace(self.creature.LINK, scale=scale), effects=lambda burst: {
                'signature': [burst(2, 'x', 'root', x=.67, z=1.06)]})
            for takes in (False, True):
                with self.subTest(scale=scale, takes=takes), patch.object(mobs, 'EFFECTS_TAKE_UNIT_SCALE', takes):
                    grown = scale if takes else 1
                    for art in (circle, crack):
                        raw = _art.picture(art, 'x', creature.LINK.effect_scale)
                        size = art.reach / art.mesh[1] / grown
                        # Four copies: PC and PS5, each in the layer and in the code that spawns it.
                        self.assertEqual(raw.count(_art.row(size)), 4)
                    offset, = [p['value'] for e in creature.particles()['signature'] for p in e['eventParams']
                               if p['parameterName'] == 'translationOffset']
                    self.assertAlmostEqual(offset['x'] * grown, .67)
                    self.assertAlmostEqual(offset['z'] * grown, 1.06)

    def test_a_theme_takes_one_creature(self):
        with mobs.only(self.creature, example('other')), self.assertRaisesRegex(SystemExit, 'both claim'):
            mobs.creatures()


class RowOrder(unittest.TestCase):
    def test_no_older_row_has_moved(self):
        for bank in (gen.EXCEL, gen.EXCEL / 'base'):
            tables = {name: gen.Table(bank / (name + '.txt')) for name in _checks.ORDERED}
            self.assertEqual(_checks.order_problems(tables), [], bank)

    def test_a_moved_row_is_noticed(self):
        tables = {name: gen.Table(gen.EXCEL / (name + '.txt')) for name in _checks.ORDERED}
        tables['skills'].rows.insert(500, list(tables['skills'].rows[0]))
        self.assertRegex(' '.join(_checks.order_problems(tables)), 'skills row 500')


@unittest.skipUnless(mobs.keys(), 'no creature modules in scripts/maps/mobs yet')
class Creatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.creatures = mobs.creatures()
        cls.banks = {bank: {name: gen.Table(bank / (name + '.txt')) for name in (*_checks.ORDERED, 'monseq', 'levels')}
                     for bank in (gen.EXCEL, gen.EXCEL / 'base')}
        cls.tables = cls.banks[gen.EXCEL]
        cls.hd = json.loads((gen.REPO / 'data/hd/missiles/missiles.json').read_bytes())

    def test_rows_themes_and_names(self):
        names = gen.load_strings('monsters.json')
        for bank, tables in self.banks.items():
            for creature in self.creatures:
                with self.subTest(creature.key, bank=bank.name):
                    self.assertEqual(_checks.row_problems(creature, tables, self.hd), [])
                    self.assertEqual(_checks.theme_problems(creature.THEME, tables), [])
                    self.assertEqual(_checks.name_problems(creature, names), [])
                    self.assertEqual(_checks.effect_problems(creature), [])

    def test_only_a_buff_ring_touches_its_own_side(self):
        """Dirgedrum's ring shipped with CollideFriend 0 once: it flew through every ally and buffed none."""
        table = gen.Table(gen.EXCEL / 'missiles.txt')
        friend, hit = table.col('CollideFriend'), table.col('pSrvHitFunc')
        for key, name, value, problem in (('dirgedrum', 'surge', '0', 'never touches it'),
                                          ('shroudray', 'crescent', '1', 'would hit its own side')):
            row = table.find(0, f'rmob_{key}_{name}')
            self.assertEqual(row[hit] == _checks.BUFFS, value == '0')
            row[friend] = value
            creature = next(c for c in self.creatures if c.key == key)
            found = _checks.row_problems(creature, {**self.tables, 'missiles': table}, self.hd)
            self.assertEqual([p for p in found if problem not in p], [])
            self.assertEqual(len(found), 1)

    def test_the_header_names_the_compiled_ids(self):
        header = gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        body = header.split('PopulationProfiles[ThemeCount]')[1].split('= {', 1)[1].split('};', 1)[0]
        lines = [re.findall(r'\{ ([\d, ]+) \}', line) for line in body.strip().splitlines()]
        ids = gen.monster_indices(self.tables['monstats'])
        for theme, variants in zip(cfg.THEMES, lines, strict=True):
            creature = mobs.creature_of(theme['key'])
            self.assertEqual(len(variants), len(cfg.EXPANSION_POPULATIONS))
            for profile in variants:
                profile = list(map(int, profile.split(',')))
                if creature:
                    self.assertEqual(profile.index(ids[creature.id]), len(profile) - 2, creature.key)

    def test_installed_files(self):
        for creature in self.creatures:
            with self.subTest(creature.key):
                if not _checks.has_assets(creature):
                    self.skipTest(f'{creature.id} has no HD unit yet: apply its model, then run stage_mobs.py')
                self.assertEqual(_checks.asset_problems(creature, self.tables, self.hd), [])

    def test_other_models_keep_their_lod_records(self):
        now = _checks.lod_records((gen.REPO / LOD_INDEX).read_bytes())
        mine = {_checks.lod_key(f'data/hd/character/enemy/{c.id}/torso.model') for c in self.creatures}
        if not mine & now.keys():
            self.skipTest('no map monster model is registered yet')
        saved = subprocess.run(['git', 'show', 'HEAD:' + LOD_INDEX], cwd=gen.REPO, capture_output=True)
        if saved.returncode:
            self.skipTest('needs git to read the committed LOD index')
        older = {k: v for k, v in _checks.lod_records(saved.stdout).items() if k not in mine}
        self.assertGreater(len(older), 1000)
        self.assertEqual({k: now.get(k) for k in older}, older)


if __name__ == '__main__':
    unittest.main()
