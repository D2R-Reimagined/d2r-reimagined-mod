"""Fractured equipment in player bind space. Requires sibling d2rr-models and extracted data."""
from copy import deepcopy
from functools import lru_cache
import json
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
import player_motion as motion
import vesper
import oath
import auras

import numpy as np
from build_harrowing_mtx_assets import WORKSPACE, VANILLA, MOD_DATA
sys.path.insert(0, str(WORKSPACE / "d2rr-models"))
from d2rr import build, mod_hd, texture
from d2rr.model import D2RModel

ROOT = 'hd/character/player'
DIR = ROOT + '/mtx'
# Class-specific upper body bind joint, clearance behind spine, height adjustment.
RIGS = {
    'amazon': ('spine_04_bind_jnt', .76, 0),
    'assassin': ('spine_03_M_JNT', .73, .22),
    'barbarian': ('chest', 1.05, .12),
    'druid': ('spine_04_bind_jnt', .94, -.1),
    'necromancer': ('chest', .84, .06),
    'paladin': ('spine_04_bind_jnt', .99, -.14),
    'sorceress': ('chest', .72, .12),
    'warlock': ('chest', .88, .06),
}
ITEMS = ('vesper', 'oath', 'orbit', 'moths')
# Match PlayerRigName in the native plugin and local launcher mirror.
RIG_NAMES = {
    1: 'vesper_wings', 2: 'oathbreakers', 4: 'fault_orbit',
    5: 'vesper_wings_fault_orbit', 6: 'oathbreakers_fault_orbit',
    8: 'cinder_moths', 9: 'vesper_wings_cinder_moths', 10: 'oathbreakers_cinder_moths',
    15: 'preview_all',
}
MAPS = dict(AlbedoTexture='alb', NormalTexture='nrm', ORMTexture='orm',
            MaskTexture='neutral', ThicknessTexture='neutral')
TEX = {key: f'data/{DIR}/textures/forge_{val}.texture' for key,val in MAPS.items()}

def material_maps(name):
    return {key: (path if path.endswith('_neutral.texture') else path.replace('forge_', name+'_'))
            for key,path in TEX.items()}


WING_TEX = material_maps('vesper')
SWORD_TEX = material_maps('oath')
ITEM_TEX = (WING_TEX,SWORD_TEX,material_maps('fault_orbit'),material_maps('cinder_moths'))


def write_textures():
    write_maps('forge',dict(neutral=np.zeros((16,16,3))))
    write_maps('fault_orbit',auras.textures(False))
    write_maps('cinder_moths',auras.textures(True))
    write_maps('vesper',vesper.textures())
    write_maps('oath',oath.textures())


def write_maps(prefix,images):
    folder = MOD_DATA/DIR/'textures'
    folder.mkdir(exist_ok=True,parents=True)
    for key,img in images.items():
        rgba = np.dstack([img,np.full(img.shape[:2],255)])
        tex = texture.encode_texture(np.clip(rgba,0,255).astype(np.uint8),
                                     62 if key=='alb' else 61, alpha=128 if key=='nrm' else 255)
        tex.write(str(folder/f'{prefix}_{key}.texture'))


@lru_cache(None)
def geometry(item,lod):
    if item==0:
        return vesper.geometry(lod,motion.WINGS)
    if item==1:
        return oath.geometry(lod)
    return (auras.orbit,auras.moths)[item-2](lod)


