"""Offline checks for the shipped Hellrift data. No Blender or running game needed."""
import json
from pathlib import Path
import unittest
import apply_underwrought as brood

ROOT = brood.ROOT


def read(path):
    return json.loads((ROOT/path).read_bytes())


class UnderwroughtTests(unittest.TestCase):
    def test_entrances_and_contacts(self):
        contacts = {'nj': ('attack2', 8, 30), 'cb': ('slam_a2', 9, 46), 'cg': ('attack2', 5, 38)}
        for family in brood.FAMILIES:
            for role, short in enumerate(brood.ROLES):
                key = brood.key(family, role)
                with self.subTest(key=key):
                    base = Path('data/hd/character/enemy')/key
                    skeleton = (ROOT/base/'skeleton'/(key+'.skeleton')).read_bytes()
                    timeline = read(base/'animation/combined.timelines')
                    clips = timeline['timelines']
                    particles = {p['path'] for p in timeline['dependencies']['particles']}
                    attack, contact, duration = contacts[short]
                    self.assertEqual(round(clips['emerge']['duration']*25), duration)
                    self.assertTrue(min(e['eventTimestamp'] for e in clips['emerge']['animationEvents']) <= .2)
                    self.assertTrue(any(e['eventTimestamp']==contact/25 for e in clips[attack]['animationEvents']))
                    for clip, track in clips.items():
                        last = 0
                        for event in track['animationEvents']:
                            self.assertIn(clip, ('emerge','attack1','attack2','slam_a1','slam_a2','death'))
                            self.assertGreaterEqual(event['eventTimestamp'], last)
                            self.assertLess(event['eventTimestamp'], track['duration'])
                            last = event['eventTimestamp']
                            params = {a['parameterName']:a['value'] for a in event['eventParams']}
                            if event['type']=='SpawnVFX':
                                self.assertIn(params['filename'], particles)
                                self.assertIn(params['boneName'].encode()+b'\0', skeleton)
                            else:
                                self.assertEqual(event['type'], 'PlaySoundById')
                                self.assertTrue(params['id'])
                    self.assertFalse(clips['dead']['animationEvents'])

    def test_projectile_budget(self):
        mapping = read('data/hd/missiles/missiles.json')
        ids = set()
        for family in brood.FAMILIES:
            for i, move in enumerate(brood.MOVES[family]):
                key = brood.projectile(family, i)
                self.assertEqual(mapping[key], key)
                shot = read('data/hd/missiles/'+key+'.json')
                components = []
                for entity in shot['entities']:
                    self.assertNotIn(entity['id'], ids)
                    ids.add(entity['id'])
                    components.extend(entity['components'])
                lit = move[1]==1 and i==2
                self.assertEqual(sum(c['type']=='PointLightDefinitionComponent' for c in components), int(lit))
                effects = [c for c in components if c['type']=='VfxDefinitionComponent']
                self.assertEqual(len(effects), 2 if lit else 1)
                for fx in effects:
                    self.assertTrue((ROOT/fx['filename']).is_file())
                    self.assertTrue(fx['hardKillOnDestroy'])

    def test_table_links(self):
        project = brood.StudioProject(ROOT)
        def table(name):
            h, _, data = brood.read(project,name)
            return {k:dict(zip(h,r)) for k,r in data.items()}
        monsters, skills, bolts = map(table, ('monstats','skills','missiles'))
        self.assertFalse(skills['s2_cairn_rise']['stsound'])
        for stock in brood.TEST:
            self.assertNotEqual(monsters[stock]['Skill1'], 's2_cairn_rise')
        for family in brood.FAMILIES:
            for role, move in enumerate(brood.MOVES[family]):
                key = brood.key(family,role)
                monster = monsters[key]
                self.assertEqual(monster['Skill1'], 's2_cairn_rise')
                self.assertEqual(monster['Sk1mode'], brood.RISES[role])
                skill = skills[monster['Skill2']]
                self.assertEqual(skill['monanim'], 'A2')
                missile = brood.projectile(family,role)
                for side in ['srv','clt']:
                    self.assertEqual(skill[side+'missile'+('' if move[1]==1 else 'a')], missile)
                self.assertEqual(bolts[missile]['Skill'], monster['Skill2'])
                self.assertEqual(int(skill['SrcDam']), move[4])
                self.assertFalse(bolts[missile]['MaxDamage'])
                self.assertFalse(bolts[missile]['ExplosionMissile'])


if __name__=='__main__':
    unittest.main()
