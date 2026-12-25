"""Code-only checks for the Season 2 HD combat assets, including exported skinning."""
import json
from pathlib import Path
import struct
import unittest

from stage_warden_models import JOB, STUDIO, bindings, table
from warden_encounters import CASTS, ENCOUNTERS, KITS
import warden_fx
from warden_fx import particles
from warden_fx.missiles import FLIGHTS


def params(event):
    return {a['parameterName']: a['value'] for a in event['eventParams']}


def folder(key):
    return Path('hd/character/enemy') / ('warden_' + key)


class Scores(unittest.TestCase):
    def test_invalid_inputs(self):
        for tick, x in ((-1, 0), (1.2, 0), (1, float('nan'))):
            with self.assertRaises(ValueError):
                warden_fx.burst(tick, 'spark', 'root', x=x)

    def test_default_package(self):
        # This test runs on a fresh checkout without Studio, the model job or base files.
        from generate_maps import EXCEL, REPO, Table
        hd = REPO / 'data/hd'
        registry = json.loads((hd / 'missiles/missiles.json').read_bytes())
        lods = json.loads((hd / 'model_lod_desc.json').read_bytes())
        skills = [row[0] for row in Table(EXCEL / 'skills.txt').rows]
        monsters = Table(EXCEL / 'monstats.txt')
        for key, flight in FLIGHTS.items():
            name = 'warden_' + key
            actor = REPO / 'data' / folder(key)
            with self.subTest(warden=key):
                self.assertIn(f'data/hd/character/enemy/{name}/torso.model', lods)
                for level in range(4):
                    self.assertTrue((actor / f'torso_lod{level}.model').is_file())
                self.assertTrue((actor / 'skeleton' / (name + '.skeleton')).is_file())
                self.assertTrue((actor / 'animation/combined.animations').is_file())
                body = json.loads((actor.parent / (name + '.json')).read_bytes())
                scale, = [c['scale'] for c in body['entities'][0]['components'] if c['type'] == 'TransformDefinitionComponent']
                self.assertEqual(scale, {'x': 1.5, 'y': 1.5, 'z': 1.5})
                machine = json.loads((actor / (name + '_state_machine.json')).read_bytes())
                # Every sequence slot needs a state of its own, or there is no clip to play.
                boss = monsters.find(0, f'rmap_{key}_boss')
                slot = lambda i: (boss[monsters.col(f'Skill{i}')], boss[monsters.col(f'Sk{i}mode')])
                clips = {number: clip for number, clip in filter(None, KITS[key]) if clip}
                played = {used: clips.get(i) for i, (used, mode) in ((i, slot(i)) for i in range(1, 9))
                          if mode.startswith('seq_')}
                states = [state for state in machine['states'] if state['modeId'] == 14]
                bound = {s['skillIndex']: s['animationBindings']['hth'] for s in states}
                self.assertEqual(set(bound), {skills.index(used) for used in played})
                self.assertEqual(len(states), len(bound))
                for used, clip in played.items():
                    if clip:
                        self.assertEqual(bound[skills.index(used)], [clip], used)
                if key not in CASTS:
                    self.assertEqual(bound[skills.index('rwarden_pose_sq')], ['signature'])
                ids = [s['stateId'] for s in machine['states']]
                self.assertEqual(ids, list(range(len(ids))))
                self.assertEqual([g['from'] for g in machine['transitions']], ids)
                for group in machine['transitions']:
                    self.assertEqual(sorted(t['to'] for t in group['settings']), ids)
                tracks = json.loads((actor / 'animation/combined.timelines').read_bytes())['timelines']
                for clip in ('attack1', 'attack2', 'cast', 'signature'):
                    events = tracks[clip]['animationEvents']
                    self.assertTrue(events and all(e['type'] == 'SpawnVFX' for e in events))
                self.assertEqual(registry['rmap_' + flight.missile], name)
                unit = json.loads((hd / 'missiles' / (name + '.json')).read_bytes())
                path = f'data/hd/vfx/particles/wardens/{key}.particles'
                self.assertIn({'path': path}, unit['dependencies']['particles'])
                self.assertTrue((REPO / path).is_file())
                textures = [t['path'] for t in unit['dependencies']['textures'] if '/wardens/' in t['path']]
                self.assertTrue(textures and all((REPO / p).is_file() for p in textures))

    def test_roster(self):
        self.assertEqual(set(FLIGHTS), set(ENCOUNTERS))
        self.assertEqual(len({v.missile for v in FLIGHTS.values()}), 10)
        self.assertEqual(len({v.colors for v in FLIGHTS.values()}), 10)
        self.assertEqual(len({v.effect for v in FLIGHTS.values()}), 10)


@unittest.skipUnless((JOB / 'report.json').is_file() and STUDIO.is_dir() and particles.BASE_DATA.is_dir(),
                     'Requires the offline model export, d2rl Studio build and extracted VFS')
