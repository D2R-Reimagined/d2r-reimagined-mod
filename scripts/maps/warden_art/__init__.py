"""What the Wardens' big attacks look like in the world.

Every effect is an authored HD unit on a harmless missile. A plain one is placed at a
point by a carrier skill. One with `vel` is launched and travels until `frames` ends.
Each Warden's module holds its ARTS. The plugin names them through warden_art.gen.h:
Art('SlagWave', ...) in infernal.py is Infernal::Art::SlagWave in C++.

Colors run dark to bright as hex, like the projectile palettes in warden_fx/missiles.py.
"""
from dataclasses import dataclass, field
from importlib import import_module
import json
from math import isfinite
from pathlib import Path
import re

from warden_fx import encode, particles

REPO = Path(__file__).resolve().parents[3]
DATA = REPO / 'data'
KEYS = ('infernal', 'worldstone', 'dunes', 'highlands', 'kurast', 'desert', 'steppes',
        'travincal', 'frozen', 'catacombs')  # WardenKind order
MAX_ARTS = 24
FRAME_RATE = 25


@dataclass(frozen=True)
class Layer:
    """One PopcornFX emitter. `effect` is a path below hd/vfx/particles, without its
    extension. `gradients` are file stems of textures it samples, repainted with `colors`.
    A stem in `veils` is a painted 2D lookup: keep its shape and alpha, change its hue."""
    effect: str
    scale: float = 1.
    y: float = 0.          # height
    z: float = 0.          # forward along a flight
    x: float = 0.
    colors: str = ''
    gradients: tuple[str, ...] = ()
    veils: tuple[str, ...] = ()
    hard_kill: bool = False
    swaps: tuple[tuple[str, str], ...] = ()  # (string in the emitter, replacement), both in full


@dataclass(frozen=True)
class Light:
    color: tuple[float, float, float]
    power: float
    radius: float
    y: float = 3.5


@dataclass(frozen=True)
class Art:
    """`base` is a stock unit below hd/missiles to start from, for its mesh, animation and
    components. `strip` drops its entities by name. `legacy` names a stock missile whose
    sprite the Legacy renderer shows. `sound` is a sounds.txt name, played while it lives."""
    name: str
    frames: int
    layers: tuple[Layer, ...] = ()
    base: str = ''
    strip: tuple[str, ...] = ()
    base_scale: float = 1.
    light: Light | None = None
    vel: int = 0            # 3 * vel / 64 subtiles a frame
    legacy: str = 'dust'
    sound: str = ''
    edit: object = field(default=None, compare=False)  # callable(unit) for the last word on it


SPECTER = 'missiles/finger_mage_spider/finger_mage_spider'
FLAME_BODY = 'data/hd/vfx/textures/pyro/T_FX_fire_plate_med_04.texture'


def creature(folder, clip, colors, part='torso', scale=1., y=0., burning=False, z=0., x=0.):
    """An animated monster body made of light: the finger mage's spider emitter with its
    mesh, skeleton and clip replaced. Clips are the files in the monster's animation folder.
    Bodies in several parts need one layer each."""
    actor = f'data/hd/character/enemy/{folder}/'
    old = 'data/hd/vfx/meshes/missiles/finger_mage_spider/'
    swaps = ((old + 'torso.model', f'{actor}{part}.model'),
             (old + 'skeleton/finger_mage_spider.skeleton', f'{actor}skeleton/{folder}.skeleton'),
             ('data/hd/character/enemy/minispider/animation/walk.animation', f'{actor}animation/{clip}.animation'))
    if burning:
        swaps += (('data/hd/vfx/textures/noise/T_FX_billowy_cloud_noise_gray.texture', FLAME_BODY),)
    return Layer(SPECTER, scale=scale, x=x, y=y, z=z, colors=colors, gradients=('FX_T_Fingermage_grad_01',), swaps=swaps)


def snake(name):
    return re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()


def missile(key, art):
    return f'rwart_{key}_{snake(art.name)}'


def unit_name(key, art):
    return f'warden_art_{key}_{snake(art.name)}'


def arts(key):
    found = tuple(import_module('.' + key, __name__).ARTS)
    names = [a.name for a in found]
    if len(set(names)) != len(names) or len(found) > MAX_ARTS:
        raise ValueError(f'{key}: duplicate names or more than {MAX_ARTS} effects')
    for a in found:
        if (not re.fullmatch(r'[A-Z][A-Za-z0-9]*', a.name) or a.name == 'Count' or not 1 <= a.frames <= 300
                or type(a.vel) is not int or not 0 <= a.vel <= 64 or not (a.layers or a.base)):
            raise ValueError(f'{key}/{a.name}: invalid effect')
    return found


def _find(rel):
    for root in (DATA, particles.BASE_DATA):
        if (root / rel).is_file():
            return root / rel
    raise FileNotFoundError(f'No such game asset: {rel}')