def skin(src,cls):
    bone = RIGS[cls][0]
    drivers = [tag or bone for tag in src.pop('drivers')]
    flex = None
    wake = src.pop('wake',None)
    if cls=='druid' and wake is not None:
        flex = .26*wake**1.6
        drivers = np.where(flex>0,motion.FLUTTER,motion.DRIFT)
    elif cls=='druid' and drivers[0] in motion.FLIGHT:
        # Grade wing-tip lift by distance to each local hinge, keeping bodies still.
        tags = np.asarray(drivers)
        flex = np.zeros(len(tags))
        for i,body in enumerate(motion.MOTHS):
            span = np.isin(tags,[body+'_l',body+'_r'])
            center,frame = motion.moth_frame(i)
            flex[span] = np.clip(abs((src['pos'][span]-center)@frame[0])/.60,0,1)
        drivers = np.where(flex>0,motion.FLUTTER,motion.DRIFT)
    names = sorted(set(drivers)-{bone})
    if wake is not None and cls!='druid':
        names = list(motion.ORBIT)
    src['joint_names'] = names+[bone]
    indices = {key:i for i,key in enumerate(src['joint_names'])}
    joints = src['joints'] = np.zeros((len(src['pos']),4),dtype=int)
    weights = src['weights'] = np.zeros_like(joints,dtype=float)
    joints[:,0] = [indices[n] for n in drivers]
    weights[:,0] = 1.
    if flex is not None:
        joints[:,1] = indices[motion.DRIFT]
        weights[:,0] = flex
        weights[:,1] = 1-flex
    elif wake is not None:
        # Quadratic B-spline across the crystal and four delayed samples.
        # Repeat end controls to pin the root and fully release the tip.
        n = motion.TRAIL_STEPS
        phase = wake*(n+1)
        k = np.floor(phase).astype(int)
        f = phase-k
        start = joints[:,0].copy()
        joints[:,:3] = start[:,None]+np.clip(k[:,None]+[-1,0,1],0,n)
        weights[:,:3] = np.stack((.5*(1-f)**2,.5+f-f*f,.5*f*f),1)
    if motion.WINGS[0] in names:
        # Keep the clasp planted and let the spars flex across the first span.
        amount = np.clip((np.abs(src['pos'][:,0])-.22)/.59,0,1)
        weights[:,0] = amount*amount*(3-2*amount)
        weights[:,1] = 1-weights[:,0]
        joints[:,1] = indices[bone]
    return names


def make_part(cls,item):
    bone,clearance,dy = RIGS[cls]
    if item==0:
        dy += motion.WING_LIFT
    # Use a skinned mesh slot with the head material for the two back pieces.
    # Replace only the bindings of the new cosmetic, never the player equipment.
    part = ('head','head','torso_med','torso_med')[item]
    folder = f'{DIR}/{cls}/{ITEMS[item]}'
    (MOD_DATA/folder).mkdir(exist_ok=True,parents=True)
    for lod in range(5):
        path = str(VANILLA/ROOT/cls/f'{part}_lod{lod}.model')
        model = D2RModel(path)
        mesh = next(a for a in model.meshes if bone in a.bone_names and
                    build.render_layer(a)==1 and 'ORMTexture' in a.texture_set())
        skel = model.skeleton(mesh.models[0])
        anchor = next(b['world'][3,:3] for b in skel if b['name']==bone)
        src = geometry(item,lod).copy()
        names = skin(src,cls)
        origin = anchor + [0,dy,-clearance] if item<2 else motion.aura_origin(anchor,dy)
        src['pos'] = src['pos'] + origin
        out = str(MOD_DATA/folder/f'{ITEMS[item]}_lod{lod}.model')
        with TemporaryDirectory() as tmp:
            rigged = Path(tmp)/'part.model'
            motion.rig_vessel(model,mesh,names,bone,rigged,np.abs(src['pos']).max(),dy)
            report = build.write_file(str(rigged),out,[(mesh.name,src)],texture_map=ITEM_TEX[item])
        if report['warnings']:
            raise ValueError(report['warnings'])
    return folder,f'{ROOT}/{cls}',part


