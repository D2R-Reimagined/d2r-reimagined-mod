"""Map-owned outdoor presets and the native dispatch metadata.

Campaign assets are never edited. The native preset constructor selects these
copies only when constructing an exterior map body.
"""
import struct
import copy
import json
from pathlib import Path
import boss_rooms
import maps_config as cfg

RANGES = {'dunes': [(364,413)], 'highlands': [(4,51)],
          'travincal': [(653,658)], 'steppes': [(799,827)],
          'infernal': [(836,851)]}

# A red portal lands on an orientation 10 special tile with main index 33: the
# tile scanner (0x3e0ff9) files it as type 11, and the portal's spawn lookup
# (0x3dac20, mode 11) accepts only that type. It uses the first special tile of
# any kind if there is none, and no special tile at all gives a null room and a
# crash. Abaddon's own entry rooms carry exactly this hidden tile (0x82100081).
RED_PORTAL_LANDING = 33

# These lair mouths carry slot 4, which Dry Hills maps do not link. Use a
# same-size solid mesa (including its HD counterpart), not an orphan warp.
CLOSED_PRESETS = {('dunes',390):398, ('dunes',391):398}

# Travincal's way down is an object, not a tile: lvlwarp 64 is NoInteract, so
# TravN's slot-0 warp only works under an OpenWarp object. Stock that is
# MephistoDoor (Act 3 objpreset 111), unselectable until the Compelling Orb is
# smashed with Khalim's Will. The map copy keeps the stairs where they stand as
# UnfoldingStairRight (Act 3 objpreset 14, objects.txt 195): the same "sv"
# stairs, clickable from the start, which is how Kurast's temples open their
# NoInteract warps (lvlwarp 61). Every other campaign object is still removed.
TRAVINCAL_STAIRS = dict(source=654, door=(2,111,74,83,0), warps=[(15,17,0)], stairs=14)

def travincal_stairs(data,object_presets):
    """The TravN object block for a map: the Durance stairs, opened."""
    spec=TRAVINCAL_STAIRS
    _,rows,_,_=objects(data)
    if struct.unpack_from('<I',data,12)[0]!=2 or list(warp_markers(data))!=spec['warps'] \
            or [r for r in rows if r[:2]==spec['door'][:2]]!=[spec['door']]:
        raise ValueError('Travincal stairs witness changed')
    if object_presets.object_class(3,spec['door'][1])!='MephistoDoor' \
            or object_presets.object_class(3,spec['stairs'])!='UnfoldingStairRight':
        raise ValueError('Travincal stairs objpreset rows changed')
    # sanitize stamps the copy Act 5, which moves objects into that namespace.
    return [(2,object_presets.remap(3,spec['stairs']),*spec['door'][2:])]

def warp_markers(data):
    width,height,layers=wall_layers(data)
    for cells,types in layers:
        for i in range(width*height):
            cell=struct.unpack_from('<I',data,cells+4*i)[0]
            kind=struct.unpack_from('<I',data,types+4*i)[0]&255
            if cell&255 and kind in (10,11) and (cell>>20)&63<8:
                yield i%width,i//width,(cell>>20)&63

def close_travincal_passage(data):
    """Extend the existing southern terrace across the Kurast causeway.

    Local row 24 is the courtyard edge, before the descending stairs. Main
    index 31/orientation 2 resolves to Kurast/Terraces.dt1, including native
    collision and legacy graphics. The paired HD edit extends that same wall.
    """
    result=bytearray(data)
    width,height,layers,floors,count=layer_info(result)
    if (width,height)!=(33,33):raise ValueError('Travincal passage dimensions changed')
    cells,types=layers[0]
    read=lambda offset,x:struct.unpack_from('<I',result,offset+4*(24*width+x))[0]
    if [(read(cells,x),read(types,x)) for x in (13,14,15,16)] != [
            (0x1f00081,2),(0x1f00081,7),(0,0),(0x1f00081,6)]:
        raise ValueError('Travincal passage wall witness changed')
    for x in (14,15,16):
        at=4*(24*width+x)
        struct.pack_into('<I',result,cells+at,0x1f00081)
        struct.pack_into('<I',result,types+at,2)
        # Also prohibit landing in the closed doorway. Do not change DT1s
        # shared with campaign areas or the interior entry marker at (15,20).
        for layer in range(count):
            offset=floors+layer*width*height*4+at
            value=struct.unpack_from('<I',result,offset)[0]
            if value&255:struct.pack_into('<I',result,offset,value|0x20000)
    return bytes(result)

