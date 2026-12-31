"""Own effect files for map monsters: pictures on the ground, a glow, and repainted missiles.

A module lists them in ART. Each becomes the particle effect 'rmob/<key>_<name>':

    ART = {'circle': Count(radius=7.5, beats=(10, 22, 34, 46, 56)), 'crack': Crack(radius=4),
           'glow': Glow(size=(1.5, 2), grows=66),
           'mine': Tooth(radius=1.5, live=15), 'line': Arc(radius=4.5, hot=17),
           'lamp': Lamp(color='D98A2B', reach=8, lasts=24), 'cut': Blade(drop=9),
           'slag': Picture(reach=2, paint=slag, when=cooling, ramp=((0, '000000'), (1, 'FFFFFF')), lasts=75, height=.2),
           'ring': Missile('blue_nova_b', gradients=('FX_T_lightningGrad_01',), colors='140A00 FFFFF0')}

One effect holds all its steps, so it costs one timeline event and a stagger or death ends it
whole. Show it with burst(tick, name, joint, until=tick). All sizes are true sizes in the game,
whatever the unit's SCALE is: see EFFECTS_TAKE_UNIT_SCALE. A Missile, a Tooth, a Blade or a Picture with
a `height` also writes the HD unit 'rmob_<key>_<name>', for kit.missile(..., unit=...).

Real particles come from the game: a Stock is one of its 1,900 effects with our colours, sizes and
curves. Layers put several effects into one missile unit, as the stock ground fires do. A Picture
with `flow` keeps moving: sand that runs, slag that creeps.

    'grit': Stock('character/enemy/sandmaggot1/vfx_sandmaggot_skill1', colors={'T_FX_x_gradient': '20140A F0D7A2'})
    'front': Layers((('cut',), ('grit', (0, .3, -1)), ('missiles/x/vfx_y', (0, 1, 0), True)), flies=True)

`--out <folder>` builds somewhere else and touches nothing in the mod. _preview.py draws the result.

How a picture changes with time: it is drawn by the Battle Orders overlay, which slides one
texture over a mesh, multiplies it with a second one and looks the result up in a colour
ramp. We slide a table whose rows are ticks over a still picture. Its speeds, tint and noise
are taken out, and so is the second layer it draws on PC. The game's own pixel shader
(ps_popcorn_uber_mesh_p) sets the opacity to cover x brightness, or to the cover alone when
AlphaMask.AlphaOnly is on. Floor pictures use the second rule and a Blade the first.

    C:/Python314/python.exe scripts/maps/mobs/_art.py [key ...] [--check]

Needs numpy, the d2rr-models repo for its texture encoder, and the extracted game
(D2R_STOCK_DATA, and D2RR_MODELS if it is not in C:/dev/d2r).
"""
from dataclasses import dataclass
from pathlib import Path
import json
import os
import struct

UNITS = 2.          # HD units in one subtile
SIZE = 512          # pixels
LIFE = 100          # ticks an effect could last. until= ends it sooner, also when the clip runs slow
ROWS = .96          # part of the time table in use, so that its last row never blends into its first
PICTURE = 'overlays/common/battleorderscast/vfx_battle_orders_start'
SPARE_LAYER = 'data/hd/vfx/textures/noise/T_FX_smokey_02.texture'  # only the second layer uses it
GLOW = 'character/enemy/ancientbarb1/vfx_ancientbarb_glowon'  # pale gold, held by a clip in stock too
GOLD = .955, .748       # its green and blue. Its red is 1
LAMP = 'character/enemy/crownest1/skill1/vfx_crowsnest_skill1_glow'  # a real light, one second long
FLYER = 'bone_spear'    # an HD missile unit that turns with its flight. +z is ahead
MODEL_INDEX = 'hd/model_lod_desc'   # a model missing from its .bin is never drawn
WHITE = 'data/hd/vfx/textures/default/White.texture'
# Stock flat meshes with the picture laid straight over them, and half their width.
RING_MESH = 'data/hd/vfx/meshes/overlay/aura_defiance_front/fx_mesh_defiance.model', 3.0      # hole up to half way
SHEET_MESH = 'data/hd/vfx/meshes/objects/shrines_healthmana/vfx_mesh_healthmana_plane.model', 1.6148
RIM = .94           # the circle's edge in the picture: the ring mesh has twelve sides, 0.966 at the flats


@dataclass(frozen=True)
class Count:
    """A circle on the ground whose outer edge lies `radius` subtiles from the joint. It has a
    mark for each of `beats`, ticks after the start, and each lights on its beat and stays lit.
    The first mark is in front, the rest follow to its left."""
    radius: float
    beats: tuple
    edge: str = '0A0500'    # outline, for light floors
    line: str = 'FFDB7A'
    empty: str = '4A2C08'
    lit: str = 'FFFFF0'

    mesh = RING_MESH
    fade = 3                # ticks to appear
    reach = property(lambda self: self.radius * UNITS / RIM)
    # A picture's brightness from 0 to 1 picks the colour. A mark halves until its beat.
    ramp = property(lambda self: ((0, self.edge), (.06, self.edge), (.11, self.line), (.36, self.line),
                                  (.41, self.empty), (.66, self.empty), (.74, self.lit), (1, self.lit)))


@dataclass(frozen=True)
class Crack:
    """One crack through paving, up to `radius` subtiles long each way. It glows for a moment,
    then cools until tick `cold`."""
    radius: float
    cold: int = 12
    dark: str = '0A0705'
    warm: str = 'B8801C'
    hot: str = 'FFFFF0'
    seed: int = 1

    mesh = SHEET_MESH
    fade = 0
    reach = property(lambda self: self.radius * UNITS)
    ramp = property(lambda self: ((0, self.dark), (.12, self.dark), (.5, self.warm), (.85, self.hot), (1, self.hot)))


@dataclass(frozen=True)
class Tooth:
    """A mine that lies on the ground as a missile: a molar in a scorched spot, `radius` subtiles
    wide each way. Until tick `live` it is ivory. On that tick it turns ember at once, a ring and
    four roots light up around it, and all of it pulses every `pulse` ticks."""
    radius: float
    live: int
    pulse: int = 25
    scorch: str = '100B08'
    ivory: tuple = ('8C8064', 'EADFBE')     # grooves, crown
    ember: tuple = ('C23A08', 'FF8A1E')     # ring and roots, dim and bright
    core: tuple = ('F04E08', 'FFA63A')      # crown, dim and bright, never pale

    mesh = SHEET_MESH
    fade = 2
    reach = property(lambda self: self.radius * UNITS / RIM)
    # Before `live` the picture shows at 0.4 of its brightness, after it at 0.86 to 1. The crown
    # stands at .85 to 1 and the ring at .7, so nothing ever shows a colour between two lines.
    ramp = property(lambda self: ((0, self.scorch), (.3, self.scorch), (.335, self.ivory[0]), (.4, self.ivory[1]),
                                  (.45, self.ivory[1]), (.5, self.scorch), (.56, self.ember[0]), (.6, self.ember[0]),
                                  (.7, self.ember[1]), (.72, self.core[0]), (1, self.core[1])))


