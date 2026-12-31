"""Skinsail: a hull of dried hide that sails the dunes under a sail of the same. It turns the sail across and
the wind heaps up a wall of sand along it. The wall stands for a moment, then rolls. Go round the end."""
import math

from mobs import Brain, Link, Sequence
from mobs._art import Lamp, Layers, Picture, Stock, _quad, noise

NAME = 'Skinsail'
THEME = 'dunes'
BASE = 'vulture4'
ROLE = 'elite'
PACK = (2, 3)
RESIST = dict(Dm=25, Ma=25, Fi=25, Li=50, Co=0, Po=25)
SPEED = (11, 11)
BODY = {'light-r': 200, 'light-g': 160, 'light-b': 100}

LINK = Link.read('skinsail', body='sandraider1')

SEQUENCES = {'signature': Sequence({LINK.contacts['signature']: 2})}

# The wall is 2 x HALF + 1 pieces side by side, on a line of the map's grid through the hull: one subtile
# apart along the grid, 1.4 on its diagonals. A hero within 1.5 of a piece is caught.
HALF = 4
STANDS, ROLLS, VEL = 20, 40, 10             # ticks and ticks, then 0.47 subtiles a tick: 19 in all

BRAINS = {
    # aip1 comes closer. aip2 is the chance to use a skill, on a hero within aip3, and aip4 that it casts then.
    # aip5 2 leaves only slot 2 on. That slot aims at the hero and rests for 11 thoughts after each use.
    # The other slots are never used, but must hold a skill. Below a third of its life it backs away.
    'Vampire': Brain(aidel=13, aips={1: 70, 2: 40, 3: 26, 4: 100, 5: 2},
                     slots={n: ('@sandfront', 'signature') for n in (1, 2, 3, 4)}),
}
AI = 'Vampire'


# ---------------------------------------------------------------------------
# Art. The dune itself stands up. While it only stands it is brown, heavy and dull. The moment it can hurt, the crest
# falls forward and a pale edge lights up along the ground. That edge is the rim of every piece's circle of 1.5 subtiles.
# ---------------------------------------------------------------------------

REACH = 3.                                  # HD units from a piece's middle to where it stops hurting
DUNE = ((0, '120B06'), (.38, '1A1009'), (.5, '2A1A0D'), (.62, '55391F'), (.73, '89633A'), (.83, 'B88C54'), (.91, 'E2BC80'),
        (.965, 'FFE4A8'), (1, 'FFF9E6'))    # The dark end is the shadow. Only the front edge may reach the pale one


def _ease(np, t, a, b):
    s = np.clip((t - a) / (b - a), 0, 1)
    return s * s * (3 - 2 * s)


def _at(strip, a=0., b=1.):
    """A stretch of one of the picture's four strips. Each strip has its own hours: see _when."""
    return tuple((strip + .04 + .92 * p) / 4 for p in (a, b))


HEAP, WAVE, EDGE, GROUND = range(4)


# (place across the piece, half width, how far) of the sand it throws, in HD units and from 0 to 1. All pieces share one
# picture, so the wall repeats every 2 to 2.8 units: many unequal tongues, and none that stands out in the middle.
LIP = ((-2.6, .8, .75), (-1.75, .9, 1.), (-.75, .5, .55), (-.1, .6, .8), (.55, .4, .35), (1.15, .7, 1.), (1.95, .5, .6), (2.7, .8, .95))
CREST = ((-2.5, .9, .6), (-1.6, .7, 1.), (-.8, .5, .4), (.0, .9, .72), (.9, .5, .35), (1.6, .8, .95), (2.5, .8, .5))


def _tongues(np, x, sizes):
    """How far the sand reaches at x, 0 to 1."""
    return np.max([far * np.clip(1 - ((x - at) / wide) ** 2, 0, 1) for at, wide, far in sizes], 0)


