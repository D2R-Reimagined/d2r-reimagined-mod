"""The custom map monsters: one regular monster per theme, one module per creature.

mobs/<key>.py says what a creature is: README.md documents the interface. Its rows
go at the physical end of every table under `rmob_`, so no existing id moves.

    python scripts/maps/mobs/__init__.py --dry-run <key>   # build in memory and report
    python scripts/maps/mobs/__init__.py --links           # the link tables, as JSON
    python scripts/maps/mobs/__init__.py --pull <key>      # copy the designer's link.json
    python scripts/maps/mobs/__init__.py --save-order      # accept a new row order (integrator)
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import import_module
import json
import os
from pathlib import Path
import re
import struct
import sys

if __name__ == '__main__':
    # Run as a script: this folder would shadow other modules, and the package would load twice.
    sys.path[0] = str(Path(__file__).resolve().parents[1])
    from mobs import main
    raise SystemExit(main())

import maps_config as cfg

FOLDER = Path(__file__).resolve().parent
REPO = FOLDER.parents[2]
LINKS = FOLDER / 'links'
TAG = 'rmob_'
CLIPS = ('neutral', 'walk', 'run', 'attack1', 'attack2', 'cast', 'signature', 'gethit', 'death', 'dead')
ACTIONS = ('attack1', 'attack2', 'cast', 'signature')
# The clip each plain mode plays in the exported state machine.
MODE_CLIPS = {'A1': 'attack1', 'A2': 'attack2', 'SC': 'cast', 'S1': 'signature',
              'S2': 'cast', 'S3': 'attack2', 'S4': 'signature'}
RESISTANCES = ('Dm', 'Ma', 'Fi', 'Li', 'Co', 'Po')
EARLIEST_RELEASE = 12  # ticks of warning before a skill that players must dodge
MAX_EVENTS = 10        # timeline events in a clip, effects and sounds together
MAX_BEATS = 3          # of them on one tick
GOOD_EVENTS = 8        # what the roster allows without a reason
# Does the game scale a timeline effect with its unit? Stock says no. The Colossal Ancients are
# the Ancients at unit scale 1.25, with the same meshes, and their copies of the same effects
# are drawn 1.25 times as large: Korlic's axe glow is 1.15 on one and 1.45 on the other.
# If a game test shows otherwise, set this to True, then rerun _art.py and stage_mobs.py.
EFFECTS_TAKE_UNIT_SCALE = False
# The loader's unit state calls take ids below 512 (RL_SERVER_UNIT_STATE_MAX_ID).
MAX_STATES = 512

# Stock AIs a creature may run: the Skill slots each one can use, and how sure we are
# that it casts a skill of ours. Every slot must hold a real skill: a Warden died at
# full life, and an empty slot is the suspected cause.
AIS = {
    'Vampire': ((1, 2, 3, 4), 'seen live'),
    'Summoner': ((1, 2, 3, 4, 5), 'seen live'),
    'CorruptArcher': ((1, 2, 3), 'seen live'),
    'HighPriest': ((1, 2), 'seen live'),
    'OblivionKnight': ((1, 3, 4, 6), 'custom skills shipped'),
    'FrozenHorror': ((1,), 'custom skills shipped'),
    'Megademon': ((1,), 'custom skills shipped'),
    'Succubus': ((1, 2), 'custom skills shipped'),
    'Imp': ((1, 2, 3, 4, 5), 'custom skills shipped'),
    'WillOWisp': ((1,), 'custom skills shipped'),
    'PinHead': ((1, 2), 'unproven live'),
    'ZakarumPriest': ((1, 2, 3, 4), 'unproven live'),
    'ClawViper': ((1,), 'unproven live'),   # Skill1 is the charge
    'ReanimatedHorde': ((2,), 'custom skills shipped'),  # Skill2 is the charge
    'SandLeaper': ((1,), 'unproven live'),  # Skill1 is the leap
}

# What the game code of an AI demands, read from its think function. (test on the brain, message)
AI_TRAPS = {
    'CorruptArcher': [(lambda b: b.aips.get(5, 0) > 0,
                       'aip5 is the distance it walks up to before it may shoot. At 0 it only ever walks')],
    'OblivionKnight': [(lambda b: b.slots[4][0] == b.slots[1][0],
                        'slot 4 is only for a curse on a hero within aip1. Repeat the Skill1 skill there, '
                        'and put a timed skill in slot 6'),
                       (lambda b: b.slots[6][0] in (b.slots[1][0], b.slots[3][0]) or b.aips.get(4, 0) > 0,
                        'slot 6 is used with the chance in aip4, then rests for aip3 ticks. aip4 is 0')],
    'HighPriest': [(lambda b: b.aips.get(4, 0) > 0,
                    'slot 2 is cast only for an ally at 75% life or less. Only slot 1, chance aip4, goes to a hero')],
    'Megademon': [(lambda b: len(b.slots[1]) > 2 and b.slots[1][2] > 2,
                   'the skill level is the range in subtiles. Give slot 1 a level')],
}

# These never swing, so their body may lack an Attack1 hit frame.
NO_MELEE = ('Summoner', 'OblivionKnight')

# monstats columns the generator owns. CELLS may not name them.
RESERVED = re.compile(
    r'Id|\*hcIdx|BaseId|NextInClass|NameStr|MonStatsEx|MonProp|AI|Code|enabled|spawn|minion[12]|SetBoss|BossXfer'
    r'|PartyM(in|ax)|(Min|Max)Grp|Rarity|Velocity|Run|boss|primeevil|noRatio|deathDmg|SplEndDeath'
    r'|(Level|aidel|aidist|aip\d|TreasureClass.*|Res..)(\([NH]\))?|(Skill|Sk)\d.*|SendSkills|TCQuest.*'
    r'|.*\([NH]\)|\*eol')
SEQUENCED = {'anim': 'SQ', 'seqtrans': 'SQ', 'monanim': 'xx', 'seqnum': '', 'range': 'none'}


@dataclass(frozen=True)
class Link:
    """What the designer and the engineer agree on. Frozen before either starts."""
    body: str           # stock monstats Id whose Code, BaseW and monstats2 row stand in for ours
    code: str           # its monstats Code
    weapon: str         # its monstats2 BaseW
    clips: dict         # clip -> length in ticks, all ten
    contacts: dict      # clip -> tick of the hit or release, for each action clip in use
    bones: tuple        # joints the effects attach to
    scale: float = 1.   # unit scale in game
    velocity: tuple = ()                        # what the walk and run clips were made for
    points: dict = field(default_factory=dict)  # clip -> {tick: (x, y, z)} from the root, in game units

    @property
    def effect_scale(self):
        """What the game multiplies an effect on this unit by. Sizes and offsets are divided by
        it, so a module gives them in game units whatever the unit's scale is."""
        return self.scale if EFFECTS_TAKE_UNIT_SCALE else 1.

    @classmethod
    def read(cls, key, body):
        """The designer's link.json, as last copied to links/ by --pull."""
        data = json.loads((LINKS / f'{key}.json').read_bytes())
        return cls(body, data['code'], data['weapon'], {c: t['frames'] for c, t in data['clips'].items()},
                   {c: t['hit'] for c, t in data['clips'].items() if t['hit'] is not None},
                   tuple(data['bones']), data['scale'], tuple(data['velocity']),
                   {c: {int(t): tuple(p) for t, p in at.items()} for c, at in data.get('points', {}).items()})


