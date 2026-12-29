"""Shroudray: a tomb ray of burial linen. Its tail lash throws a front of blades that pass overhead
at first and drop to the knee behind a line in the sand. Step in close, or get out of the way."""
import math

from mobs import Brain, Link, Sequence
from mobs._art import Glow, Lamp, Layers, Picture, Stock, _quad, noise

NAME = 'Shroudray'
THEME = 'desert'
BASE = 'clawviper5'
ROLE = 'line'
PACK = (2, 3)
RESIST = dict(Dm=40, Ma=40, Fi=0, Li=25, Co=50, Po=60)
SPEED = (9, 10)
# The viper's cold bite does not suit linen.
STATS = {'El1Pct': 0, 'El1MinD': 0, 'El1MaxD': 0, 'El1Dur': 0, 'coldeffect': 0}
CELLS = {'MonSound': 'wraith', 'UMonSound': 'wraith', 'El1Mode': '', 'El1Type': ''}
BODY = {'light-r': 217, 'light-g': 138, 'light-b': 43}

LINK = Link.read('shroudray', body='batdemon1')

STING, LASH = LINK.contacts['attack1'], LINK.contacts['signature']
SEQUENCES = {'attack1': Sequence({STING: 2}), 'signature': Sequence({LASH: 2})}
# Only the barb starts at the needle. A blade must fly over its own ground shadow from the start.
RELEASES = {'attack1': 'barb'}

# The blades. They are harmless for DROP ticks, and the picture falls to the knee on that tick.
VEL, RANGE, DROP = 14, 34, 9
STEP = 3 * VEL / 64                         # subtiles a tick
BODIES = 1.5                                # a blade hits a hero whose middle is this near
SAFE = round(DROP * STEP - BODIES, 1)       # 4.4 subtiles: nobody whose middle is inside can be hit
SEEN, SUNK = 7, 30                          # the jar comes into view, and the body has sunk again

BRAINS = {
    # Walks up to aip5. From there aip2 is the chance to act and aip3 the wait if not. Of the acts aip6 is the
    # share of slot 2, aip7 of slot 3, and the rest slot 1. Beyond aip8 it still drifts closer, chance aip1.
    # aip4 0: it never runs away, or stepping in close would not work.
    'CorruptArcher': Brain(aidel=13, aips={1: 25, 2: 45, 3: 12, 4: 0, 5: 21, 6: 45, 7: 0, 8: 16},
                           slots={1: ('@sting', 'attack1'), 2: ('@winding_lash', 'signature'),
                                  3: ('@sting', 'attack1')}),
}
AI = 'CorruptArcher'

RESIN = 'D98A2B'
JAR = tuple(v * LINK.scale for v in (0, -.75, .75))

# ---------------------------------------------------------------------------
# The pictures. Units here are HD units, 2 to a subtile. Each picture is cut into strips along u, because
# only u can change with time. A strip that is dark is also clear, so brightness is opacity as well as colour.
# ---------------------------------------------------------------------------

FAST = 2 * STEP                             # units a tick
EDGE = 2 * SAFE                             # the danger starts here, seen from the ray's middle


def _on(np, x, soft=.02):
    """0 below nought and 1 above it, with a soft step."""
    return np.clip(x / soft + .5, 0, 1)


def _band(foot, top, u, v=(0, 1)):
    """Cards between two lines of points. u runs from the foot to the top, v along the lines."""
    n = len(foot) - 1
    along = [v[0] + (v[1] - v[0]) * i / n for i in range(n + 1)]
    return [_quad((foot[i], top[i], foot[i + 1], top[i + 1]),
                  ((u[0], along[i]), (u[1], along[i]), (u[0], along[i + 1]), (u[1], along[i + 1]))) for i in range(n)]


def _around(radius, y, first, last, n):
    return [(radius * math.sin(a), y, radius * math.cos(a)) for a in (math.radians(first + (last - first) * i / n) for i in range(n + 1))]


# The blade: torn wrappings, high and pale at first. Once down, the three of a lash join into one breaking wave of
# linen and sand, so each is as wide as its reach (BODIES) and frays out at both ends. It is a flip book: a name, its
# share of the picture along u, and the ticks when it shows.
POSES = (*((f'sheet{i}', 24, [(t, t + 2) for t in range(1 + 2 * i, DROP - 2, 6)]) for i in range(3)),
         ('fall0', 24, [(DROP - 2, DROP - 1)]), ('fall1', 24, [(DROP - 1, DROP)]), ('high', 12, [(1, DROP)]),
         ('burst0', 28, [(DROP, DROP + 2)]), ('burst1', 28, [(DROP + 2, DROP + 6)]),
         ('low', 12, [(DROP, 99)]), ('dust', 16, [(DROP, 99)]), ('stream', 44, [(DROP + 1, 99)]),
         *((f'{part}{i}', size, [(t, t + 2) for t in range(DROP + 2 * i, RANGE + 9, 6)])
           for i in range(3) for part, size in (('wall', 64), ('lip', 20))))
