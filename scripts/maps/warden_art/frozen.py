"""Rime Matron. Real ice out of the ground, and hoarfrost that whitens it first.

Every fang is the stock ice bolt model in its own lit ice material, stood on end and
scaled up, the way the stock arrow units carry a model. The frost is the Tempest Choir's
rime disc, about three subtiles wide at scale 1. Frost means danger. Gold means safe: the
only warm color of the fight is the holy ground that stays whole.
"""
from dataclasses import replace
from math import cos, pi, sin

from . import Art, Layer, Light

FROST = '08123a 2456a8 8fd0f5 f4fdff'
SNOW = '1a2740 5f86b4 bcdcf2 ffffff'
CALM = '0a1a2c 3f7fa0 b9eef5 ffffff'
THREAD = '1c4f9a 8fd0f5 f4fdff ffffff'
ICE_BLUE = (.45, .72, 1.)
PALE = (.8, .95, 1.)
GOLD = (1., .82, .45)

ICE = 'data/hd/vfx/meshes/lit_mesh/icebolt/'
MODEL = ICE + 'fx_mesh_icebolt.model'


def rime(scale):
    # Snow and glitter over a frosted disc. It fades in over a second.
    return Layer('season2/boss_tc_boreal_rime', scale=scale, colors=FROST, gradients=('boss_tc_boreal_grad',),
                 hard_kill=True)


def swirl(scale):
    # Holy Freeze's flat frost pattern, 3.6 subtiles at scale 1, there from the first frame.
    return Layer('overlays/paladin/holyfreeze/fx_holyfreeze_overlay', scale=scale, colors=FROST,
                 gradients=('T_FX_lightning_gradient',), hard_kill=True)


def snow(scale):
    # The dust ring with rocks thrown up, 2.7 subtiles at scale 1, as powder snow.
    return Layer('overlays/common/dust/vfx_dust', scale=scale, colors=SNOW, gradients=('T_FX_Brown_Dust_Gradient_02',))


def ripple(scale):
    # One bright flat ring that grows to 1.5 subtiles at scale 1, over and over.
    return Layer('season2/boss_bw_thrall_ring', scale=scale, y=.2, colors=THREAD, hard_kill=True,
                 gradients=('boss_bw_crimson_grad',))


def haven(scale):
    # Sanctuary's golden floor emblem, 3.8 subtiles at scale 1, under a shaft of warm light.
    return (Layer('overlays/paladin/sanctuaryback/fx_sanctuary_overlay', scale=scale, y=.2, hard_kill=True),
            Layer('missiles/horadric_light_beamstreaks/fx_horadric_light', scale=scale, y=1., hard_kill=True))


# A gust of breaking ice with a flash, 1.4 subtiles at scale 1.
BREAK = 'season2/boss_tc_boreal_shatter'


def fangs(spikes):
    """Add ice fangs to a unit: (x, z, height, width, lean, heading) in HD units and radians.
    Two HD units are a subtile. The model's long taper points down, so each is turned over.
    It is widest at its origin, which sits just below the floor."""
    def edit(doc):
        root = doc['entities'][0]['id']
        for i, (x, z, height, width, lean, heading) in enumerate(spikes):
            pitch, yaw = (pi + lean) / 2, heading / 2
            tall, wide = height / 1.92, width / .7
            doc['entities'].append({'type': 'Entity', 'name': f'fang{i}', 'id': root + 200 + i, 'components': [
                {'type': 'ModelDefinitionComponent', 'name': f'fang{i}_ModelDefinition', 'filename': MODEL,
                 'visibleLayers': 1, 'lightMask': 19, 'shadowMask': 3, 'ghostShadows': False, 'floorModel': False,
                 'terrainBlendEnableYUpBlend': False, 'terrainBlendMode': 1},
                {'type': 'TransformDefinitionComponent', 'name': f'fang{i}_TransformDefinition',
                 'position': {'x': x, 'y': -.08 * height, 'z': z},
                 'orientation': {'x': cos(yaw) * sin(pitch), 'y': sin(yaw) * cos(pitch),
                                 'z': -sin(yaw) * sin(pitch), 'w': cos(yaw) * cos(pitch)},
                 'scale': {'x': wide, 'y': tall, 'z': wide}, 'inheritOnlyPosition': False}]})
        doc['dependencies']['models'].append({'path': MODEL})
        doc['dependencies']['textures'].extend(
            {'path': f'{ICE}IceShard_A_{kind}.texture'} for kind in ('ALB', 'NRM', 'ORM'))
    return edit


def cluster(radius, height, around, grown=1.):
    """One great fang with others leaning out of it, tips just inside `radius` HD units."""
    spikes = [(0., 0., height * grown, height * .36, .06, 1.)]
    for i in range(around):
        turn = 2 * pi * i / around + .3 * (i % 2)
        tall = height * (.62 + .16 * ((i * 5) % 3) / 2)
        lean = .42 + .1 * (i % 2)
        foot = radius - tall * sin(lean)
        spikes.append((foot * sin(turn), foot * cos(turn), tall * grown, height * .27, lean, turn))
    return fangs(spikes)


