"""The Ashen Knight: grey ash with ember cores. Orange hurts. Pale gold is where to step."""
from . import Art, Layer, Light, creature

EMBER = '120a07 7a2408 f0691a ffe2a8'
ASH = '0d0b0a 4b4541 e2631b ffd79a'   # an ashen body, lit only where the fire plate is hottest
MUTED = '080706 2e2a28 8a3d16 e08a45'  # the same body before it charges
GOLD = '2a1f10 9c7a3c ffe6a0 fffaf0'

FOOTPRINT = 'character/common/fx_chronicle_footprint'
RING = 'season2/boss_bw_thrall_ring'
IGNITER = 'missiles/firewallmaker/vfx_firewallmaker'
CINDERS = 'season2/boss_tc_solar_target'
BURST = 'missiles/exp_arrow_explode/vfx_exp_arrow_explode_armageddon'


def footprint(colors, scale):
    # Its decal lives as long as the unit. Without the hard kill a cleared print would stay.
    return Layer(FOOTPRINT, scale=scale, colors=colors, gradients=('FX_resistFire_Aura_Gradient',), hard_kill=True)


def ring(colors, radius):  # one flat ripple, 1.5 subtiles at scale 1
    return Layer(RING, scale=radius / 1.5, y=.3, colors=colors, gradients=('boss_bw_crimson_grad',))


def igniter(scale):
    """What the stock Fire Wall's maker lays as it flies. It lights a new patch, 2 subtiles at
    scale 1, for every step of ground it covers, so a fast flight has no holes. Each dies in a
    quarter second. Most fire effects only burn where they were launched."""
    return Layer(IGNITER, scale=scale, colors=EMBER, gradients=('T_FX_flame_gradient_07',))


def knight(clip, colors, burning=True):
    return tuple(creature('doomknight3', clip, colors, part=part, scale=1.35, burning=burning)
                 for part in ('torso', 'head_hrn'))


# The burning rider: a horned doom knight at a run in a swirl of ash and cinders that moves
# with him, 2.5 subtiles to each side like his lane. No lights, and nothing of him lingers.
RIDER = knight('run', ASH) + (
    Layer(CINDERS, scale=.85, colors=ASH, gradients=('boss_tc_boreal_grad',), hard_kill=True),)

ARTS = (
    # Slam. A large glowing bootprint inside one ember ripple as wide as its burst.
    Art('Print', 16, (footprint(EMBER, 3.5), ring(EMBER, 3.)), legacy='firesmall'),
    # The one to stamp out now: pale gold under a thin shaft of light.
    Art('PrintNext', 16, (footprint(GOLD, 3.5), ring(GOLD, 2.),
                          Layer('missiles/horadric_light_beamstreaks/fx_horadric_light', scale=.8, hard_kill=True)),
        legacy='sparkle'),
    # A print going out: one puff of grey dust.
    Art('Snuff', 12, (Layer('character/hit_react/vfx_attacksuccess_point_dust', scale=1.7),), legacy='dust'),
    # Three thin seams of fire creep through the wedge the sword will cut.
    Art('Rift', 24, (igniter(.5),), vel=14, legacy='firesmall'),
    # Where to stand to catch the blade: gold ripples and light, no footprint.
    Art('Catch', 16, (ring(GOLD, 2.), Layer('missiles/horadric_light_beamstreaks/fx_horadric_light', scale=1.1,
                                            hard_kill=True)), legacy='sparkle'),
    # The cleave was stopped: the Valkyrie's arrival, a gold flash with a flat star, on the Knight.
    Art('Clash', 25, (Layer('overlays/common/valkyriestart/valkriestart_overlay', scale=.8, colors=GOLD,
                            gradients=('T_FX_FadedYellow_Gradient', 'T_FX_Valkerie_grad_01')),),
        legacy='sparkle', sound='shrine_exploding'),
    # The burning slash itself: three broad seams that reach the rim in five frames, 15 subtiles
    # and the width of a patch. The blasts below fill the wedge on the frame of the hit.
    Art('Slash', 5, (igniter(1.6),), vel=64, legacy='blaze'),
    # Wide quick blast, 3 subtiles, no light. Six of them fill the wedge.
    Art('SlashFire', 18, (Layer('missiles/expansion_fire_trauma_xplosion/expansion_fire_trauma_xplosion', scale=.55,
                                colors=EMBER, gradients=('T_FX_flame_gradient_07', 'T_FX_flame_gradient_03')),),
        legacy='meteorexplode'),
    # A print going up: a smoky fire pop of its 3 subtiles.
    Art('PrintBurst', 25, (Layer(BURST, scale=.95, colors=EMBER, gradients=('T_FX_flame_gradient_09',)),),
        legacy='meteorexplode', sound='Warlock_Skill_Cleave_04'),

    # Arena. The Knight calls: rays shoot up around him and flash after a second.
    Art('Summon', 60, (Layer('missiles/herald_show/herald_show_magic', scale=.5, colors=EMBER,
                             gradients=('T_FX_flame_gradient_07', 'T_FX_gradient_fallen_shaman_desaturated')),),
        legacy='sparkle', sound='diablo_firewall'),
    # A thin seam of fire races down the middle of each lane, the way the rider will.
    Art('Lane', 26, (igniter(.5),), vel=48, legacy='firesmall'),
    # A dim knight walks out of the ash up to the line.
    Art('Muster', 25, knight('walk', MUTED), vel=4, legacy='dust'),
    Art('Rider', 53, RIDER, vel=24, legacy='blaze'),
    # One rider in each line carries the roar for all of them.
    Art('RiderLead', 53, RIDER, vel=24, legacy='blaze', sound='Warlock_Skill_Flame_Wave_Travel_03'),
)
