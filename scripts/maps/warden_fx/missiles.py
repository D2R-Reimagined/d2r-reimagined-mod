"""One HD treatment for each projectile used between arena signatures.

Keep the existing launch point, tracked components, arrow mesh and skill
filters. Add just one moving layer, killed with the missile. Never multiply
lights on the Scarab's spray, the ice shards or the Inquisitor's chain.
"""
from dataclasses import dataclass
import json
from pathlib import Path

from . import encode, particles


@dataclass(frozen=True)
class Flight:
    missile: str
    base: str
    effect: str
    gradients: tuple[str, ...]
    colors: str
    scale: float
    height: float
    forward: float = 0.


# Each palette runs from cold residue through the saturated edge to a small
# incandescent core. Leave masks, noise and alpha curves in the emitter alone.
FLIGHTS = {
    'infernal': Flight('hellfire_bolt', 'fireball', 'al_shrapnel',
                       ('T_FX_flame_gradient', 't_fx_holyfire_gradient_05_sat'),
                       '170404 8e1805 f86510 fff1a2', .77, 4., 2.3),
    'worldstone': Flight('rift_wave_m', 'expansion_shockwave', 'al_tremor',
                         ('t_fx_orangeyellow_gradient', 'T_FX_Shockwave_Gradient_02'),
                         '13090b 672126 ba4730 f9bb86', .85, .38),
    'dunes': Flight('static_bolt', 'charged_bolt', 'tc_voltaic',
                    ('boss_tc_light_grad',), '170f08 9f5d08 f2bd34 fffacf', .34, .12),
    'highlands': Flight('ember_arrow', 'fire_arrow', 'mc_needle',
                        ('boss_mc_quicksilver_grad',), '200407 921226 ed4a1d ffd68c', .43, 5., 1.),
    'kurast': Flight('pyre_bolt_missile', 'fireball', 'mc_orb',
                     ('boss_mc_orb_grad',), '160903 97531c f2ae57 fffde2', .66, 4., 2.3),
    'desert': Flight('sandstorm_devil', 'expansion_twister', 'mc_shatter_ring',
                     ('boss_mc_astral_grad', 'T_FX_Bluelightning_Gradient'),
                     '130e09 57391d b17940 eac286', .54, .15),
    'steppes': Flight('ash_skull_m', 'skull_fire', 'bw_siphon',
                      ('boss_bw_blood_ribbon_grad',), '0b060d 511128 ad281a ff8d42', .54, 4.5),
    'travincal': Flight('judgment_bolt', 'chainlightningBolt', 'tc_lash_core',
                        ('boss_tc_venom_grad', 'FX_T_AndarielMissile_GreenGrad_02'),
                        '0b0e20 465281 c6aa74 fffad8', .38, 4.),
    'frozen': Flight('glacial_orb_ball', 'ice_orb', 'tc_boreal_rime',
                     ('boss_tc_boreal_grad',), '090c25 294283 6fcada e9ffff', .61, 4.),
    'catacombs': Flight('blight_bolt', 'poison_nova', 'tc_lash',
                        ('boss_tc_venom_grad',), '0b1006 3d581a 97af2d e9d978', .57, 5.),
}


def layer(key, flight, studio, output):
    """Retarget the mod's PopcornFX indices, including the painted 2D maps."""
    source = studio / f'hd/vfx/particles/season2/boss_{flight.effect}.particles'
    raw = source.read_bytes()
    strings = particles.extract_particle_strings(raw)
    colors = [tuple(bytes.fromhex(color)) for color in flight.colors.split()]
    ramp = list(zip((0., .35, .77, 1.), colors, strict=True))
    redirects = {}
    for gradient in flight.gradients:
        old, = [s for s in strings if s.endswith('/' + gradient + '.texture')]
        # The two ribbon emitters need a 2D lookup. Preserve the mod's
        # authored falloff and alpha instead of stretching a flat ramp.
        if gradient in ('boss_mc_orb_grad', 'boss_bw_blood_ribbon_grad', 'FX_T_AndarielMissile_GreenGrad_02'):
            template = 'boss_mc_orb_grad' if gradient == 'boss_mc_orb_grad' else 'boss_bw_blood_ribbon_grad'
            texture = (studio / f'hd/vfx/textures/season2/{template}.texture').read_bytes()
            data = particles.recolor_rgba_2d_luminance(texture, ramp)
            suffix = '_veil'
        else:
            data = particles.make_rgba_ramp_texture(256, 16, ramp)
            suffix = ''
        path = Path(f'hd/vfx/textures/wardens/{key}{suffix}.texture')
        output[path] = data
        redirects[old] = 'data/' + path.as_posix()
    path = Path(f'hd/vfx/particles/wardens/{key}.particles')
    output[path] = particles.redirect_particle_strings(raw, redirects)
    return 'data/' + path.as_posix(), output[path]


def projectiles(studio):
    output = {}
    registry = Path('hd/missiles/missiles.json')
    bindings = json.loads((studio / registry).read_bytes())
    for i, (key, flight) in enumerate(FLIGHTS.items()):
        missile = 'rmap_' + flight.missile
        if bindings[missile] != flight.base:
            raise ValueError(f'{missile}: review changed flight effects before staging')
        name = 'warden_' + key
        unit = json.loads((particles.BASE_DATA / 'hd/missiles' / (flight.base + '.json')).read_bytes())
        unit['name'] = bindings[missile] = name
        vfs, raw = layer(key, flight, studio, output)
        root = 2137000000 + 100 * i
        accent = particles._make_missile_unit(name, root, [
            dict(id=root + 10, filename=vfs, y=flight.height, scale=flight.scale, hard_kill=True)
        ], None, {vfs: raw})
        entity = accent['entities'][1]
        entity['name'] = 'entity_warden_trail'
        for component in entity['components']:
            component['name'] = 'warden_' + component['name']
        transform = next(c for c in entity['components'] if c['type'] == 'TransformDefinitionComponent')
        transform['position']['z'] = flight.forward
        # Track the same moving source during the first half second of flight.
        release = next((c for e in unit['entities'] for c in e['components']
                        if c['type'] == 'TrackReleasePointDefinitionComponent'), None)
        if release:
            entity['components'].append(dict(release, name='warden_release'))
        for j, original in enumerate(unit['entities']):
            original['id'] = root + j
        unit['entities'].append(entity)
        for kind, refs in accent['dependencies'].items():
            for ref in refs:
                if ref not in unit['dependencies'][kind]:
                    unit['dependencies'][kind].append(ref)
        output[Path(f'hd/missiles/{name}.json')] = encode(unit)
    output[registry] = encode(bindings)
    return output
