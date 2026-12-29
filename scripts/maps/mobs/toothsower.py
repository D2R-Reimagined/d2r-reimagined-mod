"""Toothsower: a starved sower on three stilts. It throws a handful of teeth that burst into an
even ring around you and heat up. Stop, look, and walk out between two of them."""
from mobs import Brain, Link, Sequence
from mobs._art import Glow, Lamp, Layers, Picture, Stock, _quad, disc, flat, noise

NAME = 'Toothsower'
THEME = 'steppes'
BASE = 'fingermage1'
ROLE = 'line'
PACK = (2, 4)       # packs of 3 at most would push the Steppes below the smallest average pack
RESIST = dict(Dm=40, Ma=0, Fi=60, Li=25, Co=0, Po=25)
SPEED = (7, 9)
CELLS = {'MonSound': 'bonefetish', 'UMonSound': 'bonefetish'}
BODY = {'light-r': 232, 'light-g': 112, 'light-b': 42}

LINK = Link.read('toothsower', body='unraveler1')

REARED = 5                                 # his head is back and the mouth opens
SPIT, THROW = LINK.contacts['attack1'], LINK.contacts['signature']
SEQUENCES = {'attack1': Sequence({SPIT: 2}), 'signature': Sequence({THROW: 2})}
# Both missiles start at the joint that lets them go.
RELEASES = {'attack1': 'jaw', 'signature': 'handR'}

# The field. The game's nova burst sends one tooth along every STEPth of its 64 directions:
# 13 gives five, 71 to 74 degrees apart. So there is always the same way out between two teeth,
# and server and client agree on it. Steps such as 9 or 10 leave the last two teeth together.
STEP = 13
SKID, SKID_TICKS = 13, 12                  # speed and time from the middle to a tooth's place
RADIUS = SKID_TICKS * 3 * SKID / 64        # 7.3 subtiles
LIVE, LIFE = 15, 90                        # ticks on the ground until a tooth can burst, and until it is gone
BLAST = 1.5                                # subtiles: a hero whose middle is inside the ring is hit

BRAINS = {
    # aip1 backs away inside, aip2 casts within, aip3 ticks between throws, aip4 chance to throw once those are
    # over (so that a pack does not throw together), aip5 spits, aip7 walks closer beyond aip8.
    # Slot 4 is a curse for heroes within aip1 and stays idle here.
    'OblivionKnight': Brain(aidel=13, aips={1: 7, 2: 24, 3: 125, 4: 30, 5: 55, 6: 0, 7: 30, 8: 18},
                            slots={1: ('@cinder_tooth', 'attack1'), 3: ('@cinder_tooth', 'attack1'),
                                   4: ('@cinder_tooth', 'attack1'), 6: ('@sow_teeth', 'signature')}),
}
AI = 'OblivionKnight'

# ---------------------------------------------------------------------------
# The look. One molar, three-rooted like its sower, everywhere. Ivory is harmless and ember is live.
# Our pictures are drawn in the order of their cards, without depth, and a mine may face any way. The camera
# always looks down, so of two points behind each other the higher one is nearer: cards go from low to high.
# ---------------------------------------------------------------------------

# A level picks the colour and is the opacity too, so what must be solid stands above .78.
IVORY = ((0, '080605'), (.36, '0E0B0A'), (.46, '2C2724'), (.58, '7C736A'), (.7, '3A332E'), (.79, '1C1008'), (.83, '4A2E16'),
         (.88, '94744A'), (.93, 'CDB88A'), (.98, 'F6EBCB'), (1, 'FFF9E8'))
EMBER = ((0, '100303'), (.7, '140404'), (.8, '1E0704'), (.86, '571404'), (.90, 'A82A04'), (.94, 'EE5608'), (.97, 'FF8E1E'),
         (1, 'FFE29A'))
STEEP = -.8                 # a face that leans over this much, down over sideways, is hidden from every side


def _crown(m, a, p):
    """The crown over its neck at y 0: p from 0 at the neck over the bulge to 1 in the middle of the top."""
    side = p < .5
    q = 2 * p * side + (1 - side)
    far = (.68 + .32 * m.sin(1.95 * q) - .13 * q ** 6) * (side + (1 - side) * (2 - 2 * p))
    far = far * (1 - .07 * m.cos(4 * a) + .05 * m.cos(a + .8))
    x, z = 1.12 * far * m.sin(a), far * m.cos(a)
    cusps = .34 * m.exp(-((abs(x + .03) - .43) ** 2 + (abs(z) - .40) ** 2) / .06) * (1 + .25 * m.cos(a - .6))
    return x, (.92 + cusps - .12 * m.exp(-(x * x + z * z) / .06) * (1 - side)) * q ** .85, z