WIDE = 512              # pixels along u
AT = {name: (sum(p[1] for p in POSES[:i]), size) for i, (name, size, _) in enumerate(POSES)}


def _strip(name):
    first, size = AT[name]
    return (first + 3) / WIDE, (first + size - 3) / WIDE


def _bow(shift, y, n=6, half=2.15, wave=0., phase=0., narrow=1.):
    """A line across the high blade, bowed ahead in the middle, `shift` units behind the edge there."""
    out = []
    for i in range(n + 1):
        w = 2 * i / n - 1
        out.append((half * w, y + wave * math.sin(4.2 * w + phase), 1.4 - 1.9 * w * w - shift * (1 - narrow * .8 * w * w)))
    return out


def _front(x):
    """How far ahead the foot of the low blade is at x: nearly straight, swept a little, and never the same twice."""
    return 1.35 - .035 * x * x + .16 * math.sin(1.7 * x + .6) * (1 - (x / 3.3) ** 2)


def _blade_cards():
    cards = []
    for i in range(3):      # high and level, while its tatters whip up, down and to the sides
        turn = 2.1 * i
        tail = [(x * .8 + .9 * math.sin(turn), y, z) for x, y, z in _bow(4.6, 7.8, 4, wave=1.1, phase=turn + 1.2, narrow=.6)]
        cards += _band(_bow(0, 7.1, 4, wave=.35, phase=turn), tail, _strip(f'sheet{i}'))
    cards += _band(_bow(0, 4.6, 4, 2.6, narrow=.6), _bow(3., 8.2, 4, 2.5, narrow=.5), _strip('fall0'))
    cards += _band(_bow(.2, 2., 4, 3., narrow=.6), _bow(1.6, 7.2, 4, 2.9, narrow=.4), _strip('fall1'))
    cards += _band(_bow(0, .22, 2), _bow(1.7, .22, 2), _strip('high'))
    # The burst stands still on the ground while the blade flies on.
    for i, (low, wide, tall, age) in enumerate(((.7, 2.7, 3.6, 1.), (1.5, 4.2, 3.2, 3.6))):
        foot, top = _around(low, .2, 0, 360, 6), _around(wide, tall, 0, 360, 6)
        back = age * FAST - .4
        cards += _band([(x, y, z - back) for x, y, z in foot], [(x, y, z - back) for x, y, z in top], _strip(f'burst{i}'))
    cards += _band([(x, .16, _front(x) + .75) for x in (-3.3, 0, 3.3)], [(x, .16, -1.9) for x in (-3.1, 0, 3.1)], _strip('low'))
    cards += _band([(x, .7, .2) for x in (-3., 0, 3.)], [(x * 1.1, 1.8, -5.2) for x in (-3., 0, 3.)], _strip('dust'))
    # Long streamers. The picture bends them, the two cards only rise and fall.
    for shift, y, end, long, v in ((-.3, 3.4, 1.7, 7.4, (0, .5)), (.5, 4.4, 3.3, 5.6, (.5, 1))):
        cards += _band([(x + shift, y + .3 * math.sin(2 * x), .9) for x in (-3., 0, 3.)], [(x * 1.1 + shift, end, -long) for x in (-3., 0, 3.)], _strip('stream'), v)
    # Six standing pieces, each with its own height and lean. They fall back, then curl over the edge.
    cuts = (-3.4, -2.35, -1.05, -.2, 1.2, 2.2, 3.4)
    tops = ((4.6, .8), (6., 1.6), (5., .3), (6.2, 1.3), (4.6, 1.7), (5.7, .6))
    for i in range(3):
        cards += _band([(x, .1, _front(x)) for x in (-3.3, -1.2, .9, 3.3)],
                       [(x, 1.15 + .25 * math.sin(3 * x + 2.1 * i), _front(x) - .95) for x in (-3.2, -1.1, 1., 3.2)], _strip(f'lip{i}'))
        first, last = _strip(f'wall{i}')
        for k, (a, b, (tall, lean)) in enumerate(zip(cuts, cuts[1:], tops)):
            whip = math.sin(2.1 * i + 1.9 * k)
            foot, side = _front((a + b) / 2) - .8, .8 * whip + .4 * math.sin(5 * k)
            rows = [(p, .3 + tall * (1 + .05 * whip) * (p * 1.12 - .12 * p * p), foot + (lean + .5 * whip) * p * p, side * p * p) for p in (0, .52, 1)]
            for (p, y, z, x), (p2, y2, z2, x2) in zip(rows, rows[1:]):
                cards.append(_quad(((a + x, y, z), (a + x2, y2, z2), (b + x, y, z), (b + x2, y2, z2)),
                                   [(first + (last - first) * h, .03 + .94 * (t + 3.4) / 6.8) for t in (a, b) for h in (p, p2)]))
    return tuple(cards)


