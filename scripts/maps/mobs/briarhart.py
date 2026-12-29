"""Briarhart: a dead stag worn by a thicket. It drives its crown into the ground and three lines of briar
run out. They hurt as they come and slow whoever crosses them later. Between them the ground is free."""
import math
import random

from mobs import Brain, Link, Sequence
from mobs._art import Glow, Lamp, Layers, Picture, Stock, _quad, flat, noise

NAME = 'Briarhart'
THEME = 'highlands'
BASE = 'blunderbore4'
ROLE = 'elite'
PACK = (2, 3)
RESIST = dict(Dm=40, Ma=25, Fi=0, Li=33, Co=50, Po=60)
SPEED = (6, 13)
CELLS = {'MonSound': 'siegebeast', 'UMonSound': 'siegebeast'}
BODY = {'light-r': 120, 'light-g': 160, 'light-b': 110}

LINK = Link.read('briarhart', body='quillrat1')

# One line each on ticks 16, 18 and 20: the crown is in the ground from 16 to 36. The frame numbers aim
# them, 34 degrees to one side, straight ahead and 34 to the other. The monster faces eight ways here, so
# the middle line can miss the hero by up to 22 degrees.
LINES = {16: 5, 18: 8, 20: 11}
SEQUENCES = {'signature': Sequence(dict.fromkeys(LINES, 2), reason='one root line each', frames=LINES)}

VEL, RUNS = 8, 44                           # 0.375 subtiles a tick, 16.5 subtiles in all
LASTS, WITHERS = 125, 16                    # ticks a briar holds, and its harmless end

BRAINS = {
    # aip1 roots when the hero is out of reach, aip2 in reach, aip3 swings, aip4 comes closer, aip5 never
    # circles, aip6 ticks from one start to the next: 44 for the clip and 125 after it. The level is the range.
    'Megademon': Brain(aidel=13, aips={1: 100, 2: 50, 3: 70, 4: 100, 5: 0, 6: 169},
                       slots={1: ('@rootlines', 'signature', 16)}),
}
AI = 'Megademon'


# ---------------------------------------------------------------------------
# Art. The land attacks: turf splits along each line, and the split itself is the danger.
# ---------------------------------------------------------------------------

def _paper(np, u, v):
    """An empty picture to draw on, back to front. Clear pixels hold a middle tone, so that edges never blend into a wrong one."""
    value, cover = np.full(u.shape, .94), np.zeros(u.shape)

    def put(mask, tone):
        mask = np.clip(mask, 0, 1)
        total = mask + cover * (1 - mask)
        value[:] = np.where(mask > .02, np.where(mask > .5, tone, np.where(cover > .3, value, tone)), value)
        cover[:] = total
    return value, cover, put


def _stroke(np, x, y, points, wide, thin):
    """(distance inside the edge in HD units, side -1 to 1, place 0 to 1) of a tapering stroke through `points`."""
    best, side, place = np.full(x.shape, -9.), np.zeros(x.shape), np.zeros(x.shape)
    for i, ((ax, ay), (bx, by)) in enumerate(zip(points, points[1:])):
        dx, dy = bx - ax, by - ay
        t = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy + 1e-9), 0, 1)
        s = (i + t) / (len(points) - 1)
        half = wide + (thin - wide) * s
        ox, oy = x - ax - t * dx, y - ay - t * dy
        d = half - np.hypot(ox, oy)
        near = d > best
        best, place = np.where(near, d, best), np.where(near, s, place)
        side = np.where(near, (ox * .8 + oy * .6) / half, side)     # the light comes from the upper right
    return best, side, place


