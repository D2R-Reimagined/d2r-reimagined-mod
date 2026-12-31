"""Dirgedrum: a hide drum with four arms. Three beats, each lift higher than the last, and on the third every
monster round it is fast for two seconds. The rest of the time is yours."""
import math
import random

from mobs import Brain, Link, Sequence
from mobs._art import Picture, Stock, noise

NAME = 'Dirgedrum'
THEME = 'kurast'
BASE = 'councilmember3'
ROLE = 'elite'
PACK = (2, 3)
RESIST = dict(Dm=40, Ma=20, Fi=25, Li=40, Co=40, Po=60)
SPEED = (4, 5)
# The council member's own lightning belongs to its AI.
CELLS = {'MonSound': 'pinhead', 'UMonSound': 'pinhead', 'MissS1': ''}
BODY = {'light-r': 190, 'light-g': 60, 'light-b': 40}

LINK = Link.read('dirgedrum', body='thornhulk1')

BEATS = (10, 22, LINK.contacts['signature'])
SEQUENCES = {'signature': Sequence({BEATS[2]: 2})}

SURGE = 50                                  # ticks the surge lasts
VEL, RUNS = 24, 16                          # 1.125 subtiles a tick: the ring is at 18 subtiles in 16 ticks
REACH = 3 * VEL / 64 * RUNS

BRAINS = {
    # aip1 drums when the hero is out of reach, aip2 in reach, aip3 swings, aip4 comes closer, aip5 never
    # circles, aip6 ticks from one count to the next. The level is how near the hero must be.
    'Megademon': Brain(aidel=13, aips={1: 100, 2: 60, 3: 80, 4: 100, 5: 0, 6: 300},
                       slots={1: ('@war_tattoo', 'signature', 16)}),
}
AI = 'Megademon'

HALL = REACH * 2                            # HD units: how far the surge reaches
FLOOR = .62                                 # a picture's left part is the floor round the drum, u the distance from it
BANDS = 5                                   # the rest is five rows of dust billows, u their height, each row with its own time
TALL = (1 - FLOOR) / BANDS


def _round(radius, warp, laps=2, sectors=24, rings=(0, .5, 1), width=FLOOR):
    """The floor as a disc whose circles are bent, so that no front is ever a clean one. `warp` is how far the worst
    dents lag, and it is nothing at the rim: the wave arrives everywhere where the game's own ring does. The picture
    goes round `laps` times, and no lap looks like the next."""
    rng = random.Random(4)
    jag = [rng.uniform(-.3, .3) for _ in range(sectors)]

    def at(u, i):
        turn = 2 * math.pi * i / sectors
        lag = max(0, .5 + .2 * math.sin(3 * turn + 1) + .15 * math.sin(7 * turn + 4 * u) + jag[i % sectors])
        r = radius * u * (1 - warp * lag * (1 - u))
        return r * math.sin(turn + .1 * u * math.sin(2 * turn)), 0., r * math.cos(turn + .1 * u * math.sin(2 * turn))
    return tuple((tuple(at(u, k) for u in (a, b) for k in (i, i + 1)),
                  tuple((max(u, .01) * width * .99, k * laps / sectors) for u in (a, b) for k in (i, i + 1)))
                 for a, b in zip(rings, rings[1:]) for i in range(sectors))


def _billows(rows, seed):
    """Low billows of dust on the floor: two slopes that meet in a ridge, so that one of them faces the camera from
    every side. A row is (distance, how many, width, height) in HD units. No two are alike."""
    rng, out = random.Random(seed), []
    for band, (far, count, wide, tall) in enumerate(rows):
        foot, ridge = FLOOR + (band + .06) * TALL, FLOOR + (band + .94) * TALL
        for i in range(count):
            turn = 2 * math.pi * (i + rng.uniform(-.3, .3)) / count + band * 2.4
            r, w, h = far * rng.uniform(.94, 1.02), wide * rng.uniform(.75, 1.25) / 2, tall * rng.uniform(.7, 1.2)
            face, part = turn + rng.uniform(-.5, .5), rng.randrange(4)
            ax, az, bx, bz = math.cos(face), -math.sin(face), math.sin(face), math.cos(face)       # along it, across it
            for side in (-1, 1):
                out.append((tuple((r * math.sin(turn) + s * w * ax + d * bx, y, r * math.cos(turn) + s * w * az + d * bz)
                                  for y, d in ((0, side * h * 1.3), (h, .1 * h)) for s in (-1, 1)),
                            tuple((u, part / 4 + p) for u in (foot, ridge) for p in (.01, .24))))
    return tuple(out)