def _ribbons(np, p, v, seed, solid):
    """Torn strips of linen that run along p. (cover, tone from -1 to 1, thread). Below `solid` they are one cloth."""
    rng = np.random.default_rng(seed)
    thread = noise(np, 0 * p, v, (1, 64), 2, seed + 1)                     # the weave: long threads, all along p
    wander = noise(np, np.clip(p, 0, 1) * .5, v, (3, 9), 2, seed + 2) - .5
    along = v + .06 * wander * p + .035 * np.sin(2 * np.pi * (1.7 * v + .2)) * p * p
    hem = np.zeros(p.shape)
    cover, tone, at = np.clip((solid - p) / .12 + .5, 0, 1), np.zeros(p.shape), .0
    while at < 1.:
        wide, gap, tall, own = .045 + .12 * rng.random() ** 1.4, rng.uniform(.01, .04), rng.choice((.5, .65, .78, .9)) + rng.uniform(-.06, .06), rng.uniform(-1, 1)
        q = (along - at) / wide
        inside = np.minimum(q, 1 - q) * wide - (.003 + .01 * p) * thread            # its sides fray into single threads
        tall = min(tall, 1.02 - 1.2 * wide)                                 # a broad one is torn off lower down
        end = tall * (1 - .22 * np.abs(q - rng.uniform(.2, .8))) - .4 * np.maximum(thread - .35, 0)
        here = np.clip(inside / .007 + .3, 0, 1) * np.clip((end - p) / .07 + .5, 0, 1)
        cover, tone = np.maximum(cover, here), np.where((q >= 0) & (q < 1), own, tone)
        hem = np.where((q >= 0) & (q < 1), np.clip(1 - inside / .016, 0, 1), hem)
        at += wide + gap
    return cover, tone - .8 * hem, thread


def _blade(np, u, v):
    """Brightness: below .3 dust, .36 to .5 shade, .56 to .82 linen from dark to pale, above .88 the edge."""
    value, cover = np.zeros(u.shape), np.zeros(u.shape)
    ends = np.clip((1 - np.abs(2 * v - 1)) * 9, 0, 1)
    for name, (first, size) in AT.items():
        here = (u * WIDE >= first) & (u * WIDE < first + size)
        p = np.clip((u * WIDE - first - 3) / (size - 6), 0, 1)              # from the edge or the foot to the back or top
        i = int(name[-1]) if name[-1].isdigit() else 0
        rough = noise(np, p * .5, v, (4, 30), 3, 20 + i)
        if name.startswith(('sheet', 'fall')):
            c, tone, thread = _ribbons(np, p, v, 5, .2)
            c, b = c * ends, .79 + .04 * tone + .05 * (thread - .5) - .02 * p
        elif name.startswith('wall'):
            c, tone, thread = _ribbons(np, p, v, 11, .12)
            c = c * _on(np, .2 + 1.1 * ends - p, .1)                    # it runs out into short torn ends
            b = .57 + .24 * np.clip(p * 2.2 - .1, 0, 1) ** .8 + (.04 * tone + .035 * (thread - .5)) * np.clip(p * 4, .2, 1)
        elif name.startswith('lip'):    # sand thrown forward: clods and gaps, bright only in short stretches
            clod = noise(np, 0 * u, v, (1, 17), 3, 70 + i)
            ragged = noise(np, p * .5, v, (3, 46), 3, 80 + i)
            hot = np.clip((noise(np, 0 * u, v, (1, 9), 2, 90 + i) - .42) * 5, 0, 1)
            start, stop = .34 * (1 - clod), .34 + .62 * clod
            c = _on(np, p - start + .25 * (ragged - .5), .12) * _on(np, stop + .5 * (ragged - .5) - p, .2) * np.clip(ends * 1.3, 0, 1)
            crest = np.clip(1 - np.abs(p - start - .14) / .2, 0, 1)
            b = np.where(crest * (.35 + hot) * (.6 + .8 * ragged) > .5, .9 + .1 * hot, .7 + .12 * ragged - .1 * p)
        elif name in ('high', 'low'):
            c = np.clip(np.minimum(p * 4, (1 - p) * 2), 0, 1) * np.clip((1 - np.abs(2 * v - 1)) * 3, 0, 1) * (.75 + .35 * rough)
            b = np.full(u.shape, .48)
        elif name == 'dust':
            c = np.clip(noise(np, p * .5, v, (3, 7), 3, 8) * 1.8 - .3, 0, 1) * (1 - p) ** .7 * np.clip(p * 6, 0, 1) * ends
            b = .24 + .1 * rough
        elif name == 'stream':
            thread = noise(np, 0 * u, v, (1, 60), 2, 60)
            c = np.zeros(u.shape)
            for at, wide, bend, long in ((.09, .024, .05, 1.), (.2, .011, -.03, .6), (.38, .017, .05, .85),
                                         (.6, .013, .06, .7), (.69, .028, -.04, 1.), (.9, .016, -.05, .8)):
                line = at + bend * p * p + .009 * np.sin(6 * p + 40 * at)
                c = np.maximum(c, _on(np, wide * (1 - .55 * p / long) - np.abs(v - line) - .006 * thread, .008) * _on(np, long - .25 * thread - p, .15) * np.clip(p * 6, 0, 1))
            b = .76 + .06 * thread - .05 * p
        else:                           # jets of sand
            jet = noise(np, 0 * u, v, (1, 21), 2, 30 + i)
            c = _on(np, 1.5 * jet - .28 - p, .35) * np.clip(p * (5, 3)[i], 0, 1) * (.85, .45)[i] * np.clip((1 - p) * 3, 0, 1)
            b = (.76, .7)[i] - .05 * p + .05 * (rough - .5)
        value, cover = np.where(here, b, value), np.where(here, c, cover)
    return value, cover