@dataclass(frozen=True)
class Sequence:
    """The server side of a skill clip: {tick: event}. Event 2 releases a missile or
    spell, 1 is a melee contact. Several events need `movement`, for a charge or a leap,
    or `reason`, for anything else.

    A charge has a `lead`: (clip, rows). The game repeats those rows and loops that clip until it
    arrives, and only then plays its own clip. Its events count from the first of the lead's rows.

    `frames`, {event tick: frame}, is for skill function 88, Andariel's spray. It fires one missile for
    each frame from the row before to the event's row, and the frame decides the angle from where the
    monster faces: 4 is 45 degrees to one side, 5 is 34, 8 is straight ahead, 11 is 34 and 12 is 45 to
    the other. The row before an event gets the frame below it, so that each event is one missile.

    `later` is for an event that only plants something: the contact comes that many ticks after it."""
    events: dict
    movement: bool = False
    reason: str = ''
    lead: tuple = ()
    frames: dict = field(default_factory=dict)
    later: int = 0

    @property
    def before(self):
        """Rows ahead of the clip's own."""
        return self.lead[1] if self.lead else 0

    def frame(self, tick, usual):
        """The frame number of a row."""
        return self.frames.get(tick, self.frames[tick + 1] - 1 if tick + 1 in self.frames else usual)


@dataclass(frozen=True)
class Brain:
    """One stock AI with its numbers. Unlisted aips are written blank."""
    aips: dict          # {1: 90, ...}, meanings in monai.txt
    slots: dict         # {1: ('@skill', clip or mode), ...}, with an optional level third
    aidel: int


