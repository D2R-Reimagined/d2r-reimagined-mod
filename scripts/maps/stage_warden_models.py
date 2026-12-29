"""Stage the approved offline Warden export against a local Studio d2rl build.

Never writes to either checkout's source data or the game. The gallery keeps
its original clips and state machines. Season 2 ships the resulting states and effects.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil

import warden_fx
from warden_fx.missiles import projectiles
import warden_encounters as encounters
from warden_encounters import CASTS, ENCOUNTERS, SEQUENCES, SIGNATURE_TICKS


ROOT = Path(__file__).resolve().parents[3]
JOB = ROOT / 'd2rr-models/jobs/wardens/build'
STUDIO = ROOT / 'd2r-reimagined-mod/.studio/builds/current/output/Reimagined.mpq/data'
STAGE = ROOT / 'd2rl-plugins/build/warden-models/data'


def table(name):
    with (STUDIO / 'global/excel' / (name + '.txt')).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def sequence_state(machine, skill_id, clip, name=None):
    """Add one skill-specific state, preserving existing transition timings."""
    states = machine['states']
    groups = machine['transitions']
    if ([s['modeId'] for s in states[:15]] != [*range(14), 15] or any(s['modeId'] != 14 for s in states[15:])
            or len(groups) != len(states)):
        raise ValueError('Unexpected base machine for ' + machine['name'])
    if any(s['modeId'] == 14 and s['skillIndex'] == skill_id for s in states):
        raise ValueError(f'{machine["name"]}: skill {skill_id} already has a state')
    new = len(states)
    name = name or 'Warden' + clip.title()
    states.append(dict(states[{'signature': 8, 'attack2': 5}.get(clip, 7)], name='State_' + name, _name=name,
                       stateId=new, modeId=14, skillIndex=skill_id, stepIndex=0, loopCount=1))
    for group in groups:
        group['settings'].append(dict(type='AnimationTransitionItem', name='To' + name,
                                      crossfadeSeconds=0., to=new))
    groups.append({'type': 'AnimationTransitionGroup', 'name': 'From' + name, 'from': new,
                   'settings': [dict(type='AnimationTransitionItem', name=f'To{i}', to=i,
                                     crossfadeSeconds=.12 if i in (1, 2, 14) else 0.)
                                for i in range(len(states))]})


def bind_sequences(machine, key, slots, skills):
    """Give every skill this boss plays as a sequence its own state. `slots` maps each
    Skill slot to (skill name, mode). Starts from the 15 stock states each time."""
    del machine['states'][15:], machine['transitions'][15:]
    for group in machine['transitions']:
        group['settings'] = [t for t in group['settings'] if t['to'] < 15]
    clips = {number: clip for number, clip in filter(None, encounters.KITS[key]) if clip}
    clips[encounters.POSE_SLOT.get(key, 5)] = 'cast'
    if key in SEQUENCES:
        clips[7] = 'signature'
    sequenced = {n for n, (_, mode) in slots.items() if mode.startswith('seq_')}
    extra = sequenced - clips.keys()
    # The stock AI's filler slots repeat a skill that already has its state.
    if clips.keys() - sequenced or any(slots[n][0] not in {slots[c][0] for c in clips} for n in extra):
        raise ValueError(f'{key}: sequence slots {sorted(sequenced)}, clips {clips}')
    for number, clip in sorted(clips.items()):
        sequence_state(machine, skills.index(slots[number][0]), clip)
    return clips


def slots_of(row):
    return {i: (row[f'Skill{i}'], row[f'Sk{i}mode']) for i in range(1, 9)}


# The models stand 6 to 7 units tall, no bigger than a hero. A boss has to tower over one.
BODY_SCALE = 1.5


def resized(unit):
    """A Warden's unit definition with its body at BODY_SCALE."""
    unit = json.loads(unit)
    root, = [e for e in unit['entities'] if e['name'] == 'entity_root']
    transform, = [c for c in root['components'] if c['type'] == 'TransformDefinitionComponent']
    transform['scale'] = dict.fromkeys('xyz', BODY_SCALE)
    return json.dumps(unit, indent=2, ensure_ascii=False).encode()