def _ramp(colors):
    stops = [tuple(bytes.fromhex(c)) for c in colors.split()]
    if len(stops) == 4:
        return list(zip((0., .35, .77, 1.), stops))
    return [(i / (len(stops) - 1), c) for i, c in enumerate(stops)]


def _emitter(key, art, index, layer, output):
    """Repaint an emitter's gradients. Returns the path the unit refers to."""
    source = f'hd/vfx/particles/{layer.effect}.particles'
    raw = _find(source).read_bytes()
    if not layer.gradients and not layer.veils and not layer.swaps:
        return 'data/' + source, raw
    stem = f'art_{key}_{snake(art.name)}_{index}'
    strings = particles.extract_particle_strings(raw)
    redirects = dict(layer.swaps)
    for n, texture in enumerate(layer.gradients + layer.veils):
        matches = [s for s in strings if s.lower().endswith('/' + texture.lower() + '.texture')]
        if len(matches) != 1:
            choices = sorted(Path(s).stem for s in strings if s.lower().endswith('.texture'))
            raise ValueError(f'{key}/{art.name}: {texture} is not in {layer.effect}: {choices}')
        if texture in layer.veils:
            data = particles.recolor_rgba_2d_luminance(_find(matches[0][5:]).read_bytes(), _ramp(layer.colors))
        else:
            data = particles.make_rgba_ramp_texture(256, 16, _ramp(layer.colors))
        path = Path(f'hd/vfx/textures/wardens/{stem}_{n}.texture')
        output[path] = data
        redirects[matches[0]] = 'data/' + path.as_posix()
    path = Path(f'hd/vfx/particles/wardens/{stem}.particles')
    output[path] = particles.redirect_particle_strings(raw, redirects)
    return 'data/' + path.as_posix(), output[path]


def unit(key, order, art, output):
    root = 2138000000 + 100000 * KEYS.index(key) + 1000 * order
    raws, layers = {}, []
    for i, layer in enumerate(art.layers):
        if not all(map(isfinite, (layer.scale, layer.x, layer.y, layer.z))) or not 0 < layer.scale <= 20:
            raise ValueError(f'{key}/{art.name}: invalid layer {i}')
        path, raw = _emitter(key, art, i, layer, output)
        raws[path] = raw
        layers.append(dict(id=root + 10 + i, filename=path, y=layer.y, scale=layer.scale, hard_kill=layer.hard_kill))
    light = art.light and dict(id=root + 50, y=art.light.y, color=art.light.color, power=art.light.power,
                               radius=art.light.radius)
    name = unit_name(key, art)
    doc = particles._make_missile_unit(name, root, layers, light, raws)
    for raw in raws.values():  # animated meshes bring a skeleton and a clip
        for ref in particles.extract_particle_strings(raw):
            kind = {'.skeleton': 'skeletons', '.animation': 'animations'}.get(Path(ref).suffix.lower())
            if kind and ref.startswith('data/') and {'path': ref} not in doc['dependencies'][kind]:
                doc['dependencies'][kind].append({'path': ref})
    for entity, layer in zip(doc['entities'][1:], art.layers):
        transform = next(c for c in entity['components'] if c['type'] == 'TransformDefinitionComponent')
        transform['position'].update(x=layer.x, z=layer.z)
    if art.light:
        doc['entities'][-1]['name'] = 'entity_warden_light'
    if art.base:
        base = json.loads(_find(f'hd/missiles/{art.base}.json').read_bytes())
        kept = [e for e in base['entities'] if e['name'] not in art.strip]
        if len(kept) != len(base['entities']) - len(art.strip):
            raise ValueError(f"{key}/{art.name}: strip names {[e['name'] for e in base['entities']]}")
        for j, entity in enumerate(kept):
            entity['id'] = root + 100 + j
            if art.base_scale != 1.:
                for c in entity['components']:
                    if c['type'] == 'TransformDefinitionComponent':
                        c['scale'] = {axis: v * art.base_scale for axis, v in c['scale'].items()}
        base['name'] = name
        base['entities'] = kept + doc['entities'][1:]
        for kind, refs in doc['dependencies'].items():
            known = base['dependencies'].setdefault(kind, [])
            known.extend(ref for ref in refs if ref not in known)
        doc = base
    if art.edit:
        art.edit(doc)
    return doc


def _registered_models():
    names = set()
    for root in (particles.BASE_DATA, DATA):
        path = root / 'hd/model_lod_desc.json'
        if path.is_file():
            names |= {n.lower() for n in json.loads(path.read_bytes())}
    return names


# Clips without events are packed in the bank but missing from the timelines. Read from the bank itself:
# the state machines also name clips that do not exist.
UNLISTED = {('doomknight3', 'run'), ('hellbovine', 'walk2'), ('hellbovine', 'walk3')}


