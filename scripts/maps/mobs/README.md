# Custom map monsters

One regular monster per map theme, each with its own model, clips and skill. This folder holds the game side: one module per creature. The models come from `tools/mobs` in the `d2rr-models` repo. That folder's `INTEGRATION.md` explains the reasons behind the rules here.

## For engineers

You write one file, `scripts/maps/mobs/<key>.py`. Dropping it in this folder adds the creature. No shared file needs an edit. The key is lower case letters only, and every row gets it as a prefix: `rmob_<key>`.

Check your work with a dry run. It builds all tables in memory with your creature alone, and never writes:

```
python scripts/maps/mobs/__init__.py --dry-run <key>
```

Do not run `generate_maps.py` without `--check`, or `stage_mobs.py`. The integrator does that.

### What a module defines

| Name | Required | Meaning |
|---|---|---|
| `NAME` | yes | Name shown in game, used for every language |
| `THEME` | yes | Theme key from `maps_config.THEMES`. One creature per theme |
| `BASE` | yes | Stock `monstats` row that fills the columns you do not set, including life, armour and damage |
| `LINK` | yes | The agreement with the designer, see below |
| `RESIST` | yes | `Dm Ma Fi Li Co Po`, at most one of 95 or more |
| `SPEED` | yes | `(Velocity, Run)` |
| `BRAINS`, `AI` | yes | One `Brain` per stock AI you might use, and the name of the one in use |
| `build(kit)` | yes | Adds your skills, missiles and states |
| `SEQUENCES` | for skills | Which skill clips have a server sequence, and on which tick they act |
| `effects(burst)` | no | Particle events, as `{clip: [burst(...), ...]}` |
| `SOUNDS` | no | Sounds a clip plays, as `{clip: {tick: name}}` or `{tick: (name, volume)}` |
| `RELEASES` | no | Where a missile leaves the body, as `{clip: joint}` one tick early or `{clip: (joint, (x, y, z))}` at contact in game units. Its HD unit needs a release point: `Missile(..., release=seconds)` |
| `ART` | no | Own effect files: a danger circle that counts, a line where the danger starts, a mine, a crack, a blade that flies high and drops, a glow, a real light, a repainted missile, a `Picture` you paint yourself, which can flow, a `Stock` effect of the game with your colours and sizes, or `Layers` of several effects in one missile. See `_art.py`, and `_preview.py` to look at them |
| `ROLE` | no | `trash`, `line` (default) or `elite` |
| `PACK` | no | `(smallest, largest)` pack, if not the one of its `ROLE` |
| `STATS` | no | Overrides for `BASE`, in stock Hell numbers: `{'MinHP': 300, 'A1MinD': 80}` |
| `CELLS` | no | Other `monstats` columns, such as `MonSound` or `MissA1` |
| `BODY` | no | `monstats2` columns, such as `SizeX` |

`@name` means your own row of that name. It works in brain slots, in `CELLS` and in every value you give the kit: `'@pulse'` becomes `rmob_<key>_pulse`.

### Example

`test_mobs.py` builds this exact module, so it stays correct.

