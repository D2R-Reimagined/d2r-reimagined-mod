"""Gilded Palmer: a walking golden hand. It folds one finger at a time, and the fist that
ends the count clears a circle. Kill it or be outside the circle by five.

The circle is a Zakarum rite inlaid in the paving. Five seals stand on its rim, each a hand with one more
finger folded, and each ignites on its beat. The bright rim is the exact reach of the hit."""
from mobs import Brain, Link, Sequence
from mobs._art import Glow, Layers, Picture, Stock, _quad, noise, upright

NAME = 'Gilded Palmer'
THEME = 'travincal'
BASE = 'megademon4'
ROLE = 'elite'
RESIST = dict(Dm=50, Ma=25, Fi=33, Li=60, Co=33, Po=50)
# Its body has no run mode, so it only ever walks, at the first number.
SPEED = (5, 6)
# The Balrog's fire on a basic attack does not suit it.
STATS = {'El1Pct': 0, 'El1MinD': 0, 'El1MaxD': 0}
CELLS = {'MonSound': 'irongolem', 'UMonSound': 'irongolem', 'El1Mode': '', 'El1Type': ''}
BODY = {'light-r': 255, 'light-g': 210, 'light-b': 130}

LINK = Link.read('palmer', body='fingermage1')

FINGERS = (10, 22, 34, 46, 56)  # little, ring, middle, index, thumb
FIST = 66
SEQUENCES = {'signature': Sequence({FIST: 2})}

# The ring's reach in subtiles, which is also the circle on the floor. Neither changes with SCALE.
VEL, RANGE = 16, 10
RADIUS = RANGE * 3 * VEL / 64

BRAINS = {
    # aip1 any action, aip2 delay between attacks, aip3 approach, aip4 delay, aip5 Skill1, aip6 Skill2.
    'PinHead': Brain(aidel=13, aips={1: 90, 2: 10, 3: 100, 4: 8, 5: 40, 6: 0},
                     slots={1: ('@count_of_five', 'signature'), 2: ('@count_of_five', 'signature')}),
    # Seen casting in game. Use it if PinHead never counts.
    'Vampire': Brain(aidel=13, aips={1: 70, 2: 40, 3: 8, 4: 100, 5: 1},
                     slots={n: ('@count_of_five', 'signature') for n in (1, 2, 3, 4)}),
}
AI = 'PinHead'

# ---------------------------------------------------------------- the rite's drawings
# Everything below is in HD units, 2 to a subtile. Angles are degrees from straight ahead towards +x.
R = RADIUS * 2                      # the rim, and the end of the ring's flight
FIFTH = 360 / len(FINGERS)
SEAL = 10.4, 14.4                   # where a seal begins and ends, from the middle
SPEED_OUT = 3 * VEL / 64 * 2        # units a tick
SMITE = LINK.points.get('signature', {}).get(FIST, (.8 * LINK.scale, 0, 1.2 * LINK.scale))


def _sector(r, a, u, v, across=False):
    """A piece of a ring. u runs with the angle and v outwards, or the other way round if `across`."""
    import math
    at = [(q * math.sin(math.radians(k)), 0, q * math.cos(math.radians(k))) for q in r for k in a]
    return _quad(at, [(x, y) for x in u for y in v] if across else [(x, y) for y in v for x in u])


def _radial(turn, r, wide, u, v):
    """A straight card that points outwards. u runs outwards and v across it."""
    import math
    s, c = math.sin(math.radians(turn)), math.cos(math.radians(turn))
    return _quad([(q * s + k * c, 0, q * c - k * s) for q in r for k in (-wide / 2, wide / 2)],
                 [(x, y) for x in u for y in v])