def _blade_time(np, tick, u):
    at, out = u * WIDE, 0.
    for name, _, spans in POSES:
        first, size = AT[name]
        here = (at >= first) & (at < first + size)
        p = (at - first) / size
        # Light and shade run up the linen, so it seems to whip between two poses as well.
        lit = 1. if name.startswith(('high', 'low', 'dust')) else 1 - .05 * (1 + np.sin(2 * np.pi * (1.3 * p - tick / 3.7)))
        for begin, end in spans:                        # a little early, never a tick late
            out = out + here * lit * (tick >= begin - .3) * (tick < end - .3)
    return out


# The furrow behind a blade. It starts where the blade came down, stays when the blade is gone, and settles.
TRENCH, SETTLED = (RANGE - DROP) * FAST, RANGE + 34


def _furrow(np, u, v):
    """Three claws of one lash dig three furrows each: dark scratches between low banks of fresh sand."""
    side = 2 * v - 1 + .1 * (noise(np, u, v, (4, 1), 2, 3) - .5)
    grain, long = noise(np, u, v, (22, 26), 2, 4), noise(np, u, v, (5, 22), 3, 5)
    dig = np.maximum.reduce([deep * np.exp(-((side - at) / wide) ** 2) for at, wide, deep in ((-.5, .13, .7), (.06, .2, 1.), (.55, .1, .6))])
    bank = np.maximum.reduce([h * np.exp(-((side - at) / .1) ** 2) for at, h in ((-.76, .7), (-.24, .6), (.36, .85), (.8, .6))])
    level = np.where(dig > bank * (.5 + long), .42, .6 + .4 * bank * grain)
    return level, np.clip(np.maximum(1.1 * dig, bank * (1.5 * long - .1) * (.5 + .7 * grain)), 0, 1) * _on(np, .96 - np.abs(side), .1) * np.clip(u * 9, 0, 1)


def _furrow_cards():
    """Two halves that meet in the middle. The seam is a little ahead, so the furrow starts with a point."""
    cards, z = [], [-TRENCH + i * TRENCH / 4 for i in range(5)]
    for side in (-1, 1):
        for a, b in zip(z, z[1:]):
            us = [1 + (t - 3.4 * k) / TRENCH for t in (a, b) for k in (0, 1)]
            cards.append(_quad([(x, .16, t) for t in (a, b) for x in (0, side * 1.7)], list(zip(us, (.5, .5 + side * .48) * 2))))
    return tuple(cards)


def _furrow_time(np, tick, u):
    behind = (1 - u) * TRENCH / FAST                    # ticks since the blade was here, while it flies
    age = behind + np.maximum(tick - RANGE, 0)
    return (behind < tick - DROP) * np.clip(1.1 - age / 52, 0, 1) ** .8


# The floor in front of the ray: sand that creeps in while it rears, and the scoured line where the danger starts.
FLOOR = 1                                               # its first tick
CREEP, LINE, SPRAY = (0., .46), (.46, .86), (.86, 1.)   # its strips of u
NEAR, FAR = 8.3, 13.9


def _floor_cards():
    cards = []
    for i in range(15):     # tongues of sand of different lengths, bent the way the tail swings
        turn, far, wide = 24 * i + 9 * math.sin(i * 5.1), 11.5 + 3.4 * math.sin(i * 2.3), 1.1 + .5 * math.sin(i * 3.7)
        near, bend = 3.2 + math.sin(i * 1.9), 48 + 14 * math.sin(i * 4.3)
        def at(p, side):
            r, a = far + (near - far) * p, math.radians(turn + bend * p * p)
            return r * math.sin(a) + side * wide * math.cos(a), 0., r * math.cos(a) - side * wide * math.sin(a)
        for a, b in ((0, .36), (.36, .7), (.7, 1)):
            cards.append(_quad((at(a, -1), at(b, -1), at(a, 1), at(b, 1)),
                               [((.02 + .08 * (i % 5) + .6 * p) * CREEP[1], (i % 5 + q) / 5) for q in (.06, .94) for p in (a, b)]))
    cards += _band(_around(NEAR, 0, -78, 78, 14), _around(FAR, 0, -78, 78, 14), (LINE[0] + .004, LINE[1] - .004))
    cards += _band(_around(EDGE + .1, 0, -62, 62, 12), _around(EDGE + 1.2, 2.3, -62, 62, 12), (SPRAY[0] + .01, .99), (.1, .9))
    return tuple(cards)


