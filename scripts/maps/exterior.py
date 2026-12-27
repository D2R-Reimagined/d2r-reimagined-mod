"""Map-owned outdoor presets and the native dispatch metadata.

Campaign assets are never edited. The native preset constructor selects these
copies only when constructing an exterior map body.
"""
import struct
import copy
import json
import math
from pathlib import Path
import boss_rooms
import maps_config as cfg

# Pits 828-831 are also placed by Act 4 Outer Steppes / Field::Serpent as shared
# stock files (zero objects and zero warps), so leaving them out of RANGES keeps
# Azmodan pinned at lvlprest Def 1311.
RANGES = {'dunes': [(364,413)], 'highlands': [(4,51)],
          'travincal': [(653,658)], 'steppes': [(799,827)],
          'infernal': [(836,851)]}

# A red portal lands on an orientation 10 special tile with main index 33: the
# tile scanner (0x3e0ff9) files it as type 11, and the portal's spawn lookup
# (0x3dac20, mode 11) accepts only that type. It uses the first special tile of
# any kind if there is none, and no special tile at all gives a null room and a
# crash. Abaddon's own entry rooms carry exactly this hidden tile (0x82100081).
RED_PORTAL_LANDING = 33

# These lair mouths carry slot 4, which Dry Hills maps do not link.
# Use same-size solid replacements (including their HD counterparts).
CLOSED_PRESETS = {
    ('dunes', 390): 398,
    ('dunes', 391): 398,
}

# Per-preset file overrides for private copies (stock preset -> optional
# replacement 'dt1_mask', optional 'files': {1-based File index: replacement
# stock preset whose File1 supplies DS1+HD}, and/or optional 'sources': ordered
# list for File1..FileK where each item is a 1-based file index of the original
# preset or a (stock_preset_def, 1-based_file_index) tuple).
# - Dunes: swapping extra cliff-wall variants to the matching pass piece adds a
#   second/third ridge pass in ~89% of maps instead of a single bottleneck.
# - Infernal: drop the 6 dirty 2-door corridor twins that hold 15-32% dead-end
#   lava platforms (70-123 subtiles deep), keeping only the clean twin per
#   orientation, and attach a LevelType-28-cleaned copy of stock preset 1058's
#   Act4/Expansion/LavaNS.ds1 as File2 of 848 (NS) for NS corridor variety.
PRESET_FILE_OVERRIDES = {
    ('dunes', 377): {'dt1_mask': '523', 'files': {2: 378}},
    ('dunes', 380): {'dt1_mask': '531', 'files': {2: 381, 3: 381}},
    ('infernal', 839): {'sources': [2]},
    ('infernal', 841): {'sources': [2]},
    ('infernal', 842): {'sources': [2]},
    ('infernal', 845): {'sources': [1]},
    ('infernal', 846): {'sources': [1]},
    ('infernal', 848): {'sources': [2, (1058, 1)]},
}

def override_source_rel(presets, original, override, file_index, lookup=None):
    """Return the stock DS1 relative path (forward slashes) for `file_index`."""
    find = lookup or (lambda d: presets.find(presets.col('Def'), str(d)))
    if override and 'sources' in override:
        spec = override['sources'][file_index - 1]
        if isinstance(spec, tuple):
            src_def, src_idx = spec
            return find(src_def)[presets.col(f'File{src_idx}')].replace('\\', '/')
        return original[presets.col(f'File{spec}')].replace('\\', '/')
    if override and file_index in override.get('files', {}):
        return find(override['files'][file_index])[presets.col('File1')].replace('\\', '/')
    return original[presets.col(f'File{file_index}')].replace('\\', '/')

# Steppes arrival and Warden exit both use preset 811. Keep the stock fire,
# brazier, light and smoke props on the Warden exit copy (remapped to Act 5,
# excluding object 0 WaypointOutsideAct4) so the exit is visually distinct.
STEPPES_EXIT_OBJECTS = {16: 'HellLight3', 17: 'HellBrazier1', 18: 'HellBrazier2', 55: 'HellSmoke'}

def steppes_exit_decor(data, object_presets):
    """Decorative Act 4 fire/brazier/light/smoke objects for the Steppes exit."""
    _, rows, _, _ = objects(data)
    kept = []
    for r in rows:
        if r[0] != 2 or r[1] not in STEPPES_EXIT_OBJECTS:
            continue
        expected_cls = STEPPES_EXIT_OBJECTS[r[1]]
        if object_presets.object_class(4, r[1]) != expected_cls:
            raise ValueError(f'Steppes exit objpreset witness changed for {r[1]}')
        remapped = object_presets.remap(4, r[1])
        if remapped is None:
            raise ValueError(f'Steppes exit object {expected_cls} was excluded')
        kept.append((r[0], remapped, *r[2:]))
    if not kept:
        raise ValueError('Steppes exit preset has no decorative objects')
    return kept