class WardenEffects(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.output = bindings()
        cls.wardens = json.loads((JOB / 'report.json').read_bytes())['wardens']

    def test_combat_only_and_contact(self):
        for key, w in self.wardens.items():
            path = folder(key) / 'animation/combined.timelines'
            actual = json.loads(self.output[path])
            before = json.loads((JOB / 'data' / path).read_bytes())
            for name, track in actual['timelines'].items():
                with self.subTest(key=key, clip=name):
                    if name not in w['combatCues']:
                        self.assertEqual(track, before['timelines'][name])
                        continue
                    events = track['animationEvents']
                    self.assertEqual(len(events), len({e['name'] for e in events}))
                    times = [e['eventTimestamp'] for e in events]
                    self.assertEqual(times, sorted(times))
                    self.assertGreaterEqual(min(times), 0)
                    self.assertLess(max(times), track['duration'])
                    hit = sorted(map(int, w['combatCues'][name]))[1]
                    self.assertIn(hit / 25, times)
                    for e in events:
                        self.assertEqual(e['type'], 'SpawnVFX')
                        self.assertFalse(e['isCritical'])
                        self.assertIn({'path': params(e)['filename']}, actual['dependencies']['particles'])
                    self.assertEqual(dict(track, animationEvents=[]), before['timelines'][name])

    def test_missile_bindings_and_dependencies(self):
        registry = Path('hd/missiles/missiles.json')
        updated = json.loads(self.output[registry])
        original = json.loads((STUDIO / registry).read_bytes())
        monsters = {r['Id']: r for r in table('monstats')}
        skills = {r['skill']: r for r in table('skills')}
        ids = set()
        for key, flight in FLIGHTS.items():
            missile = 'rmap_' + flight.missile
            kit = [monsters[f'rmap_{key}_boss'][f'Skill{number}'] for number, _ in filter(None, KITS[key])]
            self.assertTrue(any(missile == value for source in kit for field, value in skills[source].items()
                                if field.startswith('srvmissile')))
            name = updated[missile]
            self.assertEqual(name, 'warden_' + key)
            unit = json.loads(self.output[Path(f'hd/missiles/{name}.json')])
            old = json.loads((particles.BASE_DATA / 'hd/missiles' / (flight.base + '.json')).read_bytes())
            self.assertEqual([e['components'] for e in unit['entities'][:-1]],
                             [e['components'] for e in old['entities']])
            for e in unit['entities']:
                self.assertNotIn(e['id'], ids)
                ids.add(e['id'])
            trail = unit['entities'][-1]
            emitter, = [c for c in trail['components'] if c['type'] == 'VfxDefinitionComponent']
            self.assertTrue(emitter['hardKillOnDestroy'])
            vfs = emitter['filename']
            self.assertIn({'path': vfs}, unit['dependencies']['particles'])
            path = Path(vfs[5:])
            refs = particles.extract_particle_strings(self.output[path])
            template = STUDIO / f'hd/vfx/particles/season2/boss_{flight.effect}.particles'
            previous = particles.extract_particle_strings(template.read_bytes())
            self.assertEqual(len(refs), len(previous))
            edits = [(a, b) for a, b in zip(previous, refs) if a != b]
            self.assertEqual({Path(a).stem for a, _ in edits}, set(flight.gradients))
            for _, new in edits:
                self.assertIn({'path': new}, unit['dependencies']['textures'])
                data = self.output[Path(new[5:])]
                magic, fmt, width, height = struct.unpack_from('<4I', data)
                self.assertEqual((magic, fmt), (particles.RGBA_TEX_MAGIC, particles.RGBA_TEX_FORMAT))
                self.assertEqual(len(data), 44 + 4 * width * height)
        # Includes all steam, warning, strike, death, stock and Season 2 bindings.
        self.assertEqual(updated, original)

    def test_reject_missing_dependency(self):
        output = self.output.copy()
        del output[Path('hd/vfx/particles/wardens/desert.particles')]
        with self.assertRaisesRegex(ValueError, 'desert.particles'):
            warden_fx.validate(output, STUDIO, JOB / 'data/hd/model_lod_desc.json')

    def test_joint_placements(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest('NumPy is required for the mesh check')
        for key in self.wardens:
            work = JOB.parents[1] / ('warden_' + key) / 'work'
            if not (work / 'decoded.npz').exists():
                self.skipTest('The mesh check needs the local rig work files')
            timeline = json.loads(self.output[folder(key) / 'animation/combined.timelines'])
            with np.load(work / 'bind.npz') as bind, np.load(work / 'decoded.npz') as mesh, \
                    np.load(work / 'playback.npz') as playback:
                joints = bind['names'].tolist()
                self.assertEqual(joints, mesh['joint_names'].tolist())
                inverse = np.linalg.inv(bind['rest'])
                points = np.c_[mesh['pos'], np.ones(len(mesh['pos']))]
                weights = mesh['weights']
                indices = np.where(weights > 0, mesh['joints'], 0)
                for clip, track in timeline['timelines'].items():
                    if not track['animationEvents']:
                        continue
                    poses = playback[clip]
                    previous = None
                    for event in track['animationEvents']:
                        tick = round(25 * event['eventTimestamp'])
                        p = params(event)
                        bone = p['boneName']
                        position = [p['translationOffset'][k] for k in 'xyz'] + [1.]
                        pose = poses[tick]
                        # Playback uses row vectors and world-space joint matrices.
                        xyz = (position @ pose[joints.index(bone)])[:3]
                        label = (key, clip, tick, bone)
                        self.assertGreaterEqual(xyz[1], -.03, label)
                        if bone == 'root' and key != 'frozen':
                            # Deliberately planted sand ridges, claw prints and ash.
                            self.assertAlmostEqual(xyz[1], 0., places=3, msg=label)
                            self.assertLess(np.linalg.norm(xyz), 9., label)
                            continue
                        if tick != previous:
                            skin = inverse @ pose
                            vertices = sum(np.einsum('ij,ijk->ik', points, skin[indices[:, i], :, :3])
                                           * weights[:, i, None] for i in range(weights.shape[1]))
                            previous = tick
                        distance = np.linalg.norm(vertices - xyz, axis=1).min()
                        # A long flat sword or arrow can have sparse vertices.
                        self.assertLess(distance, .65, label)