@dataclass(frozen=True)
class Arc:
    """A line in the sand in front of the monster, `radius` subtiles from the joint: the danger
    starts behind it. It is quiet until tick `hot` and bright from then on. It fades out
    between `width` and `width` + 25 degrees to each side."""
    radius: float
    hot: int
    width: int = 50
    edge: str = '140C06'
    scuff: str = '2E2012'
    quiet: str = 'C4AC78'
    bright: str = 'FFC45A'

    mesh = SHEET_MESH
    fade = 4
    reach = property(lambda self: self.radius * UNITS + 3)
    # The scuffed sand stands at .2, the outline at 0 and the line at .7. All of it shows at half until `hot`.
    ramp = property(lambda self: ((0, self.edge), (.04, self.edge), (.08, self.scuff), (.24, self.scuff),
                                  (.3, self.quiet), (.4, self.quiet), (.6, self.bright), (1, self.bright)))


@dataclass(frozen=True)
class Blade:
    """A crescent that flies as a missile, `width` subtiles across. Until tick `drop` it is high and
    pale, with a shadow on the ground under it. Then it falls to the knee within two ticks, turns dark
    with a bright edge, and drags dust along the ground.

    It is one mesh of flat pieces. Each piece has a strip of the picture of its own, and so a
    column of the time table that decides when it shows."""
    drop: int
    width: float = 2.
    high: float = 7.4       # HD units above the ground
    low: float = 1.2
    pale: str = 'EFE3C4'
    shade: str = '120C07'
    dust: str = '8A7452'     # dim: effects are not shaded, so a light one glows on a dark floor
    dark: str = '33200F'
    edge: str = 'FFE9B0'

    fade = 0
    size = 7.8              # HD units from the middle to the furthest point of the mesh
    # The level is both the colour and the opacity: .38 is the high blade, .5 a shadow, .66 dust,
    # .82 the low blade and 1 its edge.
    ramp = property(lambda self: ((0, self.pale), (.4, self.pale), (.44, self.shade), (.58, self.shade),
                                  (.63, self.dust), (.7, self.dust), (.78, self.dark), (.86, self.dark),
                                  (.95, self.edge), (1, self.edge)))

    @property
    def pieces(self):
        """(shape, half width across, back, front, height, first tick, last tick, level)"""
        half, drop = self.width * UNITS / 2 * 1.08, self.drop
        fall = self.high - self.low
        return (('blade', half, -1.4, 1.4, self.high, 1, drop - 2, .38),
                ('blade', half, -1.4, 1.4, self.high - .35 * fall, drop - 2, drop - 1, .38),
                ('blade', half, -1.4, 1.4, self.high - .75 * fall, drop - 1, drop, .82),
                ('edged', half, -1.4, 1.4, self.low, drop, LIFE, 1.),
                ('shade', half, -1.4, 1.4, .25, 1, drop, .47),
                ('shade', half * 1.1, -1.5, 1.6, .27, drop, LIFE, .57),
                ('trail', half, -3., .4, .29, drop, LIFE, .66),
                ('burst', half * 1.5, -2.6, 2.6, .31, drop - .3, drop + 4, .7))


@dataclass(frozen=True)
class Picture:
    """A picture of the creature's own, painted by its module. By default it lies flat, `reach` HD units
    each way from the joint. `paint(np, u, v)` gives (brightness, cover) over the picture, u from -1 to 1
    along x and v from -1 to 1 along z, the way the monster faces. `when(np, tick, u)` gives the factor
    on the brightness, so what changes with time can differ along u only. The product picks the colour
    from `ramp`, and with `solid` off the opacity too.

    `cards` puts it on other shapes: flat(), upright() and disc(). Then u and v run from 0 to 1. On a
    disc u is the distance from the middle, so rings can grow and shrink."""
    reach: float
    paint: object
    when: object
    ramp: tuple
    lasts: int = 100
    fade: int = 0           # ticks to appear
    out: int = 0            # ticks to vanish at the end
    solid: bool = True
    cards: tuple = ()
    pixels: tuple = (256, 256)
    columns: int = 128
    height: float = None    # as a missile: HD units above the ground
    flies: bool = False     # turns with the missile's flight. Otherwise it keeps the world's directions
    release: float = None   # seconds it glides from the joint in RELEASES onto its path
    stays: bool = False     # the missile's end does not remove it: it lasts its `lasts` ticks
    flow: tuple = (0., 0.)  # how many whole pictures the brightness drifts in its life, along u and v, while the
                            # cover stays put. Then the brightness must tile: see noise(). Keep it below 1 a second

    mesh = SHEET_MESH

    @property
    def size(self):
        return max(abs(c) for corners, _ in self.cards for p in corners for c in p)


def noise(np, u, v, cells=(4, 4), octaves=4, seed=1):
    """Cloudy noise from 0 to 1 that tiles over a whole picture. u and v must run 0 to 1 once over it, so on
    a picture without cards pass (u + 1) / 2. More cells one way make streaks along the other."""
    rng, total, weight = np.random.default_rng(seed), 0, 0
    for o in range(octaves):
        across, along = (max(1, round(c * 2 ** o)) for c in cells)
        grid = rng.random((along, across))
        x, y = u * across, v * along
        i, j = np.floor(x).astype(int), np.floor(y).astype(int)
        fx, fy = x - i, y - j
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        at = lambda a, b: grid[(j + b) % along, (i + a) % across]
        total = total + .5 ** o * ((at(0, 0) * (1 - fx) + at(1, 0) * fx) * (1 - fy) + (at(0, 1) * (1 - fx) + at(1, 1) * fx) * fy)
        weight += .5 ** o
    return np.clip((total / weight - .5) * 1.6 + .5, 0, 1)


def _quad(corners, places):
    """One card: its four corners and where each lies in the picture, 0 to 1. On the ground it faces up
    if the second corner is to the left of the first (+x) and the third ahead of it (+z)."""
    m = .02     # never sample over the picture's edge, where it would wrap
    return tuple(corners), tuple(tuple(min(max(p, m), 1 - m) for p in place) for place in places)


def flat(x, z, y=0., u=(0, 1), v=(0, 1), turned=False):
    """A card on the ground from x[0] to x[1] and z[0] to z[1], facing up. u runs along x and v
    along z, or `turned` u along z, for a picture that changes with time from back to front."""
    return _quad([(a, y, b) for b in z for a in x],
                 [(q, p) if turned else (p, q) for q in (u if turned else v) for p in (v if turned else u)])


def upright(at, width, tall, turn=0., u=(0, 1), v=(0, 1)):
    """A standing card: its foot's middle at `at`, turned by degrees. v runs from the foot to the top."""
    import math
    a, b = (f(math.radians(turn)) * width / 2 for f in (math.cos, math.sin))
    x, y, z = at
    return _quad([(x + s * a, y + h, z + s * b) for s in (-1, 1) for h in (0, tall)], [(p, q) for p in u for q in v])