def polish_steppes_exit_hd(hd_data, ds1_data, object_presets):
    """Add non-blocking HD firelight and ember-haze cues to the Steppes exit.

    Stock warplava/warplava1 HD scenes only carry deep pit uplights (y <= -8),
    identical on arrival and exit, while DS1 HellLight3 is a legacy-only dummy
    and HellBrazier1/2 have no HD PointLightDefinitionComponent. Adding bright
    above-ground brazier firelights, a crimson stair-mouth beacon, and rising
    chimney-pit haze makes the Warden Sanctum exit unmistakable in HD.
    """
    scene = json.loads(hd_data.decode('utf-8-sig'))
    light_matches = [e for e in scene['entities'] if e['name'] == 'act4_mesa_accent_uplight_point01_01']
    haze_matches = [e for e in scene['entities'] if e['name'] == 'FX_Act4Mesa_HoleHaze_20x20_01']
    if len(light_matches) != 1 or len(haze_matches) != 1:
        raise ValueError('Steppes exit HD witness entities changed')
    light_tpl, haze_tpl = light_matches[0], haze_matches[0]
    if any(c['type'] == 'PhysicsBodyDefinitionComponent' for e in (light_tpl, haze_tpl) for c in e['components']):
        raise ValueError('Steppes exit HD template unexpectedly carries physics')
    if not any(c['type'] == 'PointLightDefinitionComponent' for c in light_tpl['components']):
        raise ValueError('Steppes exit HD light witness missing PointLightDefinitionComponent')
    vfx_comp = next((c for c in haze_tpl['components'] if c['type'] == 'VfxDefinitionComponent'), None)
    if vfx_comp is None or not vfx_comp['filename'].endswith('FX_Act4Mesa_ChimneyPit_20x20.particles'):
        raise ValueError('Steppes exit HD haze witness changed')

    (wx, wy, wslot), = warp_markers(ds1_data)
    if wslot != 7:
        raise ValueError(f'Steppes exit warp slot expected 7, got {wslot}')
    _, rows, _, _ = objects(ds1_data)
    braziers = {}
    for r in rows:
        if r[0] != 2:
            continue
        cls = object_presets.object_class(5, r[1])
        if cls in ('HellBrazier1', 'HellBrazier2'):
            if cls in braziers:
                raise ValueError(f'Steppes exit duplicate brazier {cls}')
            braziers[cls] = (r[2] * 2.0, r[3] * 2.0)
    if set(braziers) != {'HellBrazier1', 'HellBrazier2'}:
        raise ValueError(f'Steppes exit brazier witness changed: {sorted(braziers)}')

    ids = {e['id'] for e in scene['entities']}

    def append_accent(template, name, pos, light_props=None):
        clone = copy.deepcopy(template)
        identity = 0x7f000000 + len(ids)
        if identity in ids:
            raise ValueError('Steppes exit HD entity ID collision')
        ids.add(identity)
        clone['id'] = identity
        clone['name'] = name
        for comp in clone['components']:
            if comp['type'] == 'TransformDefinitionComponent':
                comp['name'] = f'{name}_TransformDefinitionComponent'
                comp['position'] = {'x': pos[0], 'y': pos[1], 'z': pos[2]}
            elif comp['type'] == 'PointLightDefinitionComponent' and light_props:
                comp['name'] = f'{name}_PointLightDefinition'
                comp.update(light_props)
            elif comp['type'] == 'VfxDefinitionComponent':
                comp['name'] = f'{name}_VfxDefinition'
        scene['entities'].append(clone)

    brazier_light = {'color': {'x': 1.0, 'y': 0.32, 'z': 0.04}, 'power': 9000.0, 'radius': 30.0, 'attenuation': 3.0}
    beacon_light = {'color': {'x': 1.0, 'y': 0.14, 'z': 0.0}, 'power': 12000.0, 'radius': 35.0, 'attenuation': 2.5}
    bx1, bz1 = braziers['HellBrazier1']
    bx2, bz2 = braziers['HellBrazier2']
    sx, sz = wx * 10.0 + 5.0, wy * 10.0 + 5.0

    append_accent(light_tpl, 'RMAP_steppes_exit_brazier_light_1', (bx1, 6.5, bz1), brazier_light)
    append_accent(light_tpl, 'RMAP_steppes_exit_brazier_light_2', (bx2, 6.5, bz2), brazier_light)
    append_accent(light_tpl, 'RMAP_steppes_exit_stair_beacon', (sx, 9.0, sz), beacon_light)
    append_accent(haze_tpl, 'RMAP_steppes_exit_stair_haze', (sx, -2.0, sz))
    return (json.dumps(scene, separators=(',', ':')) + '\n').encode()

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

# Four seeded whole-map processional circuit variants for Fallen Travincal
# (private copies of stock presets 653..658, populated as File1..File4).
# The plugin rolls one index 0..3 from the level seed and applies it to all
# six pieces so plugs, sealed arms and the arrival marker always agree.
#
# Arrival invariant: the Warden stairs (slot 0, lvlwarp 64) sit in 654, and a
# red portal lands in the last-scanned piece carrying a live warp. Piece 653
# (scanned before 654) must therefore NEVER carry a marker; every variant puts
# slot 6 on exactly one piece in 655..658 (657 for V1..3, 655 for V4).
TRAVINCAL_VARIANT_COUNT = 4

# Sealed outer-ring arms: floor tiles marked 0x20000 (no-walk) so no monsters
# or events can spawn trapped behind the plugs. Local inclusive rects (x0,x1,y0,y1).
TRAVINCAL_EAST_ARM_FLOORS = {
    655: ((9, 11, 13, 31),),
    657: ((24, 31, 24, 26),),
    658: ((9, 11, 0, 23), (0, 12, 24, 26), (9, 12, 27, 27)),
}
TRAVINCAL_WEST_ARM_FLOORS = {
    653: ((6, 7, 13, 28), (6, 8, 29, 31)),
    656: ((6, 7, 0, 7), (6, 8, 8, 23), (5, 15, 24, 26), (5, 8, 27, 27)),
    657: ((0, 6, 24, 26),),
}

# Stock 654 (travn.json) stair entities at north gates g1 and g2, removed when
# those gates are walled over in variants 2 and 4.
TRAVINCAL_NORTH_GATE_HD_STAIRS = (
    3512208862, 3029377767, 1641741474, 605336355,  # g1
    2640173093, 2496999515, 769640426, 4044586602,  # g2
)