def close_travincal_hd(data):
    scene=json.loads(data)
    # Authored adjacent segments: preserve model/physics/orientation/height.
    # Each segment is ten HD units (one DS1 tile) long.
    sources={4218006683:(143.0,250.0),2143631721:(143.5,249.5)}
    ids={e['id'] for e in scene['entities']}
    for source,(x,z) in sources.items():
        matches=[e for e in scene['entities'] if e['id']==source]
        if len(matches)!=1:raise ValueError('Travincal HD wall witness changed')
        entity=matches[0]
        transform=next(c for c in entity['components'] if c['type']=='TransformDefinitionComponent')
        if transform['position']!={'x':x,'y':4.898979,'z':z}:
            raise ValueError('Travincal HD wall position changed')
        for shift in (10,20):
            clone=copy.deepcopy(entity)
            identity=0x7f000000+len(ids)
            if identity in ids:raise ValueError('Exterior wall entity ID collision')
            ids.add(identity);clone['id']=identity
            clone['name']=f'RMAP_closed_causeway_{source}_{shift}'
            next(c for c in clone['components'] if c['type']=='TransformDefinitionComponent')['position']['x']+=shift
            scene['entities'].append(clone)
    return (json.dumps(scene,separators=(',',':'))+'\n').encode()

def objects(data):
    version,width,height,_,sub,_=struct.unpack_from('<6I',data)
    _,_,layers,floor_start,floors=layer_info(data)
    offset=floor_start+(width+1)*(height+1)*4*(floors+1+(sub in (1,2)))
    count=struct.unpack_from('<I',data,offset)[0]
    if count>10000 or offset+4+20*count>len(data):raise ValueError('Invalid exterior object block')
    return offset,[struct.unpack_from('<5I',data,offset+4+20*i) for i in range(count)],width,height

def layer_info(data):
    version,width,height,_,_,files=struct.unpack_from('<6I',data)
    if not 10<=version<=18 or width>512 or height>512 or files>100:raise ValueError('Unsupported exterior DS1 header')
    offset=24
    for _ in range(files): offset=data.index(b'\0',offset)+1
    if 9<=version<=13:offset+=8 # legacy editor dimensions, unused by the loader
    walls=struct.unpack_from('<I',data,offset)[0];offset+=4
    floors=1
    if version>=16:floors=struct.unpack_from('<I',data,offset)[0];offset+=4
    if not 0<=walls<=4 or not 1<=floors<=2:raise ValueError('Invalid exterior layer counts')
    size=(width+1)*(height+1)*4
    return width+1,height+1,[(offset+i*size*2,offset+(i*2+1)*size) for i in range(walls)],offset+walls*size*2,floors

def wall_layers(data):return layer_info(data)[:3]

