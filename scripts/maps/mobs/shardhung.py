"""Shardhung: a man hung from a splinter of the Worldstone. The splinter leaps, with him behind it, and drives its
point in where you stood. The floor breaks a moment later. It is stuck then: that is your turn."""
import math
import random

from mobs import Brain, Link, Sequence
from mobs._art import Glow, Lamp, Layers, Picture, Stock, disc, noise

NAME = 'Shardhung'
THEME = 'worldstone'
BASE = 'cr_lancer8'
ROLE = 'line'
PACK = (2, 4)
RESIST = dict(Dm=33, Ma=50, Fi=25, Li=40, Co=40, Po=15)
SPEED = (9, 11)
# A chilled leap would take longer than its nine ticks and start over in the air.
STATS = {'coldeffect': 0}
CELLS = {'MonSound': 'trappedsoul1', 'UMonSound': 'trappedsoul1'}
BODY = {'light-r': 230, 'light-g': 50, 'light-b': 60}

LINK = Link.read('shardhung', body='sandleaper1')

# The leap. It takes off on row 6. Row 15 asks whether it has landed: if so the game goes on at row 16, which
# is fixed, and if not it starts again at row 0. On both rows the skill in calc5 is cast where the body is.
LEAVES, LANDS = 6, 15
DELAY = LINK.contacts['signature'] - LANDS  # 13 ticks from the circle to the burst
SEQUENCES = {'signature': Sequence({LEAVES: 1, LANDS: 1}, movement=True, later=DELAY)}
RADIUS = 3                                  # subtiles. A hero whose middle is inside is hit, as the game counts
SHOWS = DELAY + 12                          # ticks until the splinters have sunk again

BRAINS = {
    # aip1 leaps when the hero is out of reach, aip2 never in reach, aip3 swings, aip4 comes closer, aip5 never
    # circles, aip6 ticks from one leap to the next. The level is the range.
    'Megademon': Brain(aidel=13, aips={1: 60, 2: 0, 3: 100, 4: 100, 5: 0, 6: 90},
                       slots={1: ('@plunge', 'signature', 12)}),
}
AI = 'Megademon'

# ---------------------------------------------------------------- the art
# Three states that cannot be mixed up. Warning: the floor splits into a web of fissures, red light climbs in them from
# the point to the rim, and loose glass lifts and trembles. Burst: the light goes white and crystals punch up out of the
# fissures. Aftermath: they shatter, and only black cracks and dull stubs are left. Each circle has all of this in its
# own missile, so it is true wherever the monster is, dead or alive.
SHATTERS = DELAY + 6                        # ticks until the crystals break
SHOWS = DELAY + 38                          # and until the last crack is gone. Not 50 in all: _art.py cannot write that life
REACH = RADIUS * 2.                         # HD units, exactly the damage radius