def _burst(tick, asset, bone, x=0, y=0, z=0, until=None, outlives=False, dropped=False):
    """One particle effect on a joint. With `until` it is removed on that tick, or with the
    clip when a stagger or death cuts it short. That is how the stock Ancients glow.
    One that `outlives` its clip follows the joint for the life its file gives it, but not on
    a corpse. A `dropped` one stays on the ground where it appeared, for its own life."""
    from warden_fx import burst
    event = burst(tick, asset, bone, x, y, z)
    if outlives or dropped:
        if until is not None:
            raise ValueError(f'{asset}: an effect that outlives its clip or is dropped takes no until=')
        event['eventParams'].append({'type': 'AttachToDeadBodyEventParameter',
                                     'name': 'SpawnVFX_Track_eventParams_attachToDeadBody',
                                     'value': False, 'parameterName': 'attachToDeadBody'})
        if dropped:
            next(p for p in event['eventParams'] if p['parameterName'] == 'attachToEntity')['value'] = False
    if until is not None:
        if type(until) is not int or until <= tick:
            raise ValueError(f'{asset}: until={until} must be a tick after {tick}')
        event['duration'] = (until - tick) / 25
        next(p for p in event['eventParams'] if p['parameterName'] == 'hardKillOnTimeout')['value'] = True
        event['eventParams'].append({'type': 'AttachToDeadBodyEventParameter',
                                     'name': 'SpawnVFX_Track_eventParams_attachToDeadBody',
                                     'value': False, 'parameterName': 'attachToDeadBody'})
    return event


def _sound(tick, name, volume=-1):
    """A sounds.txt row played from a clip. Volume runs to 255, and -1 is the row's own."""
    from warden_fx import _sound as sound
    event = sound(tick, name)
    next(p for p in event['eventParams'] if p['parameterName'] == 'volume')['value'] = volume
    return event


def _release(tick, bone, offset=(0., 0., 0.)):
    """Where missiles leave this clip. A missile unit with a TrackReleasePoint component starts
    at that joint and glides onto its own path. Stock bows, skulls and javelins do the same."""
    prefix, kinds = 'AnimationReleasePoint_Track_eventParams_', 'AnimationReleasePoint'
    values = (('Bone', 'boneName', bone), ('Offset', 'offset', dict(zip('xyz', offset))),
              ('UseCurrentPosition', 'useCurrentPosition', False))
    return {'type': kinds, 'name': kinds + '_Item', 'eventTimestamp': tick / 25, 'duration': 0., 'isCritical': False,
            'eventParams': [{'type': f'{kinds}{kind}Parameter', 'name': prefix + name, 'value': value,
                             'parameterName': name} for kind, name, value in values]}


