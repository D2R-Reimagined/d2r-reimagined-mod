"""Versioned map content, generated from maps_config (Option B: 10 themes x 4 populations)."""
import json
import maps_config as cfg


def generate(api, themes, monsters, props, runtime):
    population_profiles = runtime.setdefault('population_profiles', [])
    sources = runtime.setdefault('expansion_models', {})
    compiled_ids = api.monster_indices(monsters)
    next_id = api.next_monster_index(monsters)
    base_spec = cfg.TIERS[0]
    alvl = str(cfg.tier_area_level(1))
    import endgame
    for tp in themes:
        key = tp['theme']['key']
        native = cfg.MAP_MONSTERS[key]
        last = len(native) - 1
        base = [compiled_ids[f'rmap_{key}_{slot}'] for slot in range(len(native))]
        replaced = {}
        for population, source in enumerate(cfg.EXPANSION_POPULATIONS):
            if not source:
                continue
            original = monsters.find(monsters.col('Id'), source)
            row = list(original)
            for diff in ('', '(N)', '(H)'):
                row[monsters.col('Level' + diff)] = alvl
                for stem in ('MinHP', 'MaxHP', 'AC', 'Exp', 'A1MinD', 'A1MaxD',
                             'A1TH', 'A2MinD', 'A2MaxD', 'A2TH', 'S1MinD', 'S1MaxD',
                             'S1TH', 'El1MinD', 'El1MaxD', 'El2MinD', 'El2MaxD', 'El3MinD', 'El3MaxD'):
                    target = stem + diff
                    if target not in monsters.header:
                        target = target[0].lower() + target[1:]
                    factor = 1.0 if stem in ('Exp', 'AC', 'A1TH', 'A2TH', 'S1TH') else base_spec['scale']
                    if stem in ('MinHP', 'MaxHP'):
                        factor *= 1.5
                    row[monsters.col(target)] = str(round(int(original[monsters.col(stem + '(H)')] or 0) * factor))
                for res in ('Dm', 'Ma', 'Fi', 'Li', 'Co', 'Po'):
                    row[monsters.col('Res' + res + diff)] = original[monsters.col('Res' + res + '(H)')]
            name = f'rmap_v2_{key}_{population}'
            index = next_id
            next_id += 1
            api.set_cells(row, monsters, {
                'Id': name, '*hcIdx': str(index), 'NextInClass': '',
                'MonProp': '', 'noAura': '0',
                'noRatio': '0', 'boss': '0', 'primeevil': '0',
                **cfg.spawn_cells(cfg.EXPANSION_ROLE), 'enabled': '1',
                'spawn': '', 'minion1': '', 'minion2': '',
                'TCQuestId': '', 'TCQuestCP': '',
            })
            for diff in ('', '(N)', '(H)'):
                for kind in ('', 'Champ', 'Unique', 'Quest', 'Desecrated',
                             'DesecratedChamp', 'DesecratedUnique', 'Herald'):
                    row[monsters.col('TreasureClass' + kind + diff)] = endgame.monster_class(1, bool(kind))
            endgame.apply_ai_profile(api, monsters, row)
            monsters.append(row)
            sources[name] = source
            replaced[population] = index
        # 4 population variants per theme: 0=base, 1=bovine, 2=coven, 3=legion.
        population_profiles.append([
            base[:last] + [replaced[population]] if population in replaced else list(base)
            for population in range(len(cfg.EXPANSION_POPULATIONS))])

    properties = api.Table(api.EXCEL / 'properties.txt')
    runtime['property_ids'] = {r[properties.col('code')]: int(r[properties.col('*Id')])
                               for r in properties.rows if r[properties.col('*Id')].isdigit()}
    runtime['prop_count'] = len(props.rows)