# HD stone-terrace plug specs keyed by plug name:
#   (tag, remove_ids, [(source_id, witness_pos, [target_pos, ...]), ...])
# Each plug clones adjacent wall_elevation_stone01 + wall_stone_buttress01
# entities with physics from the same stock scene (10 HD units = 1 DS1 tile).
TRAVINCAL_HD_PLUGS = {
    'south_east': (
        'south_east', (), (
            (1603066928, (235.5, 4.898979, 273.0),
             ((244.5, 9.797959, 254.0), (244.5, 9.797959, 264.0), (244.5, 9.797959, 274.0))),
            (2806305136, (236.0, 4.898979, 283.5),
             ((245.0, 9.797959, 254.0), (245.0, 9.797959, 264.0), (245.0, 9.797959, 274.0))),
        ),
    ),
    'south_west': (
        'south_west', (), (
            (1603066928, (235.5, 4.898979, 273.0),
             ((84.5, 9.797959, 254.0), (84.5, 9.797959, 264.0), (84.5, 9.797959, 274.0))),
            (2806305136, (236.0, 4.898979, 283.5),
             ((85.0, 9.797959, 254.0), (85.0, 9.797959, 264.0), (85.0, 9.797959, 274.0))),
        ),
    ),
    'east_channel': (
        'east_channel', (), (
            (3076757084, (93.5, 4.898979, 125.5),
             ((104.0, 9.797959, 134.5), (114.0, 9.797959, 134.5), (124.0, 9.797959, 134.5))),
            (968314581, (53.5, 4.898979, 126.0),
             ((103.5, 9.797959, 135.0), (113.5, 9.797959, 135.0), (123.5, 9.797959, 135.0))),
        ),
    ),
    'west_channel': (
        'west_channel', (), (
            (3963344768, (104.0, 4.898979, 125.5),
             ((74.0, 9.797959, 134.5), (84.0, 9.797959, 134.5), (94.0, 9.797959, 134.5))),
            (3242997055, (103.5, 4.898979, 126.0),
             ((73.5, 9.797959, 135.0), (83.5, 9.797959, 135.0), (93.5, 9.797959, 135.0))),
        ),
    ),
    'ne_terrace': (
        'ne_terrace', (), (
            (3564334414, (125.5, 4.898979, 133.5),
             ((104.5, 9.797959, 100.5), (104.5, 9.797959, 110.5), (104.5, 9.797959, 120.5))),
            (2909917859, (126.0, 4.898979, 133.5),
             ((105.0, 9.797959, 100.5), (105.0, 9.797959, 110.5), (105.0, 9.797959, 120.5))),
        ),
    ),
    'north_gates': (
        'north_gates', TRAVINCAL_NORTH_GATE_HD_STAIRS, (
            (2755771307, (74.0, 4.898979, 125.5),
             ((94.0, 4.898979, 125.5), (104.0, 4.898979, 125.5))),
            (2400634429, (73.5, 4.898979, 126.0),
             ((93.5, 4.898979, 126.0), (103.5, 4.898979, 126.0))),
            (2948814684, (234.0, 4.898979, 125.5),
             ((254.0, 4.898979, 125.5), (264.0, 4.898979, 125.5))),
            (4091718248, (233.5, 4.898979, 126.0),
             ((253.5, 4.898979, 126.0), (263.5, 4.898979, 126.0))),
        ),
    ),
}

# 1-based File index -> variant plan:
#   marker:      (piece_def, (local_x, local_y, slot))
#   ds1_plugs:   {piece_def: [(orientation, ((x, y), ...)), ...]}
#   hd_plugs:    {piece_def: (plug_key, ...)}
#   close_gates: whether piece 654 closes north gates g1 and g2
#   seal_floors: {piece_def: ((x0, x1, y0, y1), ...)}
TRAVINCAL_VARIANTS = {
    # Variant 1 (A): West arm, all north gates open; east arm plugged & sealed.
    1: {
        'marker': (657, (15, 27, 6)),
        'ds1_plugs': {
            657: ((1, ((23, 24), (23, 25), (23, 26))),),
            655: ((2, ((9, 12), (10, 12), (11, 12))),),
        },
        'hd_plugs': {657: ('south_east',), 655: ('east_channel',)},
        'close_gates': False,
        'seal_floors': TRAVINCAL_EAST_ARM_FLOORS,
    },
    # Variant 2 (B): West arm, only gate g3 open (g1 & g2 closed); east arm sealed.
    2: {
        'marker': (657, (15, 27, 6)),
        'ds1_plugs': {
            657: ((1, ((23, 24), (23, 25), (23, 26))),),
            655: ((2, ((9, 12), (10, 12), (11, 12))),),
        },
        'hd_plugs': {657: ('south_east',), 655: ('east_channel',), 654: ('north_gates',)},
        'close_gates': True,
        'seal_floors': TRAVINCAL_EAST_ARM_FLOORS,
    },
    # Variant 3 (C): East arm, all north gates open; west arm plugged & sealed.
    3: {
        'marker': (657, (15, 27, 6)),
        'ds1_plugs': {
            657: ((1, ((7, 24), (7, 25), (7, 26))),),
            653: ((2, ((6, 12), (7, 12))),),
        },
        'hd_plugs': {657: ('south_west',), 653: ('west_channel',)},
        'close_gates': False,
        'seal_floors': TRAVINCAL_WEST_ARM_FLOORS,
    },
    # Variant 4 (D): Full spiral NE ring -> South -> West -> North -> g3.
    4: {
        'marker': (655, (10, 11, 6)),
        'ds1_plugs': {
            655: ((1, ((9, 8), (9, 9), (9, 10))),),
        },
        'hd_plugs': {655: ('ne_terrace',), 654: ('north_gates',)},
        'close_gates': True,
        'seal_floors': {},
    },
}


def travincal_variant_marker(source, file_index):
    piece, marker = TRAVINCAL_VARIANTS[file_index]['marker']
    if piece == 653:
        raise ValueError('Travincal arrival marker must never be placed in piece 653')
    return marker if source == piece else None


def _add_travincal_wall_plug(data, cells_xy, orientation):
    """Place a terrace wall (0x1f00081) on the first empty wall layer and mark
    all non-zero floor layers 0x20000 (no-walk) at each cell."""
    result = bytearray(data)
    width, height, layers, floors, count = layer_info(result)
    for x, y in cells_xy:
        at = 4 * (y * width + x)
        for cells, types in layers:
            if struct.unpack_from('<I', result, cells + at)[0] == 0:
                struct.pack_into('<I', result, cells + at, 0x1f00081)
                struct.pack_into('<I', result, types + at, orientation)
                break
        else:
            raise ValueError(f'No free wall layer for Travincal plug at ({x},{y})')
        for layer in range(count):
            offset = floors + layer * width * height * 4 + at
            value = struct.unpack_from('<I', result, offset)[0]
            if value & 255:
                struct.pack_into('<I', result, offset, value | 0x20000)
    return bytes(result)


def _close_travincal_north_gates_ds1(data):
    """Close north gates g1 (x=6..9, y=11) and g2 (x=22..25, y=11) in piece 654."""
    result = bytearray(data)
    width, height, _, floors, count = layer_info(result)
    if (width, height) != (33, 33):
        raise ValueError('Travincal north gate dimensions changed')
    for x0 in (6, 22):
        got = [struct.unpack_from('<I', result, floors + 4 * (11 * width + x0 + dx))[0] for dx in range(4)]
        if got != [0x1f004c2, 0x1f006c2, 0x1f007c2, 0x1f008c2]:
            raise ValueError(f'Travincal north gate witness changed at x={x0}: {[hex(v) for v in got]}')
        for dx in range(4):
            at = 4 * (11 * width + x0 + dx)
            struct.pack_into('<I', result, floors + at, 0x1f004c2 | 0x20000)
            for layer in range(1, count):
                offset = floors + layer * width * height * 4 + at
                value = struct.unpack_from('<I', result, offset)[0]
                if value & 255:
                    struct.pack_into('<I', result, offset, value | 0x20000)
    return bytes(result)


