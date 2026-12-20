"""Build native Fractured overlays. See build_player_rigs.py for meshes. No account or product data is touched."""
import argparse
from copy import deepcopy
import json
import struct

import numpy as np
from PIL import Image
from build_harrowing_mtx_assets import (MOD_DATA, OVERLAY_TABLE, VANILLA,
                                       redirect_particle_strings)
import fractured_art

CELESTIAL_RIFT = 'mtx_celestial_rift'
BOOTS = 'mtx_molten_footprints'
MOTHS = 'mtx_cinder_moths'
OUT = MOD_DATA / 'hd/overlays/common'
TEX = 'hd/vfx/textures/mtx_forge/'
PART = 'hd/vfx/particles/mtx_forge/'


def raw_texture(im):
    pixels = im.convert('RGBA').tobytes()
    return struct.pack('<11I',0x2845443c,0x0102001f,*im.size,1,0,0,1,4,len(pixels),4) + pixels


def refs(data):
    pos = struct.unpack_from('<I',data,20)[0]
    count = struct.unpack_from('<I',data,pos)[0]
    pos += 4
    for _ in range(count):
        n = data[pos]
        path = data[pos+1:pos+1+n].decode()
        if path.lower().endswith('.texture'):
            yield path
        pos += 1+n
    if pos != len(data):
        raise ValueError('Invalid particle dependency table')


def overlay(name, seed, path, particle, scale, height):
    # Reuse only the component layout. The aura contributes native in-world cinders
    # and light around the skinned moths.
    doc = json.loads((OUT / ('mtx_harrowing_' + seed + '.json')).read_bytes())
    deps = doc['dependencies']
    for key in deps:
        deps[key] = []
    deps['particles'] = [dict(path=path)]
    deps['textures'] = [dict(path=k) for k in dict.fromkeys(refs(particle))]
    doc['name'] = name
    if name in (BOOTS,CELESTIAL_RIFT):
        doc['entities'] = doc['entities'][:1]
    for i, entity in enumerate(doc['entities']):
        tag = name + ('_light' if i else '_core')
        entity.update(name=tag,id={BOOTS:3621703200,MOTHS:3621703210,CELESTIAL_RIFT:3621703220}[name]+i)
        transform, fx = entity['components']
        transform.update(name=tag+'_Transform',position=dict(x=0.,y=3.85 if i else height,z=0.))
        if i:
            fx.update(name=tag+'_Light',color=dict(x=1.,y=.285,z=.045),power=94.,radius=1.95)
        else:
            transform['scale'] = dict.fromkeys('xyz',scale)
            fx.update(name=tag+'_Vfx',filename=path,hardKillOnDestroy=(name==MOTHS))
    return doc


def table():
    doc = json.loads(OVERLAY_TABLE.read_bytes())
    rows = doc['records']
    for name, seed in [(BOOTS,'footsteps'),(MOTHS,'aura'),(CELESTIAL_RIFT,'footsteps'),
                       (BOOTS+'_right','footsteps'),(CELESTIAL_RIFT+'_right','footsteps')]:
        source = next(r for r in rows if r['fields']['overlay']=='mtx_harrowing_'+seed)
        row = next((r for r in rows if r['fields'].get('overlay')==name),None)
        if row is None:
            row = deepcopy(source)
            row['sourceId'] = f'row-{len(rows):05d}'
            row['fields']['*ID'] = str(1+max(int(r['fields']['*ID']) for r in rows if r['fields'].get('*ID','').isdigit()))
            rows.append(row)
        row['fields'] = dict(source['fields'],overlay=name,**{'*ID':row['fields']['*ID']})
    return json.dumps(doc,indent=4).encode()