def _root(m, k, a, t):
    """Root k of 3: around it by the angle a, and t from 0 inside the neck to 1 at its tip."""
    way, long = (.35, 2.5, 4.45)[k], (1.55, 1.15, 1.4)[k]
    far, thick = .36 + .50 * t - .34 * t * t, .43 * (1.001 - t) ** .5 + .05
    x, z = far + thick * m.cos(a), thick * m.sin(a)
    return x * m.sin(way) + z * m.cos(way) + .55 * t * t, .14 - long * t, x * m.cos(way) - z * m.sin(way)


def _posed(m, xyz, pose):
    """Spun about its own axis, then leaning towards `turn`, by degrees. A pose is (at, size, lean, spin, turn)."""
    at, size, *turns = pose
    lean, spin, turn = (m.radians(d) for d in turns)
    x, y, z = xyz
    x, z = x * m.cos(spin - turn) + z * m.sin(spin - turn), z * m.cos(spin - turn) - x * m.sin(spin - turn)
    y, z = y * m.cos(lean) - z * m.sin(lean), y * m.sin(lean) + z * m.cos(lean)
    x, z = x * m.cos(turn) + z * m.sin(turn), z * m.cos(turn) - x * m.sin(turn)
    return at[0] + size * x, at[1] + size * y, at[2] + size * z


# How finely a tooth is cut: angles around the crown, rows from its neck to its middle, sides and rows of a root.
FINE = (0, 27, 63, 90, 117, 153, 180, 207, 243, 270, 297, 333), (0, .22, .42, .6, .8, 1), 4, (0, .5, 1)
MIDDLE = FINE[0], (0, .28, .66, 1), 3, (0, .5, 1)
LUMP = FINE[0], (0, .5, 1), 1, (0, 1)
COARSE = (0, 45, 90, 135, 180, 225, 270, 315), (0, .45, 1), 3, (0, 1)
ROUGH = (0, 60, 120, 180, 240, 300), (0, .48, 1), 1, (0, 1)
SKIN = .38, .42             # in a tooth's picture its three roots stand below, side by side, and the crown is above


def _strip(n, of, u):
    """A place across strip n of a picture with that many, clear of its neighbours."""
    return (n + .08 + .84 * u) / of


def _along(np, u, of):
    """The way back: 0 to 1 across whichever strip a place lies in."""
    return np.clip((u * of % 1 - .08) / .84, 0, .999)


