"""Offline checks for the shipped Hellrift data. No Blender or running game needed."""
import csv
import io
import json
from statistics import median
import audit_hellrifts
from pathlib import Path
import unittest
import apply_underwrought as brood

ROOT = brood.ROOT


def read(path):
    return json.loads((ROOT/path).read_bytes())


class UnderwroughtTests(unittest.TestCase):
    def test_campaign_progression(self):
        output = io.StringIO()
        audit_hellrifts.audit(output)
        rows = list(csv.DictReader(io.StringIO(output.getvalue())))
        cfg = read('data/global/season2/crafting_config.json')['fissures']
        self.assertEqual(cfg['rewardTierKillThresholds'], [0,8,18,30])
        expected = {
            'opening': (2,1,3,4,55), 'late': (2,2,4,6,65),
            '2': (3,3,6,8,75), '3': (3,4,8,10,85),
            '4': (4,5,10,13,95), '5': (5,6,12,16,105),
            'Nightmare': (5,7,15,20,115), 'Hell': (5,8,18,25,None),
        }
        for diff in ('Normal','Nightmare','Hell'):
            ids = [int(r['Area ID']) for r in rows if r['Difficulty']==diff]
            self.assertEqual(sorted(ids), sorted(set(range(2,132))-set(cfg['campaignExcludedAreaIds'])))
        ratios = {}
        for row in rows:
            stage = row['Difficulty']
            if stage=='Normal':
                stage = row['Act']
                if stage=='1':
                    stage = 'opening' if int(row['Area level'] or 7)<7 else 'late'
            with self.subTest(area=row['Area ID'],stage=stage):
                self.assertEqual(tuple(int(row[k]) for k in ('Wave size','2 offers','3 offers','Early finish')),
                                 expected[stage][:4])
                self.assertGreaterEqual(int(row['Minimum timer (s)'])-float(row['Earliest final wave (s)']),3)
                self.assertEqual(row['Roster']=='base', stage=='Hell')
                self.assertEqual(int(row['Local copies per wave'])+int(row['Underwrought per wave']),
                                 int(row['Wave size']))
                if row['Local median HP midpoint'] and stage in ('Nightmare','Hell'):
                    limit=1.26 if stage=='Nightmare' else 1.41
                    self.assertLessEqual(float(row['Local copy highest HP']),limit*float(row['Local median HP midpoint']))
                if row['Rift/local HP %']:
                    ratios.setdefault(stage,[]).append(float(row['Rift/local HP %']))
        for stage, values in expected.items():
            if values[4]:
                self.assertAlmostEqual(median(ratios[stage]),values[4],delta=1)
        self.assertEqual({r['Roster'] for r in rows},set(brood.ROSTERS)|{'base'})

    def test_mixed_pools(self):
        project=brood.StudioProject(ROOT)
        h,rows,_=brood.read(project,'monstats')
        roster=[dict(zip(h,r)) for r in rows if r[0] and r[0]!='Expansion']
        src={m['Id']:m for m in roster}
        hd=read('data/hd/character/monsters.json')
        seen=set()
        for b in brood.mixed_bands(project):
            self.assertTrue(1<=len(b['locals'])<=4)
            self.assertEqual(len(b['locals']),len(set(b['locals'])))
            if 2 in b['areaIds']:
                self.assertEqual([roster[i]['Id'] for i in b['locals']],
                                 ['s2_local_zombie1','s2_local_fallen1','s2_local_quillrat1'])
            if b.get('normalAct')==1 and b['kills']==[1,3,4]:
                self.assertNotIn('guest',b)
            if 'guest' in b:
                guest=roster[b['guest']]
                self.assertEqual(guest['demon'],'1')
                self.assertIn(guest['AI'],('Goatman','CorruptRogue','Minion'))
                self.assertNotIn(b['guest'],b['locals'])
            for index in b['locals']+([b['guest']] if 'guest' in b else []):
                m=roster[index]
                seen.add(m['Id'])
                self.assertTrue(m['Id'].startswith(brood.LOCAL_PREFIX))
                self.assertEqual(index,int(m['*hcIdx']))
                name=m['Id'].removeprefix(brood.LOCAL_PREFIX)
                self.assertEqual(hd[m['Id']],hd[name])
                self.assertEqual(m['AI'],src[name]['AI'])
                self.assertIn(m['AI'],brood.MELEE|brood.RANGED)
                self.assertFalse(name.startswith(('rmap_','bonefetish')))
                self.assertNotEqual(m['Skill1'],'CountessFirewall')
                self.assertEqual((m['MinGrp'],m['MaxGrp']),('1','1'))
                for field in ('boss','npc','spawn','minion1','minion2','MonProp','deathDmg','SplEndDeath'):
                    self.assertIn(m[field],('','0'),(name,field))
                if not b['difficulty']:
                    self.assertLessEqual(int(m['Level']),int(b['roster'][1:]))
                    if b['normalAct']==1:
                        self.assertEqual(m['DamageRegen'],'0')
                        self.assertEqual(m['El1Pct'],'0')
        for source in (hd,src):
            self.assertEqual(seen,{k for k in source if k.startswith(brood.LOCAL_PREFIX)})

    def test_tints(self):
        project=brood.StudioProject(ROOT)
        h,states,_=brood.read(project,'states')
        transforms=read('data/hd/global/palette/transforms.json')['transforms']
        families=read('scripts/season2/season2_visuals.json')['fissure_families']
        for i,family in enumerate(families):
            state=dict(zip(h,states[309+i]))
            self.assertEqual(int(state['*ID']),309+i)
            self.assertEqual(state['state'],'s2_rift_'+family['key'])
            self.assertTrue(state['overlay1'])
            self.assertLess(int(state['colorpri']),70)
            for k in ('skill','stat','group','aura','onsound','active','curse','setfunc','remfunc'):
                self.assertFalse(state[k])
            shift=transforms[int(state['colorshift'])-1]
            self.assertEqual(shift['name'],state['state'])
            rgb=family['palette']['primary_rgba'][:3]
            self.assertEqual([round(255*shift['colorTint'][k]) for k in 'xyz'],rgb)
            self.assertEqual([int(state['light-'+k]) for k in 'rgb'],rgb)

    def test_normal_monsters_and_provider_bindings(self):
        project = brood.StudioProject(ROOT)
        for stem in ('monstats','skills','missiles'):
            self.assertEqual(project.native_bytes(brood.PREFIX+stem+'.txt'),
                             project.native_bytes(brood.PREFIX+'base/'+stem+'.txt'))
        ai = brood.read(project,'monai')[1]
        self.assertEqual([ai[i][0] for i in (7,14)], ['Brute','QuillRat'])
        h, rows, lookup = brood.read(project,'monstats')
        monsters = {k:dict(zip(h,r)) for k,r in lookup.items()}
        mapping = read('data/hd/character/monsters.json')
        expected = {brood.key(f,i)+tag for f in brood.FAMILIES for i in range(3)
                    for tag in ['']+['_'+k for k in brood.ROSTERS]}
        for source in (monsters, mapping):
            self.assertEqual({key for key in source if key.startswith(('s2_nj_','s2_cb_','s2_cg_'))},expected)
        for compiled,row in enumerate(r for r in rows if r[0] and r[0]!='Expansion'):
            if row[0].startswith(('s2_nj_','s2_cb_','s2_cg_')):
                self.assertEqual(int(row[h.index('*hcIdx')]), compiled, row[0])
        for family in brood.FAMILIES:
            for role in range(3):
                base = brood.key(family,role)
                for tag in brood.ROSTERS:
                    name = f'{base}_{tag}'
                    m = monsters[name]
                    self.assertEqual(mapping[name],base)
                    self.assertEqual(m['MonStatsEx'],base)
                    self.assertEqual(m['AI'],'QuillRat' if role==2 else 'Brute')
                    if tag.startswith('nm'):
                        self.assertEqual(m['Skill2'],monsters[base]['Skill2'])
                        self.assertGreater(int(m['MinHP(N)']),0)
                        self.assertLessEqual(int(m['MinHP(N)']),int(m['MaxHP(N)']))
                        continue
                    level = int(tag[1:])
                    self.assertEqual(int(m['Level']),level)
                    pool = next(pool for group in brood.NORMAL.values() for _,lvl,_,pool in group if lvl==level)
                    self.assertEqual(m['TreasureClass'],monsters[pool[0]]['TreasureClass'])
                    self.assertTrue(0 < int(m['minHP']) <= int(m['maxHP']))
                    if level<13:
                        self.assertEqual(m['DamageRegen'],'0')
                        self.assertEqual(m['Sk2lvl'],'1')
                        self.assertFalse(int(m['El1Pct'] or 0))
                    if level>=26:
                        for field in ('DamageRegen','Sk2lvl','El1Pct','AC','A1TH'):
                            self.assertEqual(m[field],monsters[base][field])
        skills, missiles = (brood.read(project,n) for n in ('skills','missiles'))
        for role in range(3):
            base = brood.key('coven',role)
            cast = monsters[base+'_l1']['Skill2']
            bolt = base+'_early_m'
            s = dict(zip(skills[0],skills[2][cast]))
            self.assertEqual(s['HitShift'],'2')
            self.assertEqual(s['srvmissilea'],bolt)
            self.assertEqual(missiles[2][bolt][missiles[0].index('Skill')],cast)
            self.assertEqual(read('data/hd/missiles/missiles.json')[bolt],base+'_m')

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