def _seal_travincal_floors(data, rects):
    """Set floor no-walk bit 0x20000 across sealed-arm inclusive rectangles."""
    result = bytearray(data)
    width, height, _, floors, count = layer_info(result)
    for x0, x1, y0, y1 in rects:
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                at = 4 * (y * width + x)
                for layer in range(count):
                    offset = floors + layer * width * height * 4 + at
                    value = struct.unpack_from('<I', result, offset)[0]
                    if value & 255:
                        struct.pack_into('<I', result, offset, value | 0x20000)
    return bytes(result)


def apply_travincal_variant_ds1(source, file_index, data):
    """Apply shared and per-variant DS1 edits for Travincal preset `source`."""
    spec = TRAVINCAL_VARIANTS[file_index]
    if source == 657:
        data = close_travincal_passage(data)
    if source == 654 and spec['close_gates']:
        data = _close_travincal_north_gates_ds1(data)
    for orientation, cells_xy in spec['ds1_plugs'].get(source, ()):
        data = _add_travincal_wall_plug(data, cells_xy, orientation)
    rects = spec['seal_floors'].get(source)
    if rects:
        data = _seal_travincal_floors(data, rects)
    return data


def _apply_travincal_plugs_hd(data, plug_keys):
    """Clone stone-terrace wall/buttress entities with physics for each plug."""
    scene = json.loads(data)
    ids = {e['id'] for e in scene['entities']}
    for plug_key in plug_keys:
        tag, remove_ids, placements = TRAVINCAL_HD_PLUGS[plug_key]
        if remove_ids:
            remove_set = set(remove_ids)
            present = {e['id'] for e in scene['entities'] if e['id'] in remove_set}
            if present != remove_set:
                raise ValueError(f'Travincal HD gate stair witness changed for {tag}')
            scene['entities'] = [e for e in scene['entities'] if e['id'] not in remove_set]
        for source_id, (wx, wy, wz), targets in placements:
            matches = [e for e in scene['entities'] if e['id'] == source_id]
            if len(matches) != 1:
                raise ValueError(f'Travincal HD plug witness {source_id} changed for {tag}')
            entity = matches[0]
            transform = next(c for c in entity['components'] if c['type'] == 'TransformDefinitionComponent')
            if transform['position'] != {'x': wx, 'y': wy, 'z': wz}:
                raise ValueError(f'Travincal HD plug position changed for {tag} ({source_id})')
            if not any(c['type'] == 'PhysicsBodyDefinitionComponent' for c in entity['components']):
                raise ValueError(f'Travincal HD plug witness {source_id} lacks physics')
            for index, (tx, ty, tz) in enumerate(targets):
                clone = copy.deepcopy(entity)
                identity = 0x7f000000 + len(ids)
                while identity in ids:
                    identity += 1
                ids.add(identity)
                clone['id'] = identity
                clone['name'] = f'RMAP_trav_plug_{tag}_{source_id}_{index}'
                pos = next(c for c in clone['components'] if c['type'] == 'TransformDefinitionComponent')['position']
                pos['x'], pos['y'], pos['z'] = tx, ty, tz
                for comp in clone['components']:
                    if comp['type'] == 'PhysicsBodyDefinitionComponent':
                        comp['filter'] = 'wall'
                scene['entities'].append(clone)
    return (json.dumps(scene, separators=(',', ':')) + '\n').encode()


def apply_travincal_variant_hd(source, file_index, data):
    """Apply shared and per-variant HD scene edits for Travincal preset `source`."""
    if source == 657:
        data = close_travincal_hd(data)
    plug_keys = TRAVINCAL_VARIANTS[file_index]['hd_plugs'].get(source, ())
    if plug_keys:
        data = _apply_travincal_plugs_hd(data, plug_keys)
    return data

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

# --------------------------------------------------------------------------
# Sunscar Dunes directional landmarks (HD scenes only; DS1 collision untouched)
# --------------------------------------------------------------------------
DUNES_HD_SOURCES = {
    'brazier': 'hd/env/preset/act2/sewer/sewe.json',
    'brazier_flame': 'hd/objects/braziers/brazier_2.json',
    'tall_flame': 'hd/objects/braziers/desert_brazier_tall.json',
    'tablet': 'hd/env/preset/act2/ruin/ruin5.json',
    'banner': 'hd/env/preset/act2/outdoors/ruinsewr.json',
    'light': 'hd/env/preset/act2/palace/celse3.json',
}
_DUNES_BANNER_POLE_OFFSET = (-1.103, -18.274, 2.730)
_DUNES_BANNER_FLAG_OFFSET = (-0.157, 8.137, -1.812)
DUNES_HD_LANDMARKS = {
    'cliffrp': {
        'witness': (1676359662, (90.59151, 0.0, 72.0)),
        'braziers': [
            ('top_west', 89.0, 23.0, 38.0, 1.15, 'brazier_flame'),
            ('top_east', 112.0, 23.0, 38.0, 1.15, 'brazier_flame'),
            ('bot_west', 84.0, 0.0, 68.0, 1.15, 'brazier_flame'),
            ('bot_east', 110.0, 0.0, 76.5, 1.15, 'brazier_flame'),
        ],
        'obelisks': [
            ('top_east', 'tablet02', 120.5, 22.9, 37.0, 90.0),
            ('bot_west', 'tablet01', 78.0, 0.0, 69.0, 90.0),
        ],
        'banners': [
            ('top_west', 84.0, 23.0, 37.0),
            ('bot_east', 116.0, 0.0, 71.0),
        ],
    },
    'clifflp': {
        'witness': (4207274837, (70.0, -0.04963963, 108.0)),
        'braziers': [
            ('top_north', 36.0, 23.0, 86.0, 1.15, 'brazier_flame'),
            ('top_south', 36.0, 22.9, 113.0, 1.15, 'brazier_flame'),
            ('bot_south', 62.0, 0.0, 114.0, 1.15, 'brazier_flame'),
            ('bot_east', 75.0, 0.0, 112.0, 1.15, 'brazier_flame'),
        ],
        'obelisks': [
            ('top_north', 'tablet01', 34.5, 23.0, 80.0, 0.0),
            ('bot_south', 'tablet02', 64.0, 0.0, 121.0, 0.0),
        ],
        'banners': [
            ('top_south', 35.0, 22.9, 118.0),
            ('bot_east', 75.5, 0.0, 118.0),
        ],
    },
    'exit': {
        'witness': (1, (63.5, 0.0, 64.5)),
        'braziers': [
            ('door_ne', 68.0, 0.0, 42.5, 1.30, 'tall_flame'),
            ('door_se', 68.5, 0.0, 65.5, 1.30, 'tall_flame'),
            ('outer_ne', 75.5, 0.0, 45.0, 1.20, 'tall_flame'),
            ('outer_se', 75.5, 0.0, 63.0, 1.20, 'tall_flame'),
        ],
        'obelisks': [
            ('flank_n', 'tablet01', 60.0, 0.0, 37.5, 20.0),
            ('flank_s', 'tablet02', 53.0, 0.0, 68.5, -20.0),
        ],
        'banners': [
            ('outer_ne', 73.5, 0.0, 40.5),
            ('outer_se', 73.5, 0.0, 67.5),
        ],
    },
}

