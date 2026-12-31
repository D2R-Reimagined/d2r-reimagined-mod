"""Sun Scarab. Shafts of sunlight fall where the ground is about to burn, small gold
flames catch under them, then the whole line stands in white-gold fire.

Lights sit only on the few single effects: the pieces of a beam come by the dozen.
"""
from . import Art, Layer, Light

# Glows run up from black. Fire starts bright, like the stock flame ramps, or it looks like soot.
GOLD = '000000 a8680f ffd873 fffdf0'
FIRE = 'bf7a1c f4bf4a ffe9a6 ffffff'
SUN = (1., .84, .5)


def shaft(x=0.):
    # The Horadric staff room's light: one soft vertical ray, already pale gold.
    return Layer('missiles/horadric_light_beamstreaks/fx_horadric_light', x=x, hard_kill=True)


def fire(scale=1., x=0., z=0.):
    # One segment of Diablo's fire wall, about three subtiles across, burning at once.
    return Layer('missiles/diabwall/vfx_diabwall', scale=scale, x=x, z=z, colors=FIRE, hard_kill=True,
                 gradients=('T_FX_flame_gradient_07', 'T_FX_flame_gradient_09'))


def flame(x=0., z=0.):
    # The burning head of Ring of Fire's trail, about two subtiles wide. Unlike the fire wall,
    # which stays where it was lit, it travels with its missile. Only a few sparks drop behind.
    return Layer('missiles/ring_of_fire/vfx_ring_of_fire_trail', x=x, z=z, colors=FIRE, hard_kill=True,
                 gradients=('T_FX_flame_gradient_02',))


def ripple(x=0., z=0.):
    # One flat ring that swells and fades every three quarters of a second.
    return Layer('season2/boss_bw_thrall_ring', x=x, y=.1, z=z, colors=GOLD, hard_kill=True,
                 gradients=('boss_bw_crimson_grad',))


# The language of both attacks: light alone is a warning, fire is about to hurt or does.
# Beam pieces are eight subtiles long, side by side across the flight, so that neighbours in
# a line close up into one wall of fire. The first stands still and the second travels.
STANDING = (fire(x=-5.4), fire(), fire(x=5.4), shaft())
TURNING = (flame(-5.4, 1.5), flame(z=1.5), flame(5.4, 1.5), shaft())

ARTS = (
    # First warning: a shaft of sunlight with a thin gold ripple at its foot.
    Art('Dawn', 50, (shaft(), ripple()), legacy='sanctuarybolt'),
    # Second warning, for the last second: small fires catch along the line of a wheel.
    Art('Kindle', 20, (shaft(), fire(.55, -4., 2.), fire(.55, 4., -2.)), vel=1, legacy='firewall'),
    # The same for the slam, which is wider: ripples and fires run along both of its edges.
    Art('Smoulder', 21, (shaft(), *(ripple(x, z) for x in (-4., 4.) for z in (-3.2, 3.2)),
                         fire(.55, -4., 4.4), fire(.55, 4., -4.4)), vel=1, legacy='firewall'),
    # The beam while it stands still. The crawl only turns the piece along the beam.
    Art('Still', 12, STANDING, vel=1, legacy='diabwall'),
    # The turning beam. Ray<k> burns 8k-4 subtiles from the hub, so its speed is 4k-2. Half<k> is
    # the same for half a beat: the second pair of beams starts and ends its turn with it.
    *(Art(f'{name}{k}', frames, TURNING, vel=4 * k - 2, legacy='firebolt')
      for name, frames in (('Ray', 18), ('Half', 10)) for k in range(1, 6)),
    # A shaft of light gliding ahead of the beam, without fire: this is the way it turns.
    Art('Runner', 16, (shaft(), ripple()), vel=11, legacy='sanctuarybolt'),
    # A small sun over the hub for the whole wheel: the holy bolt's star of turning flares.
    Art('Sun', 96, (Layer('missiles/holy_bolt_missile/holybolt_missile_b', scale=1.6, y=9., colors=GOLD,
                          gradients=('FX_T_lightningGrad_02', 'FX_T_lightningGrad_03')),),
        light=Light(SUN, 4000., 14., 8.), legacy='taintedsunball', sound='quest_tainted_sun_ball_1'),
    # Where the beams meet.
    Art('Core', 18, (fire(1.2), shaft()), legacy='diabwall'),
    # The slam's blast: a gold fireball pop as wide as the ray, half a second long.
    Art('Sear', 14, (Layer('missiles/exp_arrow_explode/vfx_exp_arrow_explode', colors=FIRE,
                           gradients=('T_FX_flame_gradient_03',)),), legacy='explodingarrowexp'),
    # A bolt out of the sky, white with a gold glow. Strike is the one that is heard.
    *(Art(name, 12, (Layer('missiles/lightningbolt_big/lightning_bolt_big', colors=GOLD, hard_kill=True,
                           gradients=('T_FX_lightning_Grad_04',)),), legacy='handofgod', sound=sound)
      for name, sound in (('Bolt', ''), ('Strike', 'quest_tainted_sun_flash_1'))),
    # "Stand here": Sanctuary's calm floor emblem, a small one under each wing tip.
    Art('Wing', 21, (Layer('overlays/paladin/sanctuaryback/fx_sanctuary_overlay', scale=.6, y=.1,
                           hard_kill=True),), legacy='sanctuarybolt'),
    # The shell takes the light: a gold lightning burst on the boss.
    Art('Refract', 25, (Layer('missiles/bighead_lightning_explosion/bighead_lighning_explosion', y=3., colors=GOLD,
                              gradients=('FX_T_lightningGrad_01',)),),
        light=Light(SUN, 3000., 10.), legacy='handofgod', sound='impact_lightning_1'),
    # A vented wing: the Valkyrie's arrival, a holy flash with a flat star.
    Art('Vent', 25, (Layer('overlays/common/valkyriestart/valkriestart_overlay', colors=FIRE,
                           gradients=('T_FX_FadedYellow_Gradient',)),),
        legacy='sanctuarybolt', sound='paladin_holybolt_impact_1'),
)