def _split(np, u):
    """(distance from 0 to 1, height from 0 to 1, row) for a place in the picture. Row -1 is the floor."""
    row = np.where(u < FLOOR, -1, np.clip((u - FLOOR) / TALL, 0, BANDS - 1).astype(int))
    return np.clip(u / FLOOR, 0, 1), np.clip((u - FLOOR) / TALL - row, 0, 1), row


def _haze(dense):
    """Blood haze and flagstone dust: long rags along the way it flies, torn holes between them, grit in front. At the
    rim only the longest rags get to the end."""
    def paint(np, u, v):
        far, high, row = _split(np, u)
        cloud, rags, fine = noise(np, far, v, (7, 12), 4, 3), noise(np, far, v, (2, 22), 3, 8), noise(np, far, v, (16, 60), 3, 21)
        grit = np.clip(noise(np, far, v, (64, 230), 2, 5) * 6 - 4.5, 0, 1)
        value = np.clip(dense + .3 * cloud + .45 * (rags - .3) + .3 * (fine - .4) + .22 * grit, .12, 1)
        cover = np.clip(dense + 1.5 * (rags - .32) + .7 * (cloud - .4) + .5 * (fine - .5), 0, .95)
        cover = cover * np.clip((.8 + .3 * noise(np, far * 0, v, (1, 13), 4, 13) - .1 * (cloud - .5) - far) / .12, 0, 1) * np.clip((1 - far) / .02, 0, 1)
        # A slope of a billow: thick in the middle, ragged along the ridge, nothing at the foot and the ends.
        side, billow = np.abs((v * 4) % 1 * 2 - 1), noise(np, high * .6, v, (3, 24), 4, 11)
        top = np.clip((.55 + .6 * noise(np, high * 0, v, (1, 28), 3, 17) - .35 * side - high) / .35, 0, 1)
        puff = np.clip(1.35 - side ** 2 * 1.1 - 1.1 * (1 - billow), 0, 1) * top * np.clip((1 - side) / .3, 0, 1) * np.clip(high / .35, 0, 1)
        return np.where(row < 0, value, .2 + .3 * high + .5 * billow), np.where(row < 0, cover, np.clip(1.6 * puff, 0, .85))
    return paint


def _ripple(np, age, far, speed, reach, thick):
    """One shock through the floor dust: a crest that slows and thins on its way, gone at `reach`. Distances in HD units."""
    front = reach * (1 - np.exp(-np.clip(age, 0, 99) * speed / reach))
    crest = np.where(far > front, np.clip(1 - (far - front) / .5, 0, 1), np.clip(1 - (front - far) / thick, 0, 1))
    return np.where(age < 0, 0, crest * np.clip(1.3 - front / reach, 0, 1) * np.interp(age, (7, 12), (1, 0)))


SOFT, LOUD = 11., 17.                       # HD units: how far the first and the second beat shake the floor
SECOND = BEATS[1] - BEATS[0]
COUNT = BEATS[2] - BEATS[0]                 # ticks from the first beat to the third
SHAKEN = ((3.4, 3, 4., 1.5), (6, 4, 3.6, 1.2), (4.6, 4, 5.5, 2.5), (8.2, 5, 5.5, 2.3), (12, 5, 5., 1.7))


def _shakes(np, tick, u):
    """Beat one is one small ripple, beat two a wide one with a second behind it. Then the dust creeps back to the
    drum, which draws breath for the third."""
    far, high, row = _split(np, u)
    far = far * LOUD
    floor = (.9 * _ripple(np, tick, far, 1.9, SOFT * .85, 2) + 1.1 * _ripple(np, tick - SECOND, far, 3.4, LOUD, 3.4)
             + .5 * _ripple(np, tick - SECOND - 3, far, 2.4, LOUD * .7, 2))
    pull = np.clip((tick - SECOND - 6) / (COUNT - SECOND - 6), 0, 1)
    edge = 12.5 - 8.5 * pull ** 1.5
    floor = np.maximum(floor, .8 * pull ** .7 * np.exp(-((far - edge) / (3.2 - 1.6 * pull)) ** 2))
    out = floor
    for band, (start, strength) in enumerate(((2, .8), (5, .6), (SECOND + 2.2, 1), (SECOND + 4, .9), (SECOND + 6.5, .7))):
        age = tick - start
        full = np.clip((np.interp(age, (3, 11), (1.5, .5)) - high) / .4, 0, 1)
        out = np.where(row == band, strength * full * np.interp(age, (0, 1.5, 4, 11), (0, 1, .7, 0)), out)
    return out