def disc(radius, y=0., sectors=40, inner=0.):
    """A round picture from `inner` to `radius` HD units: u is the distance over `radius`, v goes once around."""
    import math
    def at(r, i):
        turn = 2 * math.pi * i / sectors
        return r * math.sin(turn), y, r * math.cos(turn)
    return tuple(_quad([at(r, k) for r in (inner, radius) for k in (i, i + 1)],
                       [(r / radius, k / sectors) for r in (inner, radius) for k in (i, i + 1)]) for i in range(sectors))


@dataclass(frozen=True)
class Glow:
    """A soft light that always faces the camera, `size` HD units wide and high.
    It starts at nothing and is brightest `grows` ticks later. Pale gold, or `color`,
    which must be a warm one: its brightest channel is red."""
    size: tuple
    grows: int
    color: str = None
    lasts: int = None       # ticks. Then it needs no until=, and lives on when its clip ends: see `outlives`


@dataclass(frozen=True)
class Lamp:
    """A real light that shines on the body and the floor, `reach` HD units far. It rises, is
    brightest at `peak` of its life and is gone after `lasts` ticks."""
    color: str
    reach: float
    lasts: int
    peak: float = .35
    power: float = 3000.    # 2000 for the crow's nest, 6000 for the catapult
    levels: tuple = ()      # optional (tick since spawn, relative intensity) keys with flat tangents


@dataclass(frozen=True)
class Missile:
    """The stock unit `base` below hd/missiles, its `gradients` (file stems) repainted with
    `colors`, dark to bright. Colors that are not in a gradient stay as they are."""
    base: str
    gradients: tuple
    colors: str
    meshes: tuple = ()      # (stock model, model to draw in its place) pairs, paths from data/
    height: float = None    # HD units above the ground, if not the stock unit's
    release: float = None   # seconds it takes to glide from the joint in RELEASES onto its path
    centered: bool = False  # discard a stock forward offset when the missile tracks a joint


@dataclass(frozen=True)
class Stock:
    """A stock particle effect (path below hd/vfx/particles, no ending) with changes. Real dust, sparks, smoke,
    debris and lights. Show it with burst() or as a part of Layers.

    `colors` repaints gradients: {file stem: 'dark ... bright'}. It only suits colour ramps. `paths` points any
    texture or model at another: {file stem: 'data/...' or the name of a Picture part, 'slag:b'}. `edits` are
    particle_fx recipe edits, see d2rr-models/vfx/README.md: sizes, speeds and life are constants of a layer.
    An effect that ends by itself needs no until=, so say how long it lasts at most in `lasts`. One that loops
    has no `lasts`, and its burst needs until=."""
    base: str
    colors: dict = None
    paths: dict = None
    edits: tuple = ()
    lasts: int = None


@dataclass(frozen=True)
class Layers:
    """The HD unit 'rmob_<key>_<name>' for a missile, made of several effects. A part is
    (own ART name or stock effect, (x, y, z) in HD units, stays, scale): with `stays` it finishes its own life when the
    missile is gone, so a trail or a burst fades instead of vanishing. The last three
    may be left out. Only one part should be a real light."""
    parts: tuple
    flies: bool = False     # turns with the missile's flight, +z ahead
    release: float = None   # seconds it glides from the joint in RELEASES onto its path


# ---------------------------------------------------------------------------
# Pictures
# ---------------------------------------------------------------------------

def paint(art):
    """(brightness, cover) of a picture, 0 to 1. Its half width is `art.reach` HD units, or 1 for a Blade."""
    import numpy as np
    if isinstance(art, Picture):
        across, along = ((np.arange(n) + .5) / n * (1 if art.cards else 2) - (0 if art.cards else 1)
                         for n in art.pixels)
        value, cover = art.paint(np, *np.meshgrid(across, along))
        return np.clip(value, 0, 1), np.clip(cover, 0, 1)
    # Keep 64 columns per blade strip, but a blade is only ~90 pixels wide
    # on screen. Use square 256px maps for mines and the caster arc.
    width, height = ((512, 128) if isinstance(art, Blade) else
                     (256, 256) if isinstance(art, (Arc, Tooth)) else (SIZE, SIZE))
    def axis(size):
        return ((np.arange(size * 2) + .5) / size - 1) * getattr(art, 'reach', 1)
    x, z = np.meshgrid(axis(width), axis(height))
    value, alpha = np.zeros(x.shape), np.zeros(x.shape)
    painter = {Count: _circle, Crack: _crack, Tooth: _tooth, Arc: _arc, Blade: _blade}[type(art)]
    for level, cover in painter(np, art, x, z):  # back to front
        cover = np.clip(cover, 0, 1)
        total = cover + alpha * (1 - cover)
        value = np.where(total > 0, (level * cover + value * alpha * (1 - cover)) / np.maximum(total, 1e-6), level)
        alpha = total

    # Average four samples a pixel, weighted by cover so that clear pixels count for nothing.
    def half(a):
        return (a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]) / 4
    a = half(alpha)
    return np.where(a > 1e-3, half(value * alpha) / np.maximum(a, 1e-6), half(value)), a


def times(art):
    """The time table: a row per moment, and a column per strip of the picture along x."""
    import numpy as np
    if isinstance(art, Picture):
        tick = ((np.arange(SIZE) + .5) / SIZE / ROWS * art.lasts)[:, None]
        u = ((np.arange(art.columns) + .5) / art.columns * (1 if art.cards else 2) - (0 if art.cards else 1))[None]
        table = np.clip(art.when(np, tick, u) * np.ones_like(u), 0, 1)
        return np.where(tick > art.lasts, table[:1], table)
    tick = ((np.arange(SIZE) + .5) / SIZE / ROWS * LIFE)[:, None]
    x = ((np.arange(128) + .5) / 64 - 1)[None] * getattr(art, 'reach', 1)
    if isinstance(art, Crack):
        table = np.clip((art.cold - tick) / (art.cold - 2), .04, 1) ** 1.5 * np.ones_like(x)
    elif isinstance(art, Tooth):
        x = x[:, :8]  # all columns are identical
        wave = .93 + .07 * np.cos(2 * np.pi * (tick - art.live) / art.pulse)
        table = np.where(tick >= art.live, wave, .4) * np.ones_like(x)
    elif isinstance(art, Arc):
        x = x[:, :8]
        table = np.where(tick >= art.hot, 1., .5) * np.ones_like(x)
    elif isinstance(art, Blade):
        begin, end = (np.array([p[i] for p in art.pieces])[_strip(np, art, x)] for i in (5, 6))
        rises = np.clip((tick - begin) / 2 + .5, 0, 1) if art.drop > 4 else 1
        table = np.where((tick >= begin) & (tick < end), np.where(begin == 1, rises, 1.), 0.)
    else:
        at = np.array([np.sin(_turn(np, art, n)) * _middle(art) for n in range(len(art.beats))])
        owner = np.abs(x[..., None] - at).argmin(-1)
        table = np.where(tick >= np.array(art.beats)[owner], 1., .5)
    # The last rows are never shown. They guard the first against the wrap.
    return np.where(tick > LIFE, table[:1], table)