def check(doc, output, models):
    """Everything a unit needs must exist, or the game draws nothing and says nothing."""
    text = json.dumps(doc['entities'])
    for kind in ('particles', 'models', 'textures', 'skeletons', 'animations', 'other', 'json'):
        for ref in (r['path'] for r in doc['dependencies'].get(kind, ())):
            if not ref:
                continue
            rel = Path(ref.replace('\\', '/').removeprefix('data/'))
            if rel in output:
                continue
            if kind == 'models':
                if ref.lower() not in models:
                    raise ValueError(f"{doc['name']}: unregistered model {ref}")
                rel = rel.with_stem(rel.stem + '_lod0')
            if kind == 'animations':  # clips ship packed, listed by name in the timelines
                try:
                    clips = json.loads(_find(rel.with_name('combined.timelines')).read_bytes())['timelines']
                except FileNotFoundError:  # some stock effect meshes ship the bank alone
                    clips = None
                if clips is not None and rel.stem not in clips and (rel.parts[-3], rel.stem) not in UNLISTED:
                    raise ValueError(f"{doc['name']}: no clip {ref}. There are {sorted(clips)}")
                rel = rel.with_name('combined.animations')
            _find(rel)
    for ref in re.findall(r'"(data/[^"]+\.particles)"', text):
        if {'path': ref} not in doc['dependencies']['particles']:
            raise ValueError(f"{doc['name']}: undeclared emitter {ref}")
    ids = [e['id'] for e in doc['entities']]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{doc['name']}: duplicate entity ids")


def build(key, models=None):
    """{path below data/: bytes} for one Warden."""
    output = {}
    models = models or _registered_models()
    for order, art in enumerate(arts(key)):
        doc = unit(key, order, art, output)
        check(doc, output, models)
        output[Path(f'hd/missiles/{unit_name(key, art)}.json')] = encode(doc)
    return output


def owned(key):
    """Every file an earlier build of this Warden may have left."""
    for folder, stem in (('hd/missiles', f'warden_art_{key}_'), ('hd/vfx/particles/wardens', f'art_{key}_'),
                         ('hd/vfx/textures/wardens', f'art_{key}_')):
        yield from (p.relative_to(DATA) for p in (DATA / folder).glob(stem + '*'))


def names_header():
    out = ['// Generated by scripts/maps/build_warden_art.py. Do not edit by hand.', '#pragma once', '',
           '#include <cstdint>', '#include <span>', '',
           '// Row numbers into WardenArts. How long each effect lasts, and subtiles a frame if it travels.',
           'namespace RMap::WardenLogic {', 'struct ArtLook { uint16_t frames; float speed; };', '}']
    for key in KEYS:
        found = arts(key)
        out += ['', f'namespace RMap::WardenLogic::{key.capitalize()}::Art {{',
                'enum : uint8_t { ' + ', '.join([a.name for a in found] + ['Count']) + ' };']
        looks = ', '.join(f'{{{a.frames}, {3 * a.vel}.f / 64.f}}' for a in found) or '{0, 0.f}'
        out.append(f'inline constexpr ArtLook Looks[] {{{looks}}};')
        for a in found:
            out.append(f'inline constexpr uint32_t {a.name}Frames = {a.frames};')
            if a.vel:
                out.append(f'inline constexpr float {a.name}Speed = {3 * a.vel}.f / 64.f;')
        out.append('}')
    return '\n'.join(out) + '\n'


def rows(kit):
    """Carrier skills and missiles, always the last block in both tables."""
    import forge
    import sandswept
    for table in (kit.skills, kit.missiles):
        table.insert_at = None
        table.drop_tagged(0, 'rwart_')
    blink = kit.skill('Imp Teleport', 'rwart_blink', {
        'anim': 'SQ', 'seqtrans': 'SQ', 'monanim': 'xx', 'seqnum': ''})
    pose = kit.skill('VampireFireball', 'rwart_pose', {
        **forge.POSE_BASE, 'anim': 'SQ', 'seqtrans': 'SQ', 'monanim': 'xx', 'seqnum': '',
        'stsound': '', 'dosound': '', 'castoverlay': ''})
    # Stock leaves ItemEffect blank, and the engine then refuses a cast made by the server.
    mend = kit.skill('ZakarumHeal', 'rwart_mend', {'ItemEffect': '1'})
    sandswept.bone_fan(kit)
    table = {}
    for key in KEYS:
        table[key] = []
        for art in arts(key):
            name = missile(key, art)
            skill = forge.marker(kit, name, art.legacy, art.frames)
            row = kit.missiles.find(0, name)
            if art.vel:
                kit.api.set_cells(row, kit.missiles, {'Vel': str(art.vel), 'MaxVel': str(art.vel)})
            if art.sound:
                kit.api.set_cells(row, kit.missiles, {'TravelSound': art.sound})
            # The engine counts rows. The *ID column is only a comment, and older rows let it run ahead.
            table[key].append((skill, kit.missiles.rows.index(row)))
    return blink, pose, mend, table


def bindings():
    return {missile(key, a): unit_name(key, a) for key in KEYS for a in arts(key)}