_dunes_hd_kit_cache = None

def _yaw_quat(degrees):
    half = math.radians(degrees) / 2.0
    return {'x': 0.0, 'y': round(math.sin(half), 9), 'z': 0.0, 'w': round(math.cos(half), 9)}

def _dunes_hd_kit():
    """Load stock Act 2 landmark templates and their minimal dependencies."""
    global _dunes_hd_kit_cache
    if _dunes_hd_kit_cache is not None:
        return _dunes_hd_kit_cache
    docs = {k: json.loads(boss_rooms._stock(Path(rel)).read_text(encoding='utf-8-sig'))
            for k, rel in DUNES_HD_SOURCES.items()}

    def pick(doc_key, entity_id):
        matches = [e for e in docs[doc_key]['entities'] if e['id'] == entity_id]
        if len(matches) != 1:
            raise ValueError(f'Dunes HD template witness {doc_key}:{entity_id} changed')
        return matches[0]

    def filter_deps(doc_key, rules):
        out = {}
        for kind, needles in rules.items():
            matched = [entry for entry in docs[doc_key]['dependencies'].get(kind, [])
                       if any(n in entry['path'].lower() for n in needles)]
            if not matched:
                raise ValueError(f'Dunes HD dependency witness missing {doc_key}:{kind}:{needles}')
            out[kind] = matched
        return out

    brazier = copy.deepcopy(pick('brazier', 3078606941))
    for comp in brazier['components']:
        if comp['type'] == 'ModelPlatformTierComponent':
            comp['visibilityTier'] = -1

    tablet01 = copy.deepcopy(pick('tablet', 753678278))
    tablet01['components'] = [c for c in tablet01['components'] if c['type'] != 'PhysicsBodyDefinitionComponent']
    tablet02 = copy.deepcopy(pick('tablet', 1508635331))
    tablet02['components'] = [c for c in tablet02['components'] if c['type'] != 'PhysicsBodyDefinitionComponent']

    _dunes_hd_kit_cache = {
        'brazier': (brazier, filter_deps('brazier', {
            'models': ('brazier_tripod01.model',),
            'textures': ('brazier_2/texture/brazier_2_',),
        })),
        'brazier_flame': (pick('brazier_flame', 4267875593), filter_deps('brazier_flame', {
            'particles': ('vfx_brazier2_neutral.particles',),
            'models': ('fx_mesh_planardisc.model',),
            'textures': ('t_fx_paraboloidgradient_padded_02.texture',),
        })),
        'tall_flame': (pick('tall_flame', 3235982752), filter_deps('tall_flame', {
            'particles': ('vfx_desertbarziertall_neutral.particles',),
            'textures': ('t_fx_radialgradient_mask_soft_02.texture',),
        })),
        'tablet01': (tablet01, filter_deps('tablet', {
            'models': ('act2_ruin_tablets/tablet01.model',),
            'textures': ('act2_ruin_tablet01_',),
        })),
        'tablet02': (tablet02, filter_deps('tablet', {
            'models': ('act2_ruin_tablets/tablet02.model',),
            'textures': ('act2_ruin_tablet02_',),
        })),
        'pole': (pick('banner', 3579845547), filter_deps('banner', {
            'models': ('pole_large01.model',),
            'textures': ('act2_town_shops_wood01_',),
        })),
        'flag': (pick('banner', 3001285982), filter_deps('banner', {
            'models': ('flag01.model',),
            'skeletons': ('flag01.skeleton',),
            'textures': ('act2_town_decorations_flag01_01_',),
        })),
        'light': (pick('light', 3865079736), {}),
    }
    return _dunes_hd_kit_cache

def dress_dunes_hd(data, kind):
    """Add Act 2 directional landmarks to a Sunscar Dunes private HD scene."""
    spec = DUNES_HD_LANDMARKS[kind]
    scene = json.loads(data)
    witness_id, (wx, wy, wz) = spec['witness']
    matches = [e for e in scene['entities'] if e['id'] == witness_id]
    if len(matches) != 1:
        raise ValueError(f'Dunes HD witness {kind}:{witness_id} changed')
    wpos = next(c for c in matches[0]['components'] if c['type'] == 'TransformDefinitionComponent')['position']
    if any(abs(wpos[a] - v) > 1e-4 for a, v in zip(('x', 'y', 'z'), (wx, wy, wz))):
        raise ValueError(f'Dunes HD witness {kind} position changed: {wpos}')

    kit = _dunes_hd_kit()
    ids = {e['id'] for e in scene['entities']}
    dep_seen = {k: {entry['path'].lower() for entry in entries}
                for k, entries in scene['dependencies'].items()}

    def merge_deps(deps):
        for dep_kind, entries in deps.items():
            bucket = scene['dependencies'].setdefault(dep_kind, [])
            seen = dep_seen.setdefault(dep_kind, set())
            for entry in entries:
                key = entry['path'].lower()
                if key not in seen:
                    seen.add(key)
                    bucket.append(dict(entry))

    def add_entity(tpl_key, name, x, y, z, *, yaw=None, scale=None):
        template, deps = kit[tpl_key]
        merge_deps(deps)
        clone = copy.deepcopy(template)
        identity = 0x7f000000 + len(ids)
        if identity in ids:
            raise ValueError(f'Dunes HD entity ID collision: {identity}')
        ids.add(identity)
        clone['id'] = identity
        clone['name'] = name
        tr = next(c for c in clone['components'] if c['type'] == 'TransformDefinitionComponent')
        tr['position'] = {'x': round(x, 4), 'y': round(y, 4), 'z': round(z, 4)}
        if yaw is not None:
            tr['orientation'] = _yaw_quat(yaw)
        if scale is not None:
            tr['scale'] = {'x': scale, 'y': scale, 'z': scale}
        scene['entities'].append(clone)

    prefix = f'RMAP_dunes_{kind}'
    for tag, x, y, z, scale, flame_key in spec['braziers']:
        add_entity('brazier', f'{prefix}_{tag}_brazier', x, y, z, yaw=0.0, scale=scale)
        add_entity(flame_key, f'{prefix}_{tag}_brazier_flame', x, y + 3.8 * scale, z, yaw=0.0, scale=1.0)
        add_entity('light', f'{prefix}_{tag}_brazier_light', x, y + 4.8 * scale, z)

    for tag, tablet_key, x, y, z, yaw in spec['obelisks']:
        add_entity(tablet_key, f'{prefix}_{tag}_obelisk', x, y, z, yaw=yaw)

    px, py, pz = _DUNES_BANNER_POLE_OFFSET
    fx, fy, fz = _DUNES_BANNER_FLAG_OFFSET
    for tag, x, y, z in spec['banners']:
        add_entity('pole', f'{prefix}_{tag}_banner_pole', x + px, y + py, z + pz)
        add_entity('flag', f'{prefix}_{tag}_banner_flag', x + fx, y + fy, z + fz)

    return (json.dumps(scene, separators=(',', ':')) + '\n').encode()