class Creature:
    """A creature module, checked. `problems` lists everything wrong with it."""

    def __init__(self, key, module):
        self.key, self.module, self.id = key, module, TAG + key
        self.name_key = 'RMapMob' + key.capitalize()
        self.problems = self._check()

    def __getattr__(self, name):
        # Reached only for names the instance lacks: the module's declarations.
        if name.startswith('__') or 'module' not in self.__dict__:
            raise AttributeError(name)
        optional = {'ROLE': 'line', 'STATS': {}, 'CELLS': {}, 'BODY': {}, 'SEQUENCES': {}, 'ART': {}, 'SOUNDS': {},
                    'RELEASES': {}, 'PACK': None}
        if hasattr(self.module, name):
            return getattr(self.module, name)
        if name in optional:
            return optional[name]
        raise AttributeError(f'{self.key}.py does not define {name}')

    @property
    def name(self):
        return self.module.NAME

    @property
    def spawn(self):
        """(Rarity, MinGrp, MaxGrp)"""
        rarity, *pack = cfg.MAP_ROLES[self.ROLE]
        return (rarity, *(self.PACK or pack))

    @property
    def brain(self):
        return self.BRAINS[self.AI]

    def own(self, value):
        """'@x' is this creature's own row x. Anything else is taken as it stands."""
        return f'{self.id}_{value[1:]}' if isinstance(value, str) and value.startswith('@') else value

    def sequence(self, clip):
        return f'seq_{self.id}_{clip}'

    def slots(self):
        """{slot: (skill name, monstats mode, level, clip)} for the chosen AI."""
        out = {}
        for number, (skill, play, *level) in sorted(self.brain.slots.items()):
            sequenced = play in self.SEQUENCES
            out[number] = (self.own(skill), self.sequence(play) if sequenced else play,
                           level[0] if level else 1, play if sequenced else MODE_CLIPS[play])
        return out

    def events(self):
        """{clip: timeline events} from the module's effects(burst), RELEASES and SOUNDS."""
        out = {clip: list(events) for clip, events in self.particles().items()}
        for clip, bone in self.RELEASES.items():
            # Stock sets the point on the tick of the hit or a little before, never after.
            hit = self.LINK.contacts[clip]
            if isinstance(bone, tuple):
                joint, offset = bone
                event = _release(hit, joint, [v / self.LINK.effect_scale for v in offset])
            else:
                event = _release(hit - 1, bone)
            out.setdefault(clip, []).append(event)
        for clip, cues in self.SOUNDS.items():
            out.setdefault(clip, []).extend(_sound(tick, *((cue,) if isinstance(cue, str) else cue))
                                            for tick, cue in cues.items())
        return out

    def particles(self):
        def burst(tick, asset, bone, x=0, y=0, z=0, **how):
            x, y, z = (v / self.LINK.effect_scale for v in (x, y, z))
            return _burst(tick, asset, bone, x, y, z, **how)
        return self.module.effects(burst) if hasattr(self.module, 'effects') else {}

    def _check(self):
        missing = [n for n in ('NAME', 'THEME', 'BASE', 'LINK', 'RESIST', 'SPEED', 'BRAINS', 'AI', 'build')
                   if not hasattr(self.module, n)]
        if missing:
            return ['missing ' + ', '.join(missing)]
        out, link = [], self.LINK
        # A number at the end of a missile name would not match its key in missiles.json.
        if not re.fullmatch(r'[a-z]+', self.key):
            out.append('the file name must be lower case letters only')
        if self.THEME not in {t['key'] for t in cfg.THEMES}:
            out.append(f'THEME {self.THEME!r} is not a map theme')
        if self.ROLE not in cfg.MAP_ROLES:
            out.append(f'ROLE {self.ROLE!r} is not one of {", ".join(cfg.MAP_ROLES)}')
        if self.PACK and not (len(self.PACK) == 2 and 1 <= self.PACK[0] <= self.PACK[1] <= 6):
            out.append(f'PACK {self.PACK} must be the smallest and largest pack, 1 to 6')
        if set(self.RESIST) != set(RESISTANCES):
            out.append(f'RESIST needs exactly {", ".join(RESISTANCES)}')
        elif sum(v >= 95 for v in self.RESIST.values()) > 1:
            out.append('RESIST: one immunity at most')
        for column in self.CELLS:
            if RESERVED.fullmatch(column):
                out.append(f'CELLS: the generator owns {column}')
        if set(link.clips) != set(CLIPS) or any(type(n) is not int or n < 2 for n in link.clips.values()):
            return out + [f'LINK.clips needs a length of 2 ticks or more for each of {", ".join(CLIPS)}']
        for clip, tick in link.contacts.items():
            if clip not in ACTIONS or type(tick) is not int or not 0 < tick < link.clips[clip]:
                out.append(f'LINK.contacts[{clip!r}] = {tick}: use a tick inside an action clip')
        if not 0 < link.scale <= 3:
            out.append('LINK.scale must be between 0 and 3')
        if link.velocity and tuple(self.SPEED) != tuple(link.velocity):
            out.append(f'SPEED is {self.SPEED}, but the clips were made for {link.velocity}')
        out += self._check_timing() + self._check_brains()
        return out or self._check_events()

    def _check_timing(self):
        out, link, frames = [], self.LINK, animdata()
        if f'{link.code}A1{link.weapon}'.upper() not in frames:
            return [f'LINK: AnimData has no {link.code}A1{link.weapon}']
        for clip, mode in (('attack1', 'A1'), ('attack2', 'A2')):
            token = f'{link.code}{mode}{link.weapon}'.upper()
            count, speed, hits = frames.get(token, (0, 0, {}))
            # The exporter retimes these two to the body that decides the server's hit.
            if len(hits) == 1:
                length, contact = (round(n * 256 / speed) for n in (count, *hits))
                if (link.clips[clip], link.contacts.get(clip)) != (length, contact):
                    out.append(f'LINK: {clip} must be {length} ticks with contact {contact} ({token} in AnimData)')
        for clip, sequence in self.SEQUENCES.items():
            if clip not in ACTIONS:
                out.append(f'SEQUENCES: {clip!r} is not an action clip')
                continue
            events, length = sequence.events, link.clips[clip] + sequence.before
            if sequence.lead and (sequence.lead[0] not in link.clips or not sequence.movement or 0 not in events):
                out.append(f'SEQUENCES[{clip!r}]: a lead is (clip, rows), needs movement=True and an event on row 0')
            if not events or any(type(t) is not int or not 0 <= t < length or e not in (1, 2, 3, 4)
                                 for t, e in events.items()):
                out.append(f'SEQUENCES[{clip!r}]: events must be {{tick: 1 to 4}} inside its {length} ticks')
            elif link.contacts.get(clip, -99) + sequence.before - sequence.later not in events:
                out.append(f'SEQUENCES[{clip!r}]: LINK.contacts must name one of its event ticks, `later` included')
            elif any(t not in events or t - 1 in sequence.frames or t < 1 for t in sequence.frames):
                out.append(f'SEQUENCES[{clip!r}]: frames belong to event ticks, with a free tick before each')
            elif len(events) > 1 and not (sequence.movement or sequence.reason):
                out.append(f'SEQUENCES[{clip!r}]: several events need movement=True or a reason')
        return out

    def _check_brains(self):
        out = []
        if self.AI not in self.BRAINS:
            out.append(f'AI {self.AI!r} has no entry in BRAINS')
        for ai, brain in self.BRAINS.items():
            if ai not in AIS:
                out.append(f'{ai} is not on the list of AIs that cast: {", ".join(AIS)}')
                continue
            if not set(brain.aips) <= set(range(1, 9)) or not set(brain.slots) <= set(range(1, 9)):
                out.append(f'{ai}: aips and slots are numbered 1 to 8')
            empty = sorted(set(AIS[ai][0]) - set(brain.slots))
            if empty:
                out.append(f'{ai} also uses Skill slot {", ".join(map(str, empty))}: repeat a real skill there')
            else:
                out += [f'{ai}: {message}' for good, message in AI_TRAPS.get(ai, ()) if not good(brain)]
            clips = {}
            for number, (skill, play, *_) in brain.slots.items():
                if play in self.SEQUENCES:
                    if not skill.startswith('@'):
                        out.append(f'{ai} slot {number}: only an own skill (@name) can play a sequence')
                    elif clips.setdefault(skill, play) != play:
                        out.append(f'{ai}: {skill} plays two clips, but a skill has one HD state')
                elif play not in MODE_CLIPS:
                    out.append(f'{ai} slot {number}: {play!r} is neither a clip in SEQUENCES nor one of '
                               + ', '.join(MODE_CLIPS))
        return out

    def _check_events(self):
        out = []
        for clip, cues in self.SOUNDS.items():
            if any(type(t) is not int or not 0 <= t < self.LINK.clips.get(clip, 0) for t in cues):
                out.append(f'SOUNDS[{clip!r}]: ticks must lie inside a clip')
        for clip, bone in self.RELEASES.items():
            if isinstance(bone, tuple):
                if len(bone) != 2 or not isinstance(bone[1], tuple) or len(bone[1]) != 3:
                    return out + [f'RELEASES[{clip!r}]: expected (joint, (x, y, z))']
                bone = bone[0]
            if clip not in self.LINK.contacts or bone not in self.LINK.bones:
                return out + [f'RELEASES[{clip!r}]: needs a clip with a contact tick and a joint in LINK.bones']
        out += [f'{clip} has {len(events)} timeline events, the limit is {MAX_EVENTS}'
                for clip, events in self.events().items() if len(events) > MAX_EVENTS]
        for clip, events in self.events().items():
            ticks = [round(e['eventTimestamp'] * 25) for e in events]
            out += [f'{clip} starts {ticks.count(t)} events on tick {t}, the limit is {MAX_BEATS}'
                    for t in sorted(set(ticks)) if ticks.count(t) > MAX_BEATS]
        for clip, events in self.particles().items():
            if clip not in CLIPS:
                out.append(f'effects: {clip!r} is not a clip')
                continue
            for event in events:
                tick, end = (round(t * 25) for t in (event['eventTimestamp'], event['eventTimestamp'] + event['duration']))
                if end > self.LINK.clips[clip]:
                    out.append(f'effects: {clip} ends before tick {end}')
                asset = next(p['value'] for p in event['eventParams'] if p['parameterName'] == 'filename')
                own = Path(asset).stem.removeprefix(self.key + '_')
                loose = any(p['parameterName'] == 'attachToDeadBody' for p in event['eventParams']) and end == tick
                if '/rmob/' in asset and own in self.ART and end == tick:
                    if not loose:
                        out.append(f'effects: {clip}: {own} outlasts the clip, so it needs until=')
                    elif not getattr(self.ART[own], 'lasts', None):
                        out.append(f'effects: {clip}: {own} is on its own, so its art needs lasts=')
                bone, = [p['value'] for p in event['eventParams'] if p['parameterName'] == 'boneName']
                if tick >= self.LINK.clips[clip]:
                    out.append(f'effects: {clip} ends before tick {tick}')
                if bone not in self.LINK.bones:
                    out.append(f'effects: {clip} uses bone {bone!r}, which LINK.bones does not list')
        return out

    def notes(self):
        """Things that are allowed but worth a second look."""
        out = [f'{self.AI}: {AIS[self.AI][1]}']
        for clip, sequence in self.SEQUENCES.items():
            release = self.LINK.contacts[clip]
            if not sequence.movement and release < EARLIEST_RELEASE:
                out.append(f'{clip} releases at tick {release}. A skill to dodge needs {EARLIEST_RELEASE} or more')
            if len(sequence.events) > 1:
                out.append(f'{clip} has {len(sequence.events)} events: {sequence.reason or "movement"}')
        out += [f'{clip} has {len(events)} timeline events, more than {GOOD_EVENTS}'
                for clip, events in self.events().items() if len(events) > GOOD_EVENTS]
        return out