def _wall(np, u, v):
    """Grain that runs, and still outlines. Along u lie four strips: the heap that stands, the wave that rolls, the
    edge on the ground, and shadow with wake. The grain repeats in every strip, so it can run down through them."""
    h, strip = np.clip((u * 4 % 1 - .04) / .92, 0, 1), np.clip((u * 4).astype(int), 0, 3)
    side = np.abs(v * 2 - 1)
    # Rivulets: long down the face, narrow across it, bent by a slower noise.
    bend = v + .035 * np.sin(2 * np.pi * (u * 4 + 2 * v))
    grain, specks = noise(np, u * 4 % 1, bend % 1, (2, 8), 2, 5), noise(np, u * 4 % 1, v, (13, 24), 3, 6)
    clots = noise(np, u * 4 % 1, v, (4, 6), 4, 9)
    value = 1 - .05 * grain - .15 * np.clip(clots * 1.5 - .3, 0, 1) - .06 * specks
    # The crest: torn, and lower towards both ends.
    torn = noise(np, u * 0 + .3, v, (1, 7), 4, 3)
    fray = noise(np, u * 4 % 1, v, (8, 14), 3, 21)
    ends = np.clip((1 - side - .12 * fray) / .36, 0, 1)
    # It runs out into the sand in tongues.
    foot = np.clip((h - .13 * torn) / .10 + .8 * (fray - .5), 0, 1)
    tufts = noise(np, u * 0 + .7, v, (1, 9), 3, 8)
    heap = np.clip((1. - .16 * tufts - .08 * torn - h) / .12 + 1.3 * (fray - .5), 0, 1) * ends * foot
    # h 0 to .5 is the back of the wave, to .74 its lip, the rest the hollow under it.
    x, soft = (v - .5) * WIDE, np.clip((1 - side - .05 * fray) / .62, 0, 1)
    clumps = noise(np, u * 4 % 1, v, (12, 27), 3, 58)         # several unequal ones to a piece's share, so none of them marks it
    lip = np.clip((.66 + .035 * _tongues(np, x, CREST) + .12 * (noise(np, u * 4 % 1, v, (38, 17), 3, 59) - .5) - h) / .04, 0, 1) * soft
    wave = np.where(h < .5, ends * foot, np.where(h < .76, lip, ends))
    # The bow wave: h .64 is where the hurt begins, and the longest tongues just touch it. Past .7 lies loose grit.
    x = (v - .5) * 2 * REACH
    front = .545 + .05 * _tongues(np, x, LIP) + .30 * (clumps - .5)
    bow = np.clip((front - h) / .05, 0, 1) * np.clip((.652 - h) / .012, 0, 1) * np.clip(h / .3 - .3 * clumps, 0, 1) * (.8 + .2 * clumps)
    grit = np.clip((noise(np, u * 4 % 1, v, (30, 38), 1, 53) - .80) / .07, 0, 1) * np.clip((1.02 - h) / .3, 0, 1)
    edge = np.where(h < .68, bow, grit) * np.clip((2.5 - np.abs(x)) / 1.6, 0, 1)
    shade = np.clip((1 - side) / .45, 0, 1) * np.clip(np.minimum(h, .55 - h) / .14, 0, 1)
    # Thin sand in the air: off the crest while it stands, and behind it when it rolls. Faint, so it needs no dark end.
    wisps = np.clip(2.2 * noise(np, u * 4 % 1, v, (3, 5), 4, 13) - .7, 0, 1)
    wake = .5 * np.clip((1 - side) / .5, 0, 1) * wisps * np.clip((h - .6) / .25, 0, 1) ** 1.4 * np.clip((1 - h) / .05, 0, 1)
    return value, np.choose(strip, (heap, wave, edge, np.where(h < .57, shade, wake)))


