"""What must hold for a creature's rows, its theme and its HD files.

The dry run and test_mobs.py share these. Each returns readable problems.
`tables` maps a table name to a generate_maps.Table, built or read from a bank."""
import json
import struct
from pathlib import Path

import maps_config as cfg
import mobs

ORDER = mobs.FOLDER / '_row_order.json'
# Tables whose row index is an id somewhere: header, state machines, other tables.
ORDERED = ('monstats', 'monstats2', 'skills', 'missiles', 'states')
SERVER = ('srvmissile', 'srvmissilea', 'srvmissileb', 'srvmissilec')
LOD_INDEX = 'data/hd/model_lod_desc'  # .bin decides what is drawn, .json lists the same models
CLIENT = ('cltmissile', 'cltmissilea', 'cltmissileb', 'cltmissilec', 'cltmissiled')
BUFFS = '18'  # pSrvHitFunc of Shout's ring: it gives the skill's aura to allies, and harms nobody


def cells(table, name):
    return dict(zip(table.header, table.find(0, name)))


def is_mob(name):
    return name.startswith((mobs.TAG, 'seq_' + mobs.TAG))


def row_problems(creature, tables, hd):
    """The creature's own rows. `hd` is missiles.json."""
    out, link = [], creature.LINK
    monster, body = cells(tables['monstats'], creature.id), cells(tables['monstats2'], creature.id)
    for column in ('NextInClass', 'MonProp', 'spawn', 'minion1', 'minion2'):
        if monster[column]:
            out.append(f'monstats {column} must be blank')
    for column in ('boss', 'primeevil', 'noRatio', 'deathDmg'):
        if monster[column] != '0':
            out.append(f'monstats {column} must be 0')
    if monster['BaseId'] != creature.id or monster['MonStatsEx'] != creature.id:
        out.append('BaseId and MonStatsEx must name the creature itself')
    if body['mSQ'] != '1' or body['revive']:
        out.append('monstats2 needs mSQ 1 and a blank revive')
    frames = mobs.animdata()
    # Attack1 is the other AIs' basic swing. A plain mode without a hit frame never releases.
    modes = (set() if monster['AI'] in mobs.NO_MELEE else {'A1'}) | {monster[f'Sk{i}mode'] for i in range(1, 9) if monster[f'Skill{i}']}
    for i in mobs.AIS[monster['AI']][0]:
        if not monster[f'Skill{i}']:
            out.append(f'{monster["AI"]} uses Skill{i}, which is empty')
    for mode in sorted(modes):
        token = f'{link.code}{mode}{link.weapon}'.upper()
        if mode == 'DT':
            out.append('no skill may be cast in DT, the death mode')
        elif not mode.startswith('seq_'):
            actions = frames.get(token, (0, 0, {}))[2]
            if not actions:
                out.append(f'{token} has no hit frame in AnimData, so the engine never lands it')
            elif 2 in actions.values() and mode in ('A1', 'A2') and not monster[f'Miss{mode}']:
                out.append(f'{token} releases a missile instead of a melee hit, and Miss{mode} is empty')

    rows = [r for r in tables['monseq'].rows if r[0].startswith(f'seq_{creature.id}_')]
    if {r[0] for r in rows} != {creature.sequence(c) for c in creature.SEQUENCES}:
        out.append('monseq rows and SEQUENCES name different sequences')
    first = frames[f'{link.code}A1{link.weapon}'.upper()][0]
    for clip, sequence in creature.SEQUENCES.items():
        mine = [r for r in rows if r[0] == creature.sequence(clip)]
        if len(mine) != link.clips[clip] + sequence.before:
            out.append(f'{clip}: {len(mine)} monseq rows for a clip of {link.clips[clip]} ticks')
        if {t: int(r[4]) for t, r in enumerate(mine) if r[4]} != sequence.events:
            out.append(f'{clip}: monseq events differ from SEQUENCES')
        if any(r[1] != ('A2' if sequence.before else 'A1') or not 0 <= int(r[2]) < first for r in mine[sequence.before:]):
            out.append(f'{clip}: monseq uses frames that {link.code} A1 does not have')

    skills = {r[0]: dict(zip(tables['skills'].header, r)) for r in tables['skills'].rows}
    for i in range(1, 9):
        skill, mode = monster[f'Skill{i}'], monster[f'Sk{i}mode']
        if not skill:
            continue
        if skill not in skills:
            out.append(f'Skill{i}: no skill {skill}')
        elif mode.startswith('seq_') and (skills[skill]['anim'], skills[skill]['monanim']) != ('SQ', 'xx'):
            out.append(f'{skill} plays a sequence, so it needs anim SQ and monanim xx')
    missiles = {r[0]: dict(zip(tables['missiles'].header, r)) for r in tables['missiles'].rows}
    for name, skill in skills.items():
        if not name.startswith(creature.id + '_'):
            continue
        for column in SERVER + CLIENT:
            if skill[column] and skill[column] not in missiles:
                out.append(f'{name} {column}: no missile {skill[column]}')
        # The client draws these columns. A clone that keeps them shows its source's effect.
        if any(is_mob(skill[c]) for c in SERVER):
            drawn = [skill[c] for c in CLIENT if skill[c]]
            out += [f'{name} draws the stock missile {m}' for m in drawn if not is_mob(m)]
            if not drawn:
                out.append(f'{name} draws no missile')
    for name, missile in missiles.items():
        if not name.startswith(creature.id + '_'):
            continue
        friends = missile['CollideFriend'] not in ('', '0')
        if missile['pSrvHitFunc'] == BUFFS and not friends:
            out.append(f'{name} buffs its own side but never touches it. Set CollideFriend to 1')
        elif friends and missile['pSrvHitFunc'] != BUFFS:
            out.append(f'{name} would hit its own side')
        if missile['Skill'] and not is_mob(missile['Skill']):
            out.append(f'{name} takes its damage from the stock skill {missile["Skill"]}. Set its Skill column')
        if name not in hd:
            out.append(f'{name} has no HD binding, so it is invisible')
    return out