def _cane(np, rng, put, x, y, points, wide, tones, thorns, soft, big=.3):
    """One woody cane with a lit side and thorns that point back towards its foot."""
    stem, lit, thorn = tones
    for i in range(thorns):
        s = (i + rng.uniform(.6, 1.2)) / (thorns + .6) * (len(points) - 1)
        k = min(int(s), len(points) - 2)
        a, b = np.array(points[k]), np.array(points[k + 1])
        way = (b - a) / max(np.hypot(*(b - a)), 1e-6)
        at = a + (b - a) * (s - k)
        out = np.array((-way[1], way[0])) * (1 if i % 2 else -1)
        d, _, _ = _stroke(np, x, y, (at, at + out * (wide * .7 + big * rng.uniform(.75, 1.2)) - way * big * .3), wide * .6, .015)
        put(d / soft + .5, thorn)
    d, side, _ = _stroke(np, x, y, points, wide, wide * .35)
    put(d / soft + .5, np.where(side > .1, lit, stem))


# Hedge ----------------------------------------------------------------------
# The time table shows a live briar at 1 and a dead one at DEAD, so every colour stands twice in the ramp: live, and
# DEAD times lower in gray. All of it is over .7, because the opacity follows the brightness.
DEAD = .84
LIVE = ((.88, '100C07', '100F0D'), (.895, '2C2116', '2A2723'), (.91, '353C20', '34332C'), (.92, '5A6334', '504E44'),
        (.935, '1F1811', '262421'), (.955, '5E4A34', '66625B'), (.97, 'A99570', '8C877C'), (.985, '7A1712', '3A312B'), (1, 'C23222', '574A42'))
HEDGE = ((0, LIVE[0][2]), *((v * DEAD, dead) for v, _, dead in LIVE), *((v, live) for v, live, _ in LIVE))
SOIL, GRASS, STEM, LIT, THORN, HIP = .88, .91, .935, .955, .97, .985
GROUND = .2             # the part of the picture, along u, that holds the ground. Two poses of the canes share the rest


def _hedge(seed, size, arcs, spears, thorns, big, leaves, hips, bend):
    """Two different panels of brambles, each in two poses: at rest, and bent over by `bend` HD units at the top."""
    wide, tall = size

    def paint(np, u, v):
        value, cover, put = _paper(np, u, v)
        rng = np.random.default_rng(seed)
        # Ground: a torn patch of turf, open in the middle.
        a, b = u / GROUND * 2 - 1, v * 2 - 1
        r, turn = np.hypot(a, b), np.arctan2(b, a)
        rim = .74 + .1 * np.sin(3 * turn + seed) + .08 * np.sin(7 * turn + 2 * seed) + .05 * np.sin(17 * turn)
        n, fine = noise(np, u / GROUND, v, (5, 5), 3, seed), noise(np, u / GROUND, v, (14, 14), 2, seed + 9)
        here = u < GROUND
        put(here * (rim - r) / .12, np.where(fine > .62, SOIL + .015, SOIL))
        put(here * np.clip((rim - r) / .06, 0, 1) * np.clip((r - .42 - .3 * n) / .05, 0, 1) * (fine > .35), np.where(fine > .6, GRASS + .01, GRASS))
        # Canes, in HD units: x across the panel, y up from the ground.
        s = (u - GROUND) / (1 - GROUND) * 2
        pose, s = np.floor(s), s % 1
        for half in (0, 1):
            here = (u >= GROUND) & (np.floor(v * 2) == half)
            y = s * tall * 1.04
            x = ((v * 2) % 1 - .5) * wide - np.where(pose > 0, bend, 0) * (y / tall) ** 1.6
            def ink(mask, tone):
                put(here * np.clip(mask, 0, 1), tone)
            soft, tips = .055, []
            for i in range(arcs):           # they rise, bow over and hang
                foot, reach = rng.uniform(-.3, .3) * wide, rng.uniform(.28, .5) * wide * rng.choice((-1, 1))
                if abs(foot + reach) > wide * .46:
                    reach = -reach
                top, drop = tall * rng.uniform(.5, .93), rng.uniform(.35, .8)
                p = [(foot + reach * t + .1 * np.sin(9 * t + i), top * (1 - ((t - .55) / .55) ** 2) if t < .55 else top * (1 - drop * ((t - .55) / .45) ** 2))
                     for t in np.linspace(0, 1, 12)]
                _cane(np, rng, ink, x, y, p, rng.uniform(.11, .16), (STEM, LIT, THORN), thorns, soft, big)
                tips.append(p[-1]), tips.append(p[7])
            for i in range(spears):         # they stand and point
                foot, lean = rng.uniform(-.25, .25) * wide, rng.uniform(-.24, .24) * wide
                top = tall * rng.uniform(.72, .97)
                p = [(foot + lean * t ** 1.4 + .09 * np.sin(7 * t + 2 * i), top * t) for t in np.linspace(0, 1, 9)]
                _cane(np, rng, ink, x, y, p, rng.uniform(.13, .19), (STEM, LIT, THORN), thorns, soft, big)
                tips.append(p[5])
            for i in range(leaves):
                (cx, cy), way = tips[i % len(tips)], rng.uniform(-2.6, .4)
                cx, cy = cx + rng.uniform(-.25, .25), cy + rng.uniform(-.2, .2)
                along, side = (x - cx) * np.cos(way) + (y - cy) * np.sin(way), (y - cy) * np.cos(way) - (x - cx) * np.sin(way)
                ink((np.abs(along - .3) < .31) * ((.17 * np.clip(1 - ((along - .3) / .32) ** 2, 0, 1) - np.abs(side)) / soft + .3), np.where(side > .01, GRASS + .01, GRASS))
            for i in range(hips):
                cx, cy = tips[(i * 2 + half) % len(tips)]
                r = np.hypot(x - cx, (y - cy + .1) * .85)
                ink((.17 - r) / soft + .5, np.where(np.hypot(x - cx - .05, y - cy + .04) < .08, 1., HIP))
        return value, cover
    return paint


