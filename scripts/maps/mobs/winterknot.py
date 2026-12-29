"""Winterknot: travellers frozen into one ball of pond ice. Dark and shut it rolls at you in a straight
line. Step aside, and it lies open with its light showing."""
import math

from mobs import Brain, Link, Sequence
from mobs._art import Picture, Stock, _quad, flat, noise

NAME = 'Winterknot'
THEME = 'frozen'
BASE = 'goatman6'
ROLE = 'trash'
PACK = (4, 6)
RESIST = dict(Dm=40, Ma=0, Fi=0, Li=25, Co=75, Po=25)
SPEED = (8, 9)
# The goatman burns mana with every hit. Ice does not.
# A charge may count as either attack, so both have the goatman's numbers.
STATS = {'El1Pct': 0, 'El1MinD': 0, 'El1MaxD': 0, 'A2MinD': 80, 'A2MaxD': 140, 'A2TH': 85}
CELLS = {'MonSound': 'frozenhorror', 'UMonSound': 'frozenhorror', 'El1Mode': '', 'El1Type': ''}
BODY = {'light-r': 120, 'light-g': 190, 'light-b': 255}

LINK = Link.read('winterknot', body='clawviper1')

# The charge. Rows 0 to 7 repeat while it rolls and need an event on every row. When it reaches the hero
# the game goes on at row 8: that is tick 0 of the signature, and the hit on row 9 is its tick 1.
# Nobody there: the sequence stops, and it lies in `neutral` until its AI runs again, aidel ticks later.
ROLL = 8
HIT = LINK.contacts['signature']
SEQUENCES = {'signature': Sequence({**dict.fromkeys(range(ROLL), 1), ROLL + HIT: 1}, movement=True, lead=('cast', ROLL))}
SPEED_UP = 120                              # per cent on top of Velocity 8
TURN = 14.1                                 # HD units it covers in one loop of `cast`

BRAINS = {
    # aip1 swings in reach or waits aip2. Out of reach it charges, chance aip4, if the hero is more than
    # 5 and less than aip3 subtiles away and the way is free. Else aip5 comes closer, aip6 a few steps, aip7
    # waits. aidel is also the rest after a miss. Slot 1 is never used by this AI.
    'ReanimatedHorde': Brain(aidel=30, aips={1: 70, 2: 12, 3: 14, 4: 40, 5: 60, 6: 65, 7: 10},
                             slots={1: ('@avalanche', 'signature'), 2: ('@avalanche', 'signature')}),
}
AI = 'ReanimatedHorde'


# ---------------------------------------------------------------- the look
# White on pale ice reads by what is dark next to it: every white edge here has blue-black behind it.
LANE = 3.                                   # HD units to each side in which the ball hits
# Opacity follows brightness too, so the thin and the shaded parts of the snow are blue-black and half clear.
SNOW = ((0, '050D17'), (.3, '12283C'), (.48, '3F6883'), (.64, '9CBFD1'), (.8, 'E6F1F6'), (1, 'FFFFFF'))
STRIDE = TURN / 2                           # HD units between two pieces of the track


def _bow_path():
    """The bank of snow from one tail over the front to the other: 15 places, each with the (x, y, z) of its foot,
    its crest, the end of its spray on the floor and the end of the powder that blows off the crest."""
    out = []
    for i in range(15):
        s = i / 7 - 1                       # -1 the right tail, 0 the front, 1 the left tail
        a, wild = abs(s), .2 * math.sin(i * 2.4) + .12 * math.sin(i * 5.1)
        turn = math.radians(min(a / .6, 1) * 92) * (1 if s >= 0 else -1)
        ahead, back = math.cos(turn), max(0, a - .6) * 11.
        # The foot runs along the edge of the danger. The crest curls back over it, highest at the shoulders.
        tall = 1.7 + 1.1 * math.exp(-((a - .5) / .2) ** 2) - max(0, a - .62) * 3.6 + wild
        place = lambda r, y: (r * math.sin(turn), y, r * (1.12 if r > 2.5 else 1.04) * ahead - back)
        out.append((place(LANE - .1, 0), place(LANE - .75 + .3 * wild, tall), place(LANE + .25 + 1.5 * max(0, ahead) + wild, .16),
                    place(LANE + .5 + .5 * wild, tall + .5 + .3 * wild)))
    return out