def _molar(pose, strip, of, detail=FINE, floor=-9.):
    """The cards of one tooth, from low to high, without those that no one can see or that lie below `floor`."""
    import math
    around, rows, sides, steps = detail
    faces = []      # (corners, their places, a point behind the face)

    def crown(points):
        faces.append(([_posed(math, _crown(math, math.radians(a), p), pose) for a, p in points],
                      [(_strip(strip, of, a / 360), SKIN[1] + (1 - SKIN[1]) * p) for a, p in points],
                      _posed(math, (0, .35, 0), pose)))
    ends = [*around, 360]
    for p0, p1 in zip(rows, rows[1:-1]):
        for a0, a1 in zip(ends, ends[1:]):
            crown([(a0, p0), (a1, p0), (a0, p1), (a1, p1)])
    for a0, a1, a2 in zip(ends[::2], ends[1::2], ends[2::2]):       # the middle of the top is a fan of folded cards
        crown([(a1, 1), (a0, rows[-2]), (a2, rows[-2]), (a1, rows[-2])])
    for i in range(1, len(around) // 2):                            # and it is closed underneath
        crown([(around[i - 1], 0), (around[i], 0), (ends[-i - 1], 0), (ends[-i - 2], 0)])
    for k in range(3):
        for t0, t1 in zip(steps, steps[1:]):
            middle = [sum(c) / 2 for c in zip(*(_root(math, k, a, (t0 + t1) / 2) for a in (0, math.pi)))]
            for i in range(sides):
                points = [((i + d) / max(sides, 2), t) for t in (t0, t1) for d in (0, 1)]
                faces.append(([_posed(math, _root(math, k, 2 * math.pi * a, t), pose) for a, t in points],
                              [(_strip(strip, of, (k + .03 + .94 * a) / 3), SKIN[0] * (1 - t)) for a, t in points],
                              _posed(math, middle, pose) if sides > 1 else None))
    seen = []
    for corners, places, behind in faces:
        a, b, c, d = corners
        high = sum(q[1] for q in corners) / 4
        if behind:
            u, w = [d[i] - a[i] for i in range(3)], [c[i] - b[i] for i in range(3)]
            out = [w[i - 2] * u[i - 1] - w[i - 1] * u[i - 2] for i in range(3)]
            side = sum(o * (sum(q[i] for q in corners) / 4 - behind[i]) for i, o in enumerate(out))
            if math.copysign(out[1], out[1] * side) < STEEP * math.hypot(out[0], out[2]):
                continue
        if high > floor:
            seen.append((high, _quad(corners, places)))
    return [card for _, card in sorted(seen, key=lambda f: f[0])]


def _skin(np, s, v, pose):
    """What a tooth's picture is made of, with s across its strip: (light on it, groove or crack, gum line, root)."""
    root = v < (SKIN[0] + SKIN[1]) / 2
    k, a, e = np.clip((s * 3).astype(int), 0, 2), 2 * np.pi * s, .01
    p = np.clip((v - SKIN[1]) / (1 - SKIN[1]), 0, .995)
    t, b = np.clip(1 - v / SKIN[0], 0, .99), 2 * np.pi * (s * 3 % 1)

    def light(at, a, t, middle):
        here, along, up = (np.stack(at(*q)) for q in ((a, t), (a + e, t), (a, t + e)))
        n = np.cross(along - here, up - here, axis=0)
        n = n * np.sign((n * (here - middle)).sum(0) + 1e-9)
        n = np.stack(_posed(np, n, ((0, 0, 0), 1., *pose[2:])))
        n = n / np.maximum(np.sqrt((n * n).sum(0)), 1e-6)
        return np.clip(.26 + .80 * (.30 * n[0] + .84 * n[1] + .45 * n[2]) + .12 * n[1], .06, 1), here
    crown, (x, y, z) = light(lambda a, t: _crown(np, a, t), a, p, np.array([0, .35, 0])[:, None, None])
    legs = [light(lambda a, t: _root(np, i, a, t), b, t, np.stack(_root(np, i, b, t) + 0 * np.stack(_root(np, i, b + np.pi, t)))
                  * .5 + .5 * np.stack(_root(np, i, b + np.pi, t)))[0] for i in range(3)]
    lit = np.where(root, np.select([k == 0, k == 1], legs[:2], legs[2]), crown)
    # The cross between the cusps, bent, with side branches, and the furrows it runs into on the flanks.
    wave = .05 * np.sin(7 * x + 1) + .04 * np.sin(9 * z)
    cross = np.minimum(np.abs(x + .03 + wave * (p > .5)), np.abs(z + wave * (p > .5)))
    groove = np.exp(-(cross / .055) ** 2) * np.clip((p - .30) / .3, 0, 1)
    web = noise(np, s, v, (5, 6), 2, 33)
    crack = np.exp(-((web - .5) / .035) ** 2) * np.clip((noise(np, s, v, (3, 3), 2, 7) - .42) / .1, 0, 1)
    gum = np.where(root, np.exp(-(t / .24) ** 2), np.exp(-(p / .20) ** 2))
    return lit, groove * ~root, crack, gum, root, t


def _bone(np, s, v, pose):
    """Stained ivory: brown in the grooves and at the gum line, yellower down the roots."""
    lit, groove, crack, gum, root, t = _skin(np, s, v, pose)
    stain = noise(np, s, v, (4, 5), 3, 5)
    tone = lit * (1.05 - .72 * groove - .85 * gum - .12 * root * (1 + t) - .22 * crack) + .26 * (stain - .55)
    return .80 + .19 * np.clip(tone, 0, 1)


def _coal(np, s, v, pose):
    """The same molar on fire inside: a dark crown, light in its grooves, cracks and gum line, roots that glow."""
    lit, groove, crack, gum, root, t = _skin(np, s, v, pose)
    hot = np.maximum.reduce([groove ** .45, .9 * crack ** .6, np.where(root, .8, 1) * gum ** .8, root * (.70 - .30 * t)])
    return np.clip(.825 + .075 * lit + .155 * hot * (.8 + .2 * lit), .81, 1)


# A mine lies in two pictures, each with strips that have ticks of their own. The harmless one: the crooked
# tooth and its ash crater. The live one: the tooth coming up, standing, and the roots and the ring, two strips wide.
HOT = LIVE - 1              # a tick early, so it never bites while ivory
EDGE = BLAST * 2            # HD units
LYING = (0, .62, .1), .92, 97, 35, 25
RISING, RISEN = ((0, .5, 0), 1., -7, 0, 40), ((0, 1.6, 0), 1., 24, 0, 40)


def _roots(np, r, v):
    """(ring, roots, glow beside them, how torn) on the ground, r from the middle to a little past EDGE, v around."""
    a = v * 2 * np.pi
    near, core = np.zeros(r.shape), np.zeros(r.shape)
    # Three thick ones under the tooth's own roots, and thin ones that start further out.
    for way, start, end, wide in ((.35, .01, .99, .17), (2.5, .01, .99, .17), (4.45, .01, .99, .17), (.95, .42, .93, .09),
                                  (1.65, .5, .97, .08), (3.1, .46, .97, .09), (3.75, .52, .93, .08), (5.1, .44, .95, .09),
                                  (5.8, .5, .97, .08)):
        bend = .16 * np.sin(r * 5.5 + way * 3) + .07 * np.sin(r * 14.8 + way * 6)
        off = np.abs((a - way - bend + np.pi) % (2 * np.pi) - np.pi) * r * EDGE
        here = np.clip((r - start) / .03, 0, 1) * np.clip((end - r) / .03, 0, 1)
        half = wide * (1.25 - .75 * (r - start) / (end - start))
        core = np.maximum(core, np.clip((half - off) / .08 + .5, 0, 1) * here)
        near = np.maximum(near, np.exp(-(off / (half * 2.6)) ** 2) * here)
    # The ring's outer edge is the reach of the blast. Inwards it is torn, thick here and thin there.
    torn = noise(np, v, v * 0, (9, 1), 4, 8)
    ring = np.clip((r - .925 + .11 * torn ** 1.5) / .014 + .5, 0, 1) * np.clip((.985 - r) / .008 + .5, 0, 1)
    return ring, core, near, torn


def _bed(np, u, v):
    s = _along(np, u, 2)
    # The crater: a dark bowl, a pale lip, and spokes of thrown ash that thin out.
    x, z = s * 2 - 1, v * 2 - 1
    r, a = np.hypot(x, z * .92 + .06), (np.arctan2(x, z) / (2 * np.pi)) % 1
    rough, ray = noise(np, s, v, (5, 5), 4, 11), noise(np, a, a * 0, (11, 1), 2, 4)
    lip = np.exp(-((r - .52 - .22 * (rough - .5)) / .10) ** 2)
    ash = np.clip(.44 + .17 * lip + .16 * (rough - .5) - .10 * np.clip((.46 - r) / .12, 0, 1), .34, .58)
    out = np.clip((.56 + .42 * ray - r) / .2, 0, 1) * np.clip((.97 - r) / .1, 0, 1)
    return np.where(u < .5, _bone(np, s, v, LYING), ash), np.where(u < .5, 1., out)


def _live(np, u, v):
    s, r = _along(np, u, 4), np.clip(u * 2 - 1, 0, 1)
    ring, core, near, torn = _roots(np, r, v)
    faint = np.clip((noise(np, v, v * 0, (13, 1), 2, 19) - .22) / .08, 0, 1)      # where the ring has nearly gone out
    hot = np.where(ring > .5, .89 + .085 * faint * (.7 + .3 * torn), np.where(core > .5, .985 - .03 * r, .80 + .09 * near))
    # Char lies between the roots, so that they show on lava too.
    glow = np.maximum.reduce([ring * (.7 + .3 * faint), core, .75 * near, .5 * np.clip((r - .2) / .3, 0, 1) * (r < .97)])
    tooth = np.where(u < .25, _coal(np, s, v, RISING), _coal(np, s, v, RISEN))
    return np.where(u < .5, tooth, hot), np.where(u < .5, 1., glow)


def _wakes(np, tick, u):
    r = np.clip(u * 2 - 1, 0, 1)
    beat = lambda late: .98 + .02 * np.cos(2 * np.pi * (tick - HOT) / 25 - late)
    up, rise = HOT - .2, HOT + 1.4
    split = np.clip((tick - (HOT - 3.2) - 2.7 * r) / .4, 0, 1)      # outwards, all of it by HOT
    split = np.where(r < .66, tick >= up, split)                    # but never over the ivory tooth
    return np.select([u < .25, u < .5], [(tick >= up) & (tick < rise), (tick >= rise) * beat(0)], split * beat(1.3 * r))


def _round(radius, u, sectors, y=0., inner=0.):
    """disc() with its distance laid over the places `u` of the picture."""
    return [(c, tuple((u[0] + p * (u[1] - u[0]), q) for p, q in places)) for c, places in disc(radius, y, sectors, inner)]


# Teeth in the air. A tumble is a flip book: each turn of the tooth has a strip of its own, lit on its ticks.
def _book(turns, hold):
    return lambda np, tick, u: np.clip((u * turns).astype(int), 0, turns - 1) == (tick / hold).astype(int) % turns


def _steady(np, tick, u):
    return 1. + 0 * tick


def _pages(skin, poses):
    """Paints a tooth in every strip, each lit for its own pose."""
    def paint(np, u, v):
        n, s = np.clip((u * len(poses)).astype(int), 0, len(poses) - 1), _along(np, u, len(poses))
        return np.select([n == i for i in range(len(poses))], [skin(np, s, v, pose) for pose in poses]), np.ones(u.shape)
    return paint


# Where the five fly (across, up, along), their size, first lean and way.
FLOCK = (((0, .3, 1.5), .60, 0, 20), ((-1.4, -.2, .5), .50, 75, 140), ((1.3, .5, .2), .56, 130, 250),
         ((-.5, .9, -1.1), .48, 200, 80), ((.75, -.5, -1.6), .57, 290, 330))


def _flock(poses=3):
    """The cards of two pictures, and the poses of the first tooth, which light them all. A sheet has room for two
    teeth and a half, so the third tooth is in both: the lower half of it in the one that is drawn first."""
    turns = [[(at, size, first + 360 / poses * k, 50 * k, way) for k in range(poses)] for at, size, first, way in FLOCK]
    teeth = [[_molar(pose, k, poses, ROUGH) for k, pose in enumerate(tooth)] for tooth in turns]
    halves = [[c for pose in teeth[2] for c in pose[part]] for part in (slice(6), slice(6, None))]
    ahead, behind = ([c for tooth in some for pose in tooth for c in pose] for some in (teeth[:2], teeth[3:]))
    return (*ahead, *halves[0]), (*halves[1], *behind), turns[0]


LEAD, REST, TURNS = _flock()
GOB = [((0, 0, 0), .78, 90 * k + 20, 47 * k, 25) for k in range(4)]
# A tooth that skids: four poses, each closer to the way it comes to rest. Height, lean, spin.
SKIPS = [((0, y, 0), .95, lean, spin, 25) for y, lean, spin in ((1.3, 60, 0), (1.9, 195, 20), (1.1, 325, 35), (.6, 457, 35))]
SKIP = SKID_TICKS / len(SKIPS)


def _skips(np, tick, u):
    return np.clip((u * 4).astype(int), 0, 3) == np.clip(tick / SKIP, 0, 3).astype(int)


# Ember spittle: strings and drops, hot at the tooth, that cool as they stretch out behind it.
DROOL = ((0, '1A0502'), (.3, '5E1202'), (.55, 'D93E05'), (.8, 'FF8A1E'), (1, 'FFE09A'))


def _drool(np, u, v):
    x = np.abs(u * 2 - 1)
    strings = noise(np, u, v, (7, 1), 2, 41)
    drops = np.clip((noise(np, u, v, (7, 5), 2, 13) - .52) / .08, 0, 1)
    body = np.clip((.40 + .6 * (1 - v) - x) / .3, 0, 1) * np.clip((1 - v) / .12, 0, 1) * np.clip(v / .25, 0, 1)
    return .25 + .75 * strings, body * np.clip(np.maximum(v ** 2 * 1.5, drops), 0, 1)


ASH = ((0, '1A1513'), (.3, '3A332E'), (.6, '857A70'), (1, 'C4B8AA'))


def _streak(np, u, v):
    """Ash torn off backwards: v runs from the tail to the tooth. The brightness tiles, so it can flow."""
    x = np.abs(u * 2 - 1)
    wisp = noise(np, u, v, (5, 2), 3, 21)
    body = np.clip((.35 + .65 * (1 - v) ** .7 - x) / .5, 0, 1)      # it widens and thins as it falls behind
    return wisp, .9 * body * np.clip(v / .7, 0, 1) * np.clip((1 - v) / .2, 0, 1) * (.3 + .7 * noise(np, u, v, (4, 3), 3, 31))


def _tail(at, long, wide):
    """A streak behind `at`: one card lies, one stands along the flight."""
    x, y, z = at
    return (flat((x - wide, x + wide), (z - long, z), y),
            _quad([(x, y + s * wide * .8, z + b) for b in (-long, 0) for s in (-1, 1)], [(s, v) for v in (0, 1) for s in (0, 1)]))


# The blast is a jaw. Hooked fangs of fire and of bone break out around the hole, stand, and snap shut over it.
# Then they come apart: cracked stumps with ember edges, and last splinters and flakes that drop.
# The curve and the taper of a fang are painted. Its cards are folded along the ridge, and bent where it shuts.
BITE = 0, 1, 2.6, 6, 8.4, 12        # ticks: out, up, shut, cracked, splinters, gone
FANGS = 9
JAW = ((0, '0E0B0A'), (.78, '0E0B0A'), (.83, '6B6159'), (.84, '2E1B0C'), (.87, '8C6C42'), (.90, 'E2CFA2'), (.915, 'FFF6DE'),
       (.925, '3A0A03'), (.945, 'A82A04'), (.965, 'F25A08'), (.985, 'FF9A2A'), (1, 'FFE9A8'))


def _fangs():
    from math import cos, pi, radians, sin
    out = []
    for phase, (tall, low, high) in enumerate(((1.7, -8, 0), (4.3, -5, 0), (3.9, 2, 84), (3.3, 30, 0), (2.4, 24, 0))):
        for k in range(FANGS):
            way = 2 * pi * (k + .38 * sin(k * 5.1)) / FANGS
            size = 1 + .30 * sin(k * 2.7 + 1)
            half, foot = .74 + .16 * sin(k * 1.9), 2.3 + .12 * sin(k * 4.4)
            a, b, tilt = radians(low + 9 * sin(k * 3.3)), radians(high + 17 * sin(k * 3.3)), .16 * sin(k * 7.7)

            def put(side, away, y):
                far, side = foot + away, side + tilt * y
                return far * sin(way) + side * cos(way), y, far * cos(way) - side * sin(way)

            def at(x, v):
                return _strip(phase, 5, (k % 2 + .04 + .92 * (x + 1) / 2) / 2), v
            tall_, bent = tall * size, phase == 2
            joint = tall_ * (.5 if bent else 1)
            bend = -joint * sin(a), joint * cos(a)
            if phase in (0, 4):         # one card each: a tip, or a shower of splinters
                wide = half * (1 if phase == 0 else 1.5)
                out.append(_quad([put(x * wide, *(bend if v else (.3, -.05))) for v in (0, 1) for x in (-1, 1)],
                                 [at(x, v) for v in (0, 1) for x in (-1, 1)]))
                continue
            for x in (-1, 1):
                ridge = bend[0] + .30 * cos(a), bend[1] + .30 * sin(a)
                out.append(_quad((put(x * half, 0, -.05), put(0, .5, -.05), put(x * half, *bend), put(0, *ridge)),
                                 [at(x, 0), at(0, 0), at(x, .5 if bent else 1), at(0, .5 if bent else 1)]))
                if bent:
                    tip = bend[0] - joint * sin(b), bend[1] + joint * cos(b)
                    out.append(_quad((put(x * half, *bend), put(0, *ridge), put(x * half, *tip), put(0, tip[0], tip[1] + .1)),
                                     [at(x, .5), at(0, .5), at(x, 1), at(0, 1)]))
    return tuple(out)


def _jaw(np, u, v):
    phase, s = np.clip((u * 5).astype(int), 0, 4), _along(np, u, 5)
    fire, x = s < .5, (np.clip((s * 2 % 1 - .04) / .92, 0, 1) * 2 - 1) * np.where(s < .5, 1, -1)
    grain, fine = noise(np, u, v, (40, 6), 3, 9), noise(np, u, v, (60, 14), 2, 15)
    # The outline: a full foot, a long taper, and a tip that swings to one side.
    spine = .62 * v ** 2.2 - .10 * np.sin(3.1 * v)
    half = .80 * np.clip(1 - v, 0, 1) ** np.where(phase == 2, .95, .72) * (1 + .10 * np.sin(5 * v)) + .015
    shape = np.clip((half - np.abs(x - spine)) / .07 + .5, 0, 1) * (v < .97) * np.clip((v - .02 - .16 * grain * np.abs(x)) / .03, 0, 1)
    across = np.clip((x - spine) / half, -1, 1)
    # Lit on one side of the ridge, shaded on the other, with a thin bright ridge between.
    lit = np.where(across < .08, .80 + .25 * across, .30 - .16 * across) + .3 * np.exp(-((across - .05) / .10) ** 2) + .5 * (grain - .5)
    root = np.clip((.30 - v + .25 * (grain - .5)) / .16, 0, 1)      # both kinds are hot where they left the ground
    flame = .935 + .06 * np.clip(lit, 0, 1) + .012 * v
    bone = np.where(root > .3, .925 + .065 * root * (.5 + .5 * np.clip(lit, 0, 1)), .845 + .07 * np.clip(lit * 1.05, 0, 1))
    value = np.where(fire, flame, bone)
    # Cracked: the same fang, eaten away from the tip, charred, with an ember edge along every hole.
    left = fine * .8 + grain * .7 + .42 - 1.0 * v - .15 * np.abs(across)
    seam = (np.abs(grain - .5) < .02) | (np.abs(left - .5) < .05)
    char = np.where(seam, .955 + .03 * fine, .78 + .045 * np.clip(lit + fine - .5, 0, 1))
    value, cover = np.where(phase == 3, char, value), np.where(phase == 3, shape * np.clip((left - .46) / .04, 0, 1), shape)
    # Splinters and flakes: slivers that lean every way, dense below and thin above.
    chips = np.zeros(u.shape)
    rng = np.random.default_rng(12)
    for cx, cy, turn, long, wide in zip(rng.uniform(-.7, .7, 9), rng.beta(1.3, 1.9, 9) * .85, rng.uniform(-1.3, 1.3, 9),
                                        rng.uniform(.18, .42, 9), rng.uniform(.07, .15, 9)):
        dx, dy = x - cx, (v - cy) * 1.9
        p, q = dx * np.sin(turn) + dy * np.cos(turn), dx * np.cos(turn) - dy * np.sin(turn)
        chips = np.maximum(chips, np.clip((wide * np.clip(1 - np.abs(p) / long, 0, 1) - np.abs(q)) / .03 + .4, 0, 1) * (np.abs(p) < long))
    chip = np.where(fine > .62, .955, np.where(fire, .80 + .03 * grain, .86 + .05 * grain))
    return np.where(phase == 4, chip, value), np.where(phase == 4, chips, cover)


def _bites(np, tick, u):
    n = np.clip((u * 5).astype(int), 0, 4)
    return (tick >= np.array(BITE[:5])[n]) & (tick < np.array(BITE[1:])[n])


SCORCH = ((0, '040303'), (.22, '0C0908'), (.4, '241A16'), (.5, '4A0F03'), (.68, 'B83205'), (.85, 'FF7C14'), (1, 'FFE09A'))


def _scorch(np, u, v):
    _, core, near, _ = _roots(np, u, v)
    rough = noise(np, u, v, (6, 9), 4, 17)
    hole = np.exp(-(u / .34) ** 2)
    value = np.clip(np.maximum.reduce([.95 * core, .5 * near, .9 * hole, .16 + .3 * rough * (u > .3)]), 0, 1)
    return value, np.clip((.80 + .30 * (rough - .5) - u) / .16, 0, 1) * np.clip(.55 + .6 * rough, 0, .95)


def _cools(np, tick, u):
    """From the rim to the middle, fast at first."""
    return .2 + .8 * np.exp(-np.clip(tick - 2, 0, None) / (5 + 9 * (1 - u)))


# The game's own fire, bone and dust. The blast of the stock catapult spike has our embers, and its light is black:
# a real light belongs to the cast, not to every tooth.
FIRE = '5E1202 D93E05 FF7C14 FFDA84'
DUST = 'character/hit_react/vfx_attacksuccess_point_dust'
DARK = 'data/hd/vfx/textures/noise/T_FX_cloudnoise_dark.texture'
FRAGMENT = 'data/hd/vfx/meshes/FX_Mesh_boneFrag02.model'
ART = {
    'bed': Picture(reach=1, paint=_bed, when=lambda np, tick, u: np.where(u < .5, tick < HOT - .2, True), ramp=IVORY, lasts=100,
                   solid=False, pixels=(256, 128), columns=8,
                   cards=(flat((-2.6, 2.6), (-2.6, 2.6), u=(_strip(1, 2, 0), _strip(1, 2, 1))), *_molar(LYING, 0, 2))),
    'live': Picture(reach=1, paint=_live, when=_wakes, ramp=EMBER, lasts=100, solid=False, columns=32,
                    cards=(*_round(EDGE / .985, (.504, .996), 28, .04, .06),
                           *_molar(RISING, 0, 4, LUMP, floor=.35), *_molar(RISEN, 1, 4, MIDDLE))),
    **{name: Picture(reach=1, paint=_pages(_bone, TURNS), when=_book(3, 2.5), ramp=IVORY, lasts=60, solid=False,
                     cards=cards, pixels=(128, 128), columns=32) for name, cards in (('lead', LEAD), ('flock', REST))},
    'gob': Picture(reach=1, paint=_pages(_coal, GOB), when=_book(4, 2.5), ramp=EMBER, lasts=48, solid=False,
                   pixels=(128, 128), columns=32, cards=tuple(c for k, pose in enumerate(GOB) for c in _molar(pose, k, 4, COARSE))),
    'trails': Picture(reach=1, paint=_streak, when=_steady, ramp=ASH, lasts=60, fade=4,
                      cards=tuple(c for at, size, *_ in FLOCK for c in _tail(at, 5.5 * size, 1.1 * size)),
                      flow=(0, -1.6), pixels=(128, 128), columns=8),
    'skip': Picture(reach=1, paint=_pages(_bone, SKIPS), when=_skips, ramp=IVORY, lasts=SKID_TICKS + 6, solid=False,
                    pixels=(256, 128), columns=32, cards=tuple(c for k, pose in enumerate(SKIPS) for c in _molar(pose, k, 4, COARSE))),
    'wake': Picture(reach=1, paint=_streak, when=_steady, ramp=ASH, lasts=26, fade=3, out=12,
                    cards=_tail((0, .2, .5), 5., 1.2), flow=(0, -.8), pixels=(128, 128), columns=8),
    'jaw': Picture(reach=1, paint=_jaw, when=_bites, ramp=JAW, lasts=BITE[-1], out=3, solid=False, cards=_fangs(),
                   pixels=(512, 128), columns=32),
    'scorch': Picture(reach=1, paint=_scorch, when=_cools, ramp=SCORCH, lasts=55, out=22, cards=disc(EDGE / .985, .08, 32),
                      pixels=(64, 256), columns=16),
    'drool': Picture(reach=1, paint=_drool, when=_steady, ramp=DROOL, lasts=48, fade=3,
                     cards=_tail((0, 0, .5), 5.2, .9), flow=(0, -1.5), pixels=(128, 128), columns=8),

    'flash': Stock('missiles/expansion_fire_spike_explode/vfx_expansion_fire_spike_explode',
                   colors={'T_FX_flame_gradient_07': FIRE, 'T_FX_flame_gradient_09': FIRE},
                   edits=({'op': 'const', 'layer': 'light', 'from': [1, .5389, .203, 1], 'to': [0, 0, 0, 1]},)),
    # Bone splinters, and the dust they come in turned to black smoke.
    'splinters': Stock('character/enemy/bonewall/vfx_bonewall_gethit', paths={'T_FX_Noise_01': DARK}),
    # The burning head of the stock Oblivion Knight's skull. A crumb of bone takes the skull's place inside our tooth.
    'blaze': Stock('missiles/skull_fire/vfx_skull_fire', colors={'T_FX_flame_gradient_07': FIRE},
                   paths={'undeadmissile_02': FRAGMENT}),

    'spit': Layers((('blaze', (0, 4.5, 0)), ('drool', (0, 4.5, 0)), ('gob', (0, 4.5, 0))), flies=True, release=.5),
    'spat': Layers((('flash', (0, 3.2, 0), True, .5), ('splinters', (0, 3.2, 0), True))),
    'handful': Layers((('trails', (0, 1, 0)), ('lead', (0, 1, 0)), ('flock', (0, 1, 0))), flies=True, release=1.),
    'thud': Layers(((DUST, (0, .3, 0), True, 1.3),)),
    'skid': Layers((('wake', (0, 0, 0), True), ('skip', (0, 0, 0))), flies=True),
    'tooth': Layers((('bed', (0, .2, 0)), ('live', (0, .2, 0)), (DUST, (0, .3, 0), True, .6))),
    'burst': Layers((('scorch', (0, .15, 0), True), ('jaw', (0, .15, 0), True), ('flash', (0, .5, 0), True),
                     ('splinters', (0, 1., 0), True, 1.8))),

    'maw': Glow(size=(1.5, 1.5), grows=4, color='FF7C14'), 'clutch': Glow(size=(1.7, 1.7), grows=6, color='FF7C14'),
    'heave': Lamp(color='FF7C14', reach=9, lasts=9, peak=.25),
}
SOUNDS = {'attack1': {SPIT: 'regurgitator_spit'}, 'signature': {4: 'bonefetish_raise', THROW: 'impact_blade_swing_4'}}


def build(kit):
    blank = {f'{end}ELev{n}': '' for end in ('Min', 'Max') for n in range(1, 6)}
    own = {**blank, 'EType': '', 'EMin': '', 'EMax': ''}
    kit.missile('undeadmissile2', 'spit', {
        **own, 'Skill': '@cinder_tooth', 'Vel': 12, 'MaxVel': 12, 'Range': 36, 'ExplosionMissile': '@spat'}, unit='rmob_toothsower_spit')
    kit.missile('catapult spike ball', 'handful', {
        'Vel': 12, 'MaxVel': 12, 'HitSound': 'bonefetish_hit_1',
        'pSrvHitFunc': 5, 'sHitPar1': STEP, 'HitSubMissile1': '@skid',
        'pCltHitFunc': 4, 'cHitPar1': STEP, 'CltHitSubMissile1': '@skid', 'CltHitSubMissile2': '',
        'ExplosionMissile': '@thud'},
        unit='rmob_toothsower_handful')
    kit.missile('catapult spike in air', 'skid', {
        'Vel': SKID, 'MaxVel': SKID, 'Range': SKID_TICKS, 'Explosion': '',
        'HitSubMissile1': '@tooth', 'CltHitSubMissile1': '@tooth'}, unit='rmob_toothsower_skid')
    # AlwaysExplode is off, so a tooth nobody touched just goes out. NextDelay keeps two teeth of one
    # throw apart. It counts per throw and target: teeth of two throwers can still hit a hero together.
    kit.missile('catapult spike on ground', 'tooth', {
        **own, 'Skill': '@sow_teeth', 'Activate': LIVE, 'Range': LIFE, 'AlwaysExplode': '', 'NextHit': 1, 'NextDelay': 25,
        'ExplosionMissile': '@burst'}, unit='rmob_toothsower_tooth')
    kit.missile('catapult spike explosion', 'burst', {}, unit='rmob_toothsower_burst')
    for name in ('spat', 'thud'):       # the spit's hit and the handful's landing. They only draw
        kit.missile('catapult spike explosion', name, {'CollideType': 0, 'HitSound': ''}, unit=f'rmob_toothsower_{name}')
    levels = {f'{e}Lev{n}': '' for e in ('EMin', 'EMax') for n in range(1, 6)}
    for name, missile, damage in (('cinder_tooth', '@spit', (60, 90)), ('sow_teeth', '@handful', (70, 100))):
        kit.skill('DoomKnightMissile', name, {
            'srvmissilea': missile, 'cltmissilea': missile, 'lob': 1 if name == 'sow_teeth' else '',
            'EType': 'fire', 'EMin': damage[0], 'EMax': damage[1], 'HitShift': 8, **levels})


def effects(burst):
    embers = 'character/enemy/firegolem/vfx_fire_golem_lshoulder_fire'
    return {
        # His head goes back and the furnace in it is stoked. Then it all comes out.
        'attack1': [burst(REARED, 'rmob/toothsower_maw', 'jaw', until=SPIT + 1),
                    burst(REARED + 1, embers, 'jaw', until=SPIT + 1),
                    burst(SPIT, 'character/enemy/hydra1/vfx_hydra1_muzzleflash', 'jaw', until=LINK.clips['attack1'])],
        # Fire licks out of the sack while he digs, the fist comes up full of teeth, and ash flies where it opens.
        'signature': [burst(2, embers, 'ember', until=10),
                      burst(10, 'rmob/toothsower_clutch', 'handR', until=THROW),
                      burst(10, 'rmob/toothsower_flock', 'handR', until=THROW),
                      burst(THROW, 'rmob/toothsower_heave', 'handR', outlives=True),
                      burst(THROW, DUST, 'handR')]}