def _web(seed=2):
    """The fissures as [(x, z, half width) from end to end], in HD units. The first ones run from the point to the rim."""
    rng, mains, twigs = random.Random(seed), [], []

    def crawl(x, z, heading, length, wide, home, out):
        """A jagged way: long straight bits and sharp bends. `home` pulls it back to its first direction."""
        way, gone = [(x, z, wide)], 0.
        while gone < length:
            step = min(rng.uniform(.45, 1.15), length - gone + .01)
            heading += rng.uniform(-.75, .75) + .7 * (home - heading)
            x, z, gone = x + step * math.sin(heading), z + step * math.cos(heading), gone + step
            r = math.hypot(x, z)
            if r > REACH * .985:
                way.append((x * REACH * .985 / r, z * REACH * .985 / r, wide * .45))
                break
            way.append((x, z, wide * (1 - .55 * gone / length)))
        out.append(way)
        return way
    turn = .35
    for gap in (.75, 1.15, .7, 1.05, .95, .62, 1.06):      # seven, unevenly spread
        way = crawl(0., 0., turn, REACH * 1.6, rng.uniform(.15, .24), turn, mains)
        side = rng.choice((-1, 1))
        for (x0, z0, _), (x, z, wide) in zip(way[1:], way[2:]):
            if rng.random() < .72:
                along, side = math.atan2(x - x0, z - z0) + side * rng.uniform(.55, 1.15), -side
                twig = crawl(x, z, along, rng.uniform(1.1, 2.7), wide * .62, along, twigs)
                if rng.random() < .45:
                    x, z, wide = twig[len(twig) // 2]
                    crawl(x, z, along - side * .9, rng.uniform(.5, 1.2), wide * .7, along - side * .9, twigs)
        turn += gap
    return mains, twigs


MAINS, TWIGS = _web()

# The floor: two discs over each other. The lower one is black cracks, the upper one light. u runs from the middle out.
DARK, LIGHT = (.52, .98), (.0, .46)


def _disc(u, sectors, at=.5, eye=.04):
    """A disc with the damage radius that shows the part `u` of the picture. It is two rings and a small card in the
    middle: slices that meet in one point would break the cracks at every seam."""
    def place(x, z, q):
        return u[0] + (u[1] - u[0]) * min(math.hypot(x, z) / REACH, 1.), q
    rings = [(corners, tuple(place(x, z, q) for (x, _, z), (_, q) in zip(corners, places)))
             for inner, outer, n in ((eye, at, sectors // 2), (at, 1., sectors)) for corners, places in disc(REACH * outer, sectors=n, inner=REACH * inner)]
    e = eye * REACH * .8
    return (tuple((x, 0., z) for z in (-e, e) for x in (-e, e)), (place(e, 0, .5),) * 4), *rings


def _far(np, x, z, ways):
    """(distance to the edge of the nearest fissure, less than 0 inside; its half width there)"""
    best, wide = np.full(x.shape, 9.), np.full(x.shape, .1)
    for way in ways:
        for (x0, z0, w0), (x1, z1, w1) in zip(way, way[1:]):
            dx, dz = x1 - x0, z1 - z0
            t = np.clip(((x - x0) * dx + (z - z0) * dz) / max(dx * dx + dz * dz, 1e-6), 0, 1)
            half = w0 + (w1 - w0) * t
            d = np.hypot(x - x0 - t * dx, z - z0 - t * dz) - half
            wide, best = np.where(d < best, half, wide), np.minimum(d, best)
    return best, wide


def _floor(np, u, v):
    turn, dark = v * 2 * np.pi, u > .49
    r = np.where(dark, (u - DARK[0]) / (DARK[1] - DARK[0]), u / LIGHT[1])
    x, z = r * REACH * np.sin(turn), r * REACH * np.cos(turn)
    far, wide = _far(np, x, z, MAINS + TWIGS)
    grain = noise(np, r, v, (5, 14), 4, 3)
    # Light. Hot along the middle of a fissure, a glow on its lips, a breath of red on the slabs.
    core = np.clip(-far / wide, 0, 1)
    lips = np.exp(-np.maximum(far, 0) / .16)
    air = np.exp(-np.maximum(far, 0) / .95) * (.65 + .7 * grain)
    light = np.maximum.reduce([np.where(far < 0, .62 + .38 * core ** .7, 0), .5 * lips, .56 * air, .1 + .1 * grain])
    # The rim. Its outside is a clean line on the damage radius, its inside broken glass that points inward.
    rng, teeth = random.Random(12), np.full(r.shape, .026)
    for _ in range(34):
        at, half, deep = rng.uniform(0, 2 * math.pi), rng.uniform(.03, .11), rng.uniform(.05, .17)
        off = np.angle(np.exp(1j * (turn - at)))
        teeth = np.maximum(teeth, deep * np.clip(1 - np.where(off > 0, off / half, -off / (.45 * half)), 0, 1))
    line = np.clip((r - (1 - teeth)) / .008, 0, 1)
    light = np.maximum(light, line * np.where(r > .968, 1., .60 + .3 * np.clip((r - .82) / .15, 0, 1)))
    # Black cracks, a little wider than the light in them, and soot along them.
    crack = np.clip((.07 - far) / .06, 0, 1)
    soot = .34 * np.exp(-np.maximum(far - .05, 0) / .35) * (.4 + .9 * grain)
    lit = np.clip((far + .10) / .05, 0, 1) * np.clip((.07 - far) / .04, 0, 1) * (np.sin(turn - .8) > 0)      # a pale broken lip
    return np.where(dark, np.where(crack > .5, .94 + .06 * lit, .94), light), np.where(dark, np.maximum(crack, soot) * (r < 1), r <= 1)


def _floor_time(np, tick, u):
    dark, r = u > .49, np.where(u > .49, (u - DARK[0]) / (DARK[1] - DARK[0]), u / LIGHT[1])
    opens = tick > r * 2.2                                          # the cracks run out to the rim in two ticks
    climb = np.clip((tick / DELAY * 1.04 - r) / .16, 0, 1)            # and the light follows, on the rim when it bursts
    swell = np.clip(tick / DELAY, 0, 1) ** 1.5
    beat = .03 * np.sin(tick * 2.4) * swell
    warns = opens * (.40 + .30 * climb + .12 * swell * climb + beat)
    edge = np.clip((r - .80) / .14, 0, 1)                            # the rim never waits for the light
    warns = np.maximum(warns, edge * np.clip(tick / 1.5, 0, 1) * (.72 + .12 * swell))
    after = np.interp(tick - DELAY, (0, .4, 2.5, 5, 9, 15), (.9, 1, .86, .5, .2, 0))
    after = np.where(r > .93, np.interp(tick - DELAY, (0, .4, 2, 4.5), (.98, 1, .8, 0)), after)     # the rim goes first: it is over
    return np.where(dark, opens * 1., np.where(tick < DELAY, warns, .86 * after))


# The crystals. One picture with a strip along u for each thing that has a time of its own, and four shapes along v.
TALL, STUB, SPRAY = (.0, .30), (.32, .40), (.82, 1.)
LIFTS = tuple((.425 + .077 * i, .425 + .077 * i + .07) for i in range(5))
LIFT_STEP = 2.4                             # ticks a loose shard stays on each step of its way up


def _shard(np, s, x, wide, bulge, tip, seed):
    """(level, cover) of one crystal. s runs from the root to the tip, x across it from -1 to 1."""
    x = x - tip * s ** 1.5
    half = wide * np.interp(s, (0, bulge, .93, 1), (.50, 1, .30, 0)) * (1 + .05 * np.sin(s * 23 + seed) + .04 * np.sign(np.sin(s * 11 + 2 * seed)))
    across = x / np.maximum(half, 1e-3)
    ridge, back = -.22 + .3 * np.sin(s * 3 + seed), .5 + .12 * np.sin(s * 5 + seed)
    level = np.where(across < ridge, .68, np.where(across < back, .78, .60))
    level = level + .05 * np.sin(s * 17 + 3 * across + seed) * (np.abs(across - .2) > .2)     # flaws inside
    level = np.where(np.abs(across - ridge) < .09, .93, level)                                # the lit ridge
    level = np.where((across < -.88) | (s > .95), .86, level)                                 # and one bright side
    level = np.where(across > .9, .57, level)
    return np.clip(level + .08 * (1 - s) ** 4, .56, 1), np.clip((half - np.abs(x)) / .035, 0, 1) * (s < 1) * np.clip((s - .02 - .09 * np.abs(across + .2)) / .015, 0, 1)


def _glass(np, u, v):
    level, cover = np.zeros(u.shape), np.zeros(u.shape)
    kind, x = np.clip((v * 4).astype(int), 0, 3), (v * 4 % 1 - .5) * 2.15

    def inside(strip):
        return (u >= strip[0]) & (u < strip[1]), np.clip((u - strip[0]) / (strip[1] - strip[0]) * 1.04 - .02, 0, 1)
    here, s = inside(TALL)
    for k, (wide, bulge, tip) in enumerate(((.80, .30, .10), (.62, .42, -.22), (.74, .22, .26), (.56, .36, -.05))):
        a, c = _shard(np, s, x, wide, bulge, tip, k * 2.1)
        level, cover = np.where(here & (kind == k), a, level), np.where(here & (kind == k), c, cover)
    # Stubs: the roots of the same crystals, snapped off. Dull, with one paler broken face.
    here, s = inside(STUB)
    side, split = np.where(kind % 2, 1, -1), -.2 + .15 * kind
    snapped = np.where(side * x < split, .88 - .5 * np.abs(side * x - split), .50 - .30 * (side * x - split)) + .05 * np.sin(x * 14 + kind)
    half = .78 - .30 * s
    dull = np.where(side * x < split, .935, .975)
    dull = np.where(np.abs(s - snapped) < .11, 1., dull)
    c = np.clip((snapped - s) / .08, 0, 1) * np.clip((half - np.abs(x)) / .05, 0, 1)
    level, cover = np.where(here, dull, level), np.where(here, c, cover)
    # Loose shards, the same four on every step.
    for i, strip in enumerate(LIFTS):
        here, s = inside(strip)
        t, y = kind * 1.3 + i * .5, s * 2 - 1
        a, b = x * np.cos(t) + y * np.sin(t), -x * np.sin(t) + y * np.cos(t)
        c = np.clip((.80 - np.abs(a) / .42 - np.abs(b + .15 * a)) / .12, 0, 1)
        level, cover = np.where(here, np.where(a > .05, .88, .72), level), np.where(here, c, cover)
    # Glass dust: many splinters, dense at the foot and thin at the top.
    here, s = inside(SPRAY)
    rng = np.random.default_rng(5)
    for h, m, size, t in zip(rng.random(150) ** 1.25, rng.random(150), .011 + .040 * rng.random(150) ** 3, rng.random(150) * 3.2):
        dx, dy = (v - m) * 1.0, (s - h) * 1.0
        a, b = dx * np.cos(t) + dy * np.sin(t), -dx * np.sin(t) + dy * np.cos(t)
        c = np.clip((1 - np.abs(a) / (size * .45) - np.abs(b) / (size * 1.6)) * 4, 0, 1) * here
        level, cover = np.where(c > cover * here, np.where(a > 0, .95, .72), level), np.maximum(cover, c)
    return level, cover


def _glass_time(np, tick, u):
    def along(strip):
        return (u >= strip[0] - .01) & (u < strip[1] + .01), (u - strip[0]) / (strip[1] - strip[0])
    here, s = along(TALL)
    up = np.interp(tick, (DELAY - 1, DELAY - .1), (-.2, 1.2))
    breaks = np.interp(tick, (SHATTERS, SHATTERS + 1.2), (1.25, -.2))       # it goes from the tip down
    glows = np.interp(tick - DELAY, (0, 1.5, 6), (.86, .86, .74))
    out = here * np.clip((np.minimum(up, breaks) - s) * 9, 0, 1) * glows
    here, s = along(STUB)
    out = np.where(here, (tick > SHATTERS + .3) * 1., out)
    for i, strip in enumerate(LIFTS):
        here, s = along(strip)
        begins = 1.5 + i * LIFT_STEP
        shows = (tick >= begins) & (tick < min(begins + LIFT_STEP, DELAY + .6))
        out = np.where(here, shows * (.66 + .04 * i + .05 * np.sin(tick * 4 + i)), out)
    here, s = along(SPRAY)
    age = tick - SHATTERS
    front, tail = np.interp(age, (0, 1.2, 3, 8), (0, .6, .95, 1.1)), np.interp(age, (1, 4, 8), (-.3, .3, .8))
    window = np.clip((front - s) * 6, 0, 1) * np.clip((s - tail) * 5, 0, 1) * (age > 0)
    return np.where(here, window * np.interp(age, (0, 3, 5, 8), (.86, .74, .55, 0)), out)


def _card(at, wide, tall, turn, u, v, lean=(0., 0.)):
    """An upright card whose top leans over by `lean`, for the strip `u` of the picture."""
    a, b = math.cos(turn) * wide / 2, math.sin(turn) * wide / 2
    x, y, z = at
    return (tuple((x + s * a + h * lean[0], y + h * tall, z + s * b + h * lean[1]) for s in (-1, 1) for h in (0, 1)),
            tuple((p, q) for q in v for p in (u[0] + .004, u[1] - .004)))


def _grove():
    """Crystals, their stubs, loose shards and glass dust, all standing on the fissures."""
    rng, cards = random.Random(4), []
    faces = -math.pi / 4                    # a card with this turn faces the camera

    def fourth(k):
        return k / 4 + .004, (k + 1) / 4 - .004

    def spot(way, want):
        """Where a fissure is `want` units from the middle."""
        return min(((x0 + (x1 - x0) * f / 8, z0 + (z1 - z0) * f / 8) for (x0, z0, _), (x1, z1, _) in zip(way, way[1:]) for f in range(9)),
                   key=lambda p: abs(math.hypot(*p) - want))
    # (which fissure, how far out, height, width, sideways). They stand in clumps: one tall crystal, short ones at its foot.
    for n, (way, want, tall, wide, aside) in enumerate((
            (0, 2.7, 6.9, 1.9, 0), (0, 3.6, 3.6, 1.2, .7), (0, 5.0, 2.3, .9, 0), (1, 4.4, 4.7, 1.4, 0), (1, 5.1, 2.6, 1.0, -.5),
            (2, 3.4, 3.2, 1.1, 0), (3, 3.6, 6.2, 1.7, 0), (3, 4.6, 3.7, 1.2, -.6), (4, 5.0, 3.0, 1.1, 0), (4, 2.4, 4.2, 1.3, 0),
            (5, 3.9, 5.4, 1.5, 0), (5, 4.9, 2.8, 1.0, .6), (6, 3.0, 3.4, 1.1, 0), (6, 4.9, 4.0, 1.3, 0))):
        x, z = spot(MAINS[way], want)
        r = math.hypot(x, z)
        x, z = x + aside * z / r, z - aside * x / r
        tilt = rng.uniform(.10, .38) * tall * (1.2 if aside else 1) * min(1., (REACH + .7 - r) / 2)
        lean = (tilt * x / r + rng.uniform(-.5, .5), tilt * z / r + rng.uniform(-.5, .5))
        turn, look = faces + rng.uniform(-.25, .25), n % 4
        for k in ((-.6, .6) if tall > 4.5 else (0.,)):
            cards.append(_card((x, -.05, z), wide * 1.15, tall, turn + k, TALL, fourth(look), lean))
        if tall > 2.9:
            cards.append(_card((x, -.05, z), wide * 1.25, .75 + .17 * tall, turn, STUB, fourth(look), (lean[0] * .2, lean[1] * .2)))
        if tall > 4:
            cards.append(_card((x, .1, z), 3.6, 5., turn, SPRAY, (.02, .98) if n % 2 else (.98, .02), (lean[0] * .8, lean[1] * .8)))
    for n in range(8):
        x, z = spot(MAINS[n * 3 % 7], (4.6, 2.6, 3.9, 5.2, 3.2, 4.9, 2.2, 5.0)[n])
        high, size = rng.uniform(1.6, 3.2), rng.uniform(1.0, 1.7)
        for i, strip in enumerate(LIFTS):
            y = .1 + high * ((i + 1) / len(LIFTS)) ** 1.4
            cards.append(_card((x + rng.uniform(-.13, .13), y, z + rng.uniform(-.13, .13)), size, size, faces, strip, fourth(n % 4)))
    # The mesh is drawn in this order, so the far ones come first.
    return tuple(sorted(cards, key=lambda c: sum(p[0] + p[2] for p in c[0])))


def _smear(np, u, v):
    """The light the point drags behind it: u from the point to the tail, v across."""
    streak = noise(np, u * .5, v, (3, 14), 3, 6)
    y = np.abs(v * 2 - 1) / np.maximum(1 - .75 * u, .05)
    return np.clip((1 - y) * 1.3, 0, 1) * (.55 + .6 * streak) * np.clip((1 - u) * 1.6, 0, 1) * np.clip(u * 9, 0, 1), np.clip((1 - y) * 3, 0, 1)


def _smear_time(np, tick, u):
    long, short = np.interp(tick, (0, 2.5), (.15, 1.1)), np.interp(tick, (3, 7), (0, 1))       # it stretches, then thins from the tail
    return np.clip((long - u) * 6, 0, 1) * np.clip((1.15 - short * 1.2 - u) * 4, 0, 1) * np.interp(tick, (0, 5, 8), (1, .8, 0))


def _streak(across, tall):
    """From the point of the crystal in the air to the ground it left: a card `across` wide and `tall` high."""
    ends = (0., 3.6, .3), (0., 1.0, -8.)
    return (tuple((x + s * across / 2, y + s * tall / 2, z) for s in (-1, 1) for x, y, z in ends),
            tuple((p, q) for q in (.02, .98) for p in (.02, .98)))


CRYSTAL = 'data/hd/vfx/meshes/missiles/world_stone_chip/'    # what falls from the walls of the Worldstone Chamber in stock
CHIP = {'mesh': CRYSTAL + 'world_stone_chip_04.model', **{k: f'{CRYSTAL}worldcrystal04_{k}.texture' for k in ('alb', 'nrm', 'orm')}}

OWN = 'rmob/shardhung_'
SLIVER = 'data/hd/vfx/meshes/FX_Mesh_iceshard_b.model'

ART = {
    'web': Picture(reach=1, paint=_floor, when=_floor_time, lasts=SHOWS, out=14, solid=False, pixels=(512, 512), columns=128,
                   ramp=((0, '240206'), (.2, '5A0810'), (.42, 'A81420'), (.6, 'E8303A'), (.74, 'FF7058'), (.86, 'FFE6D2'), (.885, 'FFE6D2'),
                         (.905, '0A0405'), (.95, '0A0405'), (1, '3A2224')),
                   cards=_disc(DARK, 28) + _disc(LIGHT, 28)),
    'grove': Picture(reach=1, paint=_glass, when=_glass_time, lasts=SHOWS, out=14, solid=False, pixels=(512, 512), columns=256,
                     ramp=((0, '3A040A'), (.46, '5E0812'), (.56, 'A0121E'), (.66, 'E0303A'), (.75, 'FF7A62'), (.86, 'FFE6D2'), (.885, 'FFE6D2'),
                           (.91, '2E1216'), (.945, '2E1216'), (.965, '16090B'), (1, '5A3A3C')),
                     cards=_grove()),
    # Two crossed streaks from the point down and back to where it came from.
    'smear': Picture(reach=1, paint=_smear, when=_smear_time, lasts=8, solid=False, pixels=(128, 64), columns=32,
                     ramp=((0, '4A0610'), (.35, 'B01624'), (.7, 'FF5A46'), (1, 'FFD8C0')),
                     cards=(_streak(1.5, 0.), _streak(0., 1.9))),
    # Real splinters of the Worldstone that fly, fall and lie there for a moment.
    'glass': Stock('character/enemy/boneprison1/boneprison_skill1_debris', lasts=75, paths={
        'vfx_lava_rock_small': CHIP['mesh'], 'act4_lava_stone01_ALB': CHIP['alb'], 'act4_lava_stone01_NRM': CHIP['nrm'],
        'enemy_claygolem_rock_NRM': CHIP['nrm'], 'enemy_claygolem_rock_ORM': CHIP['orm']}),
    # A small spray of slivers with a puff of stone dust, where the point tears itself out.
    'slivers': Stock('character/hit_react/vfx_attacksuccess_point_bone', lasts=50, paths={
        **{f'FX_Mesh_boneFrag0{i}': SLIVER for i in (1, 3, 4)}, 'FX_T_bone_ORM': CHIP['orm']},
        edits=({'op': 'path', 'layer': 'bits', 'name': 'Diffuse.DiffuseMap', 'value': CHIP['alb']},)),
    # Glass thrown up by the burst itself, on both circles. Its stock delay of a tenth of a second becomes the warning.
    'shower': Stock('character/enemy/necroskeleton/vfx_necroskeleton_skill1_resurrection', lasts=75, edits=(
        {'op': 'const', 'layer': 'EventDelay', 'from': [10], 'to': [25 / DELAY]},
        {'op': 'feature', 'layer': 'Dust', 'name': 'EnableRendering', 'on': False},
        {'op': 'path', 'layer': 'Rocks', 'name': 'Blend.TextureBase', 'value': CHIP['alb']})),
    'mark': Layers((('web', (0, .15, 0), True), ('grove', (0, 0, 0), True), ('shower', (0, .2, 0), True))),
    # The one real light of a cast. It climbs with the warning, jumps with the burst and is gone before the monster is.
    'lamp': Lamp(color='FF3A2C', reach=13, lasts=DELAY + 11, levels=((0, .05), (6, .22), (DELAY - 1, .5), (DELAY, 1.5), (DELAY + 3, .8), (DELAY + 11, 0))),
    'flash': Glow(size=(10, 7), grows=1, color='FF6A50', lasts=9),
}
SOUNDS = {'signature': {LANDS: 'object_glass_break_hd2', LANDS + DELAY: 'siege_beast_stomp_hd3', LANDS + SHATTERS: 'object_glass_break_hd1'}}


def effects(burst):
    # Everything a hero must read is in the missiles. A stagger or a death can only take these extras away.
    return {'signature': [
        burst(LEAVES, OWN + 'slivers', 'root', y=.3, dropped=True),
        burst(LEAVES + 1, OWN + 'smear', 'root', until=LANDS),
        burst(LANDS, OWN + 'lamp', 'root', y=1.6, dropped=True),
        burst(LANDS + DELAY, OWN + 'glass', 'root', y=.2, dropped=True),
        burst(LANDS + DELAY, OWN + 'flash', 'root', y=1.6, dropped=True)]}


def build(kit):
    # Lies still, and when its time is up hurts everyone within sHitPar1 subtiles, once, as a meteor does.
    kit.missile('vampiremeteorcenter', 'mark', {
        'Skill': '@break', 'Range': DELAY, 'sHitPar1': RADIUS, 'HitSubMissile1': '', 'pCltDoFunc': 1, 'pCltHitFunc': '',
        **{f'CltParam{i}': '' for i in (1, 2, 3)}, **{f'cHitPar{i}': '' for i in (1, 2, 3)}, 'Light': '',
        **{f'CltSubMissile{i}': '' for i in (1, 2)}, **{f'CltHitSubMissile{i}': '' for i in (1, 2, 3, 4)}}, unit='rmob_shardhung_mark')
    # The leap casts it by its row number, and the game refuses a skill without ItemEffect.
    number = kit.skills.next_index
    levels = {f'{e}Lev{n}': '' for e in ('EMin', 'EMax') for n in range(1, 6)}
    kit.skill('KorlicEruption', 'break', {
        'srvmissilea': '@mark', 'cltmissilea': '@mark', 'ItemEffect': 1, 'localdelay': '', 'LineOfSight': '', 'SearchOpenXY': '',
        'stsound': '', 'castoverlay': '', 'ItemCastOverlay': '', **levels, 'EType': 'mag', 'EMin': 180, 'EMax': 270, 'HitShift': 8,
        **{f'calc{i}': '' for i in (1, 2, 5, 6)}, 'Param1': '', 'Param2': ''})
    # Korlic's leap: it lands on the spot where the hero stood. Its own blow does nothing.
    kit.skill("Korlic's Leap Attack", 'plunge', {
        'srvmissilea': '', 'cltmissilea': '', 'srvoverlay': '', 'stsoundclass': '', 'itypea1': '', 'durability': '',
        'calc1': 0, 'calc5': number, 'calc6': 1, 'Param3': '', 'Param4': '', 'Param5': 8, 'Param7': 350, 'Param8': '',
        'ToHit': '', 'LevToHit': '', 'SrcDam': '', 'MinDam': '', 'MaxDam': '', 'DmgSymPerCalc': '',
        **{f'{e}LevDam{n}': '' for e in ('Min', 'Max') for n in range(1, 6)}})