def _bow_cards():
    cards, path = [], _bow_path()
    for i, ((f0, c0, s0, p0), (f1, c1, s1, p1)) in enumerate(zip(path, path[1:])):
        u = i / 14, (i + 1) / 14
        cards.append(_quad([f0, f1, c0, c1], [(u[0], 0), (u[1], 0), (u[0], .62), (u[1], .62)]))
        # The bank shows its face when it comes towards the camera, and this when it rolls away from it.
        cards.append(_quad([c0, c1, p0, p1], [(u[0], .24), (u[1], .24), (u[0], .62), (u[1], .62)]))
        cards.append(_quad([(f0[0], .16, f0[2]), (f1[0], .16, f1[2]), s0, s1], [(u[0], .67), (u[1], .67), (u[0], 1), (u[1], 1)]))
    return tuple(cards)


def _bow(np, u, v):
    """Plumes that lean back along the wave, and below them (v above .65) the spray on the floor."""
    rng, side = np.random.default_rng(11), u * 2 - 1
    away, up = np.abs(side), np.clip(v / .62, 0, 1)
    billow = noise(np, u, up * .999, (16, 3), 4, seed=4)
    # A solid bank with a torn top, then plumes over it, far ones first.
    top = .42 + .4 * noise(np, u, 0 * u, (22, 1), 3, seed=6)
    cover = np.clip((top - up) * 7, 0, 1)
    value = .5 + .5 * billow + .1 * up
    for i in range(38):
        s, tall, wide = rng.uniform(-.98, .98), rng.uniform(.55, 1.), rng.uniform(.03, .075)
        lean = np.sign(s) * (.04 + .1 * abs(s))
        d = (side - s - lean * up ** 1.7) / (wide * np.clip(1.1 - (up / tall) ** 2, .02, 2))
        body = np.clip((1 - np.abs(d)) * 2.2, 0, 1) * np.clip((tall - up) * 6, 0, 1)
        lit = np.clip(.56 + .4 * up / tall + .22 * d * np.sign(s + 1e-6) + .3 * (billow - .5), .3, 1)      # one flank in shadow
        value, cover = value * (1 - body) + lit * body, np.maximum(cover, body * (1 - .35 * (up / tall) ** 3))
    value *= np.clip(.5 + up * 3.5, 0, 1)                               # the foot is dark, on any floor
    # The spray: thin streaks away from the ball, and chips with a dark side.
    out = np.clip((v - .67) / .33, 0, 1)
    streak = noise(np, u, out * .999, (40, 1), 2, seed=8)
    floor = np.clip((streak - .4) * 3.4, 0, 1) * np.clip(1.1 - out / (.35 + .75 * streak), 0, 1)
    shade = .72 - .2 * out
    for i in range(22):
        cu, cv, r, turn = rng.uniform(.2, .8), rng.uniform(.25, .9), rng.uniform(.006, .012), rng.uniform(0, 3.1)
        x, y = (u - cu) / r, (out - cv) / (r * 9)
        p, q = x * np.cos(turn) + y * np.sin(turn), y * np.cos(turn) - x * np.sin(turn)
        chip = np.abs(p) + np.abs(q) * .55 < 1
        floor, shade = np.where(chip, 1., floor), np.where(chip, np.where(p > 0, 1., .42), shade)
    here = v > .645
    ends = np.clip((.95 - away) * 5, 0, 1)
    return np.where(here, shade, value), np.where(here, floor, cover) * ends


def _surge(np, tick, u):
    """Snow that runs from the front to both tails as fast as the floor passes: three uneven surges a turn.
    After ten ticks it is where it began, so nobody sees the clip start again."""
    phase = 2 * np.pi * (tick / 10 - np.abs(u * 2 - 1) * .5 + .07 * np.sin(2 * np.pi * u))
    wave = .5 + .28 * np.cos(3 * phase) + .17 * np.cos(2 * phase + 1.3) + .13 * np.cos(5 * phase + .4)
    return np.clip(.66 + .46 * wave, .66, 1)