def write_data():
    """Rebuild the shipped state machines and body sizes. Needs no model job."""
    from generate_maps import EXCEL, REPO, Table
    skills = [r[0] for r in Table(EXCEL / 'skills.txt').rows]
    monsters = Table(EXCEL / 'monstats.txt')
    changed = 0
    for key in ENCOUNTERS:
        unit = REPO / f'data/hd/character/enemy/warden_{key}.json'
        old, size = unit.read_bytes(), resized(unit.read_bytes())
        if b'\r\n' in old:
            size = size.replace(b'\n', b'\r\n')
        if old != size:
            unit.write_bytes(size)
            changed += 1
        path = REPO / f'data/hd/character/enemy/warden_{key}/warden_{key}_state_machine.json'
        machine = json.loads(path.read_bytes())
        row = dict(zip(monsters.header, monsters.find(0, f'rmap_{key}_boss')))
        bind_sequences(machine, key, slots_of(row), skills)
        data = warden_fx.encode(machine)
        if path.read_bytes().replace(b'\r\n', b'\n') != data:
            path.write_bytes(data)
            changed += 1
    print(f'Warden bodies and state machines: {changed} changed')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').digest()


def bindings():
    report = json.loads((JOB / 'report.json').read_bytes())
    if digest(STUDIO / 'global/animdata.d2').hex() != report['source']['global/animdata.d2']:
        raise ValueError('AnimData changed since HD export. Rebuild the Warden job first.')
    # The normal build already includes the model registrations. Preserve
    # its complete registries so an older job cannot roll back other actors.
    overrides = {Path(name): (STUDIO / name).read_bytes() for name in
                 ('hd/character/monsters.json', 'hd/model_lod_desc.bin', 'hd/model_lod_desc.json')}
    live = json.loads(overrides[Path('hd/character/monsters.json')])
    lods = json.loads(overrides[Path('hd/model_lod_desc.json')])
    exported = json.loads((JOB / 'data/hd/model_lod_desc.json').read_bytes())
    monsters = {r['Id']: r for r in table('monstats')}
    bodies = {r['Id']: r for r in table('monstats2')}
    skills = [r['skill'] for r in table('skills')]
    seen = set()
    for key in ENCOUNTERS:
        model = 'warden_' + key
        w = report['wardens'][key]
        resource = f'data/hd/character/enemy/{model}/torso.model'
        if lods.get(resource) != exported[resource]:
            raise ValueError('Missing or incorrect Season 2 LOD registration for ' + key)
        folder = Path('hd/character/enemy') / model
        unit = Path('hd/character/enemy') / (model + '.json')
        overrides[unit] = resized((JOB / 'data' / unit).read_bytes())
        path = folder / (model + '_state_machine.json')
        machine = json.loads((JOB / 'data' / path).read_bytes())
        track = JOB / 'data' / folder / 'animation/combined.timelines'
        tracks = json.loads(track.read_bytes())['timelines']
        seconds = tracks['signature']['duration']
        ticks = round(25 * seconds)
        if w['clips']['signature']['samples'] != ticks + 1:
            raise ValueError('Invalid signature length for ' + key)
        mode = 'S1'
        skill = 'rforge_pose' if key == 'infernal' else 'rwarden_pose_s1'
        state = machine['states'][8]
        sequence = 'seq_rw_' + key
        if key in SEQUENCES:
            mode, skill = sequence, 'rwarden_pose_sq'
            clip, frames = 'signature', SEQUENCES[key]
            length, event, contact = SIGNATURE_TICKS, None, 23
            check_sequence(key, w, tracks, sequence, clip, frames, length, event, contact)
        elif ticks != warden_fx.native_ticks(w['contacts']['signature'], 'frames') or state['animationBindings'][w['weapon']] != ['signature']:
            raise ValueError('S1 mismatch for ' + key)
        frames = CASTS[key][1] if key in CASTS else SEQUENCES[key]
        overrides[folder / 'animation/combined.timelines'] = warden_fx.render(key, JOB / 'data' / folder, w)
        clips = bind_sequences(machine, key, slots_of(monsters[f'rmap_{key}_boss']), skills)
        for clip in sorted(set(clips.values()) - {'signature'}):
            if key == 'desert' and clip == 'attack2':
                continue  # the rush keeps the viper's own seq_serpentcharge
            name, length, contact = encounters.clip_sequence(key, clip)
            check_sequence(key, w, tracks, name, clip, frames, length, contact, contact)
        for state in machine['states'][15:]:
            if len(state['animationBindings'][w['weapon']]) != 1:
                raise ValueError(f'Missing clip for {model}')
        overrides[path] = warden_fx.encode(machine)
        uid = f'rmap_{key}_boss'
        row = monsters[uid]
        body = bodies[row['MonStatsEx']]
        if (uid in seen or live[uid] != model or row['Code'].upper() != w['code']
                or body['BaseW'].lower() != w['weapon'] or body['mSQ'] != '1'
                or (key in CASTS and body['mS1'] != '1')
                or (row['Skill7'], row['Sk7mode']) != (skill, mode)):
            raise ValueError('Mismatched Warden binding ' + uid)
        seen.add(uid)
    if seen != {k for k, v in live.items() if v.startswith('warden_')}:
        raise ValueError('Unexpected HD model registrations')
    overrides.update(projectiles(STUDIO))
    warden_fx.validate(overrides, STUDIO, STUDIO / 'hd/model_lod_desc.json')
    return overrides


