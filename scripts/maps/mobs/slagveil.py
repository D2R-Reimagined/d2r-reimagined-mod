"""Slagveil: a hood of volcanic glass over a burnt trunk. When its chain tips light up, everything it
drifts over burns behind it. It follows you, so you decide where the line goes."""
from mobs import Brain, Link, Sequence
from mobs._art import Glow, Lamp, Layers, Picture, Stock, noise

NAME = 'Slagveil'
THEME = 'infernal'
BASE = 'overseer1'
ROLE = 'elite'
PACK = (2, 3)
RESIST = dict(Dm=33, Ma=0, Fi=75, Li=25, Co=0, Po=25)
SPEED = (8, 8)
CELLS = {'MonSound': 'firegolem', 'UMonSound': 'firegolem'}
BODY = {'light-r': 232, 'light-g': 100, 'light-b': 32}

LINK = Link.read('slagveil', body='willowisp1')

LIT = LINK.contacts['signature']            # the four tips are in the floor
SEQUENCES = {'signature': Sequence({LIT: 2})}

# The fire is laid by the game's walk mode, one patch for every subtile it moves, as long as the state lasts.
DRAWS = 90                                  # ticks of walking with the state, after the clip has ended
STATE = LINK.clips['signature'] - LIT + DRAWS
BURNS = 50                                  # ticks a patch hurts
CRUST = 28                                  # ticks its black crust stays after that
WIDE = .85                                  # subtiles from its middle to its edge
# A hero in the middle of the line stands in one to three patches at once, mostly two. Each does a
# point of damage every 1 to 1.5 ticks at tier 1: 25 to 38 a second, and 50 to 75 for two.
FIRE = (32, 48)

BRAINS = {
    # aip1 lights up when the hero is out of reach, aip2 in reach, aip3 swings, aip4 comes closer, aip5
    # never circles, aip6 ticks from one start to the next. The level is the range, about the screen's edge.
    'Megademon': Brain(aidel=13, aips={1: 100, 2: 30, 3: 100, 4: 100, 5: 0, 6: 220},
                       slots={1: ('@slag_wake', 'signature', 24)}),
}
AI = 'Megademon'


def _outline(np, turn):
    """The puddle's edge in HD units for each direction. It is the edge of the damage, give or take a splash."""
    return 2 * WIDE * (1 + .05 * np.sin(2 * turn + 1) + .045 * np.sin(3 * turn + 2.4) + .035 * np.sin(5 * turn + .4)
                       + .02 * np.sin(8 * turn + 1.9))


EDGE = .8                                   # the outline's place between the middle (0) and the end of the mesh (1)


def _puddle(rings=(0, .3, .56, .78, .985), sectors=22, high=0.):
    """A round sheet that follows the outline, a little higher in the middle. u runs outward and v once around, so
    that what changes with time can spread from the middle and crumble from the edge."""
    import numpy as np

    def at(u, k):
        turn = 2 * np.pi * k / sectors
        r = u / EDGE * _outline(np, turn)
        return float(r * np.sin(turn)), .22 * (1 - u * u) + high, float(r * np.cos(turn))
    return tuple((tuple(at(u, i) for u in pair for i in (k, k + 1)), tuple((u, i / sectors) for u in pair for i in (k, k + 1)))
                 for pair in zip(rings, rings[1:]) for k in range(sectors))


def _crust(np, u, v):
    """The bed of the river: a skin in broad folds, warmer in the middle, with a torn edge where the damage ends.
    It has no line that the eye could find again in the next patch."""
    turn = 2 * np.pi * v
    r = u / EDGE * _outline(np, turn)
    x, z = r * np.sin(turn) / 5.2 + .5, r * np.cos(turn) / 5.2 + .5     # places on the floor, not on a wheel
    bend = noise(np, x, z, (3, 3), 2, 11) - .5
    folds = noise(np, x + .25 * bend, z - .25 * bend, (9, 9), 3, 3)
    heat = .775 + .11 * (folds - .5) + .035 * np.exp(-(u / .5) ** 4)
    torn = .30 * (noise(np, x, z, (9, 9), 4, 17) - .5)
    # The torn edge glows through the skin. A sharp bright ring would lie across the next patch and look like scales.
    heat = heat + .075 * np.clip((u - torn - .56) / .2, 0, 1) ** 2
    return np.clip(heat, .752, 1), np.clip((EDGE - .02 - u + torn) / .25 + .5, 0, 1)