@lru_cache(None)
def animdata():
    """{'YEA1HTH': (frames, speed, {action frame: action})} from the mod's AnimData.
    Speed 256 is one frame a tick. Action 1 is a melee hit and 2 releases a missile."""
    data = (REPO / 'data/global/animdata.d2').read_bytes()
    out, at = {}, 0
    for _ in range(256):
        count, = struct.unpack_from('<I', data, at)
        at += 4
        for _ in range(count):
            name, frames, speed, flags = struct.unpack_from('<8sII144s', data, at)
            out[name.partition(b'\0')[0].decode().upper()] = (
                frames, speed, {i: f for i, f in enumerate(flags[:frames]) if f})
            at += 160
    if at != len(data):
        raise ValueError('animdata.d2 has an unexpected layout')
    return out


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------

_override = None


def keys():
    """Every file in this folder is a creature, except those starting with an underscore."""
    return sorted(p.stem for p in FOLDER.glob('*.py') if not p.stem.startswith('_'))


def load(key):
    if key not in keys():
        raise SystemExit(f'No creature {key!r} in {FOLDER}. Found: {", ".join(keys()) or "none"}')
    return Creature(key, import_module('mobs.' + key))


def creatures():
    """The creatures in theme order. A theme has room for one."""
    found = [load(k) for k in keys()] if _override is None else list(_override)
    broken = [f'{c.key}: {p}' for c in found for p in c.problems]
    if broken:
        raise SystemExit('Broken map monsters:\n  ' + '\n  '.join(broken))
    order = [t['key'] for t in cfg.THEMES]
    found.sort(key=lambda c: order.index(c.THEME))
    for a, b in zip(found, found[1:]):
        if a.THEME == b.THEME:
            raise SystemExit(f'{a.key} and {b.key} both claim {a.THEME}. A theme takes one creature')
    return found