def _when(np, tick, u):
    h, strip = np.clip((u * 4 % 1 - .04) / .92, 0, 1), np.clip((u * 4).astype(int), 0, 3)
    go, end = STANDS, STANDS + ROLLS
    # It climbs in three heaves, sags a little and then only trickles.
    high = np.interp(tick, (0, 2, 3, 5, 6, 9, 13, go), (.02, .4, .44, .78, .8, 1.1, 1.05, 1.04))
    heap = np.clip((high - h) / .03, 0, 1) * np.interp(h, (0, .1, .55, .85, 1), (.6, .7, .83, .89, .91)) * (1 - _ease(np, tick, go - .5, go + 1.5))
    # It breaks loose: all of it within two ticks, and the lip falls over during four. At the end the lip goes first.
    falls = np.interp(tick, (go - 2, go + 3, end - 6, end - 1), (.5, .8, .8, .5))
    wave = np.interp(h, (0, .1, .42, .5, .62, .74, .76, .84, 1), (.64, .74, .86, .9, .93, .975, .64, .56, .5))
    wave = wave * _ease(np, tick, go - 2, go) * np.where((h > .5) & (h < .75), np.clip((falls - h) / .04, 0, 1), 1)
    # Sand colour at the back, pale only at the tips, and there only where the running grain lets it. It is there exactly as
    # long as the wall hurts. The grit ahead hops: three rows take turns.
    hop = .5 + .5 * np.cos(2 * np.pi * (tick / 5. - h * 5))
    edge = np.where(h < .68, np.interp(h, (0, .25, .42, .54, .64), (.70, .84, .93, .99, 1.)), .55 + .33 * hop) * _ease(np, tick, go - 1, go)
    shade = .46 * _ease(np, tick, 0, 7)
    wake = .87 * _ease(np, tick, 6, 12)
    return np.choose(strip, (heap, wave, edge, np.where(h < .57, shade, wake)))


WIDE = 5.7                                  # HD units. The next piece stands 2 to 2.8 beside it


def _sheet(profile, strip, a, b, tall, wide=WIDE, mirror=False, turn=0., at=(0., 0.)):
    """A sheet across the wall through the points (z, height) of `profile`, with the stretch a to b of a strip
    along them. `tall` scales its height at even steps from side to side, so its crest is a broken line. `turn`
    degrees swing it around, and at 90 it runs along the wall's way: a slice that shows from the end."""
    out, n, m = [], len(profile) - 1, len(tall) - 1
    side = lambda j: 1 - j / m if mirror else j / m
    c, k = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    put = lambda x, y, z: (at[0] + x * c - z * k, y, at[1] + x * k + z * c)
    for i in range(n):
        for j in range(m):
            out.append(_quad([put((q / m - .5) * wide, y * tall[q], z) for q in (j, j + 1) for z, y in profile[i:i + 2]],
                             [(h, side(q)) for q in (j, j + 1) for h in _at(strip, a + (b - a) * i / n, a + (b - a) * (i + 1) / n)]))
    return tuple(out)


def _rim():
    """The bow wave: it humps up and falls on the line where the hurt begins, bent back at the sides like that circle."""
    xs = [REACH * i / 8 for i in range(-6, 7, 2)]
    back = lambda x: REACH - math.sqrt(REACH ** 2 - max(0., abs(x) - .75) ** 2 * 1.6)
    out = []
    for (z0, y0, a), (z1, y1, b) in (((1., .25, 0.), (2.1, .85, .35)), ((2.1, .85, .35), (REACH + .02, .1, .64)), ((2.8, .15, .70), (4.2, .8, 1.))):
        out += [_quad([(x, y, z - back(x)) for x in pair for z, y in ((z0, y0), (z1, y1))],
                      [(h, .5 + x / REACH / 2) for x in pair for h in _at(EDGE, a, b)]) for pair in zip(xs, xs[1:])]
    return tuple(out)


