"""HD asset bindings for every generated monster and map item."""
import json

import maps_config as cfg
import normal_shamans


def generate(api, plans, monsters, runtime=None):
    path = api.REPO / 'data/hd/character/monsters.json'
    models = json.loads(path.read_text(encoding='utf-8-sig'))
    models = {key: value for key, value in models.items()
              if not key.startswith('rmap_') and key not in normal_shamans.REPLACEMENTS.values()}
    sources = {}
    for p in plans:
        codes = cfg.MAP_MONSTERS[p['theme']['key']]
        for i, code in enumerate(codes):
            sources[f"rmap_{p['item_code']}_{i}"] = code
        sources[f"rmap_{p['item_code']}_boss"] = cfg.warden_body(p['theme']['key'])
    for row in monsters.rows:
        name = row[monsters.col('Id')]
        if name.startswith('rmap_e_'):
            sources[name] = name.removeprefix('rmap_e_')
    sources.update((runtime or {}).get('expansion_models', {}))
    for name, source in sources.items():
        if source not in models:
            raise ValueError(f'No HD monster binding for {source} (used by {name})')
        models[name] = models[source]
    # Rows with an HD unit of their own rather than another monster's.
    models.update((runtime or {}).get('hd_units', {}))
    assets = {}
    # Preserve monster IDs, hit boxes and AI vessels. Each theme has one
    # authored HD rig and state machine shared by all eleven map tiers.
    for p in plans:
        models[f"rmap_{p['item_code']}_boss"] = 'warden_' + p['theme']['key']
    assets[path] = (json.dumps(models, indent=4, ensure_ascii=False) + '\n').encode('utf-8')
    item_path = api.REPO / 'data/hd/items/items.json'
    items = json.loads(item_path.read_text(encoding='utf-8-sig'))
    codes = {code for p in plans for code in (p['item_code'], cfg.expansion_code(p['item_code']))}
    codes.update(cur['code'] for cur in cfg.CURRENCY)
    codes.update(rel['code'] for rel in cfg.RELICS)
    insert_at = next((i for i, entry in enumerate(items) if codes.intersection(entry)), len(items))
    items = [entry for entry in items if not codes.intersection(entry)]
    generated = [{cur['code']: {'asset': cur['asset']}} for cur in cfg.CURRENCY]
    generated.extend({rel['code']: {'asset': rel['asset']}} for rel in cfg.RELICS)
    for p in plans:
        asset = f"map/map_t{p['tier']}"
        for code in cfg.plan_item_codes(p):
            generated.append({code: {'asset': asset}})
    items[insert_at:insert_at] = generated
    # Keep the existing compact one-item-per-line formatting.
    lines = ['  ' + json.dumps(entry, separators=(', ', ': ')).replace('{', '{ ').replace('}', ' }')
             for entry in items]
    assets[item_path] = ('[\n' + ',\n'.join(lines) + '\n]\n').encode('utf-8')
    # Reuse a shipped charm ground model; inventory art is tier-specific.
    ground = (api.REPO / 'data/hd/items/misc/charm/charm_sunder.json').read_bytes()
    for tier in range(1, len(cfg.TIERS) + 1):
        assets[api.REPO / f'data/hd/items/misc/map/map_t{tier}.json'] = ground
    # Relic ground models reuse horadric_sextant.json (gem drop mesh + drop light) with distinct unit name.
    relic_ground_tpl = json.loads((api.REPO / 'data/hd/items/misc/map/horadric_sextant.json').read_text(encoding='utf-8-sig'))
    for rel in cfg.RELICS:
        unit_name = rel['asset'].split('/')[-1]
        model_def = dict(relic_ground_tpl)
        model_def['name'] = unit_name
        assets[api.REPO / f"data/hd/items/misc/{rel['asset']}.json"] = (
            json.dumps(model_def, indent=4, ensure_ascii=False) + '\n'
        ).encode('utf-8')
    return assets
