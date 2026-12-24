"""The Worldbreaker: broken ground, red-violet worldstone light, and the herd.

Red-violet always means danger. Gold appears only where the quake can be thrown back.
"""
from . import Art, Layer, Light, creature

CORRUPT = '12020c 6a0f3a d8386f ffc4e0'     # light out of the cracks
DUST = '180a12 4a2536 9a5a76 d8a8bc'        # floor dust in that light
GHOST = '16031a 6e1650 e0508c ffe0f0'
GOLD = '2a1c06 8a6420 e8c86a fff6d8'

RIPPLE = 'season2/boss_bw_thrall_ring'      # one flat ring, growing every 0.75 s, r 1.5
JOLT = 'overlays/common/dust/vfx_dust'      # Seismic trail: dust ring and hopping rocks, r 2.7, 1.6 s
STOMP = 'character/enemy/siegebeast1/vfx_siegebeast_dust'  # wide dust ring and clouds, r 6, 2 s
CHUNKS = 'character/enemy/boneprison1/boneprison_skill1_debris'


def cracks(radius):
    """The Charge quake's fractured floor, a decal of this radius in subtiles, without its orange glow."""
    return Layer(f'missiles/charge_quake/vfx_charge_quake_t1_r{radius}')


def ripple(scale):
    return Layer(RIPPLE, scale=scale, y=.15, colors=CORRUPT, gradients=('boss_bw_crimson_grad',))


def jolt(scale):
    return Layer(JOLT, scale=scale, colors=DUST, gradients=('T_FX_Brown_Dust_Gradient_02',))


ARTS = (
    # Quake. A quarter with its aisle is 28 subtiles square: one big fracture and eight small.
    # One wide flat ring runs over the ground: this quarter is next.
    Art('Shiver', 19, (ripple(8.),), legacy='shockwave'),
    # A web of cracks 16 across, a slow violet pulse over it, light from below.
    Art('Fault', 57, (cracks(8), ripple(5.)), light=Light((.85, .15, .5), 9000., 22.),
        legacy='erruption crack 1', sound='andariel_quake_loop'),
    Art('Splinter', 57, (cracks(4), ripple(2.4)), legacy='erruption crack 2'),
    # Red smoke and glow climb out of the big fracture for the last second and a half.
    Art('Seethe', 42, (Layer('character/enemy/minionspawner1/vfx_minionspawner_attack1', scale=1.5, colors=CORRUPT,
                             gradients=('T_FX_FingerMageGard_02', 'T_FX_flame_gradient_04')),),
        legacy='volcano overlay fire'),
    # The floor tears open with corrupt fire inside and falls shut again.
    Art('Rupture', 60, (Layer('missiles/expansion_eruption_crack/vfx_expansion_eruption_crack', scale=1.8, colors=CORRUPT,
                              gradients=('T_FX_flame_gradient_07',)),), legacy='volcano explosion',
        sound='druid_boulderexplode_1'),
    # A heavy stomp: a wide dust ring, clouds and flying rock.
    Art('Upheaval', 50, (Layer(STOMP, colors=DUST, gradients=('T_FX_Brown_Dust_Gradient',)), Layer(CHUNKS, y=.1)),
        legacy='volcano explosion'),
    Art('Spall', 40, (jolt(1.5),), legacy='dust'),
    # The catch: a slowly turning golden emblem under a soft shaft of light.
    Art('Garnet', 57, (Layer('overlays/paladin/redemptionback/fx_redemption_overlay', scale=1.5, y=.2, colors=GOLD,
                             gradients=('T_FX_RedOrange_Gradient2',)),
                       Layer('missiles/horadric_light_beamstreaks/fx_horadric_light', scale=1.4)),
        light=Light((1., .8, .35), 5000., 12.), legacy='sanctuarycenter'),
    # The Valkyrie's arrival flash under a gold light: the shock went back into the Warden.
    Art('Grounded', 25, (Layer('overlays/common/valkyriestart/valkriestart_overlay', scale=1.5),),
        light=Light((1., .8, .35), 6000., 14.), legacy='sanctuarycenter'),

    # Stampede. A lane is 7 subtiles wide.
    # The Worldbreaker stamps: dust rolls out from its feet, and the floor rumbles until the herd has passed.
    Art('Bellow', 130, (Layer(STOMP, colors=DUST, gradients=('T_FX_Brown_Dust_Gradient',)),), legacy='volcano explosion',
        sound='andariel_quake_loop'),
    # The floor jumps and stays cracked and pulsing, as wide as the lane, until the herd is through.
    Art('Tremor', 90, (cracks(3), jolt(1.2), ripple(2.1)), legacy='erruption crack 2'),
    # A ghost cow tramples on the spot. It creeps, because only a flight turns to face its way.
    Art('Pawing', 40, (creature('hellbovine', 'walk', GHOST, scale=1.4),), vel=1, legacy='bonespirit',
        sound='creature_cow_1'),
    # The same ghost at full charge, 21 subtiles a second. One mesh and no light: up to ten run at once.
    Art('Cattle', 79, (creature('hellbovine', 'walk', GHOST, scale=1.4),), vel=18, legacy='bonespirit'),
    # Two-layer puff under the hooves.
    Art('Hoofbeat', 10, (Layer('character/hit_react/vfx_attacksuccess_point_dust', scale=1.8, y=.3),), legacy='dust'),
)