```python
"""Ember Ram: stamps the ground and sends out a ring of sparks."""
from mobs import Brain, Link, Sequence

NAME = 'Ember Ram'
THEME = 'highlands'
BASE = 'goatman5'
ROLE = 'line'
RESIST = dict(Dm=25, Ma=0, Fi=75, Li=25, Co=0, Po=25)
SPEED = (8, 10)
STATS = {'MinHP': 200, 'MaxHP': 240}
CELLS = {'MonSound': 'siegebeast', 'UMonSound': 'siegebeast'}

LINK = Link(
    body='goatman5', code='GM', weapon='2hs',
    clips=dict(neutral=50, walk=24, run=16, attack1=20, attack2=16, cast=24,
               signature=42, gethit=9, death=40, dead=2),
    contacts=dict(attack1=12, attack2=8, signature=23),
    bones=('root', 'skull'))

# The stamp lands on tick 23. Event 2 releases the skill.
SEQUENCES = {'signature': Sequence({23: 2})}

# Change AI to 'Vampire' to switch. Slots are (skill, clip or mode), then a level if not 1.
BRAINS = {
    'PinHead': Brain(aidel=13, aips={1: 90, 2: 10, 3: 100, 4: 8, 5: 40, 6: 0},
                     slots={1: ('@stamp', 'signature'), 2: ('@stamp', 'signature')}),
    'Vampire': Brain(aidel=13, aips={1: 70, 2: 40, 3: 8, 4: 100, 5: 1},
                     slots={n: ('@stamp', 'signature') for n in (1, 2, 3, 4)}),
}
AI = 'PinHead'


def build(kit):
    # Clone a stock row, name it, then list what differs. missile() also takes unit=,
    # the name of an HD unit in data/hd/missiles. Without it the source's unit is drawn.
    # The missile's Skill column says whose damage it deals.
    kit.missile('storm_pulse', 'spark_ring', {
        'Skill': '@stamp', 'Vel': 16, 'MaxVel': 16, 'Accel': 0, 'Range': 10, 'NextDelay': 25})
    kit.skill('Storm Pulse', 'stamp', {
        'srvmissilea': '@spark_ring', 'srvmissileb': '@spark_ring', 'srvmissilec': '@spark_ring',
        'cltmissilea': '@spark_ring', 'castoverlay': '', 'stsound': 'sorceress_cast_fire',
        'EType': 'fire', 'EMin': 120, 'EMax': 160, 'HitShift': 8})


def effects(burst):
    # burst(tick, particle below data/hd/vfx/particles, joint, x, y, z)
    return {'signature': [
        burst(4, 'character/hit_react/vfx_attacksuccess_point_dust', 'skull'),
        burst(23, 'character/enemy/claygolem/Spawn/vfx_claygolem_spawn_dirtspray', 'root')]}
```

### Rules the checks enforce

- **Damage.** A warned special attack does 0.75 to 1.25 ordinary hits of its theme on average, tier for tier, and up to 1.5 if the warning lasts two seconds or more. An attack that hits many times, stays on the floor or mainly slows stays below that. No creature with such an attack comes in packs above 4, except the Winterknot. Use flat damage when skill level controls AI range.
- **AI.** The names in `monai.txt` mislead. Read `AI_TRAPS` in `__init__.py` for what the game code really does with a slot or number.
- **AI slots.** Only the AIs in `mobs.AIS`. Others never cast. Fill every slot the AI uses: repeat a real skill in the spare ones and set its chance to 0. Unlisted `aips` are blank, and `AI_PROFILES` does not apply here.
- **Skills play a sequence.** Name the clip in `SEQUENCES` and use it in a slot. Each skill has one clip. The kit sets `anim`, `seqtrans`, `monanim`, `seqnum` and `range` for you.
- **Plain modes** (`A1 A2 SC S1` to `S4`) work only if the fallback body has a hit frame for them.
- **One event per sequence.** A charge or leap needs several, so it declares them: `Sequence({2: 1, 4: 1, 6: 1, 19: 1}, movement=True)`. Its skill keeps the source row's own animation columns. Any other list of events needs `reason='...'`. Three fields cover the odd cases, and `Sequence` explains them: `lead` for a charge that loops one clip until it arrives, `frames` for the angles of a fan, and `later` when the danger comes some ticks after the event.
- **Windup.** Release no earlier than tick 12 if players should dodge. The dry run mentions an earlier one but allows it.
- **Missiles.** Point the `clt` columns of a skill at your own missiles, or it draws its source's. Set a cloned missile's `Skill` column, or it deals its source's damage. `CollideFriend` is 0, unless the missile buffs allies (`pSrvHitFunc` 18, like Shout's ring): that one needs 1.
- **Elites.** 330 Hell life or more means `elite`. A theme may hold 25% elites, which rules them out in Worldstone and Steppes.
- **States.** `kit.state(source, name, values)` adds one. Prefer a stock state. The loader's state calls stop at id 511.
- **Events.** At most 8 per clip, 10 with a good reason, including release points and sounds, and at most 3 on one tick. Lamp levels are (tick since spawn, intensity) pairs from tick 0 through lasts. An effect with steps is one event: `Count` holds a circle and all its marks. The dry run mentions a clip with more than 8.
- **Sizes.** Every size and offset is in game units, whatever `SCALE` is: 2 units are 1 subtile. The game does not scale a timeline effect with its unit, so a circle's `radius` is the damage radius. Compute it from the missile: `Range * 3 * Vel / 64`. The reason and the switch are at `EFFECTS_TAKE_UNIT_SCALE` in `__init__.py`.
- **Particles.** Only on joints listed in `LINK.bones`. `burst(..., until=tick)` removes one on that tick, or earlier when a stagger or death cuts the clip. Pictures and glows from `ART` need it, because they would outlast the clip. For one that should, give the art `lasts=` and the burst `outlives=True` (it follows the joint, but not on a corpse) or `dropped=True` (it stays on the ground).
- **Mines.** Spread them with a nova burst, not at random. `pSrvHitFunc` 5 and `pCltHitFunc` 4 send a missile along every `sHitPar1`th of 64 directions, so the gaps are always there. 13 gives five and 16 gives four. 9 and 10 leave two side by side. See `toothsower.py`.
- **One hit a second.** `NextHit` with `NextDelay` 25 counts per cast and target. It keeps the missiles of one throw from hitting a hero together. It does nothing between two throwers, and it blocks no other damage.
- **Fans.** `AmaDoMultipleShot` (`srvdofunc` 8) aims its missiles 1 to 1.7 subtiles apart at the target, whatever the distance. So three of them are one broad front with no gap. For lines with real gaps use Andariel's spray (`srvdofunc` 88, `cltdofunc` 48, both start functions blank) and pick each angle with `Sequence.frames`. It turns with the body, which faces one of 8 ways, so the middle line can miss the hero by up to 22 degrees. See `briarhart.py`. The wall skills wander at random.
- **Opacity.** Effects are not shaded, so a light colour glows on a dark floor. Look at every picture on both.
- **Sounds.** A skill's `stsound` plays when the clip starts, not when it hits. Put the sound of the hit in `SOUNDS`. Many stock names, such as `siegebeast_stomp_1`, have no audio file in HD. The dry run reports them.
- **Speed.** Most bodies have no run mode (`mRN` in `monstats2`). They only ever walk, so the walk clip must fit `Velocity`.

