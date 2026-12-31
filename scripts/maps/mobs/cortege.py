"""Cortege. Follow one stolen light away from seven darkening candles."""
import math

from mobs import Brain, Link, Sequence
from mobs._art import Lamp, Layers, Picture, Stock, _quad, flat, noise, upright

NAME = 'Cortege'
THEME = 'catacombs'
BASE = 'arach4'
ROLE = 'line'
PACK = (2, 4)
RESIST = dict(Dm=50, Ma=25, Fi=40, Li=0, Co=0, Po=60)
SPEED = (4, 4)
CELLS = {'MonSound': 'mummy', 'UMonSound': 'mummy', 'El1Mode': '', 'El1Type': ''}
STATS = {'El1Pct': 0, 'El1MinD': 0, 'El1MaxD': 0}
BODY = {'SizeX': 3, 'SizeY': 3}
LINK = Link.read('cortege', body='arach1')
RELEASE = LINK.contacts['signature']
SEQUENCES = {'signature': Sequence({RELEASE: 2})}
# Sample the moving wick on contact. A tick early would miss the last lift.
RELEASES = {'signature': ('flame1', (0., .3 * LINK.scale, 0.))}

AI = 'Megademon'
COOLDOWN = 130
BRAINS = {AI: Brain(aidel=13, aips={1: 100, 2: 40, 3: 60, 4: 100, 5: 0, 6: COOLDOWN},
                    slots={1: ('@vigil', 'signature', 24)})}

VEL, LIFE, TURN = 7, 90, 5
COLOR = 'BFE3B0'
TOP = .4 * LINK.scale       # from a candle's crown to the middle of its flame

# The light runs up the backs on ticks 1 to 11, one candle after the other gives its share, and the
# leader's flame takes it along on tick 12. The sculpted flames sink on 11 to 17 and stand again on 33.
# Black from release through 25 is the moment to strike, so nothing on the body glows then.
WICKS = {1: (.5, 3.9, 4.8), 2: (.7, 3.4, 3.7), 3: (.5, 3.4, 1.6), 4: (-.3, 4.8, 0.),    # flames on ticks 10 to 12,
         5: (-1., 3.7, -1.9), 6: (-.5, 3.8, -3.9), 7: (.6, 3.7, -5.4)}                 # in HD units from the root
RELIT = {3: (26, (.3, 2.9, 1.2)), 2: (27, (.9, 3.5, 3.)), 5: (28, (-1., 2.8, -2.)), 4: (29, (-.3, 4.1, -.5)),
         6: (30, (-.5, 3.1, -3.9)), 7: (30, (.5, 3.1, -5.4)), 1: (31, (.8, 3.4, 4.2))}
GATHER, SNUFF = 1, 12       # first ticks of two pictures