def _strip(np, art, x):
    """Which piece of a Blade a column of its picture belongs to."""
    return np.clip(((x + 1) / 2 * len(art.pieces)).astype(int), 0, len(art.pieces) - 1)


def _turn(np, art, n):
    return 2 * np.pi * n / len(art.beats)


def _middle(art):
    return art.radius * UNITS - 2.35


def _circle(np, art, x, z):
    edge = art.radius * UNITS
    r, angle = np.hypot(x, z), np.arctan2(x, z)
    soft = art.reach / SIZE

    def band(inner, outer):
        return np.clip((r - inner) / soft + .5, 0, 1) * np.clip((outer - r) / soft + .5, 0, 1)
    # Brightness .02 is the outline, .25 the line, .92 the inside of a mark.
    layers = [(.25, .22 * np.clip((r - .78 * edge) / (.22 * edge), 0, 1) ** 2 * (r <= edge)),
              (.02, .8 * band(edge - 1.0, edge)), (.25, band(edge - .74, edge - .16))]
    for n in range(len(art.beats)):
        turn = angle - _turn(np, art, n)
        side, along = np.abs(r * np.sin(turn)), r * np.cos(turn)
        # A lozenge across the inside of the line, never past it.
        d = side / 1.15 + np.abs(along - _middle(art)) / 1.95
        d = np.where(along > 0, d, 9)
        for size, level, cover in ((1.2, .02, .85), (1., .25, 1), (.74, .92, 1)):
            layers.append((level, cover * np.clip((size - d) / (soft * 1.5) + .5, 0, 1) * (r <= edge)))
    return layers


def _crack(np, art, x, z):
    rng = np.random.default_rng(art.seed)
    dark, near = np.zeros(x.shape), np.zeros(x.shape)
    reach = art.reach * .96

    def branch(start, heading, length, width):
        at, steps = np.array(start, float), max(3, round(length / .7))
        for i in range(steps):
            bend = heading + rng.uniform(-.6, .6)
            end = at + length / steps * np.array([np.sin(bend), np.cos(bend)])
            step = end - at
            t = np.clip(((x - at[0]) * step[0] + (z - at[1]) * step[1]) / (step @ step), 0, 1)
            d = np.hypot(x - at[0] - t * step[0], z - at[1] - t * step[1])
            half = width * (1 - (i + t) / steps) + .03
            np.maximum(dark, np.clip((half - d) / .05 + .5, 0, 1), out=dark)
            np.maximum(near, np.exp(-(d / (half * 2.2 + .1)) ** 2) * (1 - .8 * (i + t) / steps), out=near)
            if width > .12 and 0 < i < steps - 2 and rng.random() < .45:
                branch(end, heading + rng.choice((-1, 1)) * rng.uniform(.5, 1.), length * .35, width * .5)
            at = end
    # One fracture that runs both ways under the fist, not a star.
    branch((0, 0), .5, reach, .3)
    branch((0, 0), .5 + np.pi + .25, reach * .85, .3)
    fade = np.clip((art.reach * .98 - np.hypot(x, z)) / .8, 0, 1)
    return [(.45, .55 * near * fade), (.92, .95 * dark * fade)]


def _tooth(np, art, x, z):
    edge, soft = art.radius * UNITS, art.reach / SIZE * 1.5
    r, angle = np.hypot(x, z), np.arctan2(x, z)

    def inside(d):
        return np.clip(d / soft + .5, 0, 1)
    ring = inside(r - (edge - .5)) * inside(edge - .06 - r)
    # Four roots, wide at the crown and pointed at the ring.
    turn = (angle + np.pi / 4) % (np.pi / 2) - np.pi / 4
    along, side = r * np.cos(turn), np.abs(r * np.sin(turn))
    roots = inside(.36 * np.clip((edge - .55 - along) / (edge - 1.4), 0, 1) - side) * (along > .5)
    # The crown is a rounded square, set between the roots. Two grooves divide it into cusps.
    u, v = np.abs(x + z) / 2 ** .5, np.abs(x - z) / 2 ** .5
    size = 1.12
    crown = inside(size - (u ** 4 + v ** 4) ** .25)
    groove = np.exp(-(np.minimum(u, v) / .13) ** 2)
    lobe = np.clip(1 - np.hypot(u - .52, v - .52) / .6, 0, 1)
    rim = np.clip(((u ** 4 + v ** 4) ** .25 - (size - .16)) / .16, 0, 1)
    level = np.clip(.9 + .1 * lobe - .1 * groove - .06 * rim, .84, 1)
    return [(.02, .82 * np.clip((edge - r) / .5, 0, 1)), (.7, ring), (.7, roots),
            (.02, inside(size + .14 - (u ** 4 + v ** 4) ** .25)), (level, crown)]


def _arc(np, art, x, z):
    radius, soft = art.radius * UNITS, art.reach / SIZE * 1.5
    r, angle = np.hypot(x, z), np.degrees(np.abs(np.arctan2(x, z)))
    side = np.clip((art.width + 25 - angle) / 25, 0, 1)
    rng = np.random.default_rng(3)
    turn = np.arctan2(x, z)
    streak = sum(a * np.sin(turn * f + p) for a, f, p in zip((.5, .3, .2), (61, 113, 197), rng.uniform(0, 6, 3)))

    def band(inner, outer):
        return np.clip((r - inner) / soft + .5, 0, 1) * np.clip((outer - r) / soft + .5, 0, 1)
    out = np.clip((r - radius) / 2.6, 0, 1)     # the sand is torn up on the dangerous side only
    return [(.2, .75 * side * (r > radius) * np.clip(1 - out * (1.25 + .5 * streak), 0, 1)),
            (.01, .85 * side * band(radius - .42, radius + .1)), (.7, side * band(radius - .3, radius))]


def _blade(np, art, x, z):
    """All pieces side by side. In a strip, x runs from its back to its front and z across it."""
    n = len(art.pieces)
    strip = _strip(np, art, x)
    ahead = np.clip((((x + 1) / 2 * n - strip) - .5) / .44, -1.2, 1.2)     # -1 back, 1 front, inside its margins
    across = np.clip(z / .96, -1.1, 1.1)
    value, cover = np.zeros(x.shape), np.zeros(x.shape)
    rng = np.random.default_rng(7)
    waves = [(f, p, a) for f, p, a in zip((9, 23, 41), rng.uniform(0, 6, 3), (.5, .3, .2))]
    streak = sum(a * np.sin(across * f + p) for f, p, a in waves)
    for i, (shape, half, back, front, _, _, _, level) in enumerate(art.pieces):
        here = strip == i
        w, d = across * half, (back + front) / 2 + ahead * (front - back) / 2     # HD units
        u = np.clip(np.abs(across) * 1.02, 0, 1)
        outer = 1.05 - 1.75 * u ** 2                    # the points trail behind the middle
        thick = 1.25 * np.sqrt(np.clip(1 - u ** 2, 0, 1)) + .02
        inside = np.clip(np.minimum(outer - d, d - outer + thick) / .07 + .5, 0, 1) * (np.abs(across) < .98)
        if shape == 'blade':
            c, v = inside * (.82 + .18 * streak), level
        elif shape == 'edged':
            c, v = inside, np.where(outer - d < .3, 1., .82)
        elif shape == 'shade':
            soft = np.clip(np.minimum(outer - d, d - outer + thick) / .35 + .35, 0, 1)
            c, v = soft * (np.abs(across) < .98), level
        elif shape == 'trail':
            gone = np.clip((d - back) / (front - back), 0, 1)
            c, v = gone ** 1.2 * np.clip(.55 + .6 * streak, 0, .8) * np.clip((1 - u) * 5, 0, 1) * (d < outer), level
        else:
            far = np.hypot(w / half, d / 2.6)
            ray = np.sin(np.arctan2(d, w) * 17 + 1) * .5 + .5
            c, v = np.clip((1 - far) * 3, 0, 1) * np.clip((far - .25) * 4, 0, 1) * (.3 + .4 * ray), level
        value, cover = np.where(here, v, value), np.where(here, c * (np.abs(ahead) <= 1), cover)
    return [(value, cover)]


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