def _floor(np, u, v):
    """Brightness: up to .42 creeping sand, .48 to .6 dark, .68 to .78 quiet sand, 1 the line when it is live."""
    r = NEAR + (FAR - NEAR) * (u - LINE[0]) / (LINE[1] - LINE[0])
    turn = np.abs(2 * v - 1) * 78
    side = np.clip((77 - turn) / 24, 0, 1)
    # Wind-blown scratches that all start at the line, lean the way the tail swings and end at different lengths.
    lean = (v + .008 * np.maximum(r - EDGE, 0) * (1 + .5 * np.sin(9 * v))) % 1
    reach = .3 + 5.6 * noise(np, 0 * u, lean, (1, 54), 3, 11) ** 2.4
    hair = noise(np, u * .5, lean, (2, 120), 2, 12)
    out = np.clip((r - EDGE) / reach, 0, 1)
    crest = _on(np, r - EDGE, .05) * _on(np, EDGE + .2 + .45 * noise(np, 0 * u, v, (1, 17), 4, 13) - r, .1)
    lip = _on(np, r - EDGE + .24, .06) * _on(np, EDGE - r, .05)
    scratch = _on(np, r - EDGE, .05) * (1 - out) ** .8 * _on(np, hair - .36, .3)
    level = np.where(crest > .5, .92 + .08 * hair, np.where(r < EDGE, .56, np.where(hair > .56, .74, .54)))
    cover = np.maximum.reduce([crest, lip * .95, scratch * .85]) * side
    p = (u / CREEP[1] - .02 - .08 * (v * 5).astype(int)) / .6           # along each tongue
    creep = np.clip(1.1 - np.abs(((v * 5) % 1) * 2 - 1) * 1.2, 0, 1) * np.clip(np.minimum(p * 3, (1 - p) * 5), 0, 1) ** .7
    creep = creep * np.clip(2.2 * noise(np, u, (v + .3 * u) % 1, (7, 36), 3, 14) - .3, 0, 1)
    high = (u - SPRAY[0]) / (SPRAY[1] - SPRAY[0])
    spray = _on(np, .35 + .9 * noise(np, u, v, (2, 40), 3, 15)[:, -1:] - high, .3) * np.clip((1 - np.abs(2 * v - 1)) * 4, 0, 1)
    first, last = u < CREEP[1], u >= SPRAY[0]
    return (np.where(first, 1., np.where(last, .8 - .1 * high, level)), np.where(first, creep, np.where(last, spray * .8, cover)))


def _floor_time(np, tick, u):
    now = tick + FLOOR + .3                             # a little early, never a tick late
    # Ripples of pale sand that run towards the ray. Along u a tongue runs inwards.
    ripple = .1 + .34 * np.clip(np.sin(2 * np.pi * (u / CREEP[1] * 4 - now / 6)), 0, 1)
    creep = ripple * np.clip((now - 1) / 7, 0, 1) * np.clip((LASH + 1 - now) / 3, 0, 1)
    r = NEAR + (FAR - NEAR) * (u - LINE[0]) / (LINE[1] - LINE[0])
    live = now >= LASH + DROP - 1
    grown = _on(np, EDGE + .5 + (now - 12) * .45 - r, .5) * (now >= 12)     # the scratches grow out from the line
    line = grown * np.where((r > EDGE - .02) & (r < EDGE + .6), np.where(live, 1., .76), 1.)
    high, since = (u - SPRAY[0]) / (SPRAY[1] - SPRAY[0]), now - (LASH + DROP - 1)
    spray = (since >= 0) * _on(np, since / 2.5 + .3 - high, .2) * np.clip((8 - since) / 5, 0, 1)
    return np.where(u < CREEP[1], creep, np.where(u >= SPRAY[0], spray, line))


# The air: motes that rise into the light of the jar, and the crack of the tail over the ray's head.
AIR = 4
WHIP, CRACK, MOTES = (0., .45), (.45, .6), (.6, 1.)
# Where the needle is on ticks 17 to 22, read from the clip: (z, y).
SWING = ((-5.2, 7.), (-4.3, 8.6), (-.8, 10.6), (4.9, 8.), (6.2, 6.1), (6.6, 5.))