@contextmanager
def only(*chosen):
    """Generate with exactly these creatures, whatever the folder holds."""
    global _override
    before, _override = _override, chosen
    try:
        yield
    finally:
        _override = before


def creature_of(theme):
    return next((c for c in creatures() if c.THEME == theme), None)


def population_names(theme):
    """A theme's level cells. The creature goes second to last: population affixes
    replace the last one."""
    names = [f'rmap_{theme}_{i}' for i in range(len(cfg.MAP_MONSTERS[theme]))]
    creature = creature_of(theme)
    if creature:
        names.insert(len(names) - 1, creature.id)
    return names


# ---------------------------------------------------------------------------
# Rows
# ---------------------------------------------------------------------------

class Kit:
    """What a creature's build(kit) adds rows with. Names are short, without '@', and
    every value may use '@name' for one of the creature's own rows."""

    def __init__(self, api, creature, skills, states, missiles):
        self.api, self.creature = api, creature
        self.skills, self.states, self.missiles = skills, states, missiles
        self.clips = {skill: clip for skill, mode, _, clip in creature.slots().values() if mode.startswith('seq_')}
        self.sources, self.units = {}, {}

    def _clone(self, table, column, source, name, values):
        if not re.fullmatch(r'[a-z]+(_[a-z]+)*', name):
            raise SystemExit(f'{self.creature.key}: row name {name!r} must be lower case words')
        full = f'{self.creature.id}_{name}'
        if any(r[table.col(column)] == full for r in table.rows):
            raise SystemExit(f'{self.creature.key}: {full} is defined twice')
        row = list(table.find(table.col(column), source))
        if table is self.skills and row[table.col('charclass')]:
            row[table.col('maxlvl')] = cfg.MONSTER_SKILL_MAXLVL
        self.api.set_cells(row, table, {column: full, **{k: str(self.creature.own(v)) for k, v in values.items()}})
        table.append(row)
        return row, full

    def skill(self, source, name, values):
        """Clone a skill row without its class, cost and requirements. A skill that plays
        a sequence gets the columns for it, unless it is a movement skill."""
        at = self.skills.next_index
        full = f'{self.creature.id}_{name}'
        sequence = self.creature.SEQUENCES.get(self.clips.get(full))
        played = SEQUENCED if sequence and not sequence.movement else {}
        _, full = self._clone(self.skills, 'skill', source, name, {
            '*Id': at, 'charclass': '', 'skilldesc': '', 'reqskill1': '', 'reqskill2': '', 'reqskill3': '',
            'reqlevel': '1', 'mana': '0', 'minmana': '0', 'startmana': '0', 'lvlmana': '0',
            'ItemEffect': '', 'ItemCastSound': '', **played, **values})
        return full

    def missile(self, source, name, values, unit=None):
        """Clone a missile row. It is drawn as the source's HD unit, or as `unit`, the
        name of a file in data/hd/missiles."""
        column = self.missiles.col('*ID')
        # Hand-authored missiles can follow the generated block. Keep existing
        # map IDs stable and skip any occupied IDs when the block grows.
        next_id = 1 + max(int(r[column]) for r in self.missiles.head() if r[column].isdigit())
        taken = {int(r[column]) for r in self.missiles.rows[self.missiles.next_index:] if r[column].isdigit()}
        while next_id in taken:
            next_id += 1
        _, full = self._clone(self.missiles, 'Missile', source, name,
                              {'*ID': next_id, 'CollideFriend': '0', **values})
        self.sources[full] = source
        if unit:
            self.units[full] = unit
        return full

    def state(self, source, name, values):
        """Clone a states row. A last resort: prefer a stock state."""
        at = self.states.next_index
        if at >= MAX_STATES:
            raise SystemExit(f'states.txt is full: ids must stay below {MAX_STATES}')
        return self._clone(self.states, 'state', source, name, {'*ID': at, **values})[1]