def theme_problems(theme, tables):
    """The theme's level cells and its balance with the creature in it."""
    out = []
    monsters = {r[0]: dict(zip(tables['monstats'].header, r)) for r in tables['monstats'].rows}
    index = next(i for i, t in enumerate(cfg.THEMES) if t['key'] == theme)
    levels = tables['levels']
    level = dict(zip(levels.header, levels.find(levels.col('Id'), str(cfg.FIRST_LEVEL_ID + index * 2))))
    names = mobs.population_names(theme)
    for group in ('mon', 'nmon', 'umon'):
        if [level[f'{group}{i}'] for i in range(1, 26)] != names + [''] * (25 - len(names)):
            out.append(f'levels {group} cells differ from the population')
    if int(level['NumMon']) != len(names) or len(names) > cfg.MAP_MONSTER_LIMIT:
        out.append(f'NumMon {level["NumMon"]} for {len(names)} types, the limit is {cfg.MAP_MONSTER_LIMIT}')

    packs = bodies = elites = 0
    immune = dict.fromkeys(mobs.RESISTANCES, 0)
    roles = {f'rmap_{theme}_{i}': cfg.map_role(code) for i, code in enumerate(cfg.MAP_MONSTERS[theme])}
    for name in names:
        row = monsters[name]
        creature = mobs.creature_of(theme) if is_mob(name) else None
        role = creature.ROLE if creature else roles[name]
        rarity, low, high = (int(row[c]) for c in ('Rarity', 'MinGrp', 'MaxGrp'))
        if (rarity, low, high) != (creature.spawn if creature else cfg.MAP_ROLES[role]):
            out.append(f'{name}: rarity and pack size are not those of {role}')
        if creature and role != 'elite':
            # Undo the map scaling to compare with the stock rows of the same rule.
            stock = int(row['MinHP(H)']) / cfg.TIERS[0]['scale'] / 1.5
            if stock >= 330:
                out.append(f'{name}: {stock:.0f} Hell life or more makes it an elite')
        count = rarity * (low + high) / 2
        packs, bodies, elites = packs + rarity, bodies + count, elites + count * (role == 'elite')
        for kind in immune:
            immune[kind] += count * (int(row[f'Res{kind}(H)'] or 0) >= 95)
    if elites / bodies > .25:
        out.append(f'{theme}: {elites / bodies:.1%} elites, the limit is 25%')
    if not 3.5 <= bodies / packs <= 4.6:
        out.append(f'{theme}: average pack {bodies / packs:.2f}, the range is 3.5 to 4.6')
    out += [f'{theme}: {n / bodies:.0%} immune to {kind}, the limit is 50%' for kind, n in immune.items() if n / bodies >= .5]
    for ai in ('Vampire', 'BloodLord'):
        if sum(monsters[n]['AI'] == ai for n in names) > 1:
            out.append(f'{theme}: more than one monster runs the {ai} AI')
    return out