def dunes_hd_kind(key, source, role, source_rel):
    """Return the DUNES_HD_LANDMARKS key for a Dunes private preset file, or None."""
    if key != 'dunes':
        return None
    if role == 'exit' and source == 388:
        return 'exit'
    if role is None:
        low = source_rel.replace('\\', '/').lower()
        if low == 'act2/bigcliff/cliffrp.ds1':
            return 'cliffrp'
        if low == 'act2/bigcliff/clifflp.ds1':
            return 'clifflp'
    return None

# Stock Act4/Expansion/LavaNS.ds1 (preset 1058 File1, Abaddon LevelType 35)
# uses 21 wall cells from Act4/Expansion/Specials.dt1 (main 40) which LevelType
# 28 does not load, plus 9 hidden InvisWal.dt1 (main 49) floor-0 collision pads.
# Clearing those 21 wall cells, restoring the 9 floor-0 cells to plain walkable
# Act4/Lava/Floor.dt1 (main 20 sub 7), and removing the 12 matching HD props
# turns it into a clean, LevelType-28-native NS ring corridor.
LAVANS_SPECIAL_WALLS = (
    (0, 9, 3, 0x02800b81, 1),
    (0, 15, 3, 0x02800481, 12),
    (0, 9, 4, 0x02800a81, 1),
    (0, 9, 5, 0x02800981, 1),
    (0, 9, 6, 0x02800881, 1),
    (0, 9, 7, 0x02800781, 1),
    (0, 2, 9, 0x02800081, 12),
    (0, 22, 9, 0x02800081, 12),
    (0, 9, 10, 0x02800181, 12),
    (0, 14, 10, 0x02800181, 12),
    (0, 2, 15, 0x02800081, 12),
    (0, 22, 15, 0x02800081, 12),
    (0, 14, 16, 0x02800681, 1),
    (0, 14, 17, 0x02800581, 1),
    (0, 14, 18, 0x02800481, 1),
    (0, 14, 19, 0x02800381, 1),
    (0, 15, 19, 0x02800281, 1),
    (0, 8, 20, 0x02800481, 12),
    (0, 15, 20, 0x02800181, 1),
    (0, 15, 21, 0x02800081, 1),
    (1, 9, 3, 0x02800481, 12),
)
LAVANS_INVISWAL_FLOORS = (
    (8, 3, 0x831007c2),
    (8, 4, 0x831007c2),
    (8, 5, 0x831007c2),
    (8, 6, 0x831007c2),
    (13, 17, 0x831007c2),
    (13, 18, 0x831007c2),
    (13, 19, 0x831003c2),
    (14, 19, 0x831009c2),
    (14, 20, 0x831007c2),
)
LAVANS_WALKABLE_FLOOR = 0x014007c2
LAVANS_STONE_FLOOR1 = 0x026019c2
LAVANS_EXPANSION_PROPS = {
    3945714842: 'wagon01_01',
    3139912775: 'cart01_01',
    4012013824: 'cart01_02',
    1681454310: 'weapon_rack01_01',
    3434183372: 'weapon_rack01_02',
    3678587036: 'weapon_rack01_03',
    3364855726: 'prefab',
    3606271401: 'prefab001',
    1571106727: 'prefab002',
    940421354: 'prefab003',
    3749379188: 'prefab004',
    2586250282: 'prefab005',
}
LAVANS_EXPANSION_DEP_TOKENS = (
    'act4_expansion_props/',
    'act4_expansion_cart01_',
    'act4_expansion_wagon01_',
    'act4_expansion_weapon_rack01_',
    'banner_01_',
)