def _cards():
    return (
        *_sheet(((-3.4, .04), (3.5, .04)), GROUND, 0, .55, (1, 1), 6.8),
        *_sheet(((-7.5, .3), (-1.5, .5)), GROUND, .6, 1, (1, 1), 6.),
        *_sheet(((-4., 3.7), (-.2, 3.8)), GROUND, .6, 1, (1.1, .9, 1.05), 6., mirror=True),
        # Standing: a steep dune, with torn sheets behind and inside it, so that it has a thickness.
        *_sheet(((-2.6, 0), (-1.5, 1.5), (-.8, 3.)), HEAP, 0, 1, (.8, .97, .92, 1., .82), mirror=True),
        *_sheet(((-.6, 0), (-.1, 4.1)), HEAP, 0, 1, (.8, .95, 1.02, .93, 1., .8)),
        *_sheet(((0, 0), (0, 3.9)), HEAP, 0, 1, (.12, .62, .95, 1., .7, .15), 5.2, turn=70, at=(-.7, -.2)),
        *_sheet(((0, 0), (0, 3.7)), HEAP, 0, 1, (.12, .6, 1., .9, .6, .12), 5., turn=108, at=(.9, -.1), mirror=True),
        *_sheet(((2.2, 0), (1.3, 1.3), (.6, 3.4)), HEAP, 0, 1, (.82, .93, 1.02, .95, .8), mirror=True),
        # Rolling: a long back, a hollow front, and a lip that hangs over it.
        *_sheet(((-3.2, 0), (-1.5, 2.), (.6, 4.3)), WAVE, 0, .5, (.94, 1.01, .98, .95)),
        *_sheet(((0, 0), (0, 4.2)), WAVE, 0, .47, (.1, .45, .8, 1., .95), 5.4, turn=82, at=(.2, -.3)),
        *_sheet(((1.5, 0), (.8, 1.6), (1.2, 4.)), WAVE, .78, 1, (.94, 1.01, .98, .95)),
        *_sheet(((.4, 4.3), (1.4, 4.6), (2.3, 3.9), (2.8, 2.7)), WAVE, .48, .74, (1., 1.01, .99, 1.)),
        # Its shade falls ahead of it, so the lip stands out on bright sand.
        *_sheet(((1.2, .07), (4.1, .07)), GROUND, .12, .55, (1, 1), 5.6),
        *_rim(),
    )


def _drift(np, u, v):
    """A low dune, u from its long windward foot to the foot of its steep lee side. Its colour changes along u only,
    for whatever changes along v comes back in every piece as a rib."""
    side, grains = np.abs(v * 2 - 1), noise(np, u, v, (26, 60), 2, 31)
    crumbs = noise(np, u, v, (9, 21), 3, 17)
    windward = np.clip(u / .38 - .25 * crumbs, 0, 1)
    lee = np.clip((.965 - u - .16 * crumbs) / .05, 0, 1)
    across = np.clip((1 - side) / .8, 0, 1)
    return 1 - .07 * grains, across * across * (3 - 2 * across) * windward * lee


def _settles(np, tick, u):
    """Hardly seen under the wall. When that falls, all its sand lies here. Then the light on its two sides evens
    out and it draws in from the edges, so it seems to sink."""
    end = STANDS + ROLLS
    much, flat = np.interp(tick, (0, 8, end - 4, end), (0, .8, .8, 1.)), _ease(np, tick, end + 4, end + 34)
    form = np.interp(u, (0, .35, .62, .69, .74, 1), (.80, .83, .87, .885, .67, .70))
    low = np.clip((1.1 - .55 * flat - np.abs(u - .6) * 1.6) / .25, 0, 1)
    return much * (form + (.80 - form) * flat) * (.6 + .4 * low)


def _streams(np, u, v):
    """Sand on its way to the wall: u 0 is far out and u 1 at the hull. The upper fifth of v is one ribbon of wind."""
    lanes = noise(np, u, (v + .05 * np.sin(2 * np.pi * u)) % 1, (1, 34), 3, 41)
    broad = noise(np, u, v, (2, 5), 2, 43)
    ground = np.clip(lanes * 3 - 1.2, 0, 1) * np.clip(broad * 2 - .1, 0, 1) * np.clip(v / .06, 0, 1) * np.clip((.78 - v) / .06, 0, 1)
    ribbon = np.clip(1 - np.abs(v - .9) / .075, 0, 1) ** .7 * (.45 + .55 * noise(np, u, v, (3, 40), 2, 47))
    value = 1 - .3 * noise(np, u, v, (4, 20), 3, 45)
    return value, np.where(v < .8, .5 * ground, .7 * ribbon) * np.clip(u / .1, 0, 1) * np.clip((1.0 - u) / .06, 0, 1)


def _blows(np, tick, u):
    """Three gusts, each faster than the last, and the sand arrives as the wall comes up."""
    out = 0
    for start, takes in ((0, 9), (4, 8), (8, 6)):
        head = (tick - start) / takes * 1.5
        out = np.maximum(out, np.clip((head - u) / .12, 0, 1) * np.clip((.75 - head + u) / .5, 0, 1))
    return out * (.75 + .2 * u)