def name_problems(creature, entries):
    entry = next((e for e in entries if e.get('Key') == creature.name_key), None)
    if entry is None:
        return [f'{creature.name_key} is not in monsters.json']
    empty = [k for k, v in entry.items() if k not in ('id', 'Key') and not v]
    return [f'{creature.name_key} is empty in {", ".join(empty)}'] if empty else []


def _asset(ref):
    """Whether a data/... path exists in the mod or the extracted game. None if the
    extracted game is not on this machine and the mod does not have it."""
    from warden_fx import particles
    relative = ref.removeprefix('data/')
    if (mobs.REPO / 'data' / relative).is_file():
        return True
    return (particles.BASE_DATA / relative).is_file() if particles.BASE_DATA.is_dir() else None


def effect_problems(creature):
    """The particles and sounds the module names."""
    from generate_maps import EXCEL, Table
    table = Table(EXCEL / 'sounds.txt')
    known = {r[0]: r for r in table.rows}
    silent = {n for n, r in known.items() if not r[table.col('Redirect')] and r[table.col('FileName')] in ('', 'none.flac')}
    sounds = {cue if isinstance(cue, str) else cue[0] for cues in creature.SOUNDS.values() for cue in cues.values()}
    refs = {p['value'] for events in creature.events().values() for e in events
            for p in e['eventParams'] if p['parameterName'] == 'filename'}
    return ([f'effects: no particle {ref}' for ref in sorted(refs) if _asset(ref) is False]
            + [f'SOUNDS: no sound {name}' for name in sorted(sounds - set(known))]
            + [f'SOUNDS: {name} has no audio file' for name in sorted(sounds & silent)])


def lod_key(path):
    """The FNV-1a hash that names a model in model_lod_desc.bin."""
    key = 0x811C9DC5
    for byte in path.lower().encode():
        key = (key ^ byte) * 0x01000193 & 0xFFFFFFFF
    return key


def lod_records(data):
    """{key: bounding box and level mask} from model_lod_desc.bin."""
    count, start = struct.unpack_from('<2I', data)
    return {struct.unpack_from('<I', data, at)[0]: data[at + 4:at + 29]
            for at in range(4 + start, 4 + start + 44 * count, 44)}


def folder(creature):
    return mobs.REPO / 'data/hd/character/enemy' / creature.id


def has_assets(creature):
    return folder(creature).with_suffix('.json').is_file()