def _lives(shivers):
    """Growth, shivers, and an end. `shivers` are (first, last) ticks in which it trembles between its two poses."""
    def when(np, tick, u):
        s = np.clip((u - GROUND) / (1 - GROUND) * 2, 0, 1.9999)
        pose, s = np.floor(s), s % 1
        rng = np.random.default_rng(5)
        chip = rng.random(64)[(u * 30).astype(int)]                              # its own moment for every bit of cane
        bent = (tick >= 5) & (tick < 7)                                         # whips over once as it bursts out
        for a, b in (*shivers, (LASTS - 7, LASTS)):
            bent = bent | ((tick >= a) & (tick < b) & ((tick - a) % 4 < 2))
        shown = np.where(pose > 0, bent, ~bent)
        grown = np.clip((tick / 5 * 1.2 - s) * 14, 0, 1)      # steep, because a half shown colour is another colour
        # The colour drains from the tips to the root in five ticks, then it breaks up from the tips, bit by bit.
        dead = np.clip((tick - LASTS - 3 * (1 - s)) / 2, 0, 1)
        gone = np.clip((tick - LASTS - 5 - 7 * (1 - s) - 2.5 * chip) / 1.2, 0, 1)
        canes = shown * grown * (1 - (1 - DEAD) * dead) * (1 - gone)
        ground = (tick >= .5) * np.where(tick > LASTS + 3, DEAD, 1) * np.clip((LASTS + WITHERS - tick) / 5, 0, 1)
        return np.where(u < GROUND, ground, canes)
    return when


def _panel(foot, wide, tall, turn, lean, u, v):
    """A leaning card: u runs from its foot to its top, v across. `lean` moves the top, in x and z."""
    a, b = (f(math.radians(turn)) * wide / 2 for f in (math.cos, math.sin))
    (x, z), (dx, dz) = foot, lean
    return _quad([(x + s * a + h * dx, .02 + h * tall, z + s * b + h * dz) for h in (0, 1) for s in (-1, 1)],
                 [(p, q) for p in u for q in v])


