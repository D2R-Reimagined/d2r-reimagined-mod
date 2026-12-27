"""Validate the installed HD inputs and decode every generated LOD with d2rr."""
import json
import unittest
import numpy as np
import build_player_rigs as rigs
from d2rr.lod_desc import LodDesc
from d2rr import anim
import player_motion as motion

PLAYER = rigs.MOD_DATA / rigs.ROOT


class PlayerRigs(unittest.TestCase):
    def test_combinations_preserve_class(self):
        for cls in rigs.RIGS:
            base = json.loads((PLAYER/f'{cls}.json').read_bytes())
            self.assertEqual(len(rigs.RIG_NAMES),9)
            self.assertEqual({path.name for path in PLAYER.glob(f'{cls}_mtx*.json')},
                             {f'{cls}_mtx_{name}.json' for name in rigs.RIG_NAMES.values()})
            for mask,name in rigs.RIG_NAMES.items():
                with self.subTest(cls=cls,mask=mask):
                    doc = json.loads((PLAYER/f'{cls}_mtx_{name}.json').read_bytes())
                    self.assertEqual(doc,rigs.variant(cls,mask))
                    self.assertEqual(doc['entities'][1:len(base['entities'])],base['entities'][1:])
                    root = doc['entities'][0]['components']
                    for path in (root[0]['state_machine_filename'],root[1]['filename']):
                        self.assertIn('/mtx/'+cls+'/',path)
                        self.assertTrue((rigs.MOD_DATA.parent/path).is_file())
                    self.assertEqual(len(doc['entities']),len({e['id'] for e in doc['entities']}))
                    added = doc['entities'][len(base['entities']):]
                    lights = [e for e in added if e['components'][-1]['type']=='PointLightDefinitionComponent']
                    moth_lights = [motion.DRIFT]*2 if cls=='druid' else [motion.MOTHS[0],motion.MOTHS[3]]
                    self.assertEqual([e['components'][1]['targetbone'] for e in lights],
                                     (list(motion.WINGS) if mask&1 else []) + ([motion.BLADES[1]] if mask&2 else []) +
                                     (list(motion.shards(cls)) if mask&4 else []) + (moth_lights if mask&8 else []))
                    meshes = [e for e in added if e not in lights]
                    maps = {tex['path'] for tex in doc['dependencies']['textures']}
                    for index,material in enumerate(rigs.ITEM_TEX):
                        self.assertEqual(set(material.values())<=maps,bool(mask&(1<<index)))
                    self.assertEqual(len(meshes),mask.bit_count())
                    for entity in meshes:
                        component, = entity['components']
                        self.assertEqual(component['type'],'ModelDefinitionComponent')
                        self.assertEqual(component['lightMask'],19)
                        self.assertEqual(component['shadowMask'],3)
                        self.assertIn(dict(path=component['filename']),doc['dependencies']['models'])

    def test_mesh_bindings(self):
        lods = LodDesc((rigs.MOD_DATA/'hd/model_lod_desc.bin').read_bytes())
        desc = json.loads((rigs.MOD_DATA/'hd/model_lod_desc.json').read_bytes())
        for cls,(bone,clearance,dy) in rigs.RIGS.items():
            for i,item in enumerate(rigs.ITEMS):
                key = f'data/{rigs.DIR}/{cls}/{item}/{item}.model'
                record = lods.record(lods.find(key))
                self.assertEqual(record['mask'],62)
                self.assertEqual(desc[key]['lods'],62)
                for level in range(5):
                    with self.subTest(cls=cls,item=item,level=level):
                        model = rigs.D2RModel(str(PLAYER/f'mtx/{cls}/{item}/{item}_lod{level}.model'))
                        # Unused slots have one degenerate triangle per material group.
                        mesh, = [m for m in model.meshes if np.any(model.decode(m)['faces'])]
                        data = model.decode(mesh)
                        self.assertEqual(rigs.build.render_layer(mesh),1)
                        np.testing.assert_allclose(data['weights'].sum(axis=1),1,atol=1e-6)
                        used = {mesh.bone_names[k] for k in data['joints'][data['weights']>0]}
                        drivers = (set(motion.WINGS)|{bone},set(motion.BLADES)|{bone},
                                   set(motion.orbit_joints(cls)),set(motion.swarm(cls)))[i]
                        self.assertEqual(used,drivers)
                        self.assertTrue(used.issubset({b['name'] for b in model.skeleton(mesh.models[0])}))
                        self.assertGreater(np.ptp(data['pos'][:,2]),.4)
                        anchor = next(b['world'][3,:3] for b in model.skeleton(mesh.models[0]) if b['name']==bone)
                        expected = rigs.geometry(i,level)
                        height = dy + (motion.WING_LIFT if i==0 else 0)
                        origin = anchor+[0,height,-clearance] if i<2 else motion.aura_origin(anchor,dy)
                        pos = expected['pos'] + origin
                        self.assertLess(np.abs(pos).max(),mesh.vertex_scale)
                        np.testing.assert_allclose(data['pos'],pos,atol=.0002)
                        np.testing.assert_array_equal(data['faces'],expected['faces'])
                        self.assertTrue(np.all(np.linalg.norm(data['nrm'],axis=1)>.97))
                        for channel in ('AlbedoTexture','NormalTexture','ORMTexture'):
                            path = rigs.ITEM_TEX[i][channel]
                            self.assertEqual(mesh.texture_set()[channel],path)
                            self.assertTrue((rigs.MOD_DATA.parent / path).is_file())

    def test_wing_dimensions_and_detail(self):
        # Compare to the first released pair in bind space.
        last = 40000
        for lod in range(5):
            data = rigs.geometry(0,lod)
            ratio = np.ptp(data['pos'][:,:2],axis=0)/[8.856,4.304]
            np.testing.assert_allclose(ratio,[1.2,1.2],atol=.025)
            self.assertLess(len(data['faces']),last)
            last = len(data['faces'])
            np.testing.assert_allclose((data['nrm']*data['tan'][:,:3]).sum(1),0.,atol=.0001)
            self.assertTrue(((data['uv']>0)&(data['uv']<1)).all())

    def test_blade_separation_and_transitions(self):
        src = rigs.geometry(1,0)
        t = np.linspace(0,1,81)
        drivers = np.asarray(src['drivers'])
        samples = [src['pos'][drivers==n] for n in motion.BLADES]
        rest = None
        for clip,seconds in [('townneutral',2.1),('neutral',4.1),('run',.43),('walk',.87),
                             ('attack1',.58),('cast',.72),('block',.2)]:
            tracks = np.stack([motion.choreograph(n,t,seconds,np.zeros(3),0.,0.,'hth_'+clip)
                               for n in motion.BLADES])
            if rest is None:
                rest = tracks[:,0]
            np.testing.assert_allclose(tracks[:,0],rest,atol=1e-6)
            np.testing.assert_allclose(tracks[:,-1],rest,atol=1e-6)
            # Project every vertex onto the normal of a line between the two
            # blades. The line follows the angle of the fan in the back view.
            for i,normal in enumerate(([1,.12,0],[1,-.12,0])):
                def extent(j):
                    projected = tracks[j]@[*normal,0]
                    return samples[j]@projected[:,:3].T + projected[:,3]
                gap = extent(i+1).min(0)-extent(i).max(0)
                self.assertGreater(gap.min(),.04,clip)

    def test_aura_detail_and_flight_paths(self):
        for item in (2,3):
            last = 24000
            for lod in range(5):
                src = rigs.geometry(item,lod)
                self.assertLess(len(src['faces']),last)
                last = len(src['faces'])
                np.testing.assert_allclose((src['nrm']*src['tan'][:,:3]).sum(1),0.,atol=.0001)
                self.assertTrue(((src['uv']>0)&(src['uv']<1)).all())
        t = np.linspace(0,1,113)
        for secs,walking,attack in ((1.93,False,False),(.53,True,False),(.58,False,True)):
            bodies = []
            for name in motion.MOTHS:
                pivot,offset,body = motion.aura_motion(name,t,secs,walking,attack,np.zeros(3))
                for other in bodies:
                    self.assertGreater(np.linalg.norm(pivot+offset-other,axis=1).min(),1.04)
                bodies.append(pivot+offset)
                for side in ('_l','_r'):
                    hinge,flight,flap = motion.aura_motion(name+side,t,secs,walking,attack,np.zeros(3))
                    np.testing.assert_allclose(hinge+flight,pivot+offset)
                    self.assertGreater(np.abs(flap-np.eye(3)).max(),.38)
            if walking:
                # Consecutive thirds of the gait exchange whole sectors.
                src = rigs.geometry(2,0)
                projected = []
                for name in motion.SHARDS:
                    p = src['pos'][np.asarray(src['drivers'])==name]
                    tr = motion.choreograph(name,t,secs,np.zeros(3),0.,0.,'hth_run')
                    projected.append(p@tr[[0,-1],:3,:3]+tr[[0,-1],None,3,:3])
                for i,current in enumerate(projected):
                    np.testing.assert_allclose(projected[i-1][1],current[0],atol=.0001)

    def test_orbit_follow_through(self):
        src = rigs.geometry(2,0).copy()
        wake = src['wake']
        crystal = np.asarray(src['drivers'])
        rigs.skin(src,'paladin')
        # Check the skin against a complete turn and a sector exchange.
        t = np.linspace(0,1,73)
        for clip,seconds in (('hth_townneutral',1.93),('hth_run',.53),('hth_attack1',.6)):
            tracks = np.stack([motion.choreograph(n,t,seconds,np.zeros(3),0.,0.,clip)
                               for n in motion.ORBIT])
            sectors = []
            for name in motion.SHARDS:
                selection = crystal==name
                p = src['pos'][selection]
                # Endpoints at the cage, middle and tip of each filament.
                indices = [np.argmin(abs(wake[selection]-lag)) for lag in (0,.32,.58,.83,1)]
                points = np.column_stack((p[indices],np.ones(len(indices))))
                joints = src['joints'][selection][indices]
                weights = src['weights'][selection][indices]
                pose = np.einsum('pi,pj,pjtik->ptk',points,weights,tracks[joints])
                rigid = points@tracks[motion.ORBIT.index(name)]
                offset = pose[:,:,:3]-rigid.transpose(1,0,2)[:,:,:3]
                np.testing.assert_allclose(offset[0],0.,atol=1e-6)
                self.assertGreater(np.linalg.norm(offset[-1],axis=1).max(),.12)
                self.assertGreater(np.linalg.norm(offset[-1]-offset[1],axis=1).max(),.1)
                sectors.append(pose)
            for i,current in enumerate(sectors):
                previous = sectors[i-1] if clip=='hth_run' else current
                np.testing.assert_allclose(previous[:,-1],current[:,0],atol=.0001)

    def test_native_playback(self):
        clips = ['hth_neutral','hth_townneutral','hth_run','hth_attack1','1hs_run']
        for cls,(chest,_,dy) in rigs.RIGS.items():
            folder = PLAYER/'mtx'/cls
            self.assertEqual((folder/'animation/combined.timelines').read_bytes(),
                             (PLAYER/cls/'animation/combined.timelines').read_bytes())
            names = ['root',chest]+motion.joints(cls)
            mesh = rigs.D2RModel(str(folder/'moths/moths_lod0.model'))
            inverse = {b['name']:b['inverse_world'] for b in mesh.skeleton()}
            def sample(path,bones):
                return anim.sample(str(path/f'skeleton/{cls}.skeleton'),
                                   str(path/'animation/combined.animations'),bones,
                                   np.tile(np.eye(4),(len(bones),1,1)),frames=127,only=clips)
            stock = sample(rigs.VANILLA/rigs.ROOT/cls,names[:2])
            new = sample(folder,names)
            self.assertEqual(set(clips),set(new))
            for key,(duration,times,world) in new.items():
                with self.subTest(cls=cls,clip=key):
                    self.assertEqual(duration,stock[key][0])
                    np.testing.assert_array_equal(times,stock[key][1])
                    np.testing.assert_allclose(world[:,:2],stock[key][2],atol=.00001)
                    def relative(driver):
                        owner = motion.parent(driver,chest)
                        return world[:,names.index(driver)]@np.linalg.inv(world[:,names.index(owner)])
                    for driver in motion.WINGS:
                        span = relative(driver)[:,:3,:3]
                        sweep = np.ptp(span,axis=0).max()
                        self.assertGreater(sweep,.025)
                        self.assertLess(sweep,.30)
                        if key.endswith('_run'):
                            self.assertLess(sweep,.11)
                        np.testing.assert_allclose(span[0],span[-1],atol=.002)
                    blades = [relative(d) for d in motion.BLADES]
                    for i,blade in enumerate(blades):
                        np.testing.assert_allclose(blade[0],blade[-1],atol=.002)
                        travel = np.linalg.norm(blade[:,3,:3]-blade[0,3,:3],axis=1).max()
                        if key.endswith('_run'):
                            self.assertLess(travel,.16)
                        else:
                            self.assertGreater(travel,.09)
                            self.assertGreater(np.max(np.abs(blade-blades[i-1])),.12)
                    # Short actions return to rest. On strides the three identical
                    # shard clusters exchange places instead of spinning once per footfall.
                    for driver in {*motion.orbit_joints(cls),*motion.swarm(cls)}:
                        pose = relative(driver)
                        self.assertTrue(np.isfinite(pose).all())
                        np.testing.assert_allclose(np.linalg.det(pose[:,:3,:3]),1.,atol=.002)
                        if driver in motion.ORBIT and key.endswith('_run'):
                            continue
                        np.testing.assert_allclose(pose[0],pose[-1],atol=.002)
                    if cls=='druid':
                        lift = relative(motion.FLUTTER)[:,3,1]-relative(motion.DRIFT)[:,3,1]
                        self.assertGreater(np.ptp(lift),.45)
                    else:
                        origin = motion.aura_origin(np.linalg.inv(inverse[chest])[3,:3],dy)
                        centers = []
                        for i,name in enumerate(motion.MOTHS):
                            pivot = np.r_[origin+motion.moth_frame(i)[0],1.]
                            pos = pivot@inverse[name]@world[:,names.index(name)]
                            for other in centers:
                                self.assertGreater(np.linalg.norm(pos-other,axis=1).min(),.98)
                            centers.append(pos)
                            for side in ('_l','_r'):
                                wing = inverse[name+side]@world[:,names.index(name+side)]
                                np.testing.assert_allclose(pivot@wing,pos,atol=.001)
                                hinge = relative(name+side)[:,:3,:3]
                                cosine = (np.trace(hinge,axis1=1,axis2=2)-1)*.5
                                self.assertGreater(np.arccos(np.clip(cosine,-1,1)).max(),.68)
                    if key=='hth_townneutral':
                        for name in motion.shards(cls):
                            pose = relative(name)
                            angle = np.unwrap(np.arctan2(pose[:,0,2],pose[:,0,0]))
                            self.assertGreater(abs(angle[-1]-angle[0]),6.)
