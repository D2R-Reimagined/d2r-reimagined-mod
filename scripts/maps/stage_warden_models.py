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
from warden_encounters import CASTS, ENCOUNTERS, SEQUENCES, SIGNATURE_TICKS


ROOT = Path(__file__).resolve().parents[3]
JOB = ROOT / 'd2rr-models/jobs/wardens/build'
STUDIO = ROOT / 'd2r-reimagined-mod/.studio/builds/current/output/Reimagined.mpq/data'
STAGE = ROOT / 'd2rl-plugins/build/warden-models/data'


def table(name):
    with (STUDIO / 'global/excel' / (name + '.txt')).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def sequence_state(machine, skill_id, clip):
    """Add one skill-specific state, preserving existing transition timings."""
    states = machine['states']
    groups = machine['transitions']
    if [s['modeId'] for s in states] != [*range(14), 15] or len(groups) != len(states):
        raise ValueError('Unexpected base machine for ' + machine['name'])
    new = len(states)
    name = 'Warden' + clip.title()
    states.append(dict(states[8 if clip == 'signature' else 7], name='State_' + name, _name=name,
                       stateId=new, modeId=14, skillIndex=skill_id, stepIndex=0, loopCount=1))
    for group in groups:
        group['settings'].append(dict(type='AnimationTransitionItem', name='To' + name,
                                      crossfadeSeconds=0., to=new))
    groups.append({'type': 'AnimationTransitionGroup', 'name': 'From' + name, 'from': new,
                   'settings': [dict(type='AnimationTransitionItem', name=f'To{i}', to=i,
                                     crossfadeSeconds=.12 if i in (1, 2, 14) else 0.)
                                for i in range(len(states))]})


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
    seq_id = skills.index('rwarden_pose_sq')
    models = json.loads((JOB / 'data/hd/character/monsters.json').read_bytes())
    seen = set()
    for key in ENCOUNTERS:
        model = 'warden_' + key
        w = report['wardens'][key]
        resource = f'data/hd/character/enemy/{model}/torso.model'
        if lods.get(resource) != exported[resource]:
            raise ValueError('Missing or incorrect Season 2 LOD registration for ' + key)
        folder = Path('hd/character/enemy') / model
        path = folder / (model + '_state_machine.json')
        machine = json.loads((JOB / 'data' / path).read_bytes())
        track = JOB / 'data' / folder / 'animation/combined.timelines'
        tracks = json.loads(track.read_bytes())['timelines']
        seconds = tracks['signature']['duration']
        ticks = round(25 * seconds)
        if len(w['ids']) != 11 or w['clips']['signature']['samples'] != ticks + 1:
            raise ValueError('Invalid tier count or signature length for ' + key)
        mode = 'S1'
        skill = 'rforge_pose' if key == 'infernal' else 'rwarden_pose_s1'
        state = machine['states'][8]
        sequence = 'seq_rw_' + key
        if key in SEQUENCES:
            mode, skill = sequence, 'rwarden_pose_sq'
            clip, skill_id, frames = 'signature', seq_id, SEQUENCES[key]
            length, event, contact = SIGNATURE_TICKS, None, 23
        else:
            if ticks != w['contacts']['signature']['frames'] or state['animationBindings'][w['weapon']] != ['signature']:
                raise ValueError('S1 mismatch for ' + key)
            clip, skill_id, frames = 'cast', skills.index('rwarden_cast_' + key), CASTS[key][1]
            length, event, contact = 24, 13, 13
        if (w['contacts']['attack1']['frames'] != frames or round(25 * tracks[clip]['duration']) != length
                or str(contact) not in w['combatCues'][clip]):
            raise ValueError('Unexpected clip contact or Legacy frame count for ' + key)
        for prefix in ('', 'base/'):
            rows = [r for r in table(prefix + 'monseq') if r['sequence'] == sequence]
            if len(rows) != length or any(r['event'] != ('2' if i == event else '') or r['mode'] != 'A1' or
                    int(r['frame']) != i * frames // length for i, r in enumerate(rows)):
                raise ValueError('Invalid sequence ' + sequence)
        sequence_state(machine, skill_id, clip)
        overrides[path] = warden_fx.encode(machine)
        overrides[folder / 'animation/combined.timelines'] = warden_fx.render(key, JOB / 'data' / folder, w)
        if machine['states'][-1]['animationBindings'][w['weapon']] != [clip]:
            raise ValueError(f'Missing {clip} clip for {model}')
        for uid in w['ids']:
            row = monsters[uid]
            body = bodies[row['MonStatsEx']]
            if (uid in seen or live[uid] != model or models[uid] != model or row['Code'].upper() != w['code']
                    or body['BaseW'].lower() != w['weapon'] or body['mSQ'] != '1'
                    or (key in CASTS and (body['mS1'] != '1' or row['Skill6'] != skills[skill_id]
                                          or row['Sk6mode'] != sequence))
                    or (row['Skill7'], row['Sk7mode']) != (skill, mode)):
                raise ValueError('Mismatched Warden binding ' + uid)
            seen.add(uid)
    if seen != {k for k, v in models.items() if v.startswith('warden_')}:
        raise ValueError('Unexpected HD model registrations')
    overrides.update(projectiles(STUDIO))
    warden_fx.validate(overrides, STUDIO, STUDIO / 'hd/model_lod_desc.json')
    return overrides


def matches(src, dst, generated):
    if not dst.is_file():
        return False
    if generated is not None:
        return dst.read_bytes() == generated
    return digest(src) == digest(dst)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify the existing stage without writing')
    args = parser.parse_args()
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
    print(f'Checked 110 bindings, {len(ENCOUNTERS)} SQ machines, {cues} combat cues, {len(paths)} HD files in {STAGE}')


if __name__ == '__main__':
    main()