FANGS, GREAT = (7., 12., 6), (10., 16., 8)
# A palisade eight subtiles long across its flight, leaning the way it goes.
FACE = tuple((-6.6 + 2.2 * i, (.9, -1., .6, -.4, 1., -.9, .5)[i], (7., 10., 8.5, 12., 9., 11., 7.5)[i],
              (3.4, 3.9, 3.7, 4.3, 3.7, 4., 3.4)[i], .22, (.3, -.1, .1, 0., -.1, .1, -.3)[i]) for i in range(7))

ARTS = (
    # --- Spikes ---
    # Her frost circles under her while the arms come up, then a funnel pulls the cold in.
    Art('Gather', 58, (swirl(1.2),), light=Light(ICE_BLUE, 2500., 10.), legacy='icesparkle',
        sound='sorceress_cast_cold'),
    Art('Indraw', 30, (Layer('season2/boss_bw_siphon_vortex', scale=1.4, colors=FROST,
                             gradients=('boss_bw_siphon_grad',)),), legacy='icesparkle'),
    # The ground whitens to exactly the size of the burst.
    Art('Chill', 36, (rime(1.15),), legacy='icesparkle'),
    Art('GreatChill', 36, (rime(1.65),), legacy='icesparkle'),
    # The points break the surface.
    Art('Tips', 10, (snow(.5),), legacy='icebreaksmall', edit=cluster(*FANGS, grown=.2)),
    Art('GreatTips', 10, (snow(.8),), legacy='icebreaksmall', edit=cluster(*GREAT, grown=.2)),
    # Man-high fangs and more, in a burst of snow. The first of each volley flash.
    Art('FirstFangs', 26, (snow(1.3),), light=Light(ICE_BLUE, 4000., 12.), legacy='icebreaklarge',
        sound='sorceress_glacialspike_1', edit=cluster(*FANGS)),
    Art('Fangs', 26, (snow(1.3),), legacy='icebreaklarge', edit=cluster(*FANGS)),
    Art('GreatFangs', 26, (snow(1.9),), light=Light(ICE_BLUE, 5000., 14.), legacy='icebreaklarge',
        sound='sorceress_glacialspike_2', edit=cluster(*GREAT)),
    # They break up instead of vanishing: every other one throws shards.
    Art('Crumble', 25, (Layer(BREAK, scale=1.6, colors=FROST, gradients=('boss_tc_boreal_grad',)),),
        legacy='iceexplode'),
    Art('Powder', 25, (snow(1.1),), legacy='iceexplode'),
    # The open side of the cage, and the aisle a cut thread leaves: exactly the open width.
    Art('Door', 52, haven(.78), light=Light(GOLD, 3000., 8.), legacy='sanctuarycenter'),
    # --- Pinch ---
    # The thread: knots of light along a line, then needles running down it.
    Art('Knot', 20, (ripple(1.2),), legacy='icesparkle'),
    Art('Needle', 27, (Layer('season2/boss_mc_needle', scale=1.1, y=3., colors=FROST,
                             gradients=('boss_mc_quicksilver_grad',)),), vel=32, legacy='icebolt'),
    # The hurt Horror she is about to mend.
    Art('Tend', 20, (ripple(1.),), light=Light(PALE, 2000., 6.), legacy='icesparkle'),
    Art('Snap', 30, (Layer(BREAK, scale=2., y=2., colors=CALM, gradients=('boss_tc_boreal_grad',)),),
        light=Light(PALE, 5000., 14.), legacy='iceexplode', sound='sorceress_ice_orb_explode_hd_1'),
    # Cold smoke where the ice will come from. Its own colors, white to grey.
    Art('Fog', 40, (Layer('missiles/expansion_ice_smoke/fx_ice_smoke', scale=1.6),), legacy='ice vapor 1'),
    # The glacier: a wall of leaning fangs that drags its frost behind it, off the safe lane.
    Art('Glacier', 72, (replace(rime(1.3), z=-4.),), vel=6, legacy='glacialspike', edit=fangs(FACE)),
    # The lane along the thread, ten subtiles wide.
    Art('Haven', 73, haven(1.3), light=Light(GOLD, 4000., 11.), legacy='sanctuarycenter'),
    # Hoarfrost left behind the glaciers, by how long until all of it breaks.
    Art('RimeLong', 72, (rime(2.3),), legacy='ice crack 1'),
    Art('Rime', 51, (rime(2.3),), legacy='ice crack 1'),
    Art('RimeShort', 15, (swirl(1.8),), legacy='ice crack 1'),
    # A cold flash with a flat ring, 9 subtiles wide, and snow over all of it.
    Art('Shatter', 25, (Layer('objects/env_organic/anya_yet_again/fx_anya_yet_again_burst', scale=1.1, colors=FROST,
                              gradients=('T_FX_Bluelightning_Gradient',)), snow(2.4)),
        legacy='freezingarrowexp1'),
    # Every other piece of it is only snow and shards of frost: the flash brings its own light.
    Art('Whiteout', 25, (snow(2.9), swirl(1.9)), legacy='freezingarrowexp2'),
)