def _melt(np, u, v):
    """The hot middle: broad currents that turn slowly, so that no two patches of a trail show the same picture. Its
    cover is thickest in the middle and gone before the edge, and so a row of them makes one bright line."""
    turn = 2 * np.pi * v
    x, z = .5 + .4 * u * np.sin(turn), .5 + .4 * u * np.cos(turn)
    bend = .07 * np.sin(2 * np.pi * (z + .1)) + .04 * np.sin(4 * np.pi * x)
    heat = .875 + .18 * (noise(np, x + bend, z + .5 * bend, (7, 10), 3, 9) - .5)
    plates = np.clip(3 * noise(np, x + bend, z, (5, 5), 2, 27) - 1.3, 0, 1)      # they cool first, and never reach the middle
    heat = heat - .13 * plates * np.clip((u / EDGE - .35) / .3, 0, 1)
    return np.clip(heat, .5, 1), np.interp(u / EDGE, (0, .3, .59, .74, .92), (1, .97, .8, .34, 0))


def _cools(np, tick, u):
    """The crust spreads in two ticks, white. The skin forms and darkens. On the tick the damage ends all of it turns
    dead at once, never earlier. Then it is thin and soft at the edge, so that patches do not darken in steps."""
    burns = np.interp(tick, (0, 4, 15, 30, BURNS), (1, 1, .875, .845, .81))
    burns = burns * np.clip((.6 + tick / 4 - u) / .08, 0, 1)
    dead = np.interp(tick, (BURNS, BURNS + 6, BURNS + CRUST), (.5, .46, .3)) * np.clip((1.02 - u) / .62, 0, 1)
    dead = dead * np.clip((1.3 - 1.45 * (tick - BURNS - 6) / (CRUST - 6) - u) / .5, 0, 1)
    return np.where(tick < BURNS, burns, dead)


def _runs(np, tick, u):
    """White when it lands, then amber. In the last two fifths a dark skin closes in from the sides. It stops where the
    middles of two neighbours still touch, so a bright vein is left until the last tick."""
    closed = np.clip((tick - .56 * BURNS) / (.38 * BURNS), 0, 1)
    skin = np.clip((u / EDGE - (1.3 - .57 * closed)) / .4 + .5, 0, 1)
    return np.interp(tick, (0, 6, 22, BURNS), (1, 1, .91, .79)) * (1 - .52 * skin * closed ** .5)


# The fire of the skeletons that climb out of Hell's floor: one layer of flames, one of sparks, both glowing.
FLAMES = 'objects/characters/skeleton_spawn_hell/fx_skelton_spawnhell_flames'
FLAME, SPARK = .6667, .5                    # what its two spawners hold now: 1 / seconds
WHITE_HOT = '140302 A82A08 FF9A3C FFE9C0 FFFFF4'
POURS = LIT + STATE - 13


def spawns(now, seconds):
    """Let a spawner run for so many seconds."""
    return {'op': 'const', 'layer': 'EventMultiplier', 'from': [now], 'to': [1 / seconds]}


# Below .6 it is dead: dull steel, then grey ash. Above it burns.
STEEL = (0, '55504C'), (.18, '4C4A49'), (.3, '35353B'), (.4, '1E1E23'), (.5, '0D0C0F'), (.6, '0D0C0F')
# The melt must be drawn after the crusts of its neighbours. See-through things are drawn from far to near, so its
# middle stands this much higher, more than one patch nearer to the camera, while its sheet hangs down to the floor.
LIFT = 2.3

