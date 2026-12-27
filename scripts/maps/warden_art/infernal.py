"""Forgemaster. Fire about to hurt is orange, cooling white-hot metal and steam are safe."""
from . import Art, Layer, Light

SLAG = '1C0200 8E1400 FF7A0C FFF3C4'  # dark slag, red, orange, white-hot
POOL = '2A1000 D8780E FFE08A FFFFFF'  # mostly white: the one bright thing that is good to stand in
STEAM = '0A0C0E 5C6268 B9BEC2 FFFFFF'

# The Artificer's burning slag: a flat fire disc, flames and sparks, about 1.5 subtiles across
# each way, no light. Its fire stays where it was lit, so it must never be launched.
FIRE = 'season2/boss_al_slag'
FIRE_MAPS = ('t_fx_redgold_gradient', 't_fx_orangeyellow_gradient', 't_fx_burntorange_gradient')


def fire(scale):
    return Layer(FIRE, scale=scale, colors=SLAG, gradients=FIRE_MAPS, hard_kill=True)


def pool(scale):
    """The Holy Freeze floor disc, 3.6 subtiles each way, as swirling white-hot metal."""
    return Layer('overlays/paladin/holyfreeze/fx_holyfreeze_overlay', scale=scale, colors=POOL,
                 gradients=('T_FX_lightning_gradient',), hard_kill=True)


def steam(scale, y=0.):
    """A rising smoke column, about 3 subtiles each way, painted pale. It thickens for 1.5 s."""
    return Layer('objects/vfx_only/client_smoke_1/vfx_client_smoke_1', scale=scale, y=y, colors=STEAM,
                 gradients=('T_FX_AlphaRemapCurve_blinkfix',), hard_kill=True)


# The lava splash decal of the Druid's volcano. Flat, one layer.
LAVA = 'missiles/expansion_rock_lava_pool/vfx_expansion_rock_lava_pool'

# The Druid's Molten Boulder at its own speed, 3.9 subtiles across instead of 2.3. Only the rock
# follows the flight. Its flames and sparks fall behind for half a second.
BOULDER = Layer('missiles/expansion_molten_boulder_roll/vfx_expansion_molten_boulder_roll',
                scale=1.7, y=2.55, hard_kill=True)

ARTS = (
    # Hammer. The floor under the forge glows: a scorched, burning plate over the whole disc.
    Art('Anvil', 56, (Layer('season2/vfx_fissure_iron_sigil', scale=2., hard_kill=True),),
        legacy='firesmall', sound='druid_volcano'),
    # Small fires on the edge of the disc: outside them is safe.
    Art('Rim', 56, (fire(.75),), legacy='firesmall'),
    # The last second: high flames fill the inside.
    Art('Heat', 24, (fire(1.7),), legacy='firewall'),
    # The hammer lands: a short wide blast with a flat shock ring, 6 subtiles at scale 1.
    Art('Blow', 20, (Layer('missiles/expansion_fire_trauma_xplosion/expansion_fire_trauma_xplosion', scale=1.3),),
        light=Light((1., .55, .16), 9000, 18), legacy='explodingarrowexp', sound='quest_hellforge_smash'),
    # An orange forge burst, 3.3 subtiles, the same one his hammer throws. Also where boulders break out.
    Art('Splash', 25, (Layer('season2/boss_al_burst', scale=1.25),), legacy='explodingarrowexp'),
    # The struck floor: a swirl of white-hot metal that shrinks as it cools.
    Art('PoolWide', 12, (pool(1.95),), light=Light((1., .86, .55), 5000, 14), legacy='sanctuarycenter'),
    Art('PoolMid', 12, (pool(1.4),), light=Light((1., .8, .45), 4000, 12), legacy='sanctuarycenter'),
    Art('PoolSmall', 12, (pool(.85),), light=Light((1., .74, .36), 3000, 10), legacy='sanctuarycenter'),
    # White steam stands over the middle until the second blow: come back here.
    Art('Steam', 49, (steam(1.3),), legacy='icebreaksmoke', sound='quest_anyasteam'),
    # Ground that will erupt, first and second half of the warning: a splash of lava with a
    # low flame, then a fire twice the size.
    Art('Crack', 23, (Layer(LAVA, hard_kill=True), fire(.6)), legacy='firesmall'),
    Art('HotCrack', 22, (Layer(LAVA, hard_kill=True), fire(1.35)), legacy='firewall'),
    # Andariel's column of fire out of the floor, 1.3 s, no light.
    Art('Pillar', 20, (Layer('missiles/andariel_flame_death/andariel_flame_death', scale=.65),),
        legacy='andycolumnfire'),
    # The same for one hero who stands far off: a single patch, 3.5 subtiles each way.
    Art('Spark', 23, (Layer(LAVA, scale=1.6, hard_kill=True), fire(1.2)), legacy='firesmall'),
    Art('HotSpark', 22, (Layer(LAVA, scale=1.6, hard_kill=True), fire(2.2)), legacy='firewall'),
    Art('Eruption', 25, (Layer('missiles/andariel_flame_death/andariel_flame_death', scale=.65),
                         Layer('season2/boss_al_burst', scale=1.1)), legacy='andycolumnfire'),
    # Quenched: the cracks only give a puff of steam. The poison cloud puff, 2.9 subtiles, in white.
    Art('Hiss', 20, (Layer('missiles/poison_smoke_puff/fx_poison_smoke_puff', scale=1.1, colors=STEAM,
                           gradients=('T_FX_SickGreen_Gradient', 'T_FX_FadedYellow_Gradient')),),
        legacy='icebreaksmoke'),
    # The boss stands open, wrapped in steam for exactly as long as he is. White-hot if earned.
    Art('Vent', 60, (steam(.9, y=1.), Layer('overlays/common/valkyriestart/valkriestart_overlay')),
        legacy='icebreaksmoke', sound='quest_anyasteam'),
    Art('LongVent', 85, (steam(1.1, y=1.), pool(.8),
                         Layer('overlays/common/valkyriestart/valkriestart_overlay', scale=1.4)),
        legacy='icebreaksmoke', sound='quest_anyasteam'),

    # Slag. The lengths suit the two sides of the court, and heroes who stand outside it.
    Art('Boulder', 66, (BOULDER,), vel=8, legacy='moltenboulder'),
    Art('ShortBoulder', 54, (BOULDER,), vel=8, legacy='moltenboulder'),
    Art('LongBoulder', 88, (BOULDER,), vel=8, legacy='moltenboulder'),
    # Heard, once for each rank: the volcano at the forge as it breaks.
    Art('Rumble', 60, (Layer('season2/boss_al_burst', scale=1.6),), light=Light((1., .5, .12), 8000, 16),
        legacy='explodingarrowexp', sound='druid_boulderloop'),
)