def sanitize(data, *, exit_slot=None, marker=None, keep=()):
    offset,rows,_,_=objects(data)
    block=struct.pack('<I',len(keep))+b''.join(struct.pack('<5I',*r) for r in keep)
    result=bytearray(data[:offset]+block+data[offset+4+20*len(rows):])
    struct.pack_into('<I',result,12,4)
    width,height,layers=wall_layers(result)
    if exit_slot is not None:
        found=0
        for cells,types in layers:
            for i in range(width*height):
                cell=struct.unpack_from('<I',result,cells+4*i)[0]
                kind=struct.unpack_from('<I',result,types+4*i)[0]&255
                # Orientation 10/11 also serves decorative indexes >=8.
                if kind in (10,11) and ((cell>>20)&63)<8:
                    struct.pack_into('<I',result,cells+4*i,(cell&~0x03f00000)|(exit_slot<<20));found+=1
        if not found: raise ValueError('Entrance preset has no warp markers')
    if marker:
        x,y,slot=marker
        if not (0<x<width-1 and 0<y<height-1):raise ValueError('Warp marker outside interior')
        for cells,types in layers:
            at=(y*width+x)*4
            if struct.unpack_from('<I',result,cells+at)[0]==0:
                # Synthetic landing markers have no matching DT1 wall tile.
                # Bit 31 selects the engine's hidden-warp path; leaving it
                # clear creates a tile with null art and can crash rendering.
                struct.pack_into('<I',result,cells+at,0x80000081|(slot<<20))
                struct.pack_into('<I',result,types+at,10)
                break
        else: raise ValueError(f'Warp marker would overwrite a wall at {x},{y}')
    return bytes(result)

