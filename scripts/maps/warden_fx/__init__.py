"""Offline Warden effects. Share the Season 2 event and particle formats."""
from collections import Counter
from importlib import import_module
import json
from math import isfinite
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'season2'))
try:
    from underwrought_fx import burst as _burst, sound as _sound, _harvest_particle_deps
    import build_bloodwright_vfx as particles
finally:
    sys.path.pop(0)


def burst(tick, asset, bone, x=0, y=0, z=0):
    if type(tick) is not int or tick < 0 or not all(map(isfinite, (x, y, z))):
        raise ValueError(f'Invalid cue on {bone} at {tick}')
    event = _burst(tick, asset, bone, x=x, z=z)
    param = next(p for p in event['eventParams'] if p['parameterName'] == 'translationOffset')
    param['value']['y'] = y
    return event


def encode(doc):
    return (json.dumps(doc, indent=2, ensure_ascii=False) + '\n').encode()


def native_ticks(contact, field):
    """Length or hit of a native attack in 25 Hz ticks. AnimData counts frames of 256/speed ticks."""
    return round(contact[field] * 256 / contact['speed_fp8'])


def render(key, folder, warden):
    """Rebuild only combat events against the exported contact samples."""
    timeline = json.loads((folder / 'animation/combined.timelines').read_bytes())
    skeleton = (folder / 'skeleton' / (folder.name + '.skeleton')).read_bytes()
    scores = import_module('.' + key, __name__).score(burst)
    if set(scores) != set(warden['combatCues']) or not {'attack1', 'attack2', 'cast', 'signature'} <= set(scores):
        raise ValueError(f'{key}: expected one score for each combat clip')
    for clip, events in scores.items():
        track = timeline['timelines'][clip]
        ticks = round(track['duration'] * 25)
        if track['animationEvents'] or abs(track['timeStep'] - .04) > 1e-6:
            raise ValueError(f'{key}/{clip}: unexpected source events or tick rate')
        beats = sorted(map(int, warden['combatCues'][clip]))
        native = warden['contacts'].get(clip)
        contact = native_ticks(native, 'hit') if native else beats[1]
        counts = Counter(round(e['eventTimestamp'] * 25) for e in events)
        lo, hi = (4, 10) if clip == 'signature' else (2, 5)
        if (not lo <= len(events) <= hi or max(counts.values()) > 3 or contact != beats[1]
                or contact not in counts or min(counts) >= contact or max(counts) >= ticks):
            raise ValueError(f'{key}/{clip}: invalid cues at {counts}, contact {contact}, length {ticks}')
        for i, e in enumerate(sorted(events, key=lambda e: e['eventTimestamp'])):
            if e['type'] != 'SpawnVFX':
                raise ValueError('Warden combat timelines are visual only')
            e['name'] += f'{i:03}'
            for p in e['eventParams']:
                p['name'] += f'{i:03}'
                if p['parameterName'] == 'boneName' and b'\0' + p['value'].encode() + b'\0' not in skeleton:
                    raise ValueError(f"{key}/{clip}: missing joint {p['value']}")
            track['animationEvents'].append(e)
    deps = timeline['dependencies']
    paths = list(dict.fromkeys(arg['value'] for track in timeline['timelines'].values()
                               for e in track['animationEvents'] for arg in e['eventParams']
                               if arg['parameterName'] == 'filename'))
    models, textures = _harvest_particle_deps({}, paths)
    for name, refs in [('particles', paths), ('models', models), ('textures', textures)]:
        for ref in refs:
            if {'path': ref} not in deps[name]:
                deps[name].append({'path': ref})
    return encode(timeline)

def validate(output, studio, model_lods):
    """Resolve VFS dependencies before writing any part of the overlay."""
    lods = {name.lower() for name in json.loads(model_lods.read_bytes())}
    checked = set()
    for path, data in output.items():
        if path.suffix not in ('.timelines', '.json') or path.name in (
                'missiles.json', 'monsters.json', 'model_lod_desc.json'):
            continue
        deps = json.loads(data)['dependencies']
        for kind in ('particles', 'models', 'textures'):
            for entry in deps[kind]:
                ref = entry['path']
                if ref in checked:
                    continue
                checked.add(ref)
                if not ref.startswith('data/') or '..' in ref:
                    raise ValueError(f'{path}: invalid asset path {ref}')
                target = Path(ref[5:])
                if kind == 'models':
                    if ref.lower() not in lods:
                        raise ValueError(f'{path}: unregistered effect model {ref}')
                    target = target.with_stem(target.stem + '_lod0')
                if target in output:
                    continue
                # A previously built copy must not mask missing generated effects.
                if 'wardens' in target.parts or not any((p / target).is_file() for p in (studio, particles.BASE_DATA)):
                    raise ValueError(f'{path}: unresolved effect dependency {ref}')
