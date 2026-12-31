"""The Plague Abbot. Green gas hurts. Warm incense light shows where to be.

Gas must never hang over ground that is safe again. So everything launched here is made
of emitters that follow their unit (RIME, BOMB, ghosts), and what is placed is short or
killed with its unit. RIME takes a second to thicken: ghosts and DISC show at once.
"""
from . import Art, Layer, Light, creature

GAS = '070b04 2c3d12 6f9a26 cfe07a'      # the fog itself, dark olive to sick green
FUME = '050803 1c280d 44601c 8fa845'     # the same, before it is dangerous
VENOM = '0d1405 4c7a16 a4d52f f3ffb4'    # the moment it hurts
BRASS = '1c0d03 7a3f0c d99a35 fff0bd'    # the censer and its coals

RIME = 'season2/boss_tc_boreal_rime'     # low rolling cloud over a swirling floor disc
BOMB = 'missiles/expansion_catapultpoisonbomb/vfx_catapult_poisonbomb'  # the plague catapult's ball of gas
HAZE = 'env/act2/maggot/fx_ambienthaze_green_20x20'                     # the Maggot Lair's green air
PUFF = 'missiles/poison_smoke_puff/fx_poison_smoke_puff'                # one burst with spores
DISC = 'overlays/paladin/convictionfront/fx_conviction_overlay'         # flat glowing floor disc
SAFE = 'overlays/paladin/sanctuaryback/fx_sanctuary_overlay'            # Sanctuary's floor emblem
BEAM = 'missiles/horadric_light_beamstreaks/fx_horadric_light'          # soft shaft of warm light


def rime(scale, colors=GAS, **at):
    return Layer(RIME, scale=scale, colors=colors, gradients=('boss_tc_boreal_grad',), **at)


def bomb(scale, colors=VENOM, **at):
    return Layer(BOMB, scale=scale, colors=colors, gradients=('T_FX_SickGreen_Gradient',), **at)


def puff(scale, colors=VENOM, **at):
    return Layer(PUFF, scale=scale, colors=colors, gradients=('T_FX_SickGreen_Gradient',), **at)


def disc(scale, colors=BRASS, **at):
    return Layer(DISC, scale=scale, colors=colors, hard_kill=True, gradients=('T_FX_GreenYellow_Gradient',), **at)


def ghost(**at):
    """A plague wraith gliding inside the fog. It gives the wall height and a heading."""
    return tuple(creature('wraith1', 'neutral', GAS, part=part, **at) for part in ('torso', 'l_torso', 'r_torso'))


WALL = (rime(1.5, x=-4, y=.3), rime(1.5, x=4, y=2.2)) + ghost(z=2.)

ARTS = (
    # The breath. Fumes seep up along a lane through him and his target, dim at first.
    Art('Fumes', 40, (rime(1.4, FUME, y=.2),), legacy='poisonpuff'),
    # The last second: the same ground boils bright. It goes out as soon as the breath has passed.
    Art('Seethe', 14, (disc(1.9, VENOM, y=.2),), legacy='poisonpuff'),
    # A plague wraith dragged along the lane into the abbot's chest.
    Art('Inhale', 24, ghost(scale=.8), vel=16, legacy='poisonpuff'),
    # Coals glow under the censer: it can be broken.
    Art('Ember', 36, (disc(1.1, y=.2),), light=Light((1., .62, .22), 900., 12.)),
    # The censer hangs open. A blow from inside this ring shatters it.
    Art('Exposed', 15, (disc(1.7, y=.25), disc(1.2, y=.6)), light=Light((1., .74, .3), 2600., 18.),
        sound='sorceress_enchant'),
    # The cough itself, at his mouth.
    Art('Burst', 30, (puff(1.6, y=4., hard_kill=True), puff(1.3, y=1.5, hard_kill=True)), legacy='poisonpuff', sound='greatermummy_gas_1'),
    # The wraiths come back out in a rolling ball of gas. Two abreast fill the lane.
    Art('Cough', 42, (bomb(2., y=3.), disc(1.2, VENOM, y=.3)) + ghost(z=1.), vel=40, legacy='poisonpuff'),
    # The censer broke: gold ring, warm beam and sparks.
    Art('Snuffed', 30, (Layer('overlays/common/healing/fx_healing'),), sound='shrine_resistpoison'),
    # It shattered: a white flash over the same.
    Art('Shattered', 28, (Layer('overlays/common/valkyriestart/valkriestart_overlay', scale=1.3),)),

    # The fog. It piles up against the end wall.
    Art('Gather', 50, (rime(1.4, GAS, x=-4, y=.3), rime(1.4, GAS, x=4, y=3.), Layer(HAZE, y=3.)),
        legacy='poisonpuff'),
    # Low thin mist rolling half a second ahead of the bank, in the nave.
    Art('Vapour', 131, (rime(1.1, FUME, x=-6, y=.2), rime(1.1, FUME, x=6, y=.2)), vel=16, legacy='poisonpuff'),
    # Up to eight subtiles of the bank: rolling gas with a wraith in it.
    Art('Bank', 131, WALL, vel=16, legacy='poisonpuff'),
    # The two pieces beside the gap in the nave, lit so the way through stands out.
    Art('Shoulder', 131, WALL + (bomb(1.6, y=4.),), vel=16, legacy='poisonpuff', sound='object_poison_loop'),
    # Clean air travelling in the gap of the nave.
    Art('Lantern', 131, (Layer(SAFE, y=.1),), light=Light((1., .82, .5), 1800., 12.), vel=16),
    # A step on the way through: a holy floor emblem under a warm shaft. Short, so it is out
    # again long before the next bank can burn there.
    Art('Haven', 17, (Layer(SAFE, y=.1), Layer(BEAM, y=.5))),
)