def asset_problems(creature, tables, hd):
    """The installed HD files, after the models have been applied and stage_mobs.py has run."""
    from stage_mobs import scale_of, state_name
    out, link, actor = [], creature.LINK, folder(creature)
    unit = json.loads(actor.with_suffix('.json').read_bytes())
    if abs(scale_of(unit) - link.scale) > 1e-6:
        out.append(f'the unit is scaled {scale_of(unit)}, LINK says {link.scale}')
    skeleton = (actor / 'skeleton' / (creature.id + '.skeleton')).read_bytes()
    out += [f'the skeleton has no joint {b!r}' for b in link.bones if b'\0' + b.encode() + b'\0' not in skeleton]

    timeline = json.loads((actor / 'animation/combined.timelines').read_bytes())
    tracks = timeline['timelines']
    for clip, ticks in link.clips.items():
        if clip not in tracks or round(tracks[clip]['duration'] * 25) != ticks:
            out.append(f'{clip} is {round(tracks[clip]["duration"] * 25) if clip in tracks else "missing"}, LINK says {ticks}')
    expected = {clip: len(events) for clip, events in creature.events().items() if events}
    if {clip: len(t['animationEvents']) for clip, t in tracks.items() if t['animationEvents']} != expected:
        out.append('timeline events are stale. Run stage_mobs.py')

    names = [r[0] for r in tables['skills'].rows]
    machine = json.loads((actor / (creature.id + '_state_machine.json')).read_bytes())
    states, groups = machine['states'], {g['from']: g['settings'] for g in machine['transitions']}
    played = {skill: clip for skill, mode, _, clip in creature.slots().values() if mode.startswith('seq_')}
    extra = [s for s in states if s['modeId'] == 14]
    bound = {(s['skillIndex'], *s['animationBindings'].get(link.weapon, ())) for s in extra}
    leads = {s: creature.SEQUENCES[c].lead[0] for s, c in played.items() if creature.SEQUENCES[c].lead}
    wanted = {(names.index(s), c) for clips in (played, leads) for s, c in clips.items()}
    if len(extra) != len(wanted) or bound != wanted:
        out.append('the skill states do not match the skills table. Run stage_mobs.py')
    everyone = {s['stateId'] for s in states}
    for state in extra:
        skill = names[state['skillIndex']]
        lead = skill in leads and state['animationBindings'].get(link.weapon) == [leads[skill]]
        if state['loopCount'] != (0 if lead else 1) or state['name'] != 'State_' + state_name(skill) + 'Lead' * lead:
            out.append(f'{state["name"]}: wrong loop count or name')
        if ({t['to'] for t in groups.get(state['stateId'], ())} != everyone
                or any(state['stateId'] not in {t['to'] for t in g} for g in groups.values())):
            out.append(f'{state["name"]}: needs transitions to and from every state')

    units = [mobs.REPO / f'data/hd/missiles/{path}.json' for name, path in hd.items()
             if name.startswith(creature.id + '_') and '/' not in path and is_mob(path)]
    out += [f'no missile unit {p.name}' for p in units if not p.is_file()]
    lods = {n.lower() for n in json.loads((mobs.REPO / (LOD_INDEX + '.json')).read_bytes())}
    model = f'data/hd/character/enemy/{creature.id}/torso.model'
    index = lod_records((mobs.REPO / (LOD_INDEX + '.bin')).read_bytes())
    if model not in lods or lod_key(model) not in index:
        out.append(f'{model} is not in both LOD indexes, so it is not drawn')
    for path in [actor.with_suffix('.json'), actor / 'animation/combined.timelines', *(p for p in units if p.is_file())]:
        deps = json.loads(path.read_bytes())['dependencies']
        for kind in ('models', 'skeletons', 'textures', 'particles', 'json'):
            for entry in deps.get(kind, ()):
                ref = entry['path']
                # The game picks a level by itself: files are named x_lod0.model and on.
                target = str(Path(ref).with_suffix('')).replace('\\', '/') + '_lod0.model' if kind == 'models' else ref
                if _asset(target) is False:
                    out.append(f'{path.name}: no file for {ref}')
                if kind == 'models' and ref.lower() not in lods:
                    out.append(f'{path.name}: {ref} is not in the LOD index')
    return out


def row_names(table):
    return [r[0] for r in table.rows if not is_mob(r[0])]


def order_problems(tables):
    """No older row may have moved. Rows may be added after the saved ones."""
    out = []
    for name, saved in json.loads(ORDER.read_text(encoding='utf-8')).items():
        now = row_names(tables[name])
        moved = next((i for i, row in enumerate(saved) if i >= len(now) or now[i] != row), None)
        if moved is not None:
            out.append(f'{name} row {moved} was {saved[moved]!r} and is now '
                       f'{now[moved] if moved < len(now) else "missing"!r}')
    return out


def save_order():
    import generate_maps as gen
    order = {name: row_names(gen.Table(gen.EXCEL / (name + '.txt'))) for name in ORDERED}
    ORDER.write_text(json.dumps(order, indent=0, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
    print(f'{ORDER.name}: ' + ', '.join(f'{len(v)} {k}' for k, v in order.items()))
    return 0