ROLLS = ((5.5, 3, 8, 3.2), (12, 4, 10, 3.8), (19, 4, 11, 3.8), (25.5, 5, 10.5, 3.3), (30.5, 5, 9, 2.4))
SETTLES = 24                                # ticks the haze takes to sink after the wave has arrived


def _rolls(np, tick, u):
    """The wave. Its front runs with the game's own ring and shows nothing beyond it. Behind the crest it thins to a
    low haze that sinks, nearest the drum first."""
    far, high, row = _split(np, u)
    behind = np.minimum(tick, RUNS) / RUNS * HALL - far * HALL                      # HD units behind the front
    since = np.maximum(tick - far * RUNS, 0)
    crest = np.interp(behind, (0, 1, 3, 6.5, 12), (0, .62, 1, .74, .4)) * np.interp(tick, (0, 1, RUNS, RUNS + 5), (.6, 1, .85, .35))
    out = np.where(behind > 0, np.minimum(crest, np.interp(since, (0, 4, 9, 9 + SETTLES * .7), (1, .8, .48, 0))), 0)
    for band, (at, *_) in enumerate(ROLLS):
        age = tick - at / HALL * RUNS - 2
        full = np.clip((np.interp(age, (4, 13), (1.5, .5)) - high) / .4, 0, 1)
        out = np.where(row == band, full * np.interp(age, (0, 1, 4, 13), (0, 1, .8, 0)), out)
    return out


def _hatred(np, u, v):
    """Veins under the flagstones: they fork outwards, jag at the joints and stop short. Hooks sit across them like
    the letters of a script nobody should read. Painted for a third of the circle."""
    rng, line, soft = np.random.default_rng(29), np.zeros_like(u), np.zeros_like(u)

    def stroke(a, b, wide, hot):
        """From (distance, turn) to (distance, turn). Distance and turn count in HD units where they lie."""
        nonlocal line, soft
        mid = max((a[0] + b[0]) / 2, .06) * HALL
        x, y = (u - a[0]) * HALL, ((v - a[1] + .5) % 1 - .5) * 2 * np.pi / 3 * mid
        dx, dy = (b[0] - a[0]) * HALL, (b[1] - a[1]) * 2 * np.pi / 3 * mid
        t = np.clip((x * dx + y * dy) / (dx * dx + dy * dy + 1e-9), 0, 1)
        d = np.hypot(x - t * dx, y - t * dy)
        line = np.maximum(line, hot * np.clip((wide - d) / .1 + .5, 0, 1))
        soft = np.maximum(soft, hot * np.exp(-(d / (wide * 2.6)) ** 2))

    def vein(far, turn, end, wide, forks):
        lean = 0
        while far < end:
            step = rng.uniform(.03, .065)
            lean = .5 * lean + rng.uniform(-.05, .05) / (far + .25)
            there = min(far + step, end), turn + lean * .5
            thin = wide * np.clip((end - far) / .3, .35, 1)
            stroke((far, turn), there, thin, 1)
            if rng.random() < .3 and far > .15:                                     # a hook across it
                side = rng.choice((-1, 1)) * rng.uniform(.8, 1.7) / (far * HALL * 2.1)
                stroke(there, (there[0] + .006, there[1] + side), thin * .75, .9)
                stroke((there[0] + .006, there[1] + side), (there[0] + .035, there[1] + side * 1.15), thin * .6, .8)
            if forks and rng.random() < .3 and far > .12:
                vein(*there, min(end, there[0] + rng.uniform(.12, .3)), wide * .65, forks - 1)
                lean += rng.choice((-1, 1)) * .06 / (far + .25)
            far, turn = there
    for turn, end in ((.06, .93), (.27, .6), (.41, .97), (.6, .74), (.74, .5), (.87, .9)):
        vein(.05 + rng.uniform(0, .04), turn, end, .19, 2)
    broken = np.clip(noise(np, u, v, (9, 11), 2, 4) * 2.2 - .35, .12, 1)
    ends = np.clip((.985 - u) / .03, 0, 1)
    return np.clip(np.maximum(line, .5 * soft) * (.55 + .45 * broken), 0, 1), np.clip(np.maximum(line, .6 * soft), 0, 1) * broken * ends


def _lights(np, tick, u):
    """Each place lights up a moment after the front has passed, beats once more as the drum rings on, and dies."""
    since = tick - u * RUNS - 1
    return np.interp(since, (0, 1.5, 4, 8, 10, 21), (0, 1, .74, .4, .55, 0)) * (1 - .3 * u)