def _briar(seed, size, places, shivers, patch, pixels=(256, 256), unit=True, **canes):
    """`places` are (x, z, turn, lean x, lean z) of the panels. A turn of -45 faces the camera, and the far ones come first."""
    half = (1 - GROUND) / 2
    cards = [flat((-patch, patch), (-patch, patch), .04, u=(.004, GROUND - .006))]
    for i, (x, z, turn, dx, dz) in enumerate(sorted(places, key=lambda p: p[0] + p[1])):
        for pose in (0, 1):
            u = GROUND + half * pose
            cards.append(_panel((x, z), *size, turn, (dx, dz), (u + .004, u + half - .008), ((i % 2) / 2 + .004, (i % 2) / 2 + .496)))
    return Picture(reach=1, paint=_hedge(seed, size, **canes), when=_lives(shivers), ramp=HEDGE, lasts=LASTS + WITHERS, solid=False,
                   cards=tuple(cards), columns=64, pixels=pixels, **(dict(stays=True, height=.2) if unit else {}))


# The running split -----------------------------------------------------------
# One picture for everything the earth does. Its parts lie side by side along u, so each has its own clock.
EARTH = ((0, '0C0805'), (.64, '0C0805'), (.7, '1D140C'), (.76, '45331F'), (.8, '323A1E'), (.835, '5F6838'), (.865, '3A2A1C'),
         (.905, '9C7C55'), (.94, 'F2E3BC'), (.965, 'F0A83C'), (1, 'FFF3B8'))
VOID, DIRT, CLOD, SOD, BLADE, ROOT, BARE, PALE, EMBER, HOT = .62, .7, .76, .8, .835, .865, .905, .94, .965, 1.
FURROW, SLAB, TUSK, HORNS, SPUR = (0, .3), (.3, .5), (.5, .67), (.67, .835), (.835, 1)


def _earth(np, u, v):
    value, cover, put = _paper(np, u, v)
    value[:] = DIRT
    part = lambda span: ((u >= span[0]) & (u < span[1]), (u - span[0]) / (span[1] - span[0]))
    # Furrow: v from its cold end to its front, open and hot at the front.
    here, a = part(FURROW)
    n, fine = noise(np, a, v, (3, 6), 4, 3), noise(np, a, v, (12, 24), 2, 4)
    side = np.abs(a * 2 - 1 + .5 * (noise(np, a * 0, v, (1, 5), 4, 21) - .5) * np.clip(1.6 - v, 0, 1))
    edge = (.42 + .5 * v ** .7) * (.75 + .5 * n) * np.clip((1 - v) / .08, 0, 1) ** .5
    put(here * np.clip((edge - side) / .12, 0, 1) * np.clip(v / .35, 0, 1) * (.45 + .55 * np.clip(fine * 2, 0, 1)), np.where(fine > .6, CLOD, DIRT))
    split = (.05 + .3 * v ** 1.6) * (.7 + .6 * n) * np.clip((1 - v) / .1, 0, 1) ** .5
    put(here * np.clip((split - side) / .05, 0, 1) * np.clip(v / .2, 0, 1), VOID)
    put(here * np.clip((split * .55 * np.clip((v - .35) / .4, 0, 1) - side) / .04, 0, 1), np.where(side < split * .25, HOT, EMBER))
    # Slabs: u from the hinge on the ground to the torn lip, v along four of them.
    here, s = part(SLAB)
    n, fine = noise(np, s, v, (3, 10), 3, 6), noise(np, s, v, (8, 40), 2, 7)
    lip = .8 + .17 * (noise(np, s * 0, v, (1, 18), 3, 8) - .3)
    w = v * 4 % 1
    ends = np.minimum(w, 1 - w) - .03 - .13 * noise(np, s, v, (5, 4), 3, 9) - .1 * s
    grass = noise(np, s, v, (2, 70), 2, 10) * .7 + .5 * n * (1 - s)       # blades that lie from the hinge to the lip
    tone = np.where(s < lip - .22 - .3 * (1 - grass), np.where(grass > .62, BLADE, SOD), np.where(fine > .55, CLOD, DIRT))
    tone = np.where(s > lip - .1, BARE, tone)
    tone = np.where(s > lip - .045, EMBER, tone)
    put(here * np.clip((lip - s) / .02, 0, 1) * np.clip(s / .1, 0, 1) * np.clip(ends / .02, 0, 1), tone)
    # Roots that stab up: a thick horn, a pair, a thin spur. u from the ground to the tip.
    for span, seed, bases in ((TUSK, 1, ((-.1, .34, .5),)), (HORNS, 2, ((-.4, -.75, .3), (.3, .7, .27))), (SPUR, 3, ((.1, -.5, .27), (-.3, .1, .2)))):
        here, s = part(span)
        rng = np.random.default_rng(seed)
        x, y = (v - .5) * 3.2, s * 4.2
        for foot, lean, wide in bases:
            top = 4 * (1 - .12 * rng.random())
            p = [(foot + lean * t ** 1.8 + .12 * np.sin(6 * t + seed) * (1 - t), top * t) for t in np.linspace(0, 1, 12)]
            def ink(mask, tone):
                put(here * np.clip(mask, 0, 1), tone)
            for i in range(4):
                k = 2 + 2 * i
                (ax, ay), way = p[k], (1 if i % 2 else -1)
                d, _, _ = _stroke(np, x, y, ((ax, ay), (ax + way * (wide * .9 + .42), ay + .22)), wide * .45, .02)
                ink(d / .06 + .5, PALE)
            d, side, at = _stroke(np, x, y, p, wide, .03)
            grain = np.sin(side * 9 + y * 2.2) > .55
            ink(d / .06 + .5, np.where(at > .66 + .1 * side, PALE, np.where((side > .05) ^ grain, BARE, ROOT)))
    return value, cover