def row(*values):
    """A constant as the effects store it: repeated until it fills eight floats."""
    return struct.pack('<8f', *(values * 8)[:8])


class Donor:
    """A compiled stock effect, opened far enough to change constants, curves and properties.

    The file is a header, a class table, objects and strings. The header's sixth number is the
    only offset, so an object may grow. The constants of a layer stand in its first object, again
    in the code that spawns a particle, and those of a movement twice in the code that runs it.
    """

    def __init__(self, name):
        from warden_fx import particles
        raw = (particles.BASE_DATA / f'hd/vfx/particles/{name}.particles').read_bytes()
        self.name, self.strings = name, particles.extract_particle_strings(raw)
        classes, end = struct.unpack_from('<2I', raw, 16)
        at = 28 + 8 * classes
        self.head, self.layers, self.objects = raw[:at], [], []
        while at < end:
            size, = struct.unpack_from('<I', raw, at)
            self.objects.append(raw[at + 4:at + 4 + size])
            at += 4 + size
        self.kinds = kinds = [self.strings[struct.unpack_from('<I', o, 1)[0]] for o in self.objects]
        layer = None
        for i, kind in enumerate(kinds):
            if kind == 'CLayerGraphCompileCache':
                layer = None
            elif kind == 'CLayerCompileCache':
                self.layers.append(layer := [])
            if layer is not None:
                layer.append(i)
        # Only the layers that draw something matter.
        self.layers = [l for l in self.layers if any(kinds[i].endswith('RendererProperty') for i in l)]

    def swap(self, layer, old, new, spawn=False):
        """Replace a constant, given to three decimals, in both of its places. With `spawn` it is
        one the layer sets when a particle starts, and the moving code may hold the same number."""
        if spawn:
            layer = layer[0], next(i for i in layer if self.kinds[i] == 'CCompilerBlobCache')
        exact = {e for i in layer for e in self._near(self.objects[i], old)}
        found = sum(self.objects[i].count(e) for i in layer for e in exact)
        if len(exact) != 1 or found != 2:
            raise ValueError(f'{self.name}: {old} stands in {found} places, not 2')
        for i in layer:
            self.objects[i] = self.objects[i].replace(*exact, row(*new))

    @staticmethod
    def _near(data, values):
        """The constants in `data` that round to `values`. They may start on any byte."""
        want = (*values,) * 8
        for start in range(4):
            floats = struct.unpack_from(f'<{(len(data) - start) // 4}f', data, start)
            for i in range(len(floats) - 7):
                if abs(floats[i] - want[0]) < 6e-4 and all(abs(a - b) < 6e-4 for a, b in zip(floats[i:i + 8], want)):
                    yield data[start + 4 * i:start + 4 * i + 32]

    def curve(self, layer, times, values):
        """Set the layer's only curve, using zero tangents at every key."""
        i, = [i for i in layer if self.kinds[i].endswith('_Curve')]
        body, count = self.objects[i], struct.pack('<I', 3)
        at = body.index(b'\x11\0' + count)
        n = len(times)
        if n != len(values) or n < 2 or times[0] != 0 or times[-1] != 1 or any(
                x >= y for x, y in zip(times, times[1:])):
            raise ValueError('curve needs increasing keys from 0 through 1')
        new = (struct.pack(f'<HI{n}f', 17, n, *times) + struct.pack(f'<HI{n}f', 18, n, *values)
               + struct.pack('<HI', 19, 2 * n) + bytes(8 * n))
        if at + 66 != len(body):
            raise ValueError(f'{self.name}: its curve does not have three points')
        self.objects[i] = body[:at] + new

    def setting(self, layer, name, value):
        """Set a property of the layer's renderer to a number, True or a file."""
        # Seven bytes of size class and field count, then the name (field 0), type (1), numbers (2), string (3).
        key = struct.pack('<HI', 0, self.strings.index(name))
        i, = [i for i in layer if self.kinds[i].endswith('RendererProperty') and self.objects[i][7:13] == key]
        head = self.objects[i][7:19]
        if isinstance(value, str):
            if value not in self.strings:
                self.strings.append(value)
            tail = struct.pack('<HI', 3, self.strings.index(value))
        elif value is True:
            tail = struct.pack('<H4i', 2, -1, -1, -1, -1)
        else:
            tail = struct.pack('<H4i', 2, value, 0, 0, 0)
        self.objects[i] = self.objects[i][:5] + struct.pack('<H', 3) + head + tail

    def uses(self, layer, file):
        index = struct.pack('<HI', 3, self.strings.index(file))
        return any(self.kinds[i].endswith('RendererProperty') and self.objects[i].endswith(index) for i in layer)

    def write(self):
        body = self.head + b''.join(struct.pack('<I', len(o)) + o for o in self.objects)
        body = body[:20] + struct.pack('<I', len(body)) + body[24:]
        return body + struct.pack('<I', len(self.strings)) + b''.join(
            bytes([len(s.encode())]) + s.encode() for s in self.strings)