def generate(api,plans,presets,runtime,levels,object_presets):
    assets={}; mappings=[]; layouts=[]; warped=set()
    warps=api.Table(api.EXCEL/'lvlwarp.txt')
    saved_insert = presets.insert_at
    if hasattr(presets, 'exterior_insert_at') and presets.exterior_insert_at is not None:
        presets.insert_at = presets.exterior_insert_at
    next_id=1+max(int(r[presets.col('Def')] or 0) for r in presets.head())
    stock={int(r[presets.col('Def')]):r for r in presets.rows if r[presets.col('Def')]}
    for theme_index,theme in enumerate(cfg.THEMES):
        if not theme.get('exterior'):continue
        key=theme['key']; exit_id=0; entry_id=0
        def clone(source,role=None,warp_slot=None,landing_warp=None,keep_files=None):
            nonlocal next_id
            original=stock[CLOSED_PRESETS.get((key,source),source)]
            if any(original[presets.col(c)]!=stock[source][presets.col(c)] for c in ('SizeX','SizeY')):
                raise ValueError('Closed exterior replacement dimensions differ')
            row=list(original); target_id=next_id; next_id+=1
            files=int(row[presets.col('Files')] or 0)
            if not files:raise ValueError(f'Exterior preset {source} has no files')
            if keep_files:
                # One Vis slot names one lvlwarp. Keep only the leading files
                # whose warp tile matches it (e.g. a left-facing cave only).
                if not 0<keep_files<=files:raise ValueError(f'Exterior preset {source} has {files} files')
                for file_index in range(keep_files+1,files+1):row[presets.col(f'File{file_index}')]='0'
                files=keep_files;row[presets.col('Files')]=str(files)
            api.set_cells(row,presets,{'Name':f'RMAP Exterior {key} {source}'+(f' {role}' if role else ''),
                                     'Def':str(target_id),'LevelId':'0'})
            for file_index in range(1,files+1):
                rel=original[presets.col(f'File{file_index}')].replace('\\','/')
                path=boss_rooms._stock(Path('global/tiles')/rel)
                data=path.read_bytes();marker=None
                if key=='travincal' and source==657: marker=(15,20,6)
                if landing_warp is not None:
                    # Where these stairs put a player arriving by them: the
                    # warp tile plus the lvlwarp's ExitWalk (in subtiles).
                    (wx,wy,_),=warp_markers(data)
                    walk=warps.find(warps.col('Id'),str(landing_warp))
                    marker=((wx*5+int(walk[warps.col('ExitWalkX')]))//5,
                            (wy*5+int(walk[warps.col('ExitWalkY')]))//5,RED_PORTAL_LANDING)
                target=f'Maps/Exterior/{key}_{source}_{file_index}'+(f'_{role}' if role else '')
                keep=travincal_stairs(data,object_presets) if (key,source,role)==('travincal',TRAVINCAL_STAIRS['source'],None) else ()
                data=sanitize(data,exit_slot=warp_slot,marker=marker,keep=keep)
                if key=='travincal' and source==657:data=close_travincal_passage(data)
                if any(warp_markers(data)):row[presets.col('Scan')]='1';warped.add(target_id)
                for _,_,slot in warp_markers(data):
                    for p in plans:
                        if p['theme'] is not theme:continue
                        body=levels.find(levels.col('Id'),str(p['body_id']))
                        if int(body[levels.col(f'Vis{slot}')] or 0) not in (p['body_id'],p['boss_id']) or int(body[levels.col(f'Warp{slot}')] or -1)<0:
                            raise ValueError(f'{target}: unlinked warp slot {slot} in level {p["body_id"]}')
                assets[api.REPO/f'data/global/tiles/{target}.ds1']=data
                hd=boss_rooms._stock(Path('hd/env/preset')/(rel[:-4].lower()+'.json'))
                hd_data=hd.read_bytes()
                if key=='travincal' and source==657:hd_data=close_travincal_hd(hd_data)
                assets[api.REPO/f'data/hd/env/preset/{target.lower()}.json']=hd_data
                row[presets.col(f'File{file_index}')]=target+'.ds1'
            presets.append(row)
            return target_id
        for lo,hi in RANGES[key]:
            for source in range(lo,hi+1):
                if int(stock[source][presets.col('Files')] or 0)>0:
                    # The plugin's arrival placement must know which pieces
                    # the stock initializer can leave with a live warp.
                    target=clone(source)
                    mappings.append((theme_index,source,target,int(target in warped)))
        if theme.get('exit_preset'):exit_id=clone(theme['exit_preset'],'exit',7,keep_files=theme.get('exit_files'))
        if theme.get('entry_preset'):
            # Outdoor bodies: a stock piece, built from this theme's private
            # copy, that the plugin places as the arrival before the exit.
            # A red portal lands in the first live-warp room of the room
            # list, so every warp it carries must lead back to the body.
            entry_id=theme['entry_preset']
            if not theme.get('exit_preset') or not any(lo<=entry_id<=hi for lo,hi in RANGES[key]):
                raise ValueError(f'{key}: entry_preset {entry_id} needs an exit_preset and a private copy')
            row=presets.find(presets.col('Def'),str(dict((s,r) for t,s,r,_ in mappings if t==theme_index)[entry_id]))
            files=[row[presets.col(f'File{i}')] for i in range(1,int(row[presets.col('Files')])+1)]
            slots={slot for f in files for _,_,slot in warp_markers(assets[api.REPO/f'data/global/tiles/{f}'])}
            for p in plans:
                if p['theme'] is not theme:continue
                body=levels.find(levels.col('Id'),str(p['body_id']))
                if not slots or any(int(body[levels.col(f'Vis{s}')] or 0)!=p['body_id'] for s in slots):
                    raise ValueError(f'{key}: entry_preset {entry_id} warps {sorted(slots)} must link to body {p["body_id"]}')
        if theme.get('stairs_preset'):
            # Maze bodies: the plugin places one stairs room of each copy
            # after the native maze has grown. River of Flame's stairs room
            # has no special tile, so the entry copy gets the red portal
            # landing; the exit copy must not, or the portal may land there.
            (entry_slot,entry_warp),((exit_slot,_),)=theme['body_entry'],theme['body_exits']
            entry_id=clone(theme['stairs_preset'],'entry',entry_slot,entry_warp)
            exit_id=clone(theme['stairs_preset'],'exit',exit_slot)
        for p in plans:
            if p['theme'] is not theme:continue
            width,height=theme['body_size']
            body=levels.find(levels.col('Id'),str(p['body_id']))
            body_type=int(body[levels.col('LevelType')])
            if body_type!=int(theme.get('body_level_type') or levels.find(levels.col('Id'),str(theme['body_template']))[levels.col('LevelType')]):
                raise ValueError(f"{key}: body {p['body_id']} LevelType {body_type} is not the theme's")
            # The plugin writes this rectangle when the engine leaves the
            # level unsized, so it must be the body's own levels.txt cell (the
            # one check_world_layout and MapWorldRects use). A separate
            # placement here once put bodies on Crystalline Passage,
            # Nihlathak's Temple and the Throne of Destruction.
            x,y=int(body[levels.col('OffsetX')]),int(body[levels.col('OffsetY')])
            if (x,y)!=api.world_offset(p,False) or x%4 or y%4:
                raise ValueError(f"{key}: body {p['body_id']} offset {x},{y} is not its 4-aligned world cell")
            layouts.append((p['body_id'],theme['body_template'],body_type,
                width,height,x,y,theme['initializer'],exit_id,theme_index,entry_id))
    runtime['exterior_layouts']=layouts;runtime['exterior_presets']=mappings
    runtime['maze_presets']=maze_presets(plans,presets,levels)
    presets.insert_at = saved_insert
    return assets

def maze_presets(plans,presets,levels):
    """Per-body lvlprest swaps for maze themes (THEMES body_presets).

    The same construction hook applies them. A swap may only exchange rooms
    the maze routine could have placed in either spot: identical rows apart
    from name, Def and files, so size, door side, Scan and Dt1Mask agree.
    """
    swaps=[]
    stock={r[presets.col('Def')]:r for r in presets.rows if r[presets.col('Def')]}
    ignored={presets.col(c) for c in ('Name','Def',*(f'File{i}' for i in range(1,7)))}
    for theme in cfg.THEMES:
        table=theme.get('body_presets')
        if not table:continue
        if theme.get('exterior'):raise ValueError(f"{theme['key']}: body_presets is for maze bodies")
        for source,replacement in table.items():
            if table.get(replacement)!=source:
                raise ValueError(f"{theme['key']}: body_presets {source}->{replacement} is not a swap")
            a,b=stock[str(source)],stock[str(replacement)]
            if any(a[i]!=b[i] for i in range(len(a)) if i not in ignored):
                raise ValueError(f"{theme['key']}: presets {source} and {replacement} differ beyond their files")
        body_type=levels.find(levels.col('Id'),str(theme['body_template']))[levels.col('LevelType')]
        for p in plans:
            if p['theme'] is not theme:continue
            if levels.find(levels.col('Id'),str(p['body_id']))[levels.col('LevelType')]!=body_type:
                raise ValueError(f"{theme['key']}: body LevelType differs from its template")
            swaps+=[(p['body_id'],body_type,source,replacement) for source,replacement in sorted(table.items())]
    return swaps

def header(out,runtime):
    out += ['// entryPreset: maze bodies place it and exitPreset as stairs rooms; outdoor',
            '// bodies place it (a stock ID, built from its private copy) as the arrival, then the exit.',
            'struct ExteriorLayout { uint32_t level, source, type, width, height, x, y; uintptr_t initializer; uint32_t exitPreset, theme, entryPreset; };',
            'inline constexpr ExteriorLayout ExteriorLayouts[] {']
    out += [' {'+', '.join(str(v) for v in r)+'},' for r in runtime['exterior_layouts']]
    out += ['};','// warps: the private copy carries a live (self-linked) warp, so a red',
            '// portal can land on it wherever the stock initializer put it.',
            'struct ExteriorPreset { uint32_t theme, source, replacement, warps; };',
            'inline constexpr ExteriorPreset ExteriorPresets[] {']
    out += [' {'+', '.join(str(v) for v in r)+'},' for r in runtime['exterior_presets']]
    out += ['};','// Maze bodies whose arrival room needs the other special-room piece.',
            'struct MazePresetSwap { uint32_t level, type, source, replacement; };',
            'inline constexpr MazePresetSwap MazePresetSwaps[] {']
    out += [' {'+', '.join(str(v) for v in r)+'},' for r in runtime['maze_presets']]
    out += ['};']