def _line(np, x, y, ax, ay, bx, by):
    """The distance from every point to a stroke."""
    dx, dy = bx - ax, by - ay
    t = np.clip(((x - ax) * dx + (y - ay) * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
    return np.hypot(x - ax - t * dx, y - ay - t * dy)


def _hand(np, x, y, folded=0):
    """How far inside a right hand seen from above a point lies, fingers towards +y and thumb towards +x.
    It is about 2 tall. The first `folded` of little, ring, middle, index and thumb are bent to a stub."""
    d = np.maximum(np.abs(x + .02) - .36, np.abs(y + .36) - .36)
    inside = .14 - np.hypot(np.maximum(np.abs(x + .02) - .26, 0), np.maximum(np.abs(y + .36) - .28, 0))
    inside = np.maximum(inside, -d - .1)
    for i, (fx, lean, long) in enumerate(((-.40, -.20, .52), (-.16, -.07, .76), (.09, .04, .84), (.33, .16, .70))):
        end = .14 if i < folded else long
        inside = np.maximum(inside, .108 - _line(np, x, y, fx, .02, fx + lean * end / long, .06 + end))
    tip = (.34, -.08) if folded > 4 else (.86, .12)
    return np.maximum(inside, .115 - _line(np, x, y, .30, -.40, *tip))


def _script(np, x, y, seed):
    """Temple script, 0 to 1 high and a letter for every unit of x: stems, hooks, bars and dots."""
    d = np.full(x.shape, 9.)
    rng = np.random.default_rng(seed)
    for n in range(int(x.min()), int(x.max()) + 1):
        near = np.abs(x - n - .4) < .8
        a, b = x[near] - n, y[near]
        left, right, mid = .12, rng.uniform(.52, .68), rng.uniform(.4, .65)
        strokes = [[(left, .02, left, .98), (left, .95, right, rng.uniform(.6, .9))],
                   [(right, 0, right, mid), (left, mid, right, mid), (left, mid, left, 1)],
                   [(left, 0, right, .3), (right, .3, left, .65), (left, .65, right, 1)],
                   [(.38, .05, .38, .95), (left, .75, right, .75), (.38, .05, right, .22)],
                   [(left, .5, .38, 1), (.38, 1, right, .5), (right, .5, .38, 0), (.38, 0, left, .5)],
                   [(left, 1, right, 1), (right, 1, right, .5), (left, 0, left, .5), (left, .5, right, .5)]][rng.integers(6)]
        if rng.random() < .4:
            strokes = [*strokes, (.38, 1.2, .40, 1.2)]
        for s in strokes:
            d[near] = np.minimum(d[near], _line(np, a, b, *s))
    return d


def _over(np, layers):
    """One picture from (brightness, cover) layers, back to front."""
    value, alpha = 0., 0.
    for v, c in layers:
        c = np.clip(c, 0, 1)
        total = c + alpha * (1 - c)
        value = np.where(total > 0, (v * c + value * alpha * (1 - c)) / np.maximum(total, 1e-6), v)
        alpha = total
    return value, alpha


# The inlay. Two pieces of rim, each a fifth of the circle, five seals and two rays share one picture.
RIMS, SEALS, RAYS = ((.03, .26), (.29, .52)), (.55, .86), (.89, .98)
DEEP = 12.05, R + .12               # what a piece of rim shows, from inside to outside


def _seal_u(n):
    return .025 + .19 * n, .205 + .19 * n


def _rite(np, u, v):
    worn = noise(np, u, v, (9, 5), 4, 4)
    fine = noise(np, u, v, (40, 20), 2, 9)
    value, cover = np.zeros(u.shape), np.zeros(u.shape)
    for k, (low, high) in enumerate(RIMS):
        here = (v > low - .012) & (v < high + .012)
        r = DEEP[0] + (v - low) / (high - low) * (DEEP[1] - DEEP[0])
        along = (u - .02) / .96 * FIFTH / 57.2958 * 13.4        # units along the band
        ink = lambda d, half: np.clip((half - d) / .045 + .5, 0, 1)
        gone = np.clip((worn - (.62 if k else .70)) / .08, 0, 1)     # leaf rubbed off the stone
        letters = _script(np, along / .98, (r - 12.95) / .98, 21 + k) * .98
        # Joints of the paving run through the band and shift the leaf a little.
        joint = np.full(u.shape, 9.)
        for at, lean in (((.21, .25), (.66, -.3)) if k else ((.38, .3), (.83, -.12))):
            joint = np.minimum(joint, np.abs(along - at * 16.8 - lean * (r - 13.4) - .1 * np.sin(r * 5 + at * 9)))
        chip = .13 * np.clip((fine - .5) * 3, 0, 1)            # the rim is nicked on its inside only
        got = _over(np, [(.03, .42 * np.clip((r - DEEP[0]) / .6, 0, 1) * (r < R - .02) * (.6 + .8 * worn)),
                         (.05, .5 * np.exp(-((r - 12.42) / .16) ** 2)), (.44 + .2 * fine, ink(np.abs(r - 12.42), .075) * (1 - gone)),
                         (.03, .55 * np.exp(-(letters / .14) ** 2)), (.44 + .28 * fine, ink(letters, .066) * (1 - gone)),
                         (.0, .9 * ink(joint, .06) * (r < 14.3)),
                         (.0, .85 * np.clip((r - 13.95) / .5, 0, 1) * np.clip((R - r) / .045 + .5, 0, 1)),
                         (.86 + .14 * fine, np.clip((r - 14.44 - chip) / .045 + .5, 0, 1) * np.clip((R - .06 - r) / .045 + .5, 0, 1))])
        value, cover = np.where(here, got[0], value), np.where(here, got[1], cover)
    for n in range(5):
        a, b = _seal_u(n)
        here = (u > a - .008) & (u < b + .008) & (v > SEALS[0] - .015) & (v < SEALS[1] + .015)
        y, x = ((u - a) / (b - a) * 2 - 1) * 1.04, ((v - SEALS[0]) / (SEALS[1] - SEALS[0]) * 2 - 1) * 1.04
        r = np.hypot(x, y)
        ink = lambda d: np.clip(d / .022 + .5, 0, 1)
        hand = _hand(np, x * 1.28, (y + .02) * 1.28, n + 1) / 1.28
        got = _over(np, [(.0, ink(1. - r)), (.50 + .2 * fine, ink(.96 - r) * ink(r - .87)), (.13 + .06 * worn, ink(.84 - r)),
                         (.0, ink(hand + .045)), (.30 + .12 * fine, ink(hand))])
        value, cover = np.where(here, got[0], value), np.where(here, got[1], cover)
    for k, (a, b) in enumerate(((.02, .49), (.51, .98))):
        here = (u > a) & (u < b) & (v > RAYS[0] - .012)
        p, q = (u - a) / (b - a), (v - RAYS[0]) / (RAYS[1] - RAYS[0]) * 2 - 1
        half, q = _ray(np, p, q, k)
        ink = lambda d: np.clip(d / .10 + .5, 0, 1)
        rubbed = np.clip((fine * .6 + worn * .4 - .52) / .12, 0, 1)
        got = _over(np, [(.04, .50 * np.clip((half + .24 - q) / .24, 0, 1) * (p < .985)), (.17 + .12 * fine, .75 * ink(half - q)),
                         (.36 + .24 * fine, ink(half - q) * ink(q - half + .26) * (1 - .8 * rubbed))])
        value, cover = np.where(here, got[0], value), np.where(here, got[1], cover)
    return value, cover


# The sun's rays: (angle, end, width, kind). Every third one points at a seal, and the two after it share its finger.
SUN = ((0, 10.2, 1.5, 0), (22, 8.3, 1.5, 1), (-24, 8., 1.5, 1), (72, 10.2, 1.5, 0), (49, 11.6, 1.7, 1), (95, 10.9, 1.7, 1),
       (144, 10.2, 1.5, 0), (121, 7.4, 1.4, 1), (167, 8.8, 1.5, 1), (216, 10.2, 1.5, 0), (194, 11.5, 1.7, 1), (239, 9.4, 1.6, 1),
       (288, 10.2, 1.5, 0), (265, 7.6, 1.4, 1), (311, 11.2, 1.7, 1))
SUN_FROM = 3.95


def _ray(np, p, q, wavy):
    """(half its width, the distance from its middle line), both with 1 for half its card. p runs from foot to tip."""
    half = .70 * np.clip(p / .05 + .35, 0, 1) * np.clip(1 - p, 0, 1) ** .8
    return half, np.abs(q - (.34 * np.sin(p * 15) * (1 - p) if wavy else 0))


def _rite_cards():
    cards, step = [], FIFTH / 10
    for n in range(5):
        low, high = RIMS[n % 2]
        for i in range(10):
            u = [.02 + .96 * f / 10 for f in (i, i + 1)]
            if n in (2, 3):         # mirrored, so that no two fifths read alike
                u = [1 - f for f in u]
            cards.append(_sector(DEEP, (n * FIFTH + i * step, n * FIFTH + (i + 1) * step), u, (low, high)))
    for i in range(12):             # the inner ring, cut from the rim's thin line
        cards.append(_sector((3.3, 3.95), (i * 30, i * 30 + 30), (.05 + .07 * i, .12 + .07 * i), (.035, .083)))
    for turn, out, wide, kind in SUN:
        cards.append(_radial(turn, (SUN_FROM, out), wide, (.51, .98) if kind else (.02, .49), RAYS))
    return (*cards, *(_radial(n * FIFTH, SEAL, SEAL[1] - SEAL[0], _seal_u(n), SEALS) for n in range(5)))


# What lights up. A strip of the picture for each finger holds its seal, its share of the sunburst and a shaft
# of light, u from the first to the last to catch: the seal from the rim inwards, the shaft from its foot up.
LIT, RAY, WASH, SHAFT = (.03, .37), ((.40, .505), (.53, .635)), (.66, .77), (.80, .97)
GLARE = 1.8                         # how much wider the light is than the ray it lies on
AIR = (.895, .930), (.945, .980)    # two pictures of the charge along the rim that take turns


def _strip(n):
    return .02 + .172 * n, .184 + .172 * n


def _lit(np, u, v):
    value, cover = np.zeros(u.shape), np.zeros(u.shape)
    cloud = noise(np, u, v, (12, 8), 3, 5)
    for n in range(5):
        a, b = _strip(n)
        p, here = (u - a) / (b - a), (u > a - .003) & (u < b + .003)
        y, x = (1 - 2 * p) * 1.12, ((v - LIT[0]) / (LIT[1] - LIT[0]) * 2 - 1) * 1.12
        r, hand = np.hypot(x, y), _hand(np, x * 1.28, (y + .02) * 1.28, n + 1) / 1.28
        ink = lambda d: np.clip(d / .03 + .5, 0, 1)
        seal = np.maximum.reduce([ink(hand), .92 * ink(.97 - r) * ink(r - .86), (.34 + .1 * cloud) * ink(.9 - r),
                                  .30 * np.clip((1.11 - r) / .16, 0, 1)]) * (np.maximum(abs(x), abs(y)) < 1.11)
        q = np.clip((v - WASH[0]) / (WASH[1] - WASH[0]), 0, 1)
        wash = .34 * (.35 + cloud) * np.clip((1 - p) / .5, 0, 1) * np.clip((p - .04) / .25, 0, 1) * np.clip(np.minimum(q, 1 - q) / .22, 0, 1)
        for k, (low, high) in enumerate(RAY):       # p runs inwards here, from the ray's tip to its foot
            mine = here & (v > low - .01) & (v < high + .01)
            half, q = _ray(np, 1 - p, ((v - low) / (high - low) * 2 - 1) * GLARE, k)
            part = np.maximum((.60 + .16 * np.clip((half - q) / .4, 0, 1)) * np.clip((half - q) / .12 + .5, 0, 1), .42 * np.exp(-(np.maximum(q - half, 0) / .35) ** 2)
                              * np.clip(p / .06, 0, 1)) * np.clip((GLARE - .05 - q) / .3, 0, 1) * np.clip(p / .02, 0, 1) * (.72 + .5 * cloud)
            value, cover = np.where(mine, part, value), np.where(mine, np.clip(part * 1.8, 0, 1), cover)
        q = np.abs((v - SHAFT[0]) / (SHAFT[1] - SHAFT[0]) * 2 - 1)
        shaft = (.55 * np.exp(-(q / .22) ** 2) + .42 * np.exp(-(q / .55) ** 2)) * np.clip(1 - p, 0, 1) ** 1.3 * np.clip(p / .04, 0, 1) * (q < .97)
        for (low, high), part in ((LIT, seal), (WASH, wash), (SHAFT, shaft)):
            mine = here & (v > low - .012) & (v < high + .012)
            value, cover = np.where(mine, part, value), np.where(mine, np.clip(part * 3, 0, 1), cover)
    for k, (a, b) in enumerate(AIR):        # threads of charge that hang inwards from the rim
        r, here = (u - a) / (b - a), (u > a - .004) & (u < b + .004)
        glow = .45 * r ** 3 * np.clip((1 - r) / .08, 0, 1)
        for i in range(9):
            rng = np.random.default_rng(50 + 10 * k + i)
            foot, long, w = (i + rng.uniform(.2, .8)) / 9, rng.uniform(.3, .85), rng.uniform(.4, 1)
            path = foot + .018 * np.sin((1 - r) * rng.uniform(9, 16) + i) + .05 * rng.uniform(-1, 1) * (1 - r)
            glow = np.maximum(glow, 1.1 * w * np.exp(-((v - path) / .007) ** 2) * np.clip((r - 1 + long) / .3, 0, 1) * (r < .97))
        value, cover = np.where(here, glow, value), np.where(here, np.clip(glow * 3, 0, 1), cover)
    return value, cover


def _ignites(np, tick, u):
    """Each strip flares on its finger's beat, runs in within four ticks and stays lit. All swell before the fist."""
    out, swell = np.zeros((len(tick), u.shape[1])), np.clip((tick - FINGERS[-1] - 3) / (FIST - FINGERS[-1] - 3), 0, 1)
    for n, beat in enumerate(FINGERS):
        a, b = _strip(n)
        p = np.clip((u - a) / (b - a), 0, 1)
        on = np.clip(tick - beat + 1 - 3 * p, 0, 1) * (1 - .30 * np.clip((tick - beat - 4) / 7, 0, 1) * (1 - swell))
        out = np.where((u > a - .004) & (u < b + .004), on, out)
    count = sum(np.clip((tick - beat) / 3, 0, 1) for beat in FINGERS)
    for k, (a, b) in enumerate(AIR):
        turns = np.where((np.floor(tick / 2) + k) % 2 == 0, 1., .35)
        out = np.where((u > a - .006) & (u < b + .006), (.15 * count + .25 * swell) * turns, out)
    return out


def _lit_cards():
    cards = []
    for n in range(5):
        a, b = _strip(n)
        cards += [_sector((3.2, 11.6), ((n - .5 + i / 3) * FIFTH, (n - .5 + (i + 1) / 3) * FIFTH), (b, a),
                          [WASH[0] + (WASH[1] - WASH[0]) * f / 3 for f in (i, i + 1)], True) for i in range(3)]
        cards += [_radial(turn, (SUN_FROM, out), wide * GLARE, (b, a), RAY[kind]) for turn, out, wide, kind in SUN[3 * n:3 * n + 3]]
    for k, (a, b) in enumerate(AIR):
        cards += [_sector((11.4, R - .05), ((n + (i + .5 * k) / 4) * FIFTH, (n + (i + 1 + .5 * k) / 4) * FIFTH), (a, b),
                          (.02 + .24 * i, .26 + .24 * i), True) for n in range(5) for i in range(4)]
    import math
    for n in range(5):
        a, b = _strip(n)
        grow = (SEAL[1] - SEAL[0]) * .06        # its glow reaches a little past the seal, never past the rim
        cards.append(_radial(n * FIFTH, (SEAL[0] - grow, SEAL[1] + grow), (SEAL[1] - SEAL[0]) * 1.12, (b, a), LIT))
        x, z = (12.4 * f(math.radians(n * FIFTH)) for f in (math.sin, math.cos))
        for turn in (20, 110):
            corners, _ = upright((x, 0, z), 4.2, 8.5, turn)
            cards.append(_quad(corners, [(p, q) for q in SHAFT for p in (a, b)]))
    return cards


# The ring on the floor. Half the circle is one half of the picture, u outwards from the middle. The top of the
# picture holds two arcs that leap over the floor, on cards that stand along the ring's way.
FLOOR, LEAP = (.02, .80), ((.82, .89), (.91, .98))


def _bolts(np, u, v):
    half = (u > .5).astype(int)
    r, turn = (u * 2 - half) * R, ((v - FLOOR[0]) / (FLOOR[1] - FLOOR[0]) + half) * 180
    cloud = noise(np, u * 2 % 1, v, (3, 24), 3, 8)
    value = .62 * cloud * np.clip((R - .15 - r) / .3, 0, 1)
    rng = np.random.default_rng(12)
    steps = np.linspace(0, R, 40)

    def bolt(start, heading, begins, ends, wide, bright):
        """A jagged path outwards. `heading` is in units sideways, so it is as ragged near the rim as inside."""
        nonlocal value
        side = np.cumsum(rng.uniform(-.36, .36, 40) * np.clip(steps / 6, .25, 1)) + heading * np.clip(steps - begins, 0, None)
        path = start + np.degrees((side - np.interp(begins, steps, side)) / np.maximum(steps, 2.))
        d = np.abs((turn - np.interp(r, steps, path) + 180) % 360 - 180) / 57.2958 * r
        on = np.clip((r - begins) / .3, 0, 1) * np.clip((ends - r) / 1.2, 0, 1)
        value = np.maximum(value, bright * on * np.clip((wide - d) / .09 + .5, 0, 1))
        value = np.maximum(value, .55 * bright * on * np.exp(-(d / (wide * 3.2)) ** 2))
        return path
    at = 0
    while at < 352:
        path = bolt(at, rng.uniform(-.12, .12), rng.uniform(.8, 3), R - .1 if rng.random() < .75 else rng.uniform(9, 12), rng.uniform(.10, .17), 1.)
        for _ in range(rng.integers(1, 4)):
            begins = rng.uniform(3.5, 11)
            bolt(np.interp(begins, steps, path), rng.choice((-1, 1)) * rng.uniform(.5, 1.1), begins, begins + rng.uniform(2.5, 5.5), .08, .85)
        at += rng.uniform(9, 24)
    value = np.where(r < R - .12, value, 0)
    for k, (low, high) in enumerate(LEAP):
        here, y = v > low - .01, (v - low) / (high - low)
        for h in (0, 1):
            nodes = np.linspace(.6, R - .3, 34)
            tall = np.zeros(34)
            for a, b, top in (((1.5, 5.5, .6), (6, 13, .9)), ((3, 9.5, .8), (10, 14.5, .6)))[(k + h) % 2]:
                p = np.clip((nodes - a) / (b - a), 0, 1)
                tall = np.maximum(tall, top * np.sqrt(4 * p * (1 - p)) * rng.uniform(.75, 1.08, 34))
            d = np.abs(y - np.interp(r, nodes, tall)) * 3.4
            arc = np.where(np.interp(r, nodes, tall) > .06, np.maximum(np.clip((.10 - d) / .08 + .5, 0, 1), .5 * np.exp(-(d / .34) ** 2)), 0)
            value = np.where(here & (half == h), arc * np.clip(y / .06, 0, 1) * np.clip((1 - y) / .06, 0, 1), value)
    return value, np.clip(value * 2.2, 0, 1)


def _bolts_cards():
    # Three rings: a card that ran to the middle would be one triangle, and the picture would shear at every seam.
    cards = [_sector((r0, r1), ((h * 12 + i) * 15, (h * 12 + i + 1) * 15), (h / 2 + r0 / R / 2, h / 2 + r1 / R / 2),
                     [FLOOR[0] + (FLOOR[1] - FLOOR[0]) * f / 12 for f in (i, i + 1)], True)
             for r0, r1 in ((.6, 3.), (3., 8.), (8., R)) for h in (0, 1) for i in range(12)]
    import math
    for i, turn in enumerate((14, 47, 71, 118, 139, 183, 208, 251, 284, 322, 345)):
        s, c = math.sin(math.radians(turn)), math.cos(math.radians(turn))
        h, foot = i % 2, LEAP[i // 2 % 2]
        cards.append(_quad([(r * R * s, y, r * R * c) for r in (.2, .97) for y in (0, 3.4)], [(h / 2 + r / 2, v) for r in (.2, .97) for v in foot]))
    return cards


def _tears(np, tick, u):
    """The front runs out with the hit. Behind it the bolts flicker and die within a few ticks."""
    r = (u * 2 - (u > .5)) * R
    behind = SPEED_OUT * tick + .3 - r
    flicker = .82 + .18 * np.sin(np.floor(tick) * 2.4 + np.floor(r / 3) * 1.9)
    return np.clip(behind / .6, 0, 1) * np.maximum(np.exp(-behind / 2.2), flicker * np.exp(-behind / 9.) - .06)


def _front(np, u, v):
    """One of the ring's 64 pieces: left the glare on the floor behind it, right the wall of sparks over it."""
    left = u < .5
    a, b = np.where(left, u, u - .5) * 4 - 1, v
    fork = noise(np, u * 2 % 1, v, (7, 3), 3, 3)
    side = np.clip((1 - np.abs(a)) / .3, 0, 1)
    floor = side * (np.exp(-((b - .925) / .05) ** 2) + .7 * np.clip(b, 0, 1) ** 2.5 * (.3 + fork) * (b < .93))
    wall = side * (.75 * np.exp(-b / .16) + .3 * np.exp(-((a + .25 - .5 * b) / .3) ** 2) * np.exp(-b / .30) + .5 * fork * np.clip(.7 - b, 0, 1)) * np.clip(b / .03, 0, 1)
    value = np.where(left, floor, wall)
    return value, np.clip(value * 1.4, 0, 1)


# What stays: the print of the hand under the fist, and what is left of the rim.
PRINT = 10.                         # units across
SHARDS = (.03, .25), (.27, .49), (.51, .73), (.75, .97)


def _ashes(np, u, v):
    left = u < .5
    x, y = (u * 4 - 1) * PRINT / 2, (v * 2 - 1) * PRINT / 2
    cloud, fine = noise(np, u * 2 % 1, v, (5, 5), 4, 6), noise(np, u * 2 % 1, v, (24, 24), 2, 7)
    r, turn = np.hypot(x, y), np.arctan2(x, y)
    soot = np.clip((4.6 + 1.1 * (cloud - .5) + .35 * np.sin(turn * 7 + 1) - r) / 1.6, 0, 1)
    hand = _hand(np, x / 3.7, (y + .1) / 3.7) * 3.7
    cracks, rng = np.full(u.shape, 9.), np.random.default_rng(5)
    for i in range(9):
        heading = i * .7 + rng.uniform(-.25, .25)
        at, long = np.array([np.sin(heading), np.cos(heading)]) * .8, rng.uniform(2.6, 4.)
        for k in range(6):
            to = at + long / 6 * np.array([np.sin(heading + (b := rng.uniform(-.55, .55))), np.cos(heading + b)])
            cracks = np.minimum(cracks, _line(np, x, y, *at, *to) + .10 * k / 6 - .085)
            at = to
    ink = lambda d: np.clip(d / .05 + .5, 0, 1)
    print_ = _over(np, [(.10 + .10 * cloud, (.35 + .35 * cloud) * soot), (.06, .5 * np.exp(-(np.maximum(-hand, 0) / .4) ** 2)),
                        (.38 + .75 * cloud * fine, ink(hand + .07 + .12 * (fine - .5))), (.10 + .9 * np.clip(cloud - .42, 0, 1) + .22 * fine * np.exp(-np.maximum(hand, 0) / .2), ink(hand - .05 - .12 * cloud)),
                        (.95, ink(-cracks) * np.clip((4.7 - r) / .8, 0, 1))])
    value, cover = np.zeros(u.shape), np.zeros(u.shape)
    for k, (low, high) in enumerate(SHARDS):            # broken leaf, u along the rim
        a, b = u * 4 - 3, (v - low) / (high - low) * 2 - 1
        torn = noise(np, (u * 2) % 1, v, (9, 14), 3, 30 + k)
        cell = np.clip((.60 - torn) / .05, 0, 1) * np.clip((1 - np.abs(a)) / .12, 0, 1) * np.clip((.95 - np.abs(b)) / .2, 0, 1)
        here = (v > low - .01) & (v < high + .01)
        value = np.where(here, .45 + .45 * fine, value)
        cover = np.where(here, .85 * cell, cover)
    return np.where(left, print_[0], value), np.where(left, print_[1], cover)


def _cools(np, tick, u):
    """White hot, ember red after half a second, black after one. The broken leaf dims faster."""
    return np.where(u < .5, .06 + .94 * np.clip(1 - tick / 26, 0, 1) ** 1.6, .36 + .64 * np.clip((15 - tick) / 7, 0, 1))


def _ashes_cards():
    x, _, z = SMITE
    h = PRINT / 2 * .96
    cards = [_quad([(x + a * h, 0, z + b * h) for b in (-1, 1) for a in (-1, 1)], [(.25 + a * .24, .5 + b * .48) for b in (-1, 1) for a in (-1, 1)])]
    for turn, wide, r, k in ((9, 24, 14.6, 0), (41, 17, 14.65, 1), (77, 30, 14.5, 2), (118, 15, 14.6, 3), (149, 26, 14.65, 0),
                             (190, 19, 14.55, 1), (223, 28, 14.6, 3), (262, 14, 14.5, 2), (291, 25, 14.6, 1), (334, 20, 14.6, 3)):
        for i in range(3):
            cards.append(_sector((r - .3, r + .3), (turn + wide * (i / 3 - .5), turn + wide * ((i + 1) / 3 - .5)),
                                 (.52 + .46 * i / 3, .52 + .46 * (i + 1) / 3), SHARDS[k]))
    return cards


LEAF = ((0, '080300'), (.10, '0C0601'), (.22, '3A230A'), (.42, '8A6122'), (.62, 'C8963C'), (.8, 'FFDB7A'), (1, 'FFF6CF'))
HOLY = ((0, '1C0D00'), (.2, '7A4A10'), (.42, 'E3A238'), (.62, 'FFE08A'), (.82, 'FFF9E2'), (1, 'FFFFFF'))
STORM = ((0, '241203'), (.18, '8A5312'), (.36, 'F0B048'), (.55, 'FFEBB0'), (.75, 'F6F8FF'), (1, 'FFFFFF'))
ASH = ((0, '070403'), (.07, '0E0906'), (.18, '33200F'), (.3, '6A3E14'), (.42, 'B0641A'), (.6, 'F0A838'), (.8, 'FFE6A0'), (1, 'FFFFFF'))
OFF = 'EnableRendering'

ART = {'rite': Picture(R, _rite, lambda np, tick, u: 1., LEAF, fade=3, cards=tuple(_rite_cards()), pixels=(512, 256), columns=8),
       'lit': Picture(R, _lit, _ignites, HOLY, solid=False, cards=tuple(_lit_cards()), pixels=(512, 256), columns=64),
       'glow': Glow(size=(1.5, 2.), grows=FIST),
       # The slam: the stomp of the siege beast, its dust the colour of temple stone. Its own ring and its patch
       # of dirt are off, because the only ring here is the one that hurts.
       'slam': Stock('character/enemy/siegebeast1/vfx_siegebeast_attack2', {'T_FX_Brown_Dust_Gradient': '14100A 5A4C36 A8966E E2D2A4'},
                     edits=tuple({'op': 'feature', 'layer': layer, 'name': OFF, 'on': False} for layer in ('RingBurstDistorted', 'Earth_Decal')),
                     lasts=60),
       'leaf': Stock('character/enemy/baalminion1/baalminion1_deathsparks', {'T_FX_gradient_fallen_shaman': '1A0C00 B87A20 FFDB7A FFFFF0'}, lasts=60),
       'bolts': Picture(R, _bolts, _tears, STORM, lasts=20, out=5, solid=False, pixels=(256, 512), columns=64,
                        cards=tuple(_bolts_cards())),
       'front': Picture(1, _front, lambda np, tick, u: 1., STORM, lasts=20, solid=False, pixels=(256, 64), columns=8,
                        cards=(_quad([(x, 0, z) for z in (-2.6, .2) for x in (-1.15, 1.15)], [(p, q) for q in (.03, .97) for p in (.03, .47)]),
                               _quad([(x, y, -.1 - .3 * y) for x in (-1.15, 1.15) for y in (0, 2.)], [(p, q) for p in (.53, .97) for q in (.03, .97)]))),
       'charge': Stock('missiles/blue_nova_b/BlueNovaB', {'FX_T_lightningGrad_01': '140A00 B8801C FFDB7A FFFFF0', 'FX_T_lightningGrad_03': '7A4A10 FFDB7A FFFFFF'},
                       edits=tuple({'op': 'feature', 'layer': layer, 'name': OFF, 'on': False} for layer in ('Light', 'Smoke'))),
       'ring': Layers((('front', (0, .25, 0)), ('charge', (0, .5, -.8))), flies=True),
       'ashes': Picture(R, _ashes, _cools, ASH, lasts=55, out=20, cards=tuple(_ashes_cards()), pixels=(512, 256), columns=8)}
# The shrine's chord lasts 3 seconds and does not loop, so it swells under the whole count.
SOUNDS = {'signature': {0: ('object_shrine_holy_hd', 90), FIST: 'paladin_handofgod_cast_hd'}}


def build(kit):
    kit.missile('storm_pulse', 'ring', {
        'Skill': '@count_of_five', 'Vel': VEL, 'MaxVel': VEL, 'Accel': 0, 'Range': RANGE, 'NextDelay': 25},
        unit='rmob_palmer_ring')
    kit.skill('Storm Pulse', 'count_of_five', {
        **{f'srvmissile{x}': '@ring' for x in 'abc'}, 'cltmissilea': '@ring',
        # Both would play when the count starts. The clip plays the sounds instead.
        'stsound': '', 'castoverlay': '',
        'EType': 'ltng', 'EMin': 240, 'EMax': 320, 'HitShift': 8,
        **{f'{e}Lev{n}': '' for e in ('EMin', 'EMax') for n in range(1, 6)}})


def effects(burst):
    # The circle is the reach of the ring, which starts at the root. All that warns ends with the clip or the fist.
    # With its two sounds the clip has 10 events: a warning, a blow and what it leaves are three pictures, not one.
    x, _, z = SMITE
    return {'signature': [
        burst(0, 'rmob/palmer_rite', 'root', y=.25, until=FIST),
        burst(0, 'rmob/palmer_lit', 'root', y=.3, until=FIST),
        burst(1, 'rmob/palmer_glow', 'shutter', until=FIST + 10),
        burst(FIST - 1, 'character/enemy/bear/vfx_bear_skill1_lightflash', 'root', x=x, y=1.5, z=z),
        burst(FIST, 'rmob/palmer_slam', 'root', x=x, z=z, dropped=True),
        burst(FIST, 'rmob/palmer_bolts', 'root', y=.35, dropped=True),
        burst(FIST + 1, 'rmob/palmer_ashes', 'root', y=.2, dropped=True),
        burst(FIST + 1, 'rmob/palmer_leaf', 'root', x=x, y=1., z=z, dropped=True)]}