def clean_expansion_lavans(data):
    """Strip Act4/Expansion/Specials.dt1 walls and paired InvisWal floor pads
    so Act4/Expansion/LavaNS.ds1 resolves cleanly under LevelType 28."""
    result = bytearray(data)
    width, height, layers, floor_start, floors = layer_info(result)
    if (width, height) != (25, 25) or len(layers) != 2 or floors != 2:
        raise ValueError('Expansion LavaNS dimensions or layer counts changed')
    if list(warp_markers(result)):
        raise ValueError('Expansion LavaNS unexpectedly carries warp markers')
    found_walls = []
    for wi, (cells, types) in enumerate(layers):
        for i in range(width * height):
            cell = struct.unpack_from('<I', result, cells + 4 * i)[0]
            kind = struct.unpack_from('<I', result, types + 4 * i)[0] & 255
            if cell & 255 and ((cell >> 20) & 63) == 40:
                found_walls.append((wi, i % width, i // width, cell, kind))
    if tuple(found_walls) != LAVANS_SPECIAL_WALLS:
        raise ValueError('Expansion LavaNS Specials.dt1 wall witness changed')
    for wi, x, y, _, _ in LAVANS_SPECIAL_WALLS:
        cells, types = layers[wi]
        at = 4 * (y * width + x)
        struct.pack_into('<I', result, cells + at, 0)
        struct.pack_into('<I', result, types + at, 0)
    size = width * height * 4
    found_floors = []
    for i in range(width * height):
        cell = struct.unpack_from('<I', result, floor_start + 4 * i)[0]
        if cell & 255 and ((cell >> 20) & 63) == 49:
            floor1 = struct.unpack_from('<I', result, floor_start + size + 4 * i)[0]
            if floor1 != LAVANS_STONE_FLOOR1:
                raise ValueError('Expansion LavaNS InvisWal Floor1 witness changed')
            found_floors.append((i % width, i // width, cell))
    if tuple(found_floors) != LAVANS_INVISWAL_FLOORS:
        raise ValueError('Expansion LavaNS InvisWal floor witness changed')
    for x, y, _ in LAVANS_INVISWAL_FLOORS:
        struct.pack_into('<I', result, floor_start + 4 * (y * width + x), LAVANS_WALKABLE_FLOOR)
    return bytes(result)

def clean_expansion_lavans_hd(data):
    """Remove the 12 Expansion prop HD entities paired with the stripped
    Specials.dt1 cells and prune their now-unused prop dependencies."""
    scene = json.loads(data)
    found = {e['id']: e['name'] for e in scene['entities'] if e['id'] in LAVANS_EXPANSION_PROPS}
    if found != LAVANS_EXPANSION_PROPS:
        raise ValueError('Expansion LavaNS HD prop witness changed')
    scene['entities'] = [e for e in scene['entities'] if e['id'] not in LAVANS_EXPANSION_PROPS]
    pruned = 0
    for kind, items in scene.get('dependencies', {}).items():
        kept = [x for x in items if not any(tok in x.get('path', '').lower() for tok in LAVANS_EXPANSION_DEP_TOKENS)]
        pruned += len(items) - len(kept)
        scene['dependencies'][kind] = kept
    if pruned != 33:
        raise ValueError(f'Expansion LavaNS HD dependency witness changed ({pruned})')
    return (json.dumps(scene, separators=(',', ':')) + '\n').encode()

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

def generate(api,themes,presets,runtime,levels,object_presets):
    assets={}; mappings=[]; layouts=[]; warped=set()
    warps=api.Table(api.EXCEL/'lvlwarp.txt')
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
            override = None if role else PRESET_FILE_OVERRIDES.get((key, source))
            if override:
                if 'sources' in override:
                    sources = override['sources']
                    if not 0 < len(sources) <= 6:
                        raise ValueError(f'Override exterior sources count invalid for {source}')
                    for spec in sources:
                        if isinstance(spec, tuple):
                            repl_src, repl_idx = spec
                            if any(stock[repl_src][presets.col(c)] != stock[source][presets.col(c)] for c in ('SizeX', 'SizeY')):
                                raise ValueError('Override exterior replacement dimensions differ')
                            repl_files = int(stock[repl_src][presets.col('Files')] or 0)
                            if not 0 < repl_idx <= repl_files:
                                raise ValueError(f'Override exterior preset {repl_src} has {repl_files} files')
                        elif not 0 < spec <= files:
                            raise ValueError(f'Override exterior preset {source} has {files} files')
                    for file_index in range(len(sources) + 1, 7):
                        row[presets.col(f'File{file_index}')] = '0'
                    files = len(sources)
                    row[presets.col('Files')] = str(files)
                for repl_src in override.get('files', {}).values():
                    if any(stock[repl_src][presets.col(c)] != stock[source][presets.col(c)] for c in ('SizeX', 'SizeY')):
                        raise ValueError('Override exterior replacement dimensions differ')
                if 'dt1_mask' in override:
                    row[presets.col('Dt1Mask')] = override['dt1_mask']
            if key=='travincal' and role is None:
                files=TRAVINCAL_VARIANT_COUNT
                row[presets.col('Files')]=str(files)
            api.set_cells(row,presets,{'Name':f'RMAP Exterior {key} {source}'+(f' {role}' if role else ''),
                                     'Def':str(target_id),'LevelId':'0'})
            dests=set()
            for file_index in range(1,files+1):
                if key=='travincal' and role is None:
                    rel=original[presets.col('File1')].replace('\\','/')
                else:
                    rel=override_source_rel(presets, original, override, file_index, lookup=stock.__getitem__)
                path=boss_rooms._stock(Path('global/tiles')/rel)
                data=path.read_bytes();marker=None
                if key=='travincal' and role is None:
                    marker=travincal_variant_marker(source,file_index)
                if landing_warp is not None:
                    # Where these stairs put a player arriving by them: the
                    # warp tile plus the lvlwarp's ExitWalk (in subtiles).
                    (wx,wy,_),=warp_markers(data)
                    walk=warps.find(warps.col('Id'),str(landing_warp))
                    marker=((wx*5+int(walk[warps.col('ExitWalkX')]))//5,
                            (wy*5+int(walk[warps.col('ExitWalkY')]))//5,RED_PORTAL_LANDING)
                target=f'Maps/Exterior/{key}_{source}_{file_index}'+(f'_{role}' if role else '')
                if (key,source,role)==('travincal',TRAVINCAL_STAIRS['source'],None):
                    keep=travincal_stairs(data,object_presets)
                elif (key,source,role)==('steppes',811,'exit'):
                    keep=steppes_exit_decor(data,object_presets)
                else:
                    keep=()
                data=sanitize(data,exit_slot=warp_slot,marker=marker,keep=keep)
                if key=='travincal' and role is None:
                    data=apply_travincal_variant_ds1(source,file_index,data)
                if (key,source,role)==('infernal',848,None) and rel.lower()=='act4/expansion/lavans.ds1':
                    data=clean_expansion_lavans(data)
                markers=list(warp_markers(data))
                if markers:row[presets.col('Scan')]='1'
                for _,_,slot in markers:
                    for tp in themes:
                        if tp['theme'] is not theme:continue
                        body=levels.find(levels.col('Id'),str(tp['body_id']))
                        dest=int(body[levels.col(f'Vis{slot}')] or 0)
                        if dest not in (tp['body_id'],tp['boss_id']) or int(body[levels.col(f'Warp{slot}')] or -1)<0:
                            raise ValueError(f'{target}: unlinked warp slot {slot} in level {tp["body_id"]}')
                        dests.add('body' if dest==tp['body_id'] else 'boss')
                assets[api.REPO/f'data/global/tiles/{target}.ds1']=data
                hd=boss_rooms._stock(Path('hd/env/preset')/(rel[:-4].lower()+'.json'))
                hd_data=hd.read_bytes()
                if key=='travincal' and role is None:
                    hd_data=apply_travincal_variant_hd(source,file_index,hd_data)
                elif (key,source,role)==('steppes',811,'exit'):
                    hd_data=polish_steppes_exit_hd(hd_data,data,object_presets)
                elif (key,source,role)==('infernal',848,None) and rel.lower()=='act4/expansion/lavans.ds1':
                    hd_data=clean_expansion_lavans_hd(hd_data)
                else:
                    dunes_kind=dunes_hd_kind(key,source,role,rel)
                    if dunes_kind:hd_data=dress_dunes_hd(hd_data,dunes_kind)
                assets[api.REPO/f'data/hd/env/preset/{target.lower()}.json']=hd_data
                row[presets.col(f'File{file_index}')]=target+'.ds1'
            if dests=={'body','boss'}:
                raise ValueError(f'{key}: preset {source} mixes arrival and exit warps')
            # ExteriorPresets.warps marks self-linked arrival landings only
            # (Vis == body_id), never boss-exit warps like Highlands 24/25 or Travincal 654.
            if 'body' in dests:warped.add(target_id)
            presets.append(row)
            return target_id
        for lo,hi in RANGES[key]:
            for source in range(lo,hi+1):
                if int(stock[source][presets.col('Files')] or 0)>0:
                    target=clone(source)
                    mappings.append((theme_index,source,target,int(target in warped)))
        if theme.get('exit_preset'):exit_id=clone(theme['exit_preset'],'exit',7,keep_files=theme.get('exit_files'))
        elif theme.get('reserved_exit_stub'):
            # Keep the retired exit preset Def occupied so later exterior
            # presets and Azmodan (1311)..Season 2 arenas (1316) stay frozen.
            stub=list(stock[0])
            api.set_cells(stub,presets,{'Name':f'{cfg.ROW_TAG} reserved {key} exit',
                                        'Def':str(next_id),'LevelId':'0'})
            next_id+=1
            presets.append(stub)
        if theme.get('stock_exit_presets'):
            if theme.get('exit_preset'):
                raise ValueError(f'{key}: cannot set both exit_preset and stock_exit_presets')
            by_source={s:(r,w) for t,s,r,w in mappings if t==theme_index}
            found_slots=set()
            for source_id in theme['stock_exit_presets']:
                if source_id not in by_source:
                    raise ValueError(f'{key}: stock_exit_preset {source_id} needs a private copy')
                target_id,is_arrival=by_source[source_id]
                if is_arrival:
                    raise ValueError(f'{key}: stock_exit_preset {source_id} must not be marked as an arrival warp')
                row=presets.find(presets.col('Def'),str(target_id))
                files=[row[presets.col(f'File{i}')] for i in range(1,int(row[presets.col('Files')])+1)]
                slots={slot for f in files for _,_,slot in warp_markers(assets[api.REPO/f'data/global/tiles/{f}'])}
                if not slots:
                    raise ValueError(f'{key}: stock_exit_preset {source_id} has no warp markers')
                found_slots|=slots
                for tp in themes:
                    if tp['theme'] is not theme:continue
                    body=levels.find(levels.col('Id'),str(tp['body_id']))
                    if any(int(body[levels.col(f'Vis{s}')] or 0)!=tp['boss_id'] for s in slots):
                        raise ValueError(f'{key}: stock_exit_preset {source_id} warps {sorted(slots)} must link to boss {tp["boss_id"]}')
            expected_slots={slot for slot,_ in theme['body_exits']}
            if found_slots!=expected_slots:
                raise ValueError(f'{key}: stock_exit_presets slots {sorted(found_slots)} must match body_exits {sorted(expected_slots)}')
        if theme.get('entry_preset'):
            entry_id=theme['entry_preset']
            if not (theme.get('exit_preset') or theme.get('stock_exit_presets')) or not any(lo<=entry_id<=hi for lo,hi in RANGES[key]):
                raise ValueError(f'{key}: entry_preset {entry_id} needs an exit_preset or stock_exit_presets and a private copy')
            row=presets.find(presets.col('Def'),str(dict((s,r) for t,s,r,_ in mappings if t==theme_index)[entry_id]))
            files=[row[presets.col(f'File{i}')] for i in range(1,int(row[presets.col('Files')])+1)]
            slots={slot for f in files for _,_,slot in warp_markers(assets[api.REPO/f'data/global/tiles/{f}'])}
            for tp in themes:
                if tp['theme'] is not theme:continue
                body=levels.find(levels.col('Id'),str(tp['body_id']))
                if not slots or any(int(body[levels.col(f'Vis{s}')] or 0)!=tp['body_id'] for s in slots):
                    raise ValueError(f'{key}: entry_preset {entry_id} warps {sorted(slots)} must link to body {tp["body_id"]}')
        if theme.get('stairs_preset'):
            (entry_slot,entry_warp),((exit_slot,_),)=theme['body_entry'],theme['body_exits']
            entry_id=clone(theme['stairs_preset'],'entry',entry_slot,entry_warp)
            exit_id=clone(theme['stairs_preset'],'exit',exit_slot)
        for tp in themes:
            if tp['theme'] is not theme:continue
            width,height=theme['body_size']
            body=levels.find(levels.col('Id'),str(tp['body_id']))
            body_type=int(body[levels.col('LevelType')])
            if body_type!=int(theme.get('body_level_type') or levels.find(levels.col('Id'),str(theme['body_template']))[levels.col('LevelType')]):
                raise ValueError(f"{key}: body {tp['body_id']} LevelType {body_type} is not the theme's")
            x,y=int(body[levels.col('OffsetX')]),int(body[levels.col('OffsetY')])
            if (x,y)!=api.world_offset(tp,False) or x%4 or y%4:
                raise ValueError(f"{key}: body {tp['body_id']} offset {x},{y} is not its 4-aligned world cell")
            layouts.append((tp['body_id'],theme['body_template'],body_type,
                width,height,x,y,theme['initializer'],exit_id,theme_index,entry_id))
    runtime['exterior_layouts']=layouts;runtime['exterior_presets']=mappings
    runtime['maze_presets']=maze_presets(themes,presets,levels)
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