BLOOD = '120605 4A130D 8E2A1C C06A50 E0AC90'    # old blood to flagstone dust
ART = {
    # The floor under the first two beats, and the breath before the third. One effect, so a stagger takes all of it.
    'beats': Picture(reach=1, paint=_haze(.45), when=_shakes, lasts=COUNT, solid=False, columns=128, pixels=(256, 512), flow=(0, .1),
                     ramp=((0, '1E100B'), (.2, '4A281D'), (.45, '7E4A37'), (.7, 'AE7F62'), (1, 'DDBE9C')),
                     cards=_round(LOUD, .55) + _billows(SHAKEN, 5)),
    # The third beat: a rolling wave of blood haze and flagstone dust.
    'wave': Picture(reach=1, paint=_haze(.36), when=_rolls, lasts=RUNS + SETTLES, out=8, solid=False, columns=128, pixels=(512, 512),
                    flow=(0, .15), ramp=((0, '1C0806'), (.2, '4C140E'), (.45, '872F20'), (.7, 'B4644A'), (1, 'E8BC9E')),
                    cards=_round(HALL, .5) + _billows(ROLLS, 8)),
    # What the beat wakes under the floor behind it. Thin, broken and soon dark again: a sign, not a trap.
    'hatred': Picture(reach=1, paint=_hatred, when=_lights, lasts=RUNS + 24, solid=False, columns=64, pixels=(256, 512),
                      ramp=((0, '1A0304'), (.3, '5E0A0C'), (.65, 'C41E16'), (.9, 'FF5A34'), (1, 'FFA070')),
                      cards=_round(HALL, .3, laps=3, sectors=30, rings=(0, .3, .65, 1), width=1)),
    # The hide: blood mist on the first two beats, and on the third it lights up from within, with the one real light.
    'mist': Stock('character/hit_react/vfx_attacksuccess_slash', colors={'T_FX_Brown_Dust_Gradient_02': BLOOD}, lasts=25),
    'flash': Stock('character/enemy/bear/vfx_bear_skill1_lightflash', colors={'T_FX_FadedYellow_Gradient': '000000 5A0A06 C42A18 FF7A50 FFD0A8'},
                   edits=({'op': 'const', 'layer': 'Light', 'from': [1, .6148, .3636, 1], 'to': [1, .09, .05, 1]},
                          {'op': 'const', 'layer': 'glow', 'from': [4], 'to': [3]}), lasts=11),
    # Grit, dust and stones thrown up round its feet.
    'grit': Stock('character/enemy/siegebeast1/vfx_siegebeast_dust', colors={'T_FX_Brown_Dust_Gradient': BLOOD}, lasts=75),
}
# Louder every time. By their own volumes the third would be the quietest.
SOUNDS = {'signature': {BEATS[0]: ('siege_beast_stomp_hd1', 110), BEATS[1]: ('siege_beast_stomp_hd2', 155), BEATS[2]: ('warstomp_hd1', 215)}}


def build(kit):
    # The state everyone near it gets, the drum too. One state, so that two drums refresh it and never add up.
    kit.state('bloodlust', 'tattoo', {'curse': ''})
    # The ring that carries it: 64 missiles that cannot be seen. The wave shows where it is. It has to touch friends,
    # or it buffs nobody.
    kit.missile('shout', 'surge', {'Vel': VEL, 'MaxVel': VEL, 'Accel': '', 'Range': RUNS, 'TravelSound': '', 'InitSteps': '',
                                   'CollideFriend': 1})
    kit.skill('Shout', 'war_tattoo', {
        'srvmissilea': '@surge', 'cltmissilea': '@surge', 'cltdofunc': '', 'aurastate': '@tattoo', 'auratargetstate': '@tattoo',
        'auralencalc': SURGE, 'aurastat1': 'velocitypercent', 'aurastatcalc1': 35, 'aurastat2': 'attackrate',
        'aurastatcalc2': 30, 'stsoundclass': '', **{f'Param{i}': '' for i in (1, 2, 3, 4, 8)}})


def effects(burst):
    # Ten events: three beats, each with its sound, the hide and the floor. Each beat shows more than the last.
    one, two, three = BEATS
    return {'signature': [burst(one, 'rmob/dirgedrum_beats', 'root', y=.2, until=three),
                          burst(one, 'character/hit_react/vfx_attacksuccess_point', 'skin'),
                          burst(two, 'rmob/dirgedrum_mist', 'skin', outlives=True),
                          burst(three, 'rmob/dirgedrum_wave', 'root', y=.25, dropped=True),
                          burst(three, 'rmob/dirgedrum_flash', 'skin', until=three + 11),
                          burst(three + 1, 'rmob/dirgedrum_hatred', 'root', y=.18, dropped=True),
                          burst(three + 1, 'rmob/dirgedrum_grit', 'root', dropped=True)]}