def _swing(t):
    """(z, y) of the needle, `t` ticks after tick 17, on a smooth line through SWING."""
    i = min(int(t), len(SWING) - 2)
    a, b, c, d = (SWING[min(max(k, 0), len(SWING) - 1)] for k in range(i - 1, i + 3))
    t -= i
    return tuple(.5 * (2 * q + (r - p) * t + (2 * p - 5 * q + 4 * r - s) * t * t + (3 * q - p - 3 * r + s) * t ** 3) for p, q, r, s in zip(a, b, c, d))


def _air_cards():
    cards = []
    x = -.42
    for wide, lift in ((.95, 0.), (0., .8)):            # one ribbon lies across the swing, one along it
        path = [(_swing(5 * k / 12), min(1., .25 + k / 9)) for k in range(13)]
        line = [((x - wide * w, y - lift * w, z - lift * w * .4), (x + wide * w, y + lift * w, z + lift * w * .4)) for (z, y), w in path]
        n = len(line) - 1
        for i in range(n):
            us = [WHIP[0] + .01 + (WHIP[1] - .02) * k / n for k in (i, i + 1)]
            cards.append(_quad((line[i][0], line[i + 1][0], line[i][1], line[i + 1][1]), [(p, q) for q in (.04, .96) for p in us]))
    for i, (turn, long) in enumerate(((-100, 2.6), (-48, 3.4), (-14, 4.4), (22, 3.9), (57, 2.9), (118, 2.3))):
        a, drop = math.radians(turn), .16 * (i % 3) - .3
        d, s = (math.sin(a), drop, math.cos(a)), (.6 * math.cos(a), .3, -.6 * math.sin(a))
        ends = [[x + d[0] * r + s[0] * k, 7.6 + d[1] * r + s[1] * k, 5.2 + d[2] * r + s[2] * k] for k in (-1, 1) for r in (.2, long)]
        cards.append(_quad(ends, [(p, q) for q in (.05, .95) for p in (CRACK[0] + .01, CRACK[1] - .01)]))
    for i in range(16):     # each card is the path of a mote, from the floor up to the jar
        turn, far = 2.4 * i, 2.2 + 2.6 * ((i * .618) % 1)
        foot = far * math.sin(turn), .4, 2. + far * math.cos(turn)
        head = .35 * foot[0], 3.6 + 2.4 * ((i * .37) % 1), 2.2 + .35 * (foot[2] - 2.)
        size, shift = .11 + .07 * ((i * .73) % 1), .28 * ((i * .41) % 1)
        side = size * math.cos(1.3 * i), 0., size * math.sin(1.3 * i)
        us = [MOTES[0] + (MOTES[1] - MOTES[0]) * (shift + .7 * k) for k in (.02, .98)]
        cards.append(_quad([[p[k] + s * side[k] for k in range(3)] for s in (-1, 1) for p in (foot, head)], [(p, q) for q in (.05, .95) for p in us]))
    return tuple(cards)


def _air(np, u, v):
    across = np.abs(2 * v - 1)
    thread = noise(np, u, (v + 3 * u) % 1, (9, 7), 3, 41)
    whip = np.clip(1.5 - across * (1 + 2.2 * noise(np, u, 0 * v, (30, 1), 2, 42)), 0, 1) * _on(np, thread - .46, .14)
    crack = np.clip(1 - across, 0, 1) ** .7 * _on(np, noise(np, u, v, (9, 5), 2, 43) - .25, .3)
    crack = crack * np.clip((CRACK[1] - .01 - u) * 40, 0, 1)
    mote = np.clip(1.1 - across, 0, 1) ** 1.3
    return (np.where(u < WHIP[1], .5 + .3 * thread, 1.),
            np.where(u < WHIP[1], whip, np.where(u < CRACK[1], crack, mote)))


def _air_time(np, tick, u):
    now = tick + AIR
    behind = (now - 17) / 5 - u / WHIP[1]               # how far the needle is past this place
    whip = (behind > 0) * np.clip(1 - behind / .75, 0, 1) ** .6
    p, since = (u - CRACK[0]) / (CRACK[1] - CRACK[0]), now - (LASH - 1)
    crack = (since >= 0) * np.clip(1 - np.abs(p - .1 - since * .27) / .42, 0, 1) * np.where(since < 1.2, .76, .68) * np.clip((5 - since) / 2, 0, 1)
    q = (u - MOTES[0]) / (MOTES[1] - MOTES[0])
    mote = np.exp(-((((q * 2.2 - now / 9) % 1) - .5) / .13) ** 2) * np.clip((now - AIR) / 5, 0, 1) * np.clip((LASH + 1 - now) / 3, 0, 1)
    return np.where(u < WHIP[1], whip, np.where(u < CRACK[1], crack, mote))