def _smooth(np, x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- the soul
# u runs from its brow (0) to the end of its tail (1), so `when` can keep the brow bright while the noise
# streams back. v holds four strips. The camera always looks down, so the soul is made of sheets that lie
# over each other and never cross: no way it flies shows the edge of a card.
VEIL, FLAME, FACE, POOL = (0., .42), (.42, .67), (.67, .90), (.90, 1.)
FRONT, BACK, DROP = 2.3, -10.2, 3.85    # its reach ahead and behind, and the way down to the floor
HEAD = .19                              # where along u its head is widest


def _strip(v, strip):
    """-1 to 1 across a strip, and whether v is inside."""
    a, b = strip
    return (v - a) / (b - a) * 2 - 1, (v >= a) & (v < b)


def _tongues(np, u, y, threads):
    """Thin flames that part at the brow, run round the head and trail off, each in its own way and to its own end.
    A thread is (side, width, end, phase, sway)."""
    round_ = np.sqrt(np.clip(1 - ((u - HEAD) / (HEAD - .015)) ** 2, 0, 1))
    bulge = np.where(u < HEAD, round_, .30 + .70 * np.exp(-((u - HEAD) / .17) ** 2))
    out = np.zeros(u.shape)
    for side, width, end, phase, sway in threads:
        loose = _smooth(np, u, .26, .75)
        start = .035 + .05 * abs(side) + .035 * np.sin(phase * 5)      # never all from one point, like the ribs of a bulb
        at = side * .74 * bulge + sway * loose * np.sin(u * 13 + phase) + .07 * np.sin(u * 27 + phase * 2) * _smooth(np, u, .04, .3)
        wide = width * (.25 + .75 * _smooth(np, u, .02, HEAD)) * (1 - .72 * _smooth(np, u, HEAD, end))
        # Past the head it breaks into pieces with nothing between them.
        broken = _smooth(np, np.sin(u * 19 + phase * 3.1) + .5 * np.sin(u * 33 + phase), -1.2 + .7 * loose, .1 + .8 * loose)
        line = np.exp(-((y - at) / np.maximum(wide, .012)) ** 2) * (1 - loose + loose * broken)
        out = np.maximum(out, line * _smooth(np, u, start, start + .13) * _smooth(np, u, end, end - .34) * (1 - .35 * loose))
    return out


def soul(np, u, v):
    streaks = noise(np, u, v, (3, 20), 4, 5)
    value, cover = np.zeros(u.shape), np.zeros(u.shape)

    # The veil: thin tongues, grey-blue outside. As the brightness runs, it may change only across a strip.
    y, here = _strip(v, VEIL)
    veil = _tongues(np, u, y, ((-1., .13, .74, .3, .16), (-.62, .12, .93, 2.2, .14), (-.22, .13, 1., 4.1, .17), (.24, .11, .84, 5.6, .20),
                               (.66, .13, .98, 1.2, .13), (1., .12, .66, 3.2, .15)))
    mist = .30 * np.exp(-((u - HEAD - .02) / .115) ** 2 - (y / .58) ** 2)
    value = np.where(here, (.30 + .48 * _smooth(np, np.abs(y), .85, .05)) * (.62 + .5 * streaks), value)
    cover = np.where(here, np.maximum(.50 * veil, mist) * _smooth(np, np.abs(y), .99, .86), cover)

    # The flame inside: the near-white core, soft all round, and three short licks out of it.
    y, here = _strip(v, FLAME)
    core = np.exp(-((u - HEAD - .01) / np.where(u < HEAD, .085, .11)) ** 2 - (y / .60) ** 2)
    licks = _tongues(np, u, y, ((-.52, .17, .66, 1.7, .24), (.05, .17, .90, 3.9, .22), (.55, .16, .58, .4, .24)))
    value = np.where(here, (.66 + .36 * _smooth(np, np.abs(y), .8, .2)) * (.86 + .16 * streaks), value)
    cover = np.where(here, np.maximum(.96 * core, .58 * licks) * _smooth(np, np.abs(y), .99, .86), cover)

    # The face in it is only shadow: two sunken hollows ahead, a mouth torn open behind them.
    y, here = _strip(v, FACE)
    x = u / .30 * 2 - 1                                                  # -1 ahead, 1 behind
    rag = noise(np, np.clip(u / .30, 0, .999), (y + 1) / 2, (6, 6), 3, 11) - .5
    def hollow(cx, cy, long, wide, soft):
        d = np.hypot((x - cx) / long, (y - cy - .10 * (x - cx)) / wide) + .75 * rag
        return np.exp(-np.clip(d, 0, 9) ** 2 * soft)
    eyes = np.maximum(hollow(-.40, -.43, .31, .28, 1.), .92 * hollow(-.32, .45, .34, .25, 1.))
    mouth = hollow(.40, .05, .50, .27, .95)
    shade = .16 * hollow(.02, 0., .80, .66, 1.1)
    value = np.where(here, .02, value)
    cover = np.where(here, np.maximum(np.maximum(.93 * eyes, .90 * mouth), shade) * _smooth(np, np.hypot(x, y), 1., .78) * (u < .30), cover)

    # A little light on the flagstones, right under the place that hurts.
    y, here = _strip(v, POOL)
    r = np.hypot(u / .16 - 1, y)
    value = np.where(here, .52, value)
    cover = np.where(here, .13 * _smooth(np, r, .95, .1) ** 1.3 * (u < .32), cover)
    return value, cover


def soul_time(np, tick, u):
    """Bright brow, dim tail, an uneven flicker, and it burns low over its last half second."""
    flicker = .95 + .05 * np.sin(tick * 1.31) * np.sin(tick * .47 + 1)
    low = 1 - .30 * _smooth(np, tick, LIFE - 13, LIFE) * (.6 + .4 * np.sin(tick * 2.4))
    return (1 - .45 * _smooth(np, u, .26, .95)) * flicker * low


def soul_cards():
    out = [flat((-3.2, 3.2), (-3.2, 3.2), -DROP, u=(0, .32), v=POOL)]
    # (strip, half width, height, how much its tail lifts, how far it drifts aside, mirrored). The tails part from
    # each other, so the wake has depth when it is seen from the side.
    for strip, wide, high, lift, aside, turned in ((VEIL, 2.05, -.45, .3, -.6, False), (VEIL, 1.7, -.1, 1.9, .7, True), (FLAME, 1.5, .2, 1., .1, False)):
        steps = [(k / 8, FRONT + (BACK - FRONT) * k / 8) for k in range(9)]
        bend = lambda u: (aside * u * u, high + lift * u ** 1.6)
        for (u0, z0), (u1, z1) in zip(steps, steps[1:]):
            out.append(_quad([(s * wide + bend(u)[0], bend(u)[1], z) for u, z in ((u0, z0), (u1, z1)) for s in (1, -1)],
                             [(u, w) for u in (u0, u1) for w in (strip[::-1] if turned else strip)]))
    out.append(_quad([(x, .3, z) for z in (1.35, -2.15) for x in (1.22, -1.22)], [(u, w) for u in (0, .30) for w in FACE]))
    return tuple(out)


# ---------------------------------------------------------------- the light that gathers
def _spine(place):
    """The way over the candles, tail 0 to head 1, as one smooth curve (Catmull-Rom)."""
    way = [WICKS[i] for i in range(7, 0, -1)]
    at = place * 6
    k = min(int(at), 5)
    t, (a, b, c, d) = at - k, (way[min(max(k + j, 0), 6)] for j in (-1, 0, 1, 2))
    return [.5 * (2 * q + (r - p) * t + (2 * p - 5 * q + 4 * r - s) * t ** 2 + (3 * q - p - 3 * r + s) * t ** 3)
            for p, q, r, s in zip(a, b, c, d)]


def _strands():
    """[points from one candle to the leader's flame], each point with its place along the body."""
    out = []
    for i in range(6):
        points = []
        for n in range((6 - i) * 3 + 1):
            place = (i + n / 3) / 6
            x, y, z = _spine(place)
            # They wind about each other, start in their own flame and end in the one that leaves.
            wide, turn = .62 * math.sin(math.pi * n / ((6 - i) * 3)) ** .7, place * 13 + i * 2.1
            points.append((x + wide * math.sin(turn), y + .3 + .5 * wide * math.cos(turn), z, place))
        out.append(points)
    return out


def strands(np, u, v):
    k = np.floor(v * 6)
    y = (v * 6 - k) * 2 - 1
    y = y + .16 * np.sin(u * 23 + k * 1.9)
    thread = _smooth(np, np.abs(y), .82, .04)
    return .42 + .58 * thread ** 2, thread ** 1.3 * (.72 + .28 * noise(np, u, v, (16, 6), 2, 4))


def strands_time(np, tick, u):
    head = 1.06 * np.clip((tick - .2) / 9.6, 0, 9) ** 1.2      # slow out of the tail, quick into the flame
    ahead = _smooth(np, head - u, 0., .05)
    behind = _smooth(np, head - u, .60, .08)
    return ahead * (.16 + .84 * behind) * (.78 + .22 * u) * _smooth(np, tick, 12.6, 10.)


def strand_cards():
    out = []
    for k, points in enumerate(_strands()):
        sides = []
        for n, p in enumerate(points):
            (ax, _, az, _), (bx, _, bz, _) = points[max(n - 1, 0)], points[min(n + 1, len(points) - 1)]
            wide, far = (.32 + .36 * p[3]) * (1 - .9 * p[3] ** 5), math.hypot(bx - ax, bz - az) or 1
            sides.append([(p[0] - s * (bz - az) / far * wide, p[1], p[2] + s * (bx - ax) / far * wide) for s in (-1, 1)])
        for n in range(len(points) - 1):
            out.append(_quad([*sides[n], *sides[n + 1]], [(points[m][3], (k + e) / 6) for m in (n, n + 1) for e in (.02, .98)]))
    return tuple(out)


# ---------------------------------------------------------------- candles out, candles lit
ORDER = (1, 2, 3, 4, 5, 6, 7)
SMOKE = .72             # u below it: seven smokes. Above it: seven sparks


def snuff(np, u, v):
    smoke = u < SMOKE
    y = (u / SMOKE * 7) % 1 * 2 - 1
    k = np.floor(u / SMOKE * 7)
    # A thin thread that starts straight and then curls and opens.
    bend = (.42 * np.sin(v * 6.4 + k * 1.7) + .16 * np.sin(v * 15 + k)) * _smooth(np, v, .12, .75)
    wide = .16 + .36 * v
    thread = _smooth(np, np.abs(y - bend), wide, wide * .12) * _smooth(np, v, 1., .55) * _smooth(np, v, 0., .05)
    drift = .55 + .45 * noise(np, np.clip(u / SMOKE, 0, .999), v, (21, 3), 3, 6)
    w = (((u - SMOKE) / (.98 - SMOKE) * 7) % 1 * 2 - 1) * 1.12
    # A new flame flares: a drop of light in a soft halo.
    drop = _smooth(np, np.abs(w) / np.clip(.40 * np.sin(np.pi * np.clip((v - .24) / .5, 0, 1)) ** .8 * (1.35 - v), .02, 9), 1.1, .5) * (v > .24) * (v < .74)
    halo = _smooth(np, np.hypot(w, (v - .44) * 2.2), .95, 0.) ** 2
    spark = np.maximum(.85 * drop, .8 * halo)
    return np.where(smoke, .62 * drift, .58 + .42 * _smooth(np, np.abs(w), .36, .05)), np.where(smoke, thread, spark)


def snuff_time(np, tick, u):
    now = tick + SNUFF
    k = np.clip(np.floor(np.where(u < SMOKE, u / SMOKE, (u - SMOKE) / (.98 - SMOKE)) * 7), 0, 6).astype(int)
    lit = np.array([RELIT[i][0] for i in ORDER])[k]
    out = np.array([12, 14.5, 14, 13.5, 13, 12.6, 12.3])[k]      # they choke from the tail forward
    smoke = _smooth(np, now, out, out + 2.5) * _smooth(np, now, lit + 1, out + 5)
    spark = _smooth(np, now, lit - .8, lit + .4) * _smooth(np, now, lit + 3.2, lit + .6)
    return np.where(u < SMOKE, smoke, spark)


def snuff_cards():
    out = []
    for n, i in enumerate(ORDER):
        x, y, z = WICKS[i] if i > 1 else (.7, 1.7, 4.2)
        for turn, m in ((25 + 31 * n, n), (115 + 31 * n, (n + 3) % 7)):
            out.append(upright((x, y - 1.1 - .3 * (i % 2), z), 2., 4.4 + .5 * (n % 3), turn,
                               u=((m + .03) / 7 * SMOKE, (m + .97) / 7 * SMOKE)))
            a, b, c = RELIT[i][1]
            place = [SMOKE + (.98 - SMOKE) * (n + e) / 7 for e in (.04, .96)]
            out.append(upright((a, b - 1.2, c), 2.1, 2.7, turn, u=place))
    return tuple(out)


def last(np, u, v):
    y, bend = u * 2 - 1, (.40 * np.sin(v * 7 + .6) + .14 * np.sin(v * 17)) * _smooth(np, v, .1, .8)
    wide = .08 + .36 * v
    return (.75 * (.5 + .5 * noise(np, u, v, (3, 3), 3, 8)),
            _smooth(np, np.abs(y - bend), wide, wide * .1) * _smooth(np, v, 1., .5) * _smooth(np, v, 0., .04))


# ---------------------------------------------------------------- the soul tears
# Rags of flame fly out along u, and in the last part of u wax and grave dust stay on the floor.
RAGS = .62
TORN = ((8, 5.2, .5, 1.), (47, 3.6, 2.4, .7), (83, 5.9, -1.2, 1.2), (128, 3.2, 3.1, .8), (163, 4.3, .4, .9), (201, 5.6, -.6, 1.1),
        (239, 3.5, 2., .8), (271, 5., -1.4, .8), (318, 4.1, 2.7, 1.))      # degrees, length, rise, width


def rent(np, u, v):
    rag = u < RAGS
    far, k = u / RAGS, np.floor(v * 4)
    y = (v * 4 - k) * 2 - 1 + .42 * np.sin(far * 6 + k * 2.2) * far
    torn = noise(np, u, v, (7, 12), 3, 12)
    shape = _smooth(np, np.abs(y) + 1.5 * (torn - .5) * far, .70 * np.clip(1 - far, 0, 1) ** .6 + .05, .1) * _smooth(np, far, 1., .8)
    x, z = (u - RAGS) / (1 - RAGS) * 2 - 1, v * 2 - 1
    r = np.hypot(x * 1.05, z) + .5 * (noise(np, u, v, (8, 3), 3, 5) - .5)
    dust = _smooth(np, noise(np, u, v, (120, 46), 2, 21), .62, .78) * _smooth(np, r, .92, .1) + .22 * _smooth(np, r, .8, .1)
    return np.where(rag, .55 + .45 * _smooth(np, np.abs(y), .5, .05) * (1 - .5 * far), .8), np.where(rag, shape, dust)


def rent_time(np, tick, u):
    far = u / RAGS
    head = 1.5 * (1 - np.exp(-tick / 4.2))
    rag = _smooth(np, head - far, 0., .12) * _smooth(np, head - far, .95, .25) * (.55 + .45 * _smooth(np, tick, 7, 1)) * _smooth(np, tick, 20, 8)
    dust = .6 * _smooth(np, tick, 1, 6) * _smooth(np, tick, 39, 12)
    return np.where(u < RAGS, rag, dust)


def rent_cards():
    out = [flat((-4.4, 4.4), (-4.4, 4.4), .1 - DROP, u=(RAGS + .01, .99))]
    for n, (turn, far, rise, wide) in enumerate(TORN):
        a, b = math.sin(math.radians(turn)), math.cos(math.radians(turn))
        for tilt in (0, 1):     # one lies, one stands
            side = (b * wide, 0, -a * wide) if not tilt else (0, wide, 0)
            path = [(far * t, rise * t + .9 * t * (1 - t), .9 * (n % 3 - 1) * t * t, t) for t in (0., .35, .7, 1.)]    # they curl aside
            for (d0, y0, c0, u0), (d1, y1, c1, u1) in zip(path, path[1:]):
                out.append(_quad([(a * d + b * c + s * side[0], y + s * side[1], b * d - a * c + s * side[2])
                                  for d, y, c in ((d0, y0, c0), (d1, y1, c1)) for s in (-1, 1)],
                                 [(p * RAGS * .97, (n % 4 + e) / 4) for p in (u0, u1) for e in (.03, .97)]))
    return tuple(out)


def _tint(layers, stem, name='Blend.TextureBlend'):
    """These layers are drawn white. Multiply them with a plain colour of ours."""
    return tuple({'op': 'path', 'layer': layer, 'name': name, 'value': f'data/hd/vfx/textures/rmob/cortege_{stem}.texture'}
                 for layer in layers)


def _const(layer, old, new):
    return {'op': 'const', 'layer': layer, 'from': list(old), 'to': list(new)}


BLACK = 'data/hd/vfx/textures/default/Black.texture'
SOFT = 'data/hd/vfx/textures/mask/T_FX_soft_glowcard.texture'
PALE = ((0, '11181C'), (.18, '35444C'), (.40, '7A958F'), (.62, 'B9D2B8'), (.82, 'E8F6DE'), (1, 'FFFFFA'))
SMOKY = ((0, '1C2623'), (.3, '53635B'), (.55, '8FA595'), (.8, 'D8F5C8'), (1, 'FCFFF2'))

ART = {
    # One missile, three layers: its own body, the wake it leaves in the world, and one real light.
    'hunter': Layers((('soul', (0, 4., 0)), ('wake', (0, 4., 0), True), ('lantern', (0, 3.2, 0))), flies=True, release=.2),
    'soul': Picture(reach=8, paint=soul, when=soul_time, ramp=PALE, lasts=100, fade=2, cards=soul_cards(),
                    pixels=(512, 512), columns=64, flow=(3.6, 0.)),
    # The Bone Spirit's ribbons, which bend with its real way, and its sparks as grave dust that falls. Its skull and white light are put out.
    # 3.333 is one over the ribbons' life in seconds: at our slower pace .3 s would leave hardly a wake.
    'wake': Stock('missiles/bone_spirit/vfx_bone_spirit',
                  colors={'T_FX_bluegreen_white_gradientbox_01': 'DCE9D3 DCE9D3', 'T_FX_FresnelGrad_03_Hori_Mirror': '70848A 70848A'},
                  paths={'T_FX_fire_plate_med_04': BLACK, 'T_FX_fire_plate_med_02': BLACK, 'T_FX_light_flare_01': SOFT},
                  edits=(_const('TrailHead', (2000,), (0,)),
                         _const('WiderTrail_White', (3.3333,), (1.8,)), _const('WiderTrail_Color', (3.3333,), (1.05,)),
                         *_tint(('WiderTrail_White',), 'wake_a'), *_tint(('WiderTrail_Color',), 'wake_b'),
                         _const('headGlow', (.1779, .4969, .7305, .1125), (.50, .70, .56, .09)),
                         _const('headGlow', (.521, .6654, .7379, .05), (.66, .74, .62, .05)),
                         _const('headGlow', (1, 1, 1, .137), (.78, 1., .80, .07)),
                         {'op': 'curve', 'layer': 'SparksTrailing', 'name': '__sampler_1',
                          'values': [.75, 1, .62, 0, .75, 1, .62, .9, .62, .85, .55, .8, .40, .55, .38, .3, .25, .3, .24, 0]})),
    # The pulse of light at the release is its first ticks.
    'lantern': Lamp('CBDDC8', reach=6., lasts=100, power=420.,
                    levels=((0, 0.), (1, 2.2), (6, 1.), (30, .9), (47, 1.), (70, .92), (80, 1.), (LIFE, .55), (100, .4))),
    'tear': Layers((('rent', (0, 4., 0), True), ('puff', (0, 4., 0), True))),
    'rent': Picture(reach=8, paint=rent, when=rent_time, ramp=SMOKY, lasts=40, solid=False, cards=rent_cards(), pixels=(256, 256), columns=64),
    'puff': Stock('missiles/bone_spirit_explode/vfx_bonespirit_explode',
                  paths={'T_FX_light_flare_ring_01': BLACK, 'T_FX_light_flare_01': SOFT},
                  edits=(*_tint(('flare', 'CParticleEffect'), 'wake_a'),
                         {'op': 'curve', 'layer': 'flare', 'name': '__sampler_0', 'values': [0, 3.4, 0]},
                         {'op': 'curve', 'layer': 'Mist', 'name': '__sampler_3',
                          'values': [.80, 1, .74, .80, .30, .46, .36, .50, 0, 0, 0, 0]}), lasts=60),
    'gather': Picture(reach=8, paint=strands, when=strands_time, ramp=SMOKY, lasts=13, solid=False, cards=strand_cards(),
                      pixels=(256, 128), columns=64),
    'snuff': Picture(reach=8, paint=snuff, when=snuff_time, ramp=SMOKY, lasts=22, solid=False, cards=snuff_cards(),
                     pixels=(512, 128), columns=128, flow=(0., .6)),
    # The Will O' Wisp's flinch without its lamp: the lantern gives the light.
    'kindle': Stock('character/enemy/willowisp1/vfx_willowisp1_gethit', colors={'T_FX_FadedGreen_Gradient': '000000 2F6B4C BFE3B0 F8FFF0'},
                    edits=(_const('Light', (10,), (.01,)), _const('Light', (.5732, 1, .2856, 1), (0, 0, 0, 1)))),
    'last': Picture(reach=5, paint=last, when=lambda np, t, u: _smooth(np, t, 0, 3) * _smooth(np, t, 28, 8), ramp=SMOKY, lasts=30,
                    solid=False, cards=(upright((0, 0, 0), 1.6, 5.2, 20), upright((0, 0, 0), 1.6, 5.2, 110)),
                    pixels=(64, 256), columns=8, flow=(0., .7)),
    # Two lamps for the whole procession, where there were five. A pack carries them all the time.
    'steady': Lamp(COLOR, reach=6.5, lasts=60, power=850., levels=((0, 1.), (30, 1.), (60, 1.))),
    'fore': Lamp(COLOR, reach=6.5, lasts=35, power=850.,
                 levels=((0, 1.), (4, .85), (8, 1.1), (11, 1.9), (13, 0.), (25, 0.), (28, .55), (33, 1.), (35, 1.))),
    'aft': Lamp(COLOR, reach=6.5, lasts=35, power=850.,
                levels=((0, 1.), (2, .9), (7, 0.), (27, 0.), (30, .7), (33, 1.), (35, 1.))),
}
SOUNDS = {'signature': {2: ('wraith_neutral_1', 110), RELEASE: 'willowisp_appear_1'}}


def effects(burst):
    def on(tick, name, joint, *at, **how):
        return burst(tick, 'rmob/cortege_' + name, joint, *at, **how)
    out = {clip: [on(0, 'steady', f'flame{i}', 0, TOP, until=length) for i in (2, 5)]
           for clip, length in LINK.clips.items() if clip not in ('dead', 'death', 'signature')}
    length, (x, y, z) = LINK.clips['signature'], WICKS[1]
    out['signature'] = [on(0, 'fore', 'flame2', 0, TOP, until=length), on(0, 'aft', 'flame5', 0, TOP, until=length),
                        on(GATHER, 'gather', 'root', until=GATHER + 13), on(RELEASE - 2, 'kindle', 'root', x, y + .3, z, until=RELEASE + 11),
                        on(SNUFF, 'snuff', 'root', until=length)]
    # The fifth and the first candle carry the lamps here, and the first is the last to go out, at 30.
    out['death'] = [on(0, 'steady', 'flame5', 0, TOP, until=12), on(0, 'steady', 'flame1', 0, TOP, until=30),
                    on(30, 'last', 'root', 1.1, 1.4, 4., dropped=True)]       # upright, though its candle has fallen over
    return out


def build(kit):
    # Skill level is AI range. Neither level 24 nor the donor's +9 per level
    # should change damage. The only damaging object is the homing missile.
    kit.missile('monbonespirit', 'hunter', {
        'Skill': '@vigil', 'Vel': VEL, 'MaxVel': VEL, 'Range': LIFE, 'InitSteps': '',
        'Param1': TURN, 'CltParam1': TURN, 'Param2': 24,
        'Light': 4, 'Red': 191, 'Green': 227, 'Blue': 176,
        'CollideKill': 1, 'CollideType': 3, 'TravelSound': 'monster_bonespirit',
        'ExplosionMissile': '@tear', 'HitSound': 'wraith_death_1',
        'EType': '', 'EMin': '', 'EMax': '', 'SrcDamage': '',
        **{f'{end}ELev{n}': '' for end in ('Min', 'Max') for n in range(1, 6)}},
        unit='rmob_cortege_hunter')
    # Only drawn. AlwaysExplode shows it on a hero, on a wall and when the flame has burnt down.
    kit.missile('bonespiritexplode', 'tear', {}, unit='rmob_cortege_tear')
    kit.skill('MonBoneSpirit', 'vigil', {
        **{f'{side}missile{column}': '@hunter' for side in ('srv', 'clt') for column in 'ab'},
        'Param1': 24, 'stsound': '', 'EType': 'mag', 'EMin': 145, 'EMax': 215, 'HitShift': 8,
        **{f'E{end}Lev{n}': '' for end in ('Min', 'Max') for n in range(1, 6)}})