def picture(art, stem, unit_scale=1.):
    """The effect that draws a picture at its true size on a unit whose effects grow by `unit_scale`.
    Its textures are <stem>_a (time), _b (picture), _c (cover), _d (ramp)."""
    own, life = isinstance(art, Blade) or bool(getattr(art, 'cards', ())), getattr(art, 'lasts', LIFE)
    donor, (mesh, half) = Donor(PICTURE), (_model(stem), 1.6) if own else art.mesh
    scale = (art.size if own else art.reach) / half / unit_scale
    for layer in donor.layers:
        if donor.uses(layer, SPARE_LAYER):
            donor.swap(layer, (1.2, 1, 1.2), (0,))
            continue
        donor.swap(layer, (1.2, 1, 1.2), (scale,))
        # Texture scale and speeds, across and down, of the first texture and then of the second.
        # A drift equal to a number that is still to be replaced would be replaced with it, so step aside.
        across, down = (d + .004 * any(abs(-d - n) < .002 for n in (.5, 1.8)) for d in getattr(art, 'flow', (0., 0.)))
        for old, new in ((1.5, 0.), (.2, 0.), (.8, ROWS), (-.65, 0. - across), (.5, 0. - down)):
            donor.swap(layer, (old,), (new,))
        donor.swap(layer, (6, 1, 0, 0), (1, 1, 0, 0))                   # both masks lie straight
        donor.swap(layer, (5, 1, 0, 0), (1, 1, 0, 0))
        donor.swap(layer, (1.8,), (1,))                                 # strength of the second texture
        donor.swap(layer, (1.176,), (25 / life,))                       # 1 / life in seconds. Last: it may equal any of the above
        out = getattr(art, 'out', 0)
        donor.curve(layer, (0, max(art.fade, 1) / life, *([1 - out / life] if out else []), 1),
                    (0 if art.fade else 1, 1, *([1, 0] if out else [1])))
        for name, value in (('General.Mesh', mesh), ('Transparency.Type', 2),  # alpha blend
                            ('Blend.TextureBase', f'{stem}_a.texture'), ('Blend.TextureBlend', f'{stem}_b.texture'),
                            ('BlendMask.Mask', WHITE), ('AlphaMask.Mask', f'{stem}_c.texture'),
                            ('Fresnel.Gradient', WHITE), ('GradientRemap.GradientMap', f'{stem}_d.texture')):
            donor.setting(layer, name, value)
        if getattr(art, 'solid', not own):     # otherwise the cover is multiplied by the brightness, and dark parts vanish
            donor.setting(layer, 'AlphaMask.AlphaOnly', True)
    return donor.write()


def _model(stem):
    return f'data/hd/vfx/meshes/rmob/{Path(stem).name}.model'


def _cards(art):
    """Every card of a Blade or a Picture: four corners with their places in the picture."""
    if isinstance(art, Picture):
        return [[(*at, *place) for at, place in zip(*card)] for card in art.cards]
    count = len(art.pieces)
    return [[(side * half, height, ahead, (i + .5 + u) / count, .5 + side * .48)
             for ahead, u in ((back, -.44), (front, .44)) for side in (-1, 1)]
            for i, (_, half, back, front, height, _, _, _) in enumerate(art.pieces)]


def mesh(art):
    """(model file, its box) for a picture on cards: the stock sheet with its points moved there."""
    import numpy as np
    from tempfile import TemporaryDirectory
    from d2rr.granny import check_written
    from d2rr.model import D2RModel
    from warden_art import _find
    source = _find(SHEET_MESH[0][5:].replace('.model', '_lod0.model'))
    model = D2RModel(str(source))
    layout = model.meshes[0].layout
    points, faces = [], []
    for card in _cards(art):
        first = len(points)
        points += card
        # Wound like the stock sheet, so that they face up.
        faces += [(first, first + 2, first + 1), (first + 1, first + 2, first + 3)]
    points, faces = np.array(points), np.array(faces, np.uint16)
    if len(points) > layout['vertices'] or faces.size > layout['index_count']:
        raise ValueError(f'{len(points) // 4} cards. The sheet has room for {layout["vertices"] // 4}')
    unit = art.size / 1.6
    section, at = layout['vertex_data_loc']
    data, stride = model.gf.sections[section], layout['vertex_stride']
    fields = {k: v['offset'] for k, v in layout['vertex_fields'].items()}
    for n in range(layout['vertices']):
        p = points[min(n, len(points) - 1)]     # the spare points lie on the last one
        o = at + n * stride
        place = np.round(p[:3] / unit / layout['vertex_scale'] * 32767).astype(int)
        struct.pack_into('<3h', data, o + fields['Position'], *place)
        struct.pack_into('<2e', data, o + fields['TextureCoordinates0'], *p[3:])
    section, at = layout['index_data_loc']
    every = np.zeros(layout['index_count'], np.uint16)
    every[:faces.size] = faces.ravel()
    model.gf.sections[section][at:at + every.nbytes] = every.tobytes()
    with TemporaryDirectory(prefix='mesh-') as tmp:
        file = Path(tmp) / 'mesh.model'
        model.gf.save(str(file))
        check_written(str(file))
        out = file.read_bytes()
    corners = points[:, :3] / unit
    return out, (*corners.min(0), *corners.max(0))


def _resize(index, row, box):
    """Write a new box over the old one, in the entry and in all its parts."""
    at = index.rec0 + 44 * row
    struct.pack_into('<6f', index.b, at + 4, *box)
    count, first = struct.unpack_from('<2I', index.b, at + 32)
    for lod in range(count):
        entry = at + 36 + first + 12 * lod
        _, parts, off = struct.unpack_from('<3I', index.b, entry)
        for part in range(parts):
            struct.pack_into('<6f', index.b, entry + 8 + off + 32 * part, *box)


def register(data, boxes, check=False):
    """List our meshes in the game's model index, as copies of the stock sheet's entry with their
    own box. Every other entry stays as it is. Returns the names that were missing or wrong."""
    from d2rr.lod_desc import LodDesc
    binary, text = data / f'{MODEL_INDEX}.bin', data / f'{MODEL_INDEX}.json'
    index, names = LodDesc(binary.read_bytes()), text.read_text(encoding='utf-8')
    like, changed = index.record(index.find(SHEET_MESH[0])), []
    for name, box in boxes.items():
        box = struct.unpack('<6f', struct.pack('<6f', *box))
        row = index.find(name)
        same = row is not None and index.record(row)['box'] == box
        if row is None:
            index.add(name, box, like['mask'], like['flags'],
                      [{**lod, 'items': [(box, *item[1:]) for item in lod['items']]} for lod in like['lods']])
        elif not same:
            _resize(index, row, box)
        if f'"{name}"' not in names:
            names = f'{names.rstrip()[:-1]},"{name}":{{"lods":{like["mask"]}}}}}'
        elif same:
            continue
        changed.append(name)
    if changed and not check:
        json.loads(names)
        binary.write_bytes(index.data())
        text.write_bytes(names.encode())
    return changed