def _shade(np, u, v):
    """Dark under and around the ball: what lifts the white from pale ice."""
    x, z = u * 4.2, v * 5.2 + .6
    rough = noise(np, (u + 1) / 2, (v + 1) / 2, (6, 7), 4, seed=3)
    far = np.hypot(x / 3.7, np.where(z > 0, z / 4.2, z / 4.6))
    return 0 * u + .1, np.clip((1.02 - far + .3 * (rough - .5)) * 2.6, 0, .62)


def _line(np, x, z, points):
    """Distance to a broken line, and how far along it the nearest place is."""
    near, along = np.full(x.shape, 99.), np.zeros(x.shape)
    for i, ((ax, az), (bx, bz)) in enumerate(zip(points, points[1:])):
        dx, dz = bx - ax, bz - az
        k = np.clip(((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz), 0, 1)
        d = np.hypot(x - ax - k * dx, z - az - k * dz)
        along, near = np.where(d < near, (i + k) / (len(points) - 1), along), np.minimum(d, near)
    return near, along


def _track(bite, seed):
    """One piece of the gouge: u from the back to the front, v across. The one with `bite` is where the heavy
    slab comes down, once in a turn. Every stroke tapers off inside its piece, so any two pieces join."""
    def paint(np, u, v):
        rng = np.random.default_rng(seed)
        x, z = (v * 2 - 1) * 3.4, (u - .5) * (STRIDE + 1.)          # HD units
        x = x + .34 * np.sin(np.pi * u) ** 2 * np.sin(2 * np.pi * u + seed)     # it never rolls quite straight
        side, grain = np.abs(x), noise(np, u, v, (6, 9), 4, seed)
        half = 1.35 + .7 * (noise(np, u, 0 * u, (4, 1), 3, seed) - .5) * np.sin(np.pi * u)
        # The bed: a shallow dark hollow, clearer in the middle.
        value, cover = .2 + .14 * grain, np.clip((half - side) / .5, 0, 1) * (.34 + .3 * grain)
        for i in range(24):                                         # scrapes, blue where the ice is opened
            at, long, wide = rng.normal(0, .62), rng.uniform(1., 2.9), rng.uniform(.04, .15)
            mid, slant, lit = rng.uniform(-3.4, 3.4), rng.uniform(-.05, .05), rng.uniform(.46, .68)
            p = np.clip(1 - np.abs(z - mid) / long, 0, 1)
            d = (x - at - slant * (z - mid)) / (wide * p ** .6 + 1e-3)
            stroke = np.clip((1 - np.abs(d)) * 2, 0, 1) * (p > 0) * np.clip(p * 3, 0, 1) * (np.abs(at) < 1.5)
            tone = np.where(d > .25, .1, lit * (.7 + .5 * grain))    # each has its own shadow side
            value, cover = value * (1 - stroke) + tone * stroke, np.maximum(cover, stroke * .82)
        # The rim: frost shoved to both sides in heaps, some long and some missing.
        heap = noise(np, u, (x > 0) * .5 + 0 * u, (9, 2), 5, seed + 2)
        lump = noise(np, u, v, (18, 16), 3, seed + 3)
        out = (side - half + .15) / (.12 + 1.5 * np.clip(heap - .22, 0, 1))
        rim = np.clip((side - half + .22) / .14, 0, 1) * np.clip((1 - out) * 1.8, 0, 1) * np.clip(heap * 4 - .9, 0, 1)
        rim = np.clip(rim * (.35 + 1.3 * lump) * 1.15, 0, 1)
        value, cover = value * (1 - rim) + np.clip(.6 + .3 * lump, 0, .86) * rim, np.maximum(cover * (1 - rim), rim * .85)
        if bite:                                                    # ice crushed white, and cracks that run out from it
            smash = np.clip((1 - np.hypot((x - .3) / 1.6, z / 1.3)) * 2 + 1.9 * (noise(np, u, v, (11, 11), 4, seed + 7) - .5), 0, 1)
            value, cover = value * (1 - smash) + (.58 + .2 * grain) * smash, np.maximum(cover, smash * .75)
            for turn, steps in ((-2.5, 4), (-1.75, 3), (-.95, 6), (-.2, 3), (.75, 4), (1.3, 6), (2.2, 3)):
                spot, way = [.35 + .3 * math.sin(turn), .3 * math.cos(turn)], []
                for _ in range(steps):
                    way.append(tuple(spot))
                    bend, step = turn + rng.uniform(-.75, .75), rng.uniform(.4, .8)
                    spot = [spot[0] + step * math.sin(bend), spot[1] + step * math.cos(bend)]
                near, along = _line(np, x, z, way)
                thin = np.clip((.075 * (1 - along) + .016 - near) / .035 + .5, 0, 1)
                pale = np.clip(1 - np.abs(near - .13) / .09, 0, 1) * (1 - along) * .6    # a broken edge catches the light
                value, cover = value * (1 - pale) + .74 * pale, np.maximum(cover, pale)
                value, cover = value * (1 - thin) + .04 * thin, np.maximum(cover, thin * .92)
        for i in range(14):                                         # glints on the rim, off at .9 and lit at 1
            gu, gx = rng.uniform(.08, .92), rng.choice((-1, 1)) * rng.uniform(1.2, 2.)
            r = np.hypot((u - gu) * (STRIDE + 1.), x - gx)
            glint = np.clip(1.5 - r / rng.uniform(.05, .11), 0, 1)
            value, cover = np.where(glint > .3, 1., value), np.maximum(cover, glint)
        # Neighbours cross over in the last unit.
        return value, cover * np.clip(np.minimum(u, 1 - u) * (STRIDE + 1.) * 1.1, 0, 1)
    return paint


def _glitter(seed):
    def when(np, tick, u):
        rng = np.random.default_rng(seed)
        beat, late = rng.uniform(4, 9, u.shape), rng.uniform(0, 9, u.shape)
        return .9 + .1 * np.clip(np.cos(2 * np.pi * (tick + late) / beat) * 3 - 1.7, 0, 1)
    return when


ICE = ((0, '050B13'), (.25, '0E2133'), (.42, '23506F'), (.58, '5F9DBE'), (.7, 'A9C9D8'), (.84, 'DCE9EF'),
       (.9, 'BDD5E0'), (.93, 'CFE2EA'), (1, 'FFFFFF'))
TRACK = dict(reach=1, ramp=ICE, lasts=34, fade=1, out=22, columns=64, pixels=(256, 256),
             cards=(flat((-3.4, 3.4), (-STRIDE / 2 - 1.1, STRIDE / 2 - .1), turned=True),))

SPLASH = .7                                 # of the shatter's picture, u up to here flies and the rest lies on the floor


def _shatter_cards():
    """Splinters that fly on the way the ball was rolling, wide and low, and the frost they leave."""
    cards = []
    for i, (turn, lift, long, wide) in enumerate(((-63, 22, 5.2, 1.9), (-38, 38, 6.6, 2.1), (-22, 12, 8., 2.3), (-3, 44, 6.4, 1.9),
                                                  (12, 20, 8.8, 2.5), (31, 32, 6., 2.), (54, 14, 7., 2.2), (80, 28, 4.4, 1.7))):
        a, b, roll = math.radians(turn), math.radians(lift), math.radians((-1) ** i * 25)
        along = math.sin(a) * math.cos(b), math.sin(b), math.cos(a) * math.cos(b)
        over = math.cos(a) * math.cos(roll), math.sin(roll), -math.sin(a) * math.cos(roll)
        band = (i % 4) / 4 + .01, (i % 4 + 1) / 4 - .01
        point = lambda d, s: tuple(p + d * k + s * wide / 2 * o for p, k, o in zip((0, 1.1, 1.9), along, over))
        cards.append(_quad([point(0, -1), point(0, 1), point(long, -1), point(long, 1)],
                           [(0, band[0]), (0, band[1]), (SPLASH - .02, band[0]), (SPLASH - .02, band[1])]))
    for i in range(10):                     # the frost: a fan over 140 degrees ahead
        turns = [math.radians(-70 + 14 * (i + k)) for k in (0, 1)]
        cards.append(_quad([(math.sin(t) * r, .2, 1.4 + math.cos(t) * r) for r in (.5, 6.6) for t in turns],
                           [(p, (i + k) / 10) for p in (SPLASH + .02, 1) for k in (0, 1)]))
    return tuple(cards)


def _shatter(np, u, v):
    rng = np.random.default_rng(21)
    value, cover = np.zeros(u.shape), np.zeros(u.shape)
    far, band = np.clip(u / SPLASH, 0, .999), v * 4 % 1 * 2 - 1
    for lane in range(4):
        here = (v * 4).astype(int) == lane
        # Powder behind the splinters, in torn streaks.
        streak = noise(np, far, v, (4, 28), 4, seed=lane + 30)
        dust = np.clip(streak * 2.6 - .6 - np.abs(band) * .85, 0, 1) * np.clip(far * 5, 0, 1) * np.clip((1 - far) * 3, 0, 1)
        value, cover = np.where(here, .5 + .6 * streak, value), np.where(here, dust, cover)
        for i in range(6):                  # long kites, one side lit and the other in shadow
            at, off = .16 + .72 * (i + rng.uniform(0, .8)) / 6, rng.uniform(-.5, .5)
            long, wide, lean = rng.uniform(.11, .22), rng.uniform(.26, .5), rng.uniform(-.7, .7)
            p, q = (far - at) / long, (band - off - lean * (far - at)) / wide
            rand = np.abs(q) + np.where(p > 0, p, -p * .45)
            shard = here & (rand < 1)
            value = np.where(shard, np.where(rand > .84, .34, np.where(q > .02, 1., .66)), value)
            cover = np.where(shard, 1., cover)
    # The frost on the floor: a few long rays among many short ones, and grains between them.
    out = np.clip((u - SPLASH) / (1 - SPLASH), 0, 1)
    reach = np.zeros(u.shape)
    for i in range(24):
        at, long, wide = rng.uniform(.07, .93), rng.uniform(.35, .7) if i % 4 else rng.uniform(.85, 1.1), rng.uniform(.03, .07)
        reach = np.maximum(reach, long * np.clip(1.5 - np.abs(v - at) / wide / np.clip(1.25 - out / long, .05, 1), 0, 1))
    grain = noise(np, out * .999, v, (6, 40), 3, seed=41)
    ray = np.clip((reach - out) * 3., 0, 1) * np.clip(.1 + 1.5 * grain, 0, 1) * np.clip(out * 8, 0, 1)
    ray *= np.clip(np.minimum(v, 1 - v) * 10, 0, 1)
    lies = u > SPLASH
    return np.where(lies, .62 + .36 * grain * (1 - .4 * out), value), np.where(lies, ray, cover)


def _flight(np, tick, u):
    """A front that races out and slows down, bright at its head. The frost lies where it passed and dulls."""
    front = .42 + .73 * (1 - np.clip(1 - tick / 10, 0, 1) ** 2.2)
    far = u / SPLASH
    flies = np.clip((front - far) * 14, 0, 1) * np.clip(1.25 - (front - far) / .6, 0, 1) * np.clip((14 - tick) / 5, 0, 1)
    out = (u - SPLASH) / (1 - SPLASH)
    lies = np.clip((front - .15 - out) * 8, 0, 1) * (.88 + .12 * np.clip(1 - (tick - 3) / 12, 0, 1)) * np.clip((38 - tick) / 20, 0, 1) ** .7
    return np.where(u > SPLASH, lies, flies)


ART = {
    # The bow wave the ball pushes in front of it. It lives exactly as long as the clip and ends where it began.
    'bow': Picture(reach=1, paint=_bow, when=_surge, ramp=SNOW, lasts=10, solid=False, cards=_bow_cards(), pixels=(512, 256),
                   columns=64),
    'shade': Picture(reach=1, paint=lambda np, u, v: _shade(np, u * 2 - 1, v * 2 - 1), when=lambda np, tick, u: 1 + 0 * u, ramp=((0, '060D17'), (1, '0B1826')), lasts=10,
                     columns=8, pixels=(128, 128), cards=(flat((-4.2, 4.2), (-4.6, 5.8)),)),
    # The track, in two pieces of half a turn. Each lies mostly behind the ball, so that none ever runs ahead of it.
    'bite': Picture(paint=_track(True, 5), when=_glitter(1), **TRACK),
    'gouge': Picture(paint=_track(False, 9), when=_glitter(2), **TRACK),
    # One to three puffs of snow, as a heavy foot leaves in the act 5 snow. Lit by the zone.
    'puff': Stock('character/common/fx_hardpathsnow_footprint', colors={'T_FX_linearGradient_horizontal': '1C3040 86A6B8 F4FAFF'}, lasts=25),
    'splinters': Picture(reach=1, paint=_shatter, when=_flight, ramp=SNOW, lasts=38, solid=False, cards=_shatter_cards(),
                         pixels=(512, 256), columns=64),
    # Real splinters of ice, with weight, and the one light of the skill.
    'shatter': Stock('overlays/common/ice_explode/fx_ice_explode', lasts=30, edits=(
        *({'op': 'feature', 'layer': layer, 'name': 'EnableRendering', 'on': False}
          for layer in ('Flash_Core', 'shockwave', 'IceStreaks', 'IceImpact')),
        {'op': 'const', 'layer': 'Light', 'from': [17], 'to': [9]},
        {'op': 'curve', 'layer': 'Light', 'name': '__sampler_3', 'values': [0, 3200, 0]})),
}
# The crunch of every half turn tells a roll from a walk with the eyes elsewhere.
SOUNDS = {'cast': {1: ('heavy_run_snow_1', 120), 6: ('heavy_run_snow_1', 80)}, 'signature': {1: 'impact_shatter_1'}}


def build(kit):
    kit.skill('SerpentCharge', 'avalanche', {
        # Param1 is added to the walking speed in per cent, and Param3 to the damage of a hit. So 20 is 120%.
        'calc1': 'par3', 'calc2': 'par1', 'Param1': SPEED_UP, 'Param3': 20, 'Param4': '',
        # Half of it is dealt as cold.
        'EType': 'cold', 'calc4': 50, 'ELen': 25, 'stsound': 'monster_icebolt_1'})


def effects(burst):
    # On `cast` alone, from its first tick: snow is what tells a charge from a walk. There is no wind-up to draw
    # in, so the first bite of every turn is one: cracks and frost under the ball. What lies on the floor is
    # dropped and outlasts the clip, and so hides where it starts again.
    ends = LINK.clips['cast']
    return {'cast': [burst(0, 'rmob/winterknot_shade', 'root', y=.12, until=ends),
                     burst(0, 'rmob/winterknot_bow', 'root', until=ends),
                     burst(0, 'rmob/winterknot_bite', 'root', y=.2, dropped=True),
                     burst(2, 'rmob/winterknot_puff', 'root', x=1.1, y=.7, z=-2.2, dropped=True),
                     burst(5, 'rmob/winterknot_gouge', 'root', y=.2, dropped=True),
                     burst(7, 'rmob/winterknot_puff', 'root', x=-1.2, y=.7, z=-2., dropped=True)],
            'signature': [burst(HIT, 'rmob/winterknot_splinters', 'root', dropped=True),
                          burst(HIT, 'rmob/winterknot_shatter', 'root', y=1.6, z=3., until=HIT + 30),
                          # The halves drop open into the snow it brought along.
                          burst(6, 'rmob/winterknot_puff', 'root', y=.5, z=-1.5, dropped=True)]}