def _wind():
    """Sheets on the ground from all sides to the line where the wall will rise, and ribbons that bend up into the sail."""
    out = []
    for z0, z1, x, lean, wide, v in ((11, .8, 3.6, 1.6, 8.5, (0, .8)), (8.5, .6, -4.2, -2.2, 8, (.8, 0)),
                                     (-9.5, -.8, -3.4, -1.4, 8.5, (.02, .8)), (-7.5, -.5, 4.4, 2., 7.5, (.8, .02))):
        steps = 4
        for i in range(steps):
            a, b = i / steps, (i + 1) / steps
            at = lambda s: (x + lean * (1 - s) ** 2 * 1.6, z0 + (z1 - z0) * s)
            (xa, za), (xb, zb) = at(a), at(b)
            out.append(_quad([(cx + s * wide / 2, .06 + .01 * len(out) / 4, z) for s in (-1, 1) for cx, z in ((xa, za), (xb, zb))],
                             [(h, p) for p in v for h in (a, b)]))
    for x, y, z, side in ((-6.5, 1.2, -9, 1), (5.5, .8, -11, -1), (-1.5, 2.6, -11.5, 1), (8, 2., -5.5, -1)):
        end, steps = (.6 * side, 6.4, -1.4), 7
        def at(s):
            swing = math.sin(math.pi * s) * 1.8 * side
            return x + (end[0] - x) * s + swing, y + (end[1] - y) * s ** 2.2, z + (end[2] - z) * s
        for i in range(steps):
            a, b = i / steps, (i + 1) / steps
            thick = lambda s: .75 * (1 - .5 * s)
            out.append(_quad([(px, py + s * thick(q), pz + s * thick(q) * .5) for s in (-1, 1) for q, (px, py, pz) in ((a, at(a)), (b, at(b)))],
                             [(h, p) for p in (.81, .99) for h in (a, b)]))
    return tuple(out)


def _mound():
    """The low drift, its crest off to the lee and wandering a little."""
    xs, crest = (-3.4, -2.2, -1.3, -.3, .5, 1.6, 2.4, 3.4), (.62, .80, .58, .74, .52, .70, .84, .64)
    out = []
    for i in range(7):
        for (z0, y0, a), (z1, y1, b) in (((-3.4, 0, 0), (0, .95, .7)), ((0, .95, .7), (1.35, 0, 1))):
            out.append(_quad([(xs[k], y, z + (crest[k] if y else .6 * crest[k] if z > 0 else 0)) for k in (i, i + 1) for z, y in ((z0, y0), (z1, y1))],
                             [(h, (xs[k] + 3.4) / 6.8) for k in (i, i + 1) for h in (a, b)]))
    return tuple(out)


BLACK = 'data/hd/vfx/textures/default/Black.texture'
SAND = '1A1009 4A3019 7A5732 9C7646 B08A58'     # dimmer than the wall's edge, whatever the light does
ROCK = 'data/hd/vfx/textures/terrain/T_FX_outdoors_sand_rocky01_ALB.texture'