@lru_cache(None)
def item_lights(cls,item):
    bone,clearance,dy = RIGS[cls]
    model = D2RModel(str(VANILLA/ROOT/cls/'head_lod0.model'))
    chest = next(b for b in model.skeleton() if b['name']==bone)
    lights = []
    if item=='vesper':
        sources = [(i,name,[(2*i-1)*1.97,dy+motion.WING_LIFT+.57,-clearance-1.47],
                    (.54,.57,1.),145.,1.92) for i,name in enumerate(motion.WINGS)]
    elif item=='oath':
        core = motion.blade_center(0) + [0,dy-1.23,-clearance-.26]
        sources = [(2,motion.BLADES[1],core,(.51,.65,1.),82.,1.4)]
    else:
        origin = motion.aura_origin(chest['world'][3,:3],dy)
        if item=='orbit':
            sources = [(3+i,name,origin+motion.shard_frame(i)[0],(.54,.32,1.),64.,1.34)
                       for i,name in enumerate(motion.shards(cls))]
        else:
            # The existing overlay already supplies ambient embers and warm fill.
            sources = [(6+i,motion.DRIFT if cls=='druid' else motion.MOTHS[i],
                        origin+motion.moth_frame(i)[0],(1.,.28,.041),44.,1.05) for i in (0,3)]
    for i,name,offset,color,power,radius in sources:
        # The attachment offset is measured in the joint's local axes.
        if item in ('vesper','oath'):
            point = chest['world'][3].copy()
            point[:3] += offset
            local = point@chest['inverse_world']
        elif name in motion.MOTHS:
            local = np.zeros(3)
        else:
            local = offset
        tag = name+'_light' if i<3 else f'{name}_light_{i}'
        components = [
            dict(type='TransformDefinitionComponent',name=tag+'_Transform',
                 position=dict(zip('xyz',map(float,local[:3]))),
                 orientation=dict(x=0.,y=0.,z=0.,w=1.),scale=dict(x=1.,y=1.,z=1.),
                 inheritOnlyPosition=False),
            dict(type='EntityAttachmentDefinitionComponent',name=tag+'_Attach',targetbone=name),
            dict(type='PointLightDefinitionComponent',name=tag+'_Light',color=dict(zip("xyz",color)),
                 power=power,radius=radius,attenuation=16.,lightMask=19,isLocalLight=True,
                 diffuseContribution=.82,specularContribution=.48)]
        lights.append(dict(type='Entity',name=tag,id=3621703310+i,components=components))
    return lights


def variant(cls,mask):
    doc = json.loads((MOD_DATA/ROOT/(cls+'.json')).read_bytes())
    base = f'data/{ROOT}/{cls}/'
    rigged = f'data/{DIR}/{cls}/'
    for component in doc['entities'][0]['components']:
        if component['type'] in ('UnitRootComponent','SkeletonDefinitionComponent'):
            key = 'filename' if component['type']=='SkeletonDefinitionComponent' else 'state_machine_filename'
            component[key] = component[key].replace(base,rigged)
    for kind in ('json','skeletons'):
        for dep in doc['dependencies'][kind]:
            dep['path'] = dep['path'].replace(base,rigged)
    template = next(e for e in doc['entities'] if e['name']=='entity_head')
    for i,item in enumerate(ITEMS):
        if not mask & (1<<i):
            continue
        entity = deepcopy(template)
        entity.update(name='entity_mtx_'+item,id=3621703300+i)
        path = f'data/{DIR}/{cls}/{item}/{item}.model'
        component, = entity['components']
        component.update(name='component_model_mtx_'+item,filename=path,visibleLayers=1)
        doc['dependencies']['models'].append(dict(path=path))
        doc['entities'].append(entity)
    textures = {path for i,maps in enumerate(ITEM_TEX) if mask & (1<<i) for path in maps.values()}
    for i in range(len(ITEMS)):
        if mask & (1<<i):
            doc['entities'].extend(item_lights(cls,ITEMS[i]))
    for path in sorted(textures):
        doc['dependencies']['textures'].append(dict(path=path))
    return doc


def main():
    write_textures()
    folders = []
    for cls in RIGS:
        motion.build_bank(cls,RIGS[cls])
        for i in range(4):
            print(cls,ITEMS[i],flush=True)
            folders.append(make_part(cls,i))
        for mask,name in RIG_NAMES.items():
            path = MOD_DATA/ROOT/f'{cls}_mtx_{name}.json'
            path.write_bytes((json.dumps(variant(cls,mask),separators=(',',':'))+'\n').encode())
    result = mod_hd.register_lods(folders,str(MOD_DATA),str(VANILLA))
    print('Registered',len(result['added']),'kept',len(result['kept']),'dropped',result['dropped'])


if __name__=='__main__':
    main()