# The barb: a needle of hard resin with threads that trail from it. Its point is ahead.
def _needle_cards():
    shape = ((-1.5, .05), (-.5, .2), (.6, .17), (1.7, .01))
    cards = []
    for a in (0., 60., 120.):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        for (z0, w0), (z1, w1) in zip(shape, shape[1:]):
            us = [.56 + .43 * (z + 1.5) / 3.2 for z in (z0, z1)]
            cards.append(_quad([(k * w * c, k * w * s, z) for k in (-1, 1) for z, w in ((z0, w0 * 1.3), (z1, w1 * 1.3))],
                               [(p, q) for q in (.02, .48) for p in us]))
    for i in range(3):      # threads of resin
        bend = [(.16 * i * math.sin(2.1 * i + .9 * k) + .1 * (i - 1) * k ** .5, .1 * math.cos(1.7 * i + 1.1 * k) - .05 * k, -1.1 - (.95 + .22 * i) * k) for k in range(5)]
        for k in range(4):
            us = [.5 * (1 - (k + j) / 4) for j in (0, 1)]
            cards.append(_quad([(x + s * .12, y + s * .05, z) for s in (-1, 1) for x, y, z in bend[k:k + 2]], [(p, q) for q in (.52, .98) for p in us]))
    return tuple(cards)


def _needle(np, u, v):
    """Brightness: below .5 resin in a thread, .55 to .8 the dark needle, 1 its glint."""
    body = u >= .53
    across = np.abs((v % .5) * 4 - 1)
    ahead = np.clip((u - .56) / .43, 0, 1)
    vein = noise(np, u, v, (18, 8), 2, 51)
    glint = np.clip(1.4 * ahead - .5, 0, 1) * (across < .5) + .75 * (across < .16) * (ahead > .25)
    level = np.where(body, np.clip(np.maximum(.62 + .2 * vein, .55 + .5 * glint), 0, 1), .46)
    cover = np.where(body, _on(np, .96 - across, .12), np.clip(1.1 - across, 0, 1) * np.clip(u / .5, 0, 1) ** .8)
    return level, cover


def _needle_time(np, tick, u):
    beads = .6 + .4 * np.sin(2 * np.pi * (u * 6 + tick / 5))        # beads of resin run back along the threads
    return np.where(u < .52, beads, 1.)


# Four torn scraps, laid out like the stock feather sheet they take the place of.
def _scrap(np, u, v):
    u, v = (u + 1) / 2, (v + 1) / 2
    x, y = (u * 2) % 1 - .5, (v * 2) % 1 - .5
    k = (u * 2).astype(int) + 2 * (v * 2).astype(int)
    lean = np.array((.12, -.2, .3, -.08))[k] * np.sin(5 * y + k)
    half = np.array((.13, .1, .16, .09))[k] * (.75 + .6 * noise(np, u, v, (2, 34), 3, 61))
    weave = noise(np, u, v, (44, 44), 1, 62)
    return .5 + .5 * weave, _on(np, half - np.abs(x - lean), .02) * _on(np, .4 + .1 * noise(np, u, v, (40, 2), 2, 63) - np.abs(y), .03) * _on(np, weave - .03, .15)


LINEN = ((0, '6E5A38'), (.3, 'A08A5E'), (.34, '120C07'), (.5, '120C07'), (.56, '2E1E10'), (.63, '6E5232'), (.71, 'AD9365'),
         (.82, 'F0E4C6'), (.88, 'FFC66E'), (.94, 'FFE09C'), (1, 'FFF3CF'))
TWISTER = 'missiles/expansion_twister/vfx_druid_twister'
SPOUT = 'character/enemy/maggotegg1/vfx_maggotegg1_spawn'      # sand and pebbles thrown up once. All of it ends by itself