def _churn(np, tick, u):
    """The split and its slabs hold still, so that the danger never blinks. The big root always stands. The others stab in turn."""
    out = np.ones(np.broadcast_shapes(tick.shape, u.shape))
    for (a, b), start in ((HORNS, 0.), (SPUR, 4.5)):
        s, beat = (u - a) / (b - a), (tick + start) % 9
        rise = np.clip(np.minimum(beat / 2, (8.5 - beat) / 2.5), 0, 1) * 1.25
        out = np.where((u >= a) & (u < b), np.clip((rise - s) * 6, 0, 1), out)
    return out


def _root(foot, tip, wide, turn, span):
    """A root card from `foot` (x, z) on the ground to `tip` (x, y, z)."""
    (x, z), (dx, y, dz) = foot, tip
    a, b = (f(math.radians(turn)) * wide / 2 for f in (math.cos, math.sin))
    return _quad([(p + s * a, h, q + s * b) for p, h, q in ((x, -.1, z), (dx, y, dz)) for s in (-1, 1)],
                 [(p, q) for p in (span[0] + .004, span[1] - .006) for q in (0, 1)])


def _slab(hinge, lip, which):
    """A plate of turf from its `hinge` on the ground, two (x, z), to its raised `lip`, two (x, y, z)."""
    (a, b), (c, d) = hinge, lip
    return _quad([(a[0], .06, a[1]), (b[0], .06, b[1]), c, d],
                 [(p, q) for p in (SLAB[0] + .006, SLAB[1] - .004) for q in ((which + .02) / 4, (which + .98) / 4)])


def _heave():
    cards = [flat((-2.1, 2.1), (-7.2, 2.7), .05, u=(FURROW[0], FURROW[1] - .004))]
    # The plates open like doors, higher towards the front, and fall back behind it.
    for i, (z, long, high, lean) in enumerate(((-3.5, 1.7, .55, .9), (-1.7, 1.9, 1.15, .75), (.35, 2., 1.7, .6))):
        for side in (-1, 1):
            z0, h = z + .35 * side * (-1) ** i, high * (1 + .13 * side)
            cards.append(_slab(((side * 1.95, z0 - long / 2), (side * 1.95, z0 + long / 2)),
                               ((side * lean, h, z0 - long / 2 - .2), (side * lean * .8, h * 1.1, z0 + long / 2)), (2 * i + (side > 0)) % 4))
    # The bow: two plates that meet over the point.
    for side in (-1, 1):
        cards.append(_slab(((side * 1.9, 1.15), (side * .1, 2.75)), ((side * .8, 1.75, .8), (side * .05, 1.5, 1.7)), 2 + (side > 0)))
    for turn in (20, 110):
        cards.append(_root((0, .5), (.1, 4.3, 1.9), 2.9, turn, TUSK))
        cards.append(_root((-.75, -.5), (-1.5, 3.1, .5), 2.3, turn + 20, HORNS))
        cards.append(_root((.75, -.7), (1.5, 3.3, .2), 2.3, turn - 20, SPUR))
        cards.append(_root((.3, -2.4), (.5, 2.2, -1.9), 1.9, turn, HORNS))
    return Picture(reach=1, paint=_earth, when=_churn, ramp=EARTH, lasts=RUNS, solid=False, columns=64, cards=tuple(cards),
                   pixels=(512, 256), flies=True)