def _linear(color):
    """A web colour as the plain numbers the effects use, with its brightest channel at 1."""
    rgb = [int(color[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    rgb = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in rgb]
    return [c / max(rgb) for c in rgb]


def lamp(art, unit_scale=1.):
    donor = Donor(LAMP)
    layer, = donor.layers
    donor.swap(layer, (1,), (25 / art.lasts,), spawn=True)
    donor.swap(layer, (.965, .694, .429, 1), (*_linear(art.color), 1), spawn=True)
    donor.swap(layer, (5,), (art.reach / unit_scale,), spawn=True)
    donor.swap(layer, (2000,), (art.power,))
    if art.levels:
        ticks, levels = zip(*art.levels)
        donor.curve(layer, tuple(t / art.lasts for t in ticks), levels)
    else:
        donor.curve(layer, (0, art.peak, 1), (0, 1, 0))
    return donor.write()


def glow(art, unit_scale=1.):
    donor = Donor(GLOW)
    for layer in donor.layers:
        life = art.lasts or LIFE
        donor.swap(layer, (.125,), (25 / life,))
        donor.swap(layer, (3.6, 6.75), [s / unit_scale for s in art.size])
        donor.curve(layer, (0, art.grows / life, *([1 - 6 / life] if art.lasts else []), 1),
                    (0, 1, *([1, 0] if art.lasts else [1])))
        for old, new in zip(GOLD, _linear(art.color)[1:] if art.color else ()):
            donor.swap(layer, (old,), (new,))
    return donor.write()


def _textures(art, texture, particles):
    import numpy as np

    def gray(a, fmt=61):  # both formats are read as plain numbers, not as colours
        a = np.round(np.clip(a, 0, 1) * 255).astype(np.uint8)
        return np.repeat(a[..., None], 4, -1), fmt
    value, cover = paint(art)
    from tempfile import TemporaryDirectory
    out = {}
    with TemporaryDirectory(prefix='floor-') as tmp:
        for name, (image, fmt), kept in (('a', gray(times(art), 31), {'alpha': 255, 'levels': 1}),
                                         ('b', gray(value), {'alpha': 255}), ('c', gray(cover), {})):
            file = Path(tmp) / name
            texture.encode_texture(image, fmt, **kept).write(str(file))
            out[name] = file.read_bytes()
    out['d'] = particles.make_rgba_ramp_texture(256, 16, [(t, tuple(bytes.fromhex(c))) for t, c in art.ramp])
    return out


def _missile(creature, name, art, stem, particles):
    from warden_art import _find, _ramp
    from warden_fx import encode
    unit = json.loads(_find(f'hd/missiles/{art.base}.json').read_text(encoding='utf-8-sig'))
    sources = [d['path'] for d in unit['dependencies']['particles']]
    if len(sources) != 1:
        raise ValueError(f'{art.base} uses {len(sources)} particle files. Pick a unit with one')
    raw, out, redirects = _find(sources[0][5:]).read_bytes(), {}, {}
    strings = particles.extract_particle_strings(raw)
    for n, gradient in enumerate(art.gradients):
        found = [s for s in strings if s.lower().endswith(f'/{gradient.lower()}.texture')]
        if len(found) != 1:
            raise ValueError(f'{art.base} has no gradient {gradient}. It uses '
                             + ', '.join(Path(s).stem for s in strings if s.lower().endswith('.texture')))
        path = f'hd/vfx/textures/{stem}_{chr(97 + n)}.texture'
        out[Path(path)] = particles.make_rgba_ramp_texture(256, 16, _ramp(art.colors))
        redirects[found[0]] = 'data/' + path
    path = f'hd/vfx/particles/{stem}.particles'
    out[Path(path)] = particles.redirect_particle_strings(raw, {**redirects, **dict(art.meshes)})
    unit = json.loads(json.dumps(unit).replace(json.dumps(sources[0]), json.dumps('data/' + path)))
    unit['name'] = f'{creature.id}_{name}'
    for ref in redirects.values():
        unit['dependencies']['textures'].append({'path': ref})
    for _, model in art.meshes:
        unit['dependencies']['models'].append({'path': model})
    _place(unit, art.height, art.release)
    if art.centered:
        for entity in unit['entities']:
            parts = {c['type']: c for c in entity['components']}
            if 'VfxDefinitionComponent' in parts:
                parts['TransformDefinitionComponent']['position'].update(x=0., z=0.)
                parts['VfxDefinitionComponent']['hardKillOnDestroy'] = True
    out[Path(f'hd/missiles/{unit["name"]}.json')] = encode(unit)
    return out


def _place(unit, height=None, release=None):
    """Set how high a missile unit draws its effect, and how long it glides from a release point."""
    effect, = [e for e in unit['entities'] if any(c['type'] == 'VfxDefinitionComponent' for c in e['components'])]

    def part(kind, **new):
        found = next((c for c in effect['components'] if c['type'] == kind), None)
        if found is None:
            found = {'type': kind, 'name': f'{effect["name"]}_{kind.removesuffix("Component")}', **new}
            effect['components'].append(found)
        return found
    if height is not None:
        part('TransformDefinitionComponent', position={'x': 0., 'y': 0., 'z': 0.},
             orientation={'x': 0., 'y': 0., 'z': 0., 'w': 1.}, scale={'x': 1., 'y': 1., 'z': 1.},
             inheritOnlyPosition=False)['position']['y'] = height
    if release is not None:
        part('TrackReleasePointDefinitionComponent', transitionTime=release)['transitionTime'] = release


def _mine(creature, name, stem, files, base='expansion_fire_spikes_ground', model=SHEET_MESH[0], height=.25,
          release=None, stays=False):
    """The HD unit that shows a picture for as long as its missile lives, or longer if it `stays`."""
    from warden_art import _find
    from warden_fx import encode
    unit = json.loads(_find(f'hd/missiles/{base}.json').read_text(encoding='utf-8-sig'))
    path = f'data/hd/vfx/particles/{stem}.particles'
    unit['name'] = f'{creature.id}_{name}'
    unit['dependencies'].update(particles=[{'path': path}], models=[{'path': model}],
                                textures=[{'path': f} for f in (*files, WHITE)])
    effect, = [c for e in unit['entities'] for c in e['components'] if c['type'] == 'VfxDefinitionComponent']
    effect.update(filename=path, hardKillOnDestroy=not stays)
    _place(unit, height, release)
    for c in (c for e in unit['entities'] for c in e['components'] if c['type'] == 'TransformDefinitionComponent'):
        c['position'].update(x=0., z=0.)
    return {Path(f'hd/missiles/{unit["name"]}.json'): encode(unit)}


def stock(jobs):
    """[bytes] for (Stock, stem) pairs, in one run of particle_fx."""
    from subprocess import run
    from tempfile import TemporaryDirectory
    from warden_art import _ramp
    from warden_fx import particles
    tool = Path(os.environ.get('D2RR_MODELS') or 'C:/dev/d2r/d2rr-models') / 'tools/particle_fx/bin/Release/net10.0/particle_fx.exe'
    out = []
    with TemporaryDirectory(prefix='stock-') as tmp:
        recipe, files = [], []
        for n, (art, _) in enumerate(jobs):
            source = particles.BASE_DATA / f'hd/vfx/particles/{art.base}.particles'
            if not source.is_file():
                raise ValueError(f'No stock effect {art.base}')
            files.append(Path(tmp) / f'{n}.particles' if art.edits else source)
            if art.edits:
                recipe.append({'source': str(source), 'out': str(files[-1]), 'edits': list(art.edits)})
        if recipe:
            (Path(tmp) / 'recipe.json').write_text(json.dumps({'effects': recipe}), encoding='utf-8')
            done = run([str(tool), 'build', str(Path(tmp) / 'recipe.json')], capture_output=True, text=True)
            if done.returncode:
                raise ValueError(f'particle_fx: {(done.stderr or done.stdout).strip()[:900]}')
        for (art, stem), file in zip(jobs, files):
            raw, made, redirects = file.read_bytes(), {}, {}
            strings = [s for s in particles.extract_particle_strings(raw) if s.lower().endswith(('.texture', '.model'))]

            def named(name):
                found = [s for s in strings if Path(s).stem.lower() == name.lower()]
                if not found:
                    raise ValueError(f'{art.base} has no {name}. It uses ' + ', '.join(sorted({Path(s).stem for s in strings})))
                return found
            for n, (name, colors) in enumerate((art.colors or {}).items()):
                path = f'hd/vfx/textures/{stem}_{chr(97 + n)}.texture'
                made[Path(path)] = particles.make_rgba_ramp_texture(256, 16, _ramp(colors))
                redirects.update((s, 'data/' + path) for s in named(name))
            for name, path in (art.paths or {}).items():
                if not path.startswith('data/'):
                    own, _, part = path.partition(':')
                    path = f'data/hd/vfx/textures/rmob/{Path(stem).name.split("_")[0]}_{own}_{part or "b"}.texture'
                redirects.update((s, path) for s in named(name))
            made[Path(f'hd/vfx/particles/{stem}.particles')] = particles.redirect_particle_strings(raw, redirects) if redirects else raw
            out.append(made)
    return out


def _layers(creature, name, art, made):
    """The missile unit that shows several effects. `made` holds the creature's own files."""
    import copy
    import zlib
    from warden_fx import _harvest_particle_deps, encode
    parts = [(*p, *((0., 0., 0.), False, 1.)[len(p) - 1:]) for p in art.parts]
    paths = [f'data/hd/vfx/particles/{f"rmob/{creature.key}_{p}" if p in creature.ART else p}.particles' for p, *_ in parts]
    unit = json.loads(next(iter(_mine(creature, name, '', (), *((FLYER,) if art.flies else ()), height=0., release=art.release).values())))
    effect, = [e for e in unit['entities'] if any(c['type'] == 'VfxDefinitionComponent' for c in e['components'])]
    rest = [e for e in unit['entities'] if e is not effect]
    unit['entities'] = rest
    for n, (path, (_, at, stays, scale)) in enumerate(zip(paths, parts)):
        entity = copy.deepcopy(effect)
        if n:
            entity['name'] = f'{effect["name"]}_{n}'
            entity['id'] = zlib.crc32(f'{unit["name"]}_{n}'.encode())
        for c in entity['components']:
            if n:
                c['name'] = f'{c["name"]}_{n}'
            if c['type'] == 'TransformDefinitionComponent':
                c['position'].update(zip('xyz', map(float, at)))
                c['scale'] = dict.fromkeys('xyz', float(scale))
            elif c['type'] == 'VfxDefinitionComponent':
                c.update(filename=path, hardKillOnDestroy=not stays)
        rest.append(entity)
    own = {'data/' + p.as_posix(): b for p, b in made.items() if p.suffix == '.particles'}
    models, textures = _harvest_particle_deps(own, list(dict.fromkeys(paths)))
    unit['dependencies'].update({k: [{'path': f} for f in dict.fromkeys(files)] for k, files in
                                 (('particles', paths), ('models', models), ('textures', textures))})
    return {Path(f'hd/missiles/{unit["name"]}.json'): encode(unit)}


def build(creature):
    """{path below data/: bytes} for one creature's ART."""
    import sys
    sys.path.insert(0, os.environ.get('D2RR_MODELS') or 'C:/dev/d2r/d2rr-models')
    from d2rr import texture
    from warden_fx import particles
    out = {}
    creature.meshes = {}
    own = [(art, f'rmob/{creature.key}_{name}') for name, art in creature.ART.items() if isinstance(art, Stock)]
    for files in stock(own) if own else ():
        out.update(files)
    for name, art in creature.ART.items():
        if isinstance(art, (Stock, Layers)):
            continue
        stem = f'rmob/{creature.key}_{name}'
        effect = Path(f'hd/vfx/particles/{stem}.particles')
        if isinstance(art, Missile):
            out.update(_missile(creature, name, art, stem, particles))
        elif isinstance(art, Glow):
            out[effect] = glow(art, creature.LINK.effect_scale)
        elif isinstance(art, Lamp):
            out[effect] = lamp(art, creature.LINK.effect_scale)
        else:
            out[effect] = picture(art, f'data/hd/vfx/textures/{stem}', creature.LINK.effect_scale)
            for part, data in _textures(art, texture, particles).items():
                out[Path(f'hd/vfx/textures/{stem}_{part}.texture')] = data
            files = [f'data/hd/vfx/textures/{stem}_{p}.texture' for p in 'abcd']
            if isinstance(art, Tooth):
                out.update(_mine(creature, name, stem, files))
            elif isinstance(art, Blade) or art.__class__ is Picture:
                model = _model(stem)
                if isinstance(art, Blade):
                    out.update(_mine(creature, name, stem, files, FLYER, model, 0.))
                elif art.height is not None:
                    out.update(_mine(creature, name, stem, files, *((FLYER,) if art.flies else ()),
                                     model=model if art.cards else SHEET_MESH[0], height=art.height,
                                     release=art.release, stays=art.stays))
                if isinstance(art, Blade) or art.cards:
                    file, creature.meshes[model] = mesh(art)
                    out[Path(model[5:].replace('.model', '_lod0.model'))] = file
    for name, art in creature.ART.items():
        if isinstance(art, Layers):
            out.update(_layers(creature, name, art, out))
    return out


def main():
    import argparse
    import sys
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('keys', nargs='*', help='creatures to build. Default: all')
    parser.add_argument('--check', action='store_true', help='report stale files without writing')
    parser.add_argument('--out', type=Path, help='write below this folder instead, for a try. Nothing in the mod changes')
    args = parser.parse_args()
    import mobs
    if args.out:
        for key in args.keys or mobs.keys():
            output = build(mobs.load(key))
            for path, content in output.items():
                (args.out / path).parent.mkdir(parents=True, exist_ok=True)
                (args.out / path).write_bytes(content)
            print(f'{key}: {len(output)} files, {sum(map(len, output.values())) / 1e6:.1f} MB in {args.out}')
        return 0
    data, stale, total, boxes = mobs.REPO / 'data', [], 0, {}
    for key in args.keys or mobs.keys():
        creature = mobs.load(key)
        output = build(creature)
        boxes.update(creature.meshes)
        mine = {p for kind in ('textures', 'particles', 'meshes') for p in (data / 'hd/vfx' / kind / 'rmob').glob(f'{key}_*')}
        mine |= set((data / 'hd/missiles').glob(f'rmob_{key}_*.json'))
        old = mine - {data / p for p in output}
        fresh = [data / p for p, b in output.items() if not (data / p).is_file() or (data / p).read_bytes() != b]
        stale += [*old, *fresh]
        total += len(output)
        if not args.check:
            for path in old:
                path.unlink()
            for path in fresh:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(output[path.relative_to(data)])
    stale += register(data, boxes, args.check)
    print(f'Map monster effects: {total} files, {len(stale)} {"stale" if args.check else "changed"}')
    return 1 if args.check and stale else 0


if __name__ == '__main__':
    import sys
    sys.path[0] = str(Path(__file__).resolve().parents[1])
    from mobs._art import main
    raise SystemExit(main())