ART = {
    'floor': Picture(0, _floor, _floor_time, ((0, 'D8C08E'), (.44, 'EBD9AE'), (.48, '1A1108'), (.6, '1A1108'), (.68, 'A88F60'),
                                              (.78, 'DCC592'), (.88, 'FFB84A'), (1, 'FFDC90')),
                     lasts=37, out=5, solid=False, cards=_floor_cards(), pixels=(256, 512)),
    'air': Picture(0, _air, _air_time, ((0, '6E5A38'), (.45, 'B79C68'), (.7, 'F0E4C4'), (.8, 'F2C070'), (.9, 'FFB347'), (1, 'FFE3A6')),
                   lasts=23, solid=False, cards=_air_cards(), pixels=(256, 64), columns=64),
    'lamp': Lamp(RESIN, reach=8, lasts=SUNK - SEEN, levels=((0, .22), (5, 1.), (10, 1.), (22, .2), (23, 0.))),
    'halo': Glow(size=(2.4, 2.4), grows=6, color=RESIN),
    'blade': Picture(0, _blade, _blade_time, LINEN, lasts=RANGE + 6, solid=False, cards=_blade_cards(), pixels=(WIDE, 256),
                     height=0., flies=True),
    'furrow': Picture(0, _furrow, _furrow_time, ((0, '20150A'), (.45, '20150A'), (.6, '6B5836'), (1, 'A58C5E')), lasts=SETTLED, solid=False,
                      cards=_furrow_cards(),
                      pixels=(256, 128), columns=32, height=0., flies=True, stays=True),
    # The druid's twister without its funnel: dust, grit and splinters of bone that whirl over the ground.
    'grit': Stock(TWISTER, colors={'T_FX_Brown_Dust_Gradient_03': '1C130A 6B5534 B79C68'}, edits=[
        {'op': 'feature', 'layer': f'TornadoBody - {part}', 'name': 'EnableRendering', 'on': False} for part in ('Low', 'Medium/High/Ultra')]),
    'cut': Layers((('blade',), ('furrow', (0, 0, 0), True), ('grit', (0, .2, -.9), True, .5)), flies=True),
    'scrap': Picture(1, _scrap, lambda np, tick, u: 1. + 0 * u, ((0, '7C6243'), (.4, 'B9A57F'), (1, 'E8DBBB')), columns=8, pixels=(128, 128)),
    'shreds': Stock('character/enemy/chicken/vfx_chicken_run', paths={'T_FX_ChickenFeather_Atlas_ALB': 'scrap:d',
                                                                    'T_FX_RavenFeather_Atlas_Alpha': 'scrap:c'}, lasts=100),
    'needle': Picture(0, _needle, _needle_time, ((0, '5A2C08'), (.46, 'E09A3A'), (.54, '2A1406'), (.72, '6A3408'), (.86, 'E8922A'), (1, 'FFF0C4')),
                      lasts=30, solid=False, cards=_needle_cards(), pixels=(256, 64), columns=32),
    'barb': Layers((('needle', (0, 2.25, 0)), ('halo', (0, 2.25, 1.1), False, .45)), flies=True, release=.2)}
SOUNDS = {'signature': {LASH - 1: 'overseer_whipcrack_1', LASH + DROP - 1: 'sandmaggot_emerge'}}


def build(kit):
    blank = {f'{end}Lev{part}{n}': '' for end in ('Min', 'Max') for part in ('Dam',) for n in range(1, 6)}
    kit.missile('spike5', 'resin_barb', {
        **blank, 'MinDamage': '', 'MaxDamage': '', 'SrcDamage': '', 'Skill': '@sting',
        'Vel': 12, 'MaxVel': 12, 'VelLev': '', 'Range': 24}, unit='rmob_shroudray_barb')
    # All blades of one lash share one hit in 25 ticks. NextDelay is per cast and target.
    kit.missile('viper_bonespear', 'crescent', {
        'Skill': '@winding_lash', 'SrcDamage': '', 'Vel': VEL, 'MaxVel': VEL, 'Range': RANGE, 'Activate': DROP,
        'NextHit': 1, 'NextDelay': 25, 'pCltDoFunc': 1, 'CltParam1': '', 'InitSteps': '',
        'SubMissile1': '', 'SubMissile2': '', 'CltSubMissile1': '', 'ExplosionMissile': '',
        'TravelSound': '', 'Light': ''}, unit='rmob_shroudray_cut')
    levels = {f'{e}Lev{n}': '' for e in ('EMin', 'EMax') for n in range(1, 6)}
    kit.skill('DoomKnightMissile', 'sting', {
        'srvmissilea': '@resin_barb', 'cltmissilea': '@resin_barb', 'EType': '', 'EMin': '', 'EMax': '', **levels,
        'SrcDam': '', 'MinDam': 60, 'MaxDam': 85, 'HitShift': 8})
    kit.skill('labMonColdArrow', 'winding_lash', {
        **{f'{side}missile{x}': '@crescent' for side in ('srv', 'clt') for x in 'ab'},
        'calc1': 3, 'calc2': DROP, 'calc3': 3,
        'SrcDam': '', 'EType': '', 'EMin': '', 'EMax': '', 'ELen': '', 'MinDam': 130, 'MaxDam': 190, 'HitShift': 8})


def effects(burst):
    end = LINK.clips['signature']
    return {'signature': [burst(FLOOR, 'rmob/shroudray_floor', 'root', y=.3, until=end),
                          burst(AIR, 'rmob/shroudray_air', 'root', until=AIR + 23),
                          burst(SEEN, 'rmob/shroudray_lamp', 'jar', *JAR, until=SUNK),
                          burst(SEEN, 'rmob/shroudray_halo', 'jar', *JAR, until=SUNK),
                          burst(LASH, 'rmob/shroudray_shreds', 'root', y=7.6, z=5.2, dropped=True),
                          # Where the middle blade comes down, if the ray faces its target.
                          burst(LASH + DROP, SPOUT, 'root', z=DROP * FAST, dropped=True)]}