def header(out, themes, runtime):
    legacy_descriptions = [
        'Teeming: increased monster density', 'Swarming: greatly increased density',
        'Storied: more elite packs', 'Legendary: many more elite packs',
        'Sapping: -15% physical attack damage', 'Withering: -30% physical attack damage',
        'Unhallowed: -2 to all skills', 'Conviction', 'Might', 'Fanaticism',
        'Frailty: -30 fire/cold/lightning/poison resistance',
        'Ruin: -60 fire/cold/lightning/poison resistance', 'Agony: -25% physical resistance',
    ]
    out.extend([
        'enum class AffixKind : uint8_t { World, Player, Aura, Population, Monster, Reward };',
        'struct MonsterEffect { uint32_t code; int32_t parameter, minimum, maximum; };',
        'struct AffixDef {',
        '\tconst char* display; AffixKind kind; uint8_t strength, minTier, maxTier;',
        '\tint16_t densityBonus, rarityBonus; uint16_t propertyId; int16_t propertyValue;',
        '\tconst char* auraName; uint8_t auraLevel, weight, population, reward, effectCount;',
        '\tbool scaleWithTier; MonsterEffect effects[2];',
        '};',
        f'inline constexpr uint32_t LegacyAffixCount = {cfg.LEGACY_AFFIX_COUNT};',
        'inline constexpr AffixDef Affixes[] = {',
    ])
    for a in cfg.all_affixes():
        prop = a.get('props', [(None, 0, 0, 0)]) or [(None, 0, 0, 0)]
        effects = a.get('monster_props', [])
        entries = [f'{{ {runtime["property_ids"][code]}, {param}, {lo}, {hi} }}'
                   for code, param, lo, hi in effects]
        entries += ['{}'] * (2 - len(entries))
        fields = [json.dumps(a['display']), 'AffixKind::' + a['kind'].capitalize(),
                  str(a['strength']), str(min(a['tiers'])), str(max(a['tiers'])),
                  str(a.get('density_bonus', 0)), str(a.get('rarity_bonus', 0)),
                  str(runtime['property_ids'].get(prop[0][0], 0)), str(prop[0][2]),
                  json.dumps(a['aura_skill']) if 'aura_skill' in a else 'nullptr',
                  str(a.get('aura_level', 0)), str(a.get('weight', 4 if a['kind'] == 'player' else 10)),
                  str(a.get('population', 0)), str(a.get('reward', 0)), str(len(effects)),
                  'true' if a.get('scale_with_tier') else 'false', '{ ' + ', '.join(entries) + ' }']
        out.append('\t{ ' + ', '.join(fields) + ' },')
    out.extend([
        '};',
        f'inline constexpr uint32_t AffixCount = {len(cfg.all_affixes())};',
        'inline constexpr const char* AffixDescriptions[] = {',
    ])
    for description in legacy_descriptions + [a['description'] for a in cfg.EXPANSION_AFFIXES]:
        out.append('\t' + json.dumps(description) + ',')
    out.extend([
        '};',
        f'inline constexpr uint32_t PopulationVariantCount = {len(cfg.EXPANSION_POPULATIONS)};',
        f'inline constexpr uint32_t RewardProfileCount = {len(cfg.EXPANSION_REWARDS)};',
        f'inline constexpr uint32_t PopulationSlotCapacity = {cfg.MAP_MONSTER_LIMIT};',
        'inline constexpr uint8_t PopulationSlots[ThemeCount] = { ' + ', '.join(
            str(len(profiles[0])) for profiles in runtime['population_profiles']) + ' };',
        'inline constexpr bool PopulationAvailable[ThemeCount][PopulationVariantCount] = { ' + ', '.join(
            '{ ' + ', '.join('true' if replacement is None or replacement != cfg.MAP_MONSTERS[tp['theme']['key']][-1] else 'false'
                             for replacement in cfg.EXPANSION_POPULATIONS) + ' }' for tp in themes) + ' };',
        'inline constexpr uint16_t PopulationProfiles[ThemeCount][PopulationVariantCount][PopulationSlotCapacity] = {',
    ])
    for profiles in runtime['population_profiles']:
        out.append('\t{ ' + ', '.join('{ ' + ', '.join(map(str, ids)) + ' }' for ids in profiles) + ' },')
    out.extend([
        '};',
        'inline constexpr const char* RewardBonusClasses[TierCount][2] = {',
    ])
    out.extend(f'\t{{ "RMap T{tier} Gilded Bonus", "RMap T{tier} Artificer Bonus" }},'
               for tier in range(1, len(cfg.TIERS) + 1))
    out.append('};')
    for index, affix in enumerate(cfg.all_affixes()):
        out.append(f'inline constexpr uint8_t Affix_{affix["key"]} = {index};')