def _monster(api, creature, monsters):
    """The monstats row, scaled and stripped like every other map population row."""
    import endgame
    col, link, brain = monsters.col, creature.LINK, creature.brain
    diffs = ('', '(N)', '(H)')

    def column(stem, diff):
        return stem + diff if stem + diff in monsters.header else stem[0].lower() + stem[1:] + diff

    source = list(monsters.find(col('Id'), creature.BASE))
    blank = ['BaseId', 'NextInClass', 'DescStr', 'placespawn', 'spawnmode', 'SetBoss', 'BossXfer', 'PartyMin',
             'PartyMax', 'SplEndDeath', 'SplGetModeChart', 'SplEndGeneric', 'SplClientEnd', 'SkillDamage', 'SendSkills']
    blank += [c for c in monsters.header if c.startswith('Miss')]
    api.set_cells(source, monsters, {**dict.fromkeys(blank, ''),
                                     **{k: str(creature.own(v)) for k, v in creature.CELLS.items()}})
    # Maps are one difficulty: what the shared scaling leaves alone follows Hell too.
    unscaled = [f'El{i}{part}' for i in (1, 2, 3) for part in ('Pct', 'Dur')] + ['Drain', 'coldeffect', 'ToBlock']
    for stem, value in creature.STATS.items():
        if stem not in (*endgame.SCALED, *unscaled):
            raise SystemExit(f'{creature.key}: STATS has no {stem}. Use {", ".join((*endgame.SCALED, *unscaled))}')
        source[col(column(stem, '(H)'))] = str(value)
    for kind, value in creature.RESIST.items():
        source[col(f'Res{kind}(H)')] = str(value)

    row = endgame.population_row(api, monsters, source, creature.id, creature.ROLE)
    cells = {'BaseId': creature.id, 'NameStr': creature.name_key, 'MonStatsEx': creature.id, 'AI': creature.AI,
             'Code': link.code, 'deathDmg': '0', 'Velocity': str(creature.SPEED[0]), 'Run': str(creature.SPEED[1])}
    if creature.PACK:
        cells.update(MinGrp=str(creature.PACK[0]), MaxGrp=str(creature.PACK[1]))
    slots = creature.slots()
    for i in range(1, 9):
        skill, mode, level, _ = slots.get(i, ('', '', '', ''))
        cells.update({f'Skill{i}': skill, f'Sk{i}mode': mode, f'Sk{i}lvl': str(level)})
    for diff in diffs:
        cells[f'aidel{diff}'] = str(brain.aidel)
        cells[f'aidist{diff}'] = str(cfg.MAP_AIDIST)
        cells.update({f'aip{i}{diff}': str(brain.aips.get(i, '')) for i in range(1, 9)})
        cells.update({column(stem, diff): row[col(column(stem, '(H)'))] for stem in unscaled})
    api.set_cells(row, monsters, cells)
    return row