ART = {'crust': Picture(reach=0, paint=_crust, when=_cools, lasts=BURNS + CRUST, out=6, solid=False, cards=_puddle(),
                        pixels=(256, 256), columns=64,
                        ramp=(*STEEL, (.612, '3A0B06'), (.64, '5E1608'), (.68, '962C0A'), (.73, 'E05E14'), (.79, 'FFB658'),
                              (.85, 'FFDA98'), (.92, 'FFF4DA'), (1, 'FFFFFC'))),
       'melt': Picture(reach=0, paint=_melt, when=_runs, lasts=BURNS, solid=False, cards=_puddle(sectors=18, high=-LIFT),
                       pixels=(128, 256), columns=32, flow=(0, .6),
                       ramp=((0, '2A0805'), (.4, '3A0B06'), (.5, '7A200A'), (.6, 'D2500E'), (.7, 'FF9430'), (.8, 'FFC26C'),
                             (.89, 'FFEDC8'), (1, 'FFFFFA'))),
       # A few short flames, and sparks where the slag lands. They come at random and end with the damage.
       'licks': Stock(FLAMES, colors={'T_FX_flame_gradient_07': WHITE_HOT}, edits=(spawns(FLAME, 1.4), spawns(SPARK, .5))),
       'line': Layers((('crust', (0, .2, 0), True), ('melt', (0, .26 + LIFT, 0)), ('licks', (0, .15, 0), False, .7))),
       # Sparks that spit off a chain tip for as long as it pours.
       'drip': Stock(FLAMES, edits=(spawns(FLAME, .1), spawns(SPARK, POURS / 25),
                                    dict(op='feature', layer='randMotioNIssueProto', name='EnableRendering', on=False)),
                     lasts=POURS + 25),
       # The breath of the furnace: dull red under the mantle, gone when the tips go white.
       'heat': Glow(size=(3.4, 2.6), grows=9, color='FF5A1E'),
       'pulse': Lamp(color='FF9A48', reach=8, lasts=24, power=2600, levels=((0, 0), (7, .3), (10, 1), (14, .45), (24, 0))),
       'tip': Glow(size=(1.9, 1.9), grows=3, color='FFDCAE', lasts=LIT + STATE - 11)}

SOUNDS = {'signature': {12: 'impact_fire_1'}}       # a sizzle: hot metal meets stone


def build(kit):
    levels = {f'{end}ELev{n}': '' for end in ('Min', 'Max') for n in range(1, 6)}
    kit.missile('vampiremeteorfire', 'slag_line', {
        **levels, 'Range': BURNS, 'EType': 'fire', 'EMin': FIRE[0], 'EMax': FIRE[1], 'HitShift': 3, 'ApplyMastery': '',
        'Size': 1, 'Light': 3, 'Red': 255, 'Green': 120, 'Blue': 40}, unit='rmob_slagveil_line')
    # The spiders' web skill calls the same function as Blaze and is made for monsters. The state is Blaze's:
    # that is the one the walk mode looks for, and it lays the missile of the skill that set it.
    kit.skill('SpiderLay', 'slag_wake', {
        **{f'{side}missile{x}': '@slag_line' for side in ('srv', 'clt') for x in 'abc'}, 'cltmissile': '@slag_line',
        'aurastate': 'blaze', 'auratargetstate': '', 'auralencalc': STATE, 'aurastat1': '', 'aurastatcalc1': '',
        'calc4': '', 'Param1': '', 'Param2': '', 'stsound': 'sorceress_cast_fire'})


def effects(burst):
    # Nine events with the sound: four chains, and each tip must show for itself that it is lit.
    return {'signature': [burst(2, 'rmob/slagveil_heat', 'clinker', until=14),
                          burst(3, 'rmob/slagveil_pulse', 'clinker', until=27)]
                         + [burst(tick, 'rmob/slagveil_tip', f'tip{side}', outlives=True)
                            for tick, side in ((11, 'A'), (11, 'B'), (12, 'C'), (12, 'D'))]
                         + [burst(13, 'rmob/slagveil_drip', f'tip{side}', outlives=True) for side in 'AD']}