The tables hold tier 1 values. The maps plugin raises life and damage per tier.

## The link table

Designer and engineer share only this. Agree on it before either starts, and change it only together.

| Field | Meaning | Designer's side |
|---|---|---|
| key | File name in both repos | `tools/mobs/<key>.py` |
| `THEME` | Theme key | `THEME` |
| `code`, `weapon` | Stock `Code` and `BaseW` that Legacy graphics draw and that time the basic attacks | `BODY` |
| `body` | Stock `monstats` row with that code. Its `monstats2` row is copied | not needed |
| `clips` | Length of all ten clips in ticks of 1/25 second | `TICKS` |
| `contacts` | Tick of the hit or release in each action clip | `TICKS`, `CONTACT` |
| `bones` | Joints that effects attach to | must be in `BONES` |
| `scale` | Unit scale in game, 1 by default | `SCALE` |

- `attack1` and `attack2` are not free. Their length and contact come from the fallback body's `A1` and `A2` rows in AnimData, in real time: frames x 256 / speed. If yours differ, the dry run prints the right numbers.
- Once the model is built, do not type the table. `python scripts/maps/mobs/__init__.py --pull <key>` copies the designer's `link.json` to `links/<key>.json`, and `LINK = Link.read('<key>', body='<stock Id>')` reads it. Pull again after every export.
- A pulled table also has `velocity`, which `SPEED` must match, and `points`: places such as `LINK.points['signature'][66]`, as `(x, y, z)` from the root in game units.
- `python scripts/maps/mobs/__init__.py --links` prints all tables as JSON.

## For the integrator

Run these alone and in this order after any change to a creature, its model or the skills table:

1. `python scripts/maps/mobs/__init__.py --pull <key>`, if the model changed
2. `python scripts/maps/generate_maps.py`
3. Apply the model from `d2rr-models/tools/mobs`.
4. `python scripts/maps/stage_mobs.py`. It writes one HD state per skill and the particle events. A skill's state holds its row index, so it goes stale whenever skill rows move.
5. `cd scripts/maps; python -B -m unittest test_mobs test_maps test_warden_encounters`

`_row_order.json` lists every row whose position is an id. `test_mobs.py` fails if one moves. Rows added at the end are fine. After a deliberate move, run `python scripts/maps/mobs/__init__.py --save-order`.

`ART` files are built by `python scripts/maps/mobs/_art.py <key>`, which needs numpy, `d2rr-models` and the extracted game. Commit what it writes: `data/hd/vfx/*/rmob/<key>_*`, `data/hd/missiles/rmob_<key>_*` and, for a `Blade`, its mesh's entry in `data/hd/model_lod_desc.*`. Run it only after a change to `ART`.

A new creature changes `outputs/map_tables.gen.h`, so the maps plugin must be rebuilt and shipped with the data.