# The ground its crown is in ---------------------------------------------------
CROWN = 5.                  # HD units ahead of the root, between the tines


def _rent():
    cards = [_quad([(s * 4.4, .05, CROWN + z) for s in (0, 1) for z in (-1.9, 1.9)], [(q, p) for p in (.93, .42) for q in (0, .296)]),
             _quad([(-s * 4.4, .06, CROWN + z) for s in (0, 1) for z in (1.9, -1.9)], [(q, p) for p in (.93, .42) for q in (0, .296)])]
    rng = random.Random(4)
    for i in range(9):          # plates of turf around it, thrown open away from the crown
        turn, step = math.radians(i * 40 + rng.uniform(-9, 9)), math.radians(rng.uniform(13, 18))
        far, high = rng.uniform(.92, 1.2), rng.uniform(.8, 2.)
        at = lambda t, r: (math.sin(t) * 3.7 * r, CROWN + math.cos(t) * 2.5 * r)
        lips = [(x, high * k, z) for (x, z), k in ((at(turn - step * .8, far - .5), .8), (at(turn + step * .8, far - .4), 1.15))]
        cards.append(_slab((at(turn - step, far), at(turn + step, far)), lips, i % 4))
    for x, z, dx, dz, tall, span in ((-2.2, .6, -1., .5, 2.6, HORNS), (2.3, .9, 1., .6, 2.9, SPUR), (.2, 1.6, .1, 1.1, 2.4, HORNS)):
        for turn in (15, 105):
            cards.append(_root((x, CROWN + z), (x + dx, tall, CROWN + z + dz), 2., turn, span))
    return tuple(cards)


def _strikes(np, tick, u):
    """Open in two ticks and hot for four. Then the light goes out of it, its roots sink, and the bare wound stays a while."""
    # The split lies in colours that go straight to brown, the plates keep some of their green.
    cool = np.clip((tick - 3) / 4, 0, 1)
    out = np.where(u < FURROW[1], 1 - .1 * cool, 1 - .06 * cool)
    for a, b in (HORNS, SPUR):
        rise = np.clip(np.minimum((tick + .5) / 2, (24 - tick) / 5), 0, 1) * 1.25
        out = np.where((u >= a) & (u < b), np.clip((rise - (u - a) / (b - a)) * 6, 0, 1), out)
    s = (u - SLAB[0]) / (SLAB[1] - SLAB[0])
    return np.where((s >= 0) & (s < 1), out * np.clip((tick + .7) / 2 * 1.4 - s, 0, .2) * 5, out)


# Before the blow: the turf lifts and cracks along the three lines, from its hooves outwards --------------------
def _seam(np, u, v):
    """u along the line from the body outwards, v across. Half of the picture for each side of a low ridge."""
    value, cover, put = _paper(np, u, v)
    n, fine = noise(np, u, v, (7, 2), 3, 11), noise(np, u, v, (40, 12), 2, 12)
    side = np.abs(v * 2 - 1 + .22 * np.sin(u * 17) * u + .1 * np.sin(u * 39 + 2))
    thin = np.clip((1 - u) / .5, 0, 1) ** .7
    put(np.clip((.95 * thin * (.55 + .6 * n) - side) / .15, 0, 1) * np.clip(fine * 1.8, .25, 1), np.where(fine > .58, BLADE, np.where(fine > .4, CLOD, DIRT)))
    put(np.clip((.34 * thin * (.5 + .8 * n) - side) / .06, 0, 1), VOID)
    put(np.clip((.13 * thin * (.4 + n) - side) / .04, 0, 1), EMBER)
    return value, cover