def generate(api, themes, combat, bodies, missiles, sequences, runtime):
    """Append every creature's rows and put its id into the theme's populations.
    Returns the missiles' stock sources and their own HD units."""
    skills, states, _, monsters = combat
    for table in (skills, states, monsters, bodies, missiles, sequences):
        table.mob_tail()
    sources, units = {}, {}
    for creature in creatures():
        link = creature.LINK
        kit = Kit(api, creature, skills, states, missiles)
        creature.module.build(kit)
        sources.update(kit.sources)
        units.update(kit.units)

        stock = monsters.find(monsters.col('Id'), link.body)
        body = list(bodies.find(bodies.col('Id'), stock[monsters.col('MonStatsEx')]))
        found = stock[monsters.col('Code')], body[bodies.col('BaseW')]
        if tuple(map(str.upper, found)) != (link.code.upper(), link.weapon.upper()):
            raise SystemExit(f'{creature.key}: LINK says {link.code}/{link.weapon}, but {link.body} is {"/".join(found)}')
        api.set_cells(body, bodies, {'revive': '', **{k: str(v) for k, v in creature.BODY.items()},
                                     'Id': creature.id, '*hcIdx': str(bodies.next_index), 'mSQ': '1'})
        bodies.append(body)

        frames = animdata()[f'{link.code}A1{link.weapon}'.upper()][0]
        for clip, sequence in creature.SEQUENCES.items():
            length = link.clips[clip]
            before = sequence.before
            for tick in range(before + length):
                # The mode changes where the lead ends, as in the stock charges.
                mode, frame = ('WL', 2 * tick) if tick < before else ('A2' if before else 'A1', (tick - before) * frames // length)
                frame = sequence.frame(tick, frame)
                sequences.append([creature.sequence(clip), mode, str(frame), '', str(sequence.events.get(tick, '')), '0'])

        index = api.next_monster_index(monsters)
        monsters.append(_monster(api, creature, monsters))
        theme = next(i for i, tp in enumerate(themes) if tp['theme']['key'] == creature.THEME)
        for profile in runtime['population_profiles'][theme]:
            profile.insert(len(profile) - 1, index)
        runtime.setdefault('hd_units', {})[creature.id] = creature.id
    return sources, units


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def dry_run(creature):
    """Build with this creature alone and check the result. Returns its problems."""
    import generate_maps as gen
    from mobs import _checks
    if creature.problems:
        return creature.problems
    with only(creature):
        tables, strings, assets, _ = gen.build(gen.theme_plans(), gen.item_plans())
        tables = {t.path.stem: t for t in tables if t.path.parent == gen.EXCEL}
        hd = json.loads(assets[gen.REPO / 'data/hd/missiles/missiles.json'])
        own = [f'{name} {r[0]}' for name in ('monstats', 'monstats2', 'skills', 'states', 'missiles')
               for r in tables[name].rows if r[0].startswith(creature.id)]
        print(f'{creature.id}: {creature.name}, {creature.THEME}, {creature.ROLE}, {creature.AI}')
        print('  rows: ' + ', '.join(own))
        problems = (_checks.row_problems(creature, tables, hd) + _checks.theme_problems(creature.THEME, tables)
                    + _checks.name_problems(creature, strings['monsters.json']) + _checks.effect_problems(creature))
        if _checks.has_assets(creature):
            # The HD files name skills by row, so they go with the generated tables, where every
            # creature has its rows, and not with this one built alone.
            tables = {name: gen.Table(gen.EXCEL / f'{name}.txt') for name in _checks.ORDERED}
            if creature.id not in {r[0] for r in tables['monstats'].rows}:
                return problems + ['the tables lack this creature. Run generate_maps.py, then stage_mobs.py']
            return problems + _checks.asset_problems(creature, tables, hd)
        print('  no HD unit yet, so its files were not checked')
        return problems


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--dry-run', metavar='KEY', help='build one creature in memory and report problems')
    action.add_argument('--links', action='store_true', help='print every link table as JSON')
    action.add_argument('--pull', metavar='KEY', help="copy the designer's link.json from d2rr-models")
    action.add_argument('--save-order', action='store_true', help='rewrite _row_order.json')
    args = parser.parse_args()
    if args.save_order:
        from mobs import _checks
        return _checks.save_order()
    if args.pull:
        models = Path(os.environ.get('D2RR_MODELS') or 'C:/dev/d2r/d2rr-models')
        data = (models / f'jobs/{TAG}{args.pull}/link.json').read_bytes().replace(b'\r\n', b'\n')
        LINKS.mkdir(exist_ok=True)
        (LINKS / f'{args.pull}.json').write_bytes(data)
        return 0
    if args.links:
        from dataclasses import asdict
        print(json.dumps({c.key: dict(theme=c.THEME, **asdict(c.LINK)) for c in creatures()}, indent=2))
        return 0
    creature = load(args.dry_run)
    problems = dry_run(creature)
    if not problems:
        for note in creature.notes():
            print('  note: ' + note)
    for problem in problems:
        print('  PROBLEM: ' + problem)
    print(f'{len(problems)} problems. Nothing was written.')
    return 1 if problems else 0