def footfalls(out,name,cosmic):
    # One emitter leaves the ground impression and light, the second reacts
    # to the contact. Both finish naturally after the next step is triggered.
    label = 'celestial_rift' if cosmic else 'molten'
    base_key,core_key,ramp = ('celestial_rift_sky','celestial_rift_glow','celestial_rift_ramp') if cosmic else ('tread','core','heat')
    materials = fractured_art.maps(cosmic)
    animation = fractured_art.animation(cosmic)

    def save(key,im):
        out[MOD_DATA/TEX/(key+'.texture')] = raw_texture(im)
        return 'data/'+TEX+key+'.texture'

    def particle(key,seed,changes):
        raw = (VANILLA/('hd/vfx/particles/character/common/fx_'+seed+'_footprint.particles')).read_bytes()
        data = redirect_particle_strings(raw,{'data/hd/vfx/textures/'+k+'.texture':v for k,v in changes.items()})
        path = PART+key+'.particles'
        out[MOD_DATA/path] = data
        return 'data/'+path,data

    lookup = {key:save(ramp if key=='ramp' else label+'_'+key,im) for key,im in animation.items()}
    if cosmic:
        contact = particle('celestial_rift_wake','wet',{
            'noise/T_FX_Noise_Plasma_Caustic_mono_glow':lookup['nebula'],
            'fluid/T_FX_fluid_blood_tile_03_Mono':lookup['starfield'],
            'fluid/T_FX_fluid_blood_spray_02':lookup['rays'],
            'fluid/T_FX_fluid_lava_ropes_03a':lookup['nebula'],
            'mask/T_FX_EnergyWave':lookup['ripple'],
            'fluid/T_FX_BloodDroplet_Mono':lookup['drop']})
    else:
        contact = particle('molten_ash','hardpath',{
            'gradient/T_FX_Brown_Dust_Gradient_02':lookup['ash']})

    for right in (False,True):
        suffix = '_right' if right else ''
        if right and cosmic:
            materials = fractured_art.maps(cosmic,right=True)
        maps = {}
        for key,im in materials.items():
            stem = {'base':base_key,'core':core_key}.get(key,label+'_'+key)
            if right and not cosmic:
                im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                if key=='normal':
                    im.putalpha(im.getchannel('A').point(lambda a:255-a))
            maps[key] = save(stem+suffix,im)
        layers = {
            'gradient/FX_resistFire_Aura_Gradient':lookup['ramp'],
            'gradient/T_FX_AlphaRemapLinear':lookup['fade'],
            'decal/T_FX_chronicleFootprint_decal_ALB':maps['core'],
            'decal/T_FX_footstep_ALB':maps['base'],
            'decal/T_FX_footstep03_decal_NRM':maps['normal'],
            'decal/T_FX_footstep02_decal_ORM':maps['orm'],
            'mask/FX_T_HOGM_Trail_01_rotated_padded_faded_256flipped':lookup['streak'],
            'light/T_FX_light_beam_angled_atlas':lookup['rays']}
        if cosmic:
            layers.update({
                'noise/T_FX_Noise_Wispy_Spectral_Tile_Rotated':lookup['nebula'],
                'light/T_FX_light_pane_02':lookup['drop']})
        paths = particle(label+suffix,'chronicle',layers)
        doc = overlay(name,'footsteps',*paths,1.24 if cosmic else .94,.048)
        doc['name'] = name+suffix
        core = doc['entities'][0]
        first_id = core['id']+(2 if right else 0)
        doc['entities'].append(deepcopy(core))
        side = 1 if right else -1
        for j,entity in enumerate(doc['entities']):
            tag = name+suffix+('_contact' if j else '_core')
            entity.update(name=tag,id=first_id+j)
            transform,fx = entity['components']
            transform['name'] = tag+'_Transform'
            transform['position']['x'] = side*(.128 if cosmic else .245)
            yaw = side*(.033 if cosmic else .057)
            transform['orientation'].update(y=float(np.sin(yaw)),w=float(np.cos(yaw)))
            fx['name'] = tag+'_Vfx'
            if j:
                fx['filename'] = contact[0]
                transform['scale'] = dict.fromkeys('xyz',.89 if cosmic else .64)
                transform['position']['y'] = .089
        deps = doc['dependencies']
        deps['particles'].append(dict(path=contact[0]))
        textures = dict.fromkeys([*refs(paths[1]),*refs(contact[1])])
        deps['textures'] = [dict(path=ref) for ref in textures]
        out[OUT/(doc['name']+'.json')] = (json.dumps(doc,indent=4)+'\n').encode()


def build():
    out = {OVERLAY_TABLE: table()}
    footfalls(out,BOOTS,False)
    footfalls(out,CELESTIAL_RIFT,True)
    ash = 'hd/vfx/particles/env/common/generic/fx_ashembers_10x10.particles'
    doc = overlay(MOTHS,'aura','data/'+ash,(VANILLA/ash).read_bytes(),.23,2.42)
    out[OUT/(MOTHS+'.json')] = (json.dumps(doc,indent=4)+'\n').encode()
    for file,data in out.items():
        if file.suffix!='.particles':
            continue
        for tex in refs(data):
            rel = tex.removeprefix('data/')
            if MOD_DATA/rel not in out and not (VANILLA/rel).is_file():
                raise ValueError('Missing '+rel)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check',action='store_true')
    args = ap.parse_args()
    for file, data in build().items():
        old = file.read_bytes() if file.exists() else b''
        if file.suffix=='.json':
            old = old.replace(b'\r\n',b'\n')
        if data!=old:
            if args.check:
                raise SystemExit(f'Stale {file}')
            file.parent.mkdir(exist_ok=True,parents=True)
            file.write_bytes(data)
        print(file.name,len(data))
