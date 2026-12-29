"""Bind the installed map monsters to the generated tables.

Run it after generate_maps.py and after the models have been applied, every time either
changes: a skill's HD state names the skill by its row index. For each creature it
rebuilds the skill states behind the 15 stock ones and the particle events of every clip.

    python scripts/maps/stage_mobs.py [key ...]
    python scripts/maps/stage_mobs.py --check
"""
import argparse
import json

import mobs
import warden_fx
from stage_warden_models import sequence_state

STOCK_STATES = 15


def state_name(skill):
    """rmob_palmer_count_of_five -> CountOfFive"""
    return ''.join(word.title() for word in skill.split('_')[2:])


def scale_of(unit):
    root, = [e for e in unit['entities'] if e['name'] == 'entity_root']
    transform, = [c for c in root['components'] if c['type'] == 'TransformDefinitionComponent']
    scale = transform['scale']
    if not scale['x'] == scale['y'] == scale['z']:
        raise ValueError(f'{unit["name"]}: the unit scale must be the same on every axis')
    return scale['x']


def bind_skills(machine, creature, skills):
    """One state per skill that plays a sequence, on the clip the module gives it."""
    del machine['states'][STOCK_STATES:], machine['transitions'][STOCK_STATES:]
    for group in machine['transitions']:
        group['settings'] = [t for t in group['settings'] if t['to'] < STOCK_STATES]
    played = {skill: clip for skill, mode, _, clip in creature.slots().values() if mode.startswith('seq_')}
    for skill, clip in played.items():
        sequence_state(machine, skills.index(skill), clip, state_name(skill))
        machine['states'][-1]['animationBindings'] = {creature.LINK.weapon.lower(): [clip]}
        lead = creature.SEQUENCES[clip].lead
        if lead:
            # As the stock Reanimated Horde: step 0 loops while it charges, step 1 is the hit.
            machine['states'][-1]['stepIndex'] = 1
            sequence_state(machine, -2, lead[0], state_name(skill) + 'Lead')
            machine['states'][-1].update(skillIndex=skills.index(skill), stepIndex=0, loopCount=0,
                                         animationBindings={creature.LINK.weapon.lower(): [lead[0]]})
    return machine


def score(timeline, creature, skeleton):
    """Replace every clip's events with the module's, and the files they need."""
    tracks, scores = timeline['timelines'], creature.events()
    for clip, ticks in creature.LINK.clips.items():
        track = tracks.get(clip)
        if track is None or abs(track['timeStep'] - .04) > 1e-6 or round(track['duration'] * 25) != ticks:
            length = 'missing' if track is None else f'{track["duration"] * 25:g} ticks'
            raise ValueError(f'{creature.key}: {clip} is {length}, LINK says {ticks}')
        events = sorted(scores.get(clip, ()), key=lambda e: e['eventTimestamp'])
        beats = [e['eventTimestamp'] for e in events]
        if any(beats.count(b) > mobs.MAX_BEATS for b in beats):
            raise ValueError(f'{creature.key}: more than {mobs.MAX_BEATS} events on one tick of {clip}')
        for i, event in enumerate(events):
            event['name'] += f'{i:03}'
            for p in event['eventParams']:
                p['name'] += f'{i:03}'
                if p['parameterName'] == 'boneName' and b'\0' + p['value'].encode() + b'\0' not in skeleton:
                    raise ValueError(f'{creature.key}: {clip} uses joint {p["value"]}, which the skeleton lacks')
        track['animationEvents'] = events
    paths = list(dict.fromkeys(p['value'] for track in tracks.values() for e in track['animationEvents']
                               for p in e['eventParams'] if p['parameterName'] == 'filename'))
    models, textures = warden_fx._harvest_particle_deps({}, paths) if paths else ((), ())
    for kind, files in (('particles', paths), ('models', models), ('textures', textures)):
        timeline['dependencies'][kind] = [{'path': f} for f in files]
    return timeline


def stage(creature, skills):
    """{path: bytes} for one creature's state machine and timelines."""
    from mobs._checks import folder
    actor = folder(creature)
    unit = json.loads(actor.with_suffix('.json').read_bytes())
    if abs(scale_of(unit) - creature.LINK.scale) > 1e-6:
        raise ValueError(f'{creature.key}: the unit is scaled {scale_of(unit)}, LINK says {creature.LINK.scale}')
    machine = actor / (creature.id + '_state_machine.json')
    timeline = actor / 'animation/combined.timelines'
    skeleton = (actor / 'skeleton' / (creature.id + '.skeleton')).read_bytes()
    return {machine: warden_fx.encode(bind_skills(json.loads(machine.read_bytes()), creature, skills)),
            timeline: warden_fx.encode(score(json.loads(timeline.read_bytes()), creature, skeleton))}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('keys', nargs='*', help='creatures to stage. Default: all that have models')
    parser.add_argument('--check', action='store_true', help='report stale files without writing')
    args = parser.parse_args()
    from generate_maps import EXCEL, Table
    from mobs._checks import has_assets
    found = {c.key: c for c in mobs.creatures()}
    unknown = set(args.keys) - found.keys()
    if unknown:
        raise SystemExit(f'No creature {", ".join(sorted(unknown))}. Found: {", ".join(found) or "none"}')
    skills = [r[0] for r in Table(EXCEL / 'skills.txt').rows]
    output = {}
    for key in args.keys or found:
        if has_assets(found[key]):
            output.update(stage(found[key], skills))
        elif args.keys:
            raise SystemExit(f'{key}: no HD unit. Apply its model first')
        else:
            print(f'{key}: skipped, no HD unit yet')
    stale = [path for path, data in output.items() if path.read_bytes() != data]
    if not args.check:
        for path in stale:
            path.write_bytes(output[path])
    print(f'Map monsters: {len(output)} files, {len(stale)} {"stale" if args.check else "changed"}')
    return 1 if args.check and stale else 0


if __name__ == '__main__':
    raise SystemExit(main())