def check_sequence(key, w, tracks, sequence, clip, frames, length, event, contact):
    if (w['contacts']['attack1']['frames'] != frames or round(25 * tracks[clip]['duration']) != length
            or str(contact) not in w['combatCues'][clip]):
        raise ValueError(f'{key}/{clip}: unexpected contact or Legacy frame count')
    for prefix in ('', 'base/'):
        rows = [r for r in table(prefix + 'monseq') if r['sequence'] == sequence]
        if len(rows) != length or any(r['event'] != ('2' if i == event else '') or r['mode'] != 'A1' or
                int(r['frame']) != i * frames // length for i, r in enumerate(rows)):
            raise ValueError('Invalid sequence ' + sequence)


def matches(src, dst, generated):
    if not dst.is_file():
        return False
    if generated is not None:
        return dst.read_bytes() == generated
    return digest(src) == digest(dst)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify the existing stage without writing')
    parser.add_argument('--data', action='store_true', help='Only rebuild the state machines and body sizes in data/hd')
    args = parser.parse_args()
    if args.data:
        return write_data()
    overrides = bindings()
    source = JOB / 'data'
    paths = {p.relative_to(source) for p in source.rglob('*') if p.is_file()}
    paths.update(overrides)
    unexpected = {p.relative_to(STAGE) for p in STAGE.rglob('*') if p.is_file()} - paths
    if unexpected:
        raise ValueError(f'Unexpected files in Warden staging area: {unexpected}')
    for path in sorted(paths):
        src, dst = source / path, STAGE / path
        if matches(src, dst, overrides.get(path)):
            continue
        if not args.check:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if path in overrides:
                dst.write_bytes(overrides[path])
            else:
                shutil.copyfile(src, dst)
        if not matches(src, dst, overrides.get(path)):
            raise ValueError('Stale staged resource ' + str(path))
    cues = sum(len(t['animationEvents']) for path, data in overrides.items() if path.suffix == '.timelines'
               for t in json.loads(data)['timelines'].values())
    print(f'Checked {len(ENCOUNTERS)} shared bindings, {len(ENCOUNTERS)} SQ machines, {cues} combat cues, {len(paths)} HD files in {STAGE}')


if __name__ == '__main__':
    main()