ART = {
    'wall': Layers((('body', (0, .1, 0)), ('drift', (0, .14, 0), True), ('boil', (0, .3, -1.2), True, .8)), flies=True),
    'body': Picture(reach=1, paint=_wall, when=_when, lasts=STANDS + ROLLS, solid=False, ramp=DUNE, cards=_cards(),
                    pixels=(512, 256), columns=256, flow=(-.75, 0.)),
    'drift': Picture(reach=1, paint=_drift, when=_settles, lasts=STANDS + ROLLS + 38, out=26, solid=False, ramp=DUNE,
                     cards=_mound(), pixels=(128, 256), columns=64),
    'wind': Picture(reach=1, paint=_streams, when=_blows, lasts=17, out=3, solid=False, ramp=((0, 'A67C4A'), (.4, 'B98E58'), (1, 'E9C88F')), cards=_wind(),
                    pixels=(256, 256), columns=128, flow=(.55, 0.)),
    # Dust the wall kicks up and leaves in the world: the Whirlwind's, without its spinning body. It stops with the wall.
    'boil': Stock('overlays/barbarian/whirlwind/vfx_barbarian_whirlwind_mesh', colors={'T_FX_Brown_Dust_Gradient': SAND},
                  edits=tuple({'op': 'path', 'layer': layer, 'name': 'AlphaMask.Mask', 'value': BLACK}
                              for layer in ('WhirlwindCore', 'DustKickupLocalSpin'))),
    # The dune gives way where the hull stands. A Siege Beast's fall, without its ring: a ring would look like danger.
    'break': Stock('character/enemy/siegebeast1/vfx_siegebeast_dust', colors={'T_FX_Brown_Dust_Gradient': SAND},
                   paths={'T_FX_whitegrey_Ring': BLACK, 'T_FX_Ice_Chunk_ALB': ROCK}, lasts=75),
    'sun': Lamp('F0A550', reach=9, lasts=15, power=2200., levels=((0, 0.), (5, .8), (7, 1.), (8, 1.9), (10, .7), (15, 0.))),
}
# The poles bite, the sail cracks, and the wall groans as it breaks loose on the clip's last tick.
SOUNDS = {'signature': {4: 'heavy_walk_sand_hd3', LINK.contacts['signature'] - 1: 'druid_windcast', 33: 'sandmaggot_emerge_hd1'}}


def build(kit):
    # What a rolling piece leaves on every tile. The function needs one, so this one does nothing and is not drawn.
    kit.missile('flamewavefire', 'crumb', {
        'Skill': '', 'pSrvDoFunc': 1, 'pCltDoFunc': 1, 'CollideType': '', 'Range': 1, 'SubMissile1': '', 'CltSubMissile1': '',
        'CltSubMissile2': '', 'CltSubMissile3': '', 'Light': '', 'TravelSound': '',
        'EType': '', 'EMin': '', 'EMax': '', **{f'{e}ELev{n}': '' for e in ('Min', 'Max') for n in range(1, 6)}})
    quiet = {'ExplosionMissile': '', 'CltHitSubMissile1': '', 'cHitPar1': '', 'cHitPar2': '', 'ReturnFire': '', 'Light': '',
             'HitSound': '', 'Skill': '@sandfront'}
    # Activate: a piece cannot hurt until it moves. The range counts from its birth, standing included.
    kit.missile('flamewave', 'wall', {
        **quiet, 'Vel': VEL, 'MaxVel': VEL, 'Range': STANDS + ROLLS, 'Activate': STANDS, 'NextHit': 1, 'NextDelay': 40, 'TravelSound': '',
        'Param1': 1, 'Param2': 1, 'SubMissile1': '@crumb', 'SubMissile2': '', 'CltSubMissile1': '@crumb', 'CltSubMissile2': ''},
        unit='rmob_skinsail_wall')
    # It stands in the middle and builds the wall outwards, two pieces a side each tick. It is not drawn.
    kit.missile('flamewaveunveiling', 'heap', {
        **quiet, 'Vel': VEL, 'MaxVel': VEL, 'Range': STANDS + ROLLS, 'SubMissile1': '@wall', 'CltSubMissile1': '@wall',
        'TravelSound': 'druid_twister'})
    kit.skill('nakrulwave', 'sandfront', {
        'srvmissilea': '@heap', 'cltmissilea': '@heap', 'calc1': HALF, 'calc2': STANDS, 'Param1': '', 'Param2': '', 'Param3': '',
        'EType': '', 'EMin': '', 'EMax': '', 'MinDam': 160, 'MaxDam': 230, 'HitShift': 8,
        'stsound': '', 'castoverlay': '', 'ItemCastSound': '', 'ItemCastOverlay': ''})


def effects(burst):
    hit = LINK.contacts['signature']
    dig = 'character/hit_react/vfx_attacksuccess_point_dust'
    return {'signature': [burst(1, 'rmob/skinsail_wind', 'root', y=.1, until=18),
                          burst(4, dig, 'toeL'), burst(5, dig, 'toeR'),
                          burst(6, 'rmob/skinsail_sun', 'sailB2', until=21),
                          burst(hit, 'rmob/skinsail_break', 'root', y=.1, dropped=True)]}