def _creeps(np, tick, u):
    """Out to its end by the tick of the blow. The heart of it is dull until then, and dies when the lines have left."""
    grown = np.clip((tick / 12 * 1.1 - u) * 7, 0, 1)
    warm = .9 + .1 * np.clip((tick - 10.5) / 1.5, 0, 1) - .1 * np.clip((tick - 14) / 3, 0, 1)
    return grown * warm


def _seams(near=2.4, far=10.5, half=1.4, high=.9):
    cards = []
    for turn in (-34, 0, 34):
        a, b = math.sin(math.radians(turn)), math.cos(math.radians(turn))
        ridge = [(r * a, .05 + h, r * b) for r, h in ((near, high), (far, .05))]
        for side in (-1, 1):
            edge = [(r * a + side * half * b, .04, r * b - side * half * a) for r in (near, far)]
            cards.append(_quad((edge[0], ridge[0], edge[1], ridge[1]), [(p, q) for p in (0, 1) for q in ((side + 1) / 2, .5)]))
    return tuple(cards)


# What flies ------------------------------------------------------------------
def _bits(np, u, v):
    """Four shapes for the game's own debris: two sods with grass on them, a tuft and a thorned twig."""
    value, cover, put = _paper(np, u, v)
    u, v = (u + 1) / 2, (v + 1) / 2
    for k in range(4):
        rng = np.random.default_rng(20 + k)
        here = (np.floor(u * 2) == k % 2) & (np.floor(v * 2) == k // 2)
        x, y = (u * 2 % 1 - .5) * 2, (v * 2 % 1 - .5) * 2
        def ink(mask, tone=1.):
            put(here * np.clip(mask, 0, 1), tone)
        if k < 2:
            r, turn = np.hypot(x, y * 1.5 + .25), np.arctan2(y * 1.5 + .25, x)
            ink((.42 + .07 * np.sin(4 * turn + k) + .05 * np.sin(9 * turn) - r) / .05, .8)
        if k < 3:
            for i in range(7 if k < 2 else 11):
                foot, lean = rng.uniform(-.3, .3) * (1 if k < 2 else .4), rng.uniform(-.5, .5)
                top = rng.uniform(.45, .8)
                d, _, _ = _stroke(np, x, y, [(foot + lean * t * t, -.35 + (top + .35) * t) for t in np.linspace(0, 1, 6)], .05, .012)
                ink(d / .03 + .5)
        else:
            _cane(np, rng, ink, x, y, [(-.7 + 1.4 * t, .25 * np.sin(4 * t) - .1) for t in np.linspace(0, 1, 9)], .07, (.7, .9, 1.), 6, .03, .2)
    return value, cover


ART = {
    # Three kinds of hedge. The game picks one for every piece of a line.
    'briar_canes': _briar(3, (4.6, 5.), ((-.5, -.5, -58, -.3, -.5), (.5, .4, -30, .5, .3)), ((31, 39), (84, 92)), 2.15,
                          arcs=2, spears=2, thorns=6, big=.34, leaves=3, hips=1, bend=.42, pixels=(512, 256), unit=False),
    'bramble': _briar(8, (4.9, 3.), ((-.4, -.5, -42, .3, -.6), (.4, .5, -60, -.2, .7)), ((38, 46), (71, 79)), 2.3,
                      arcs=3, spears=0, thorns=5, big=.32, leaves=5, hips=1, bend=.34),
    'thorn': _briar(15, (3.9, 4.2), ((-.5, .1, -30, -.7, 0), (.5, .1, -66, .8, .3)), ((24, 32), (97, 105)), 1.95,
                    arcs=1, spears=2, thorns=5, big=.55, leaves=2, hips=0, bend=.38),
    # Every third piece also throws up sods as it bursts out, which is where the head of the line is just then.
    'briar': Layers((('briar_canes', (0, .2, 0), True), ('sod', (0, .2, 0), True))),
    # The game's burst of spinning bits from a grave, with our shapes and without its sandy dust. It ends by itself.
    'sod': Stock('character/enemy/necroskeleton/vfx_necroskeleton_skill1_resurrection', paths={'T_FX_debris_basic': 'bits:c'}, lasts=50,
                 edits=({'op': 'feature', 'layer': 'Dust', 'name': 'EnableRendering', 'on': False},)),
    'bits': Picture(reach=1, paint=_bits, when=lambda np, tick, u: 1 + 0 * tick, ramp=EARTH, columns=8, pixels=(128, 128)),
    # The head of a line. This is the part that hurts, so the only hot light on the ground is here.
    'heave': _heave(),
    'heart': Glow(size=(2.6, 1.7), grows=2, color='F0A83C', lasts=RUNS + 6),
    'hump': Layers((('heave', (0, .15, 0)), ('heart', (0, .9, .9))), flies=True),
    # The crown.
    'seams': Picture(reach=1, paint=_seam, when=_creeps, ramp=EARTH, lasts=40, out=10, solid=False, cards=_seams(), columns=32, pixels=(256, 128)),
    'rent': Picture(reach=1, paint=_earth, when=_strikes, ramp=EARTH, lasts=75, out=25, solid=False, cards=_rent(), columns=64),
    'ember': Lamp(color='D9B24A', reach=8.5, lasts=34, levels=((0, 0), (6, .22), (8, 1), (11, .5), (20, .16), (34, 0))),
}
# The crown goes in, the roots run off under the turf, and it tears itself loose.
SOUNDS = {'signature': {16: 'siege_beast_stomp_hd3', 18: 'sandmaggot_burrow_hd2', 37: 'object_wood_break_hd3'}}


def build(kit):
    # The slow is on the skill, and the briar's hit function applies it again every tick someone stands in it.
    for name in ('briar', 'bramble', 'thorn'):
        kit.missile('cyd_silkgoo', name, {'Skill': '', 'Range': LASTS, 'Size': 1}, unit=f'rmob_briarhart_{name}')
    kit.missile('vampirefirewallmaker', 'hump', {
        'Skill': '@rootlines', 'Vel': VEL, 'MaxVel': VEL, 'Range': RUNS, 'CollideType': 3, 'NextHit': 1, 'NextDelay': 25,
        'SubMissile1': '@briar', 'CltSubMissile1': '@briar', 'CltSubMissile2': '@bramble', 'CltSubMissile3': '@thorn',
        'CltParam1': '', 'Light': '', 'HitClass': ''}, unit='rmob_briarhart_hump')
    # Andariel's spray without its start functions: those fire on every row, and ours has events instead.
    kit.skill('AndarielSpray', 'rootlines', {
        'srvstfunc': '', 'cltstfunc': '', 'srvmissilea': '@hump', 'cltmissilea': '@hump',
        'auratargetstate': 'slowed', 'aurastat1': 'velocitypercent', 'aurastatcalc1': -35, 'calc4': 15,
        'MinDam': 90, 'MaxDam': 130, 'HitShift': 8})


def effects(burst):
    # Nine events with the sounds, because the blow, the lines and the tearing loose are three moments.
    return {'signature': [
        burst(4, 'rmob/briarhart_seams', 'root', until=43),
        burst(8, 'rmob/briarhart_ember', 'skull', until=42),
        burst(16, 'rmob/briarhart_rent', 'root', y=.1, dropped=True),
        burst(16, 'character/enemy/claygolem/death/vfx_claygolem_deathn_dirtspray', 'root', y=.2, z=CROWN, dropped=True),
        burst(17, 'rmob/briarhart_sod', 'root', y=.3, z=CROWN + .6, dropped=True),
        burst(37, 'rmob/briarhart_sod', 'root', y=.3, z=CROWN, dropped=True)]}
