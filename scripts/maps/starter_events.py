"""Map-owned starter encounter monsters, objects, names and native rewards (Option B).

Option B emits 1x global Raider, Guard, Hoarder, and Wandering Gambler, plus
10x theme-matched Reliquary Waves, Reliquary Keepers (empty TC: Stage 3 drops
tier/reward TC via ServerGame V16 drop_from_treasure_class), and Dark Challengers.
"""
import maps_config as cfg

NAMES = {
    'RMapEventRaider': 'Treasure Raider',
    'RMapEventGuard': 'Raider Guard',
    'RMapEventWave': 'Reliquary Guardian',
    'RMapEventKeeper': 'Reliquary Keeper',
    'RMapEventSigil': 'Dark Sigil',
    'RMapEventCache': 'Sealed Reliquary',
    'RMapEventMerchant': 'Varic the Wandering Gambler',
    'RMapEventHoarder': 'Relic Hoarder',
    **{f"RMapEventChal{t['key'].capitalize()}": f"{t['name']} Challenger" for t in cfg.THEMES},
}

MERCHANT_UNIT = 'rmap_merchant'
MERCHANT_UNIT_JSON = 'data/hd/character/npc/rmap_merchant.json'
MERCHANT_JEWELRY = ('rin', 'amu')
MERCHANT_GOSSIP_TABLE = 'rmapmerchantgossip'
MERCHANT_GOSSIP = [
    (40100, 'RMapEventMerchantGossip0',
     "Ah, a fellow traveller! Varic, at your service.\n\n"
     "I deal in chance, friend. Four wares, each wrapped in fortune. "
     "Pay my price and the dice decide what you take home: a trinket, "
     "a treasure, or something the songs remember.\n\n"
     "One purchase only. Fortune rarely knocks twice."),
    (40101, 'RMapEventMerchantGossip1',
     "Every ware has its odds, and I hide none of them. Look closely before "
     "you choose.\n\nThe road is long and I never stay in one place for long."),
]


def native_rows(table, rows=None):
    # Expansion separators occupy a TXT line but never a compiled record.
    return [r for r in (table.rows if rows is None else rows) if not any(c.strip() == 'Expansion' for c in r)]


def generate(api, themes, monsters, props, stats2, uniques, runtime):
    objects = api.Table(api.EXCEL / 'objects.txt')
    objects.drop_tagged(objects.col('Name'), 'RMapEvent')
    object_ids = []
    for key, source in [('RMapEventSigil', 17), ('RMapEventCache', 5)]:
        row = list(objects.rows[source])
        api.set_cells(row, objects, {
            'Name': key, 'InitFn': '0', 'OperateFn': '6',
            'Lockable': '0', 'Restore': '1', 'RestoreVirgins': '1', 'Overlay': '1',
            'SizeX': '1', 'SizeY': '1', 'ClientFn': '0', 'SubClass': '0', 'Selectable2': '1',
        })
        object_ids.append(len(native_rows(objects, objects.head())))
        objects.append(row)

    models = runtime['expansion_models']
    alvl = str(cfg.tier_area_level(1))

    def monster(name, source_name, label, reward='', health=1.0, stats2_extra=None, row_extra=None):
        source = monsters.find(monsters.col('Id'), source_name)
        row = list(source)
        marker = list(stats2.find(stats2.col('Id'), source[monsters.col('MonStatsEx')]))
        api.set_cells(marker, stats2, {
            'Id': name, 'revive': '0', 'corpseSel': '0',
            'ResurrectMode': '', 'ResurrectSkill': '', 'SpawnUniqueMod': '',
            **(stats2_extra or {}),
        })
        stats2.append(marker)
        index = api.next_monster_index(monsters)
        api.set_cells(row, monsters, {
            'Id': name, '*hcIdx': str(index),
            'NextInClass': '', 'MonStatsEx': name, 'MonProp': '', 'NameStr': label,
            'minion1': '', 'minion2': '', 'MinGrp': '1', 'MaxGrp': '1', 'Rarity': '0',
            'PartyMin': '0', 'PartyMax': '0', 'spawn': '', 'placespawn': '0',
            'SetBoss': '0', 'BossXfer': '0', 'deathDmg': '0', 'DamageRegen': '0',
            'boss': '0', 'primeevil': '0', 'noRatio': '0',
            'CannotDesecrate': '1', 'CannotHerald': '1', 'TCQuestId': '', 'TCQuestCP': '',
            **(row_extra or {}),
        })
        for diff in ('', '(N)', '(H)'):
            row[monsters.col('Level' + diff)] = alvl
            for col in ('MinHP', 'MaxHP'):
                dest = col + diff
                if dest not in monsters.header:
                    dest = dest[0].lower() + dest[1:]
                row[monsters.col(dest)] = str(round(int(source[monsters.col(col + '(H)')] or 0) * health))
            for col in monsters.header:
                if col.startswith('TreasureClass'):
                    row[monsters.col(col)] = reward
        models[name] = models.get(source_name, source_name)
        monsters.append(row)
        return index

    raider = monster('rmap_event_raider', 'fallen5', 'RMapEventRaider', 'RMap Event Raiders 1', 4.0)
    guard = monster('rmap_event_guard', 'fallen5', 'RMapEventGuard', '', 1.5)
    hoarder = monster(
        'rmap_event_hoarder', 'fallen5', 'RMapEventHoarder', '',
        5.5 * cfg.TIERS[0]['scale'],
        stats2_extra={'automapCel': '305', 'Utrans': '11', 'Utrans(N)': '11', 'Utrans(H)': '11'},
        row_extra={'Velocity': '14', 'Run': '17'},
    )
    merchant = monster('rmap_event_merchant', 'gheed', 'RMapEventMerchant')
    api.set_cells(monsters.last, monsters, {
        'BaseId': 'rmap_event_merchant', 'AI': 'Npc', 'Velocity': '0', 'Run': '0',
        'npc': '1', 'interact': '1', 'inTown': '1', 'inventory': '1',
        'isSpawn': '', 'killable': '', 'Align': '1',
    })
    api.set_cells(stats2.last, stats2, {'alSel': '1', 'ResurrectMode': 'NU'})
    for col in ('minHP', 'maxHP', 'MinHP(N)', 'MaxHP(N)', 'MinHP(H)', 'MaxHP(H)'):
        monsters.last[monsters.col(col)] = '5000'
    if (api.REPO / MERCHANT_UNIT_JSON).exists():
        runtime.setdefault('hd_units', {})['rmap_event_merchant'] = MERCHANT_UNIT
    runtime['extra_tables'] = merchant_talk(api)

    waves, keepers, challengers, super_ids = [], [], [], []
    next_hc = 1 + max(int(r[uniques.col('hcIdx')] or 0) for r in uniques.head())
    for tp in themes:
        key = tp['theme']['key']
        source = f'rmap_{key}_0'
        waves.append(monster(f'rmap_event_wave_{key}', source, 'RMapEventWave', '', 0.7))
        # Empty TC: Stage 3 drops exact tier + Crafting/Equipment/Maps TC via ServerGame V16.
        keepers.append(monster(f'rmap_event_keeper_{key}', source, 'RMapEventKeeper', '', 4.0))
        label = f"RMapEventChal{key.capitalize()}"
        name = f'rmap_event_chal_{key}'
        challengers.append(monster(name, source, label, 'RMap Event Challenger 1', 5.0))
        row = uniques.blank_row()
        super_ids.append(len(native_rows(uniques, uniques.head())))
        api.set_cells(row, uniques, {
            'Superunique': name, 'Name': label, 'Class': name, 'hcIdx': str(next_hc),
            'Mod1': '0', 'Mod2': '0', 'Mod3': '0', 'MinGrp': '0', 'MaxGrp': '0',
            'AutoPos': '0', 'Stacks': '0', '*eol': '0',
        })
        for col in uniques.header:
            if col.startswith('TC'):
                row[uniques.col(col)] = 'RMap Event Challenger 1'
        uniques.append(row)
        next_hc += 1

    runtime['events'] = dict(
        objects=object_ids,
        object_count=len(native_rows(objects)),
        raider=raider,
        guard=guard,
        hoarder=hoarder,
        merchant=merchant,
        waves=waves,
        keepers=keepers,
        challengers=challengers,
        super_ids=super_ids,
        gamble_vendor=api.monster_indices(monsters)['gheed'],
        merchant_bases=merchant_bases(api),
        gamble_chances=gamble_chances(api),
    )
    runtime['monster_count'] = len(api.monster_indices(monsters))
    runtime['prop_count'] = len(props.rows)
    return objects


def merchant_talk(api):
    npcs = api.Table(api.EXCEL / 'customnpcs.txt')
    npcs.drop_tagged(npcs.col('class'), 'rmap_')
    row = npcs.blank_row()
    api.set_cells(row, npcs, {
        'class': 'rmap_event_merchant', 'ShouldTalk': '1', 'talkAct': '0',
        'talkFile': MERCHANT_GOSSIP_TABLE, 'talkWelcomeGreeting': '1', 'talkGreetThisTime': '1',
    })
    npcs.append(row)
    vendors = api.Table(api.EXCEL / 'npc.txt')
    vendors.drop_tagged(vendors.col('npc'), 'rmap_')
    gheed = next(r for r in vendors.rows if r[vendors.col('npc')] == 'gheed')
    price = list(gheed)
    price[vendors.col('npc')] = 'rmap_event_merchant'
    vendors.append(price)
    gossip = api.Table(api.EXCEL / 'customgossiptbl.txt')
    gossip.path = api.EXCEL / (MERCHANT_GOSSIP_TABLE + '.txt')
    gossip.rows = []
    for string_id, last in ((MERCHANT_GOSSIP[0][0], '9'), (0, '0'), (MERCHANT_GOSSIP[1][0], '9')):
        line = gossip.blank_row()
        api.set_cells(line, gossip, {
            'stringId': str(string_id), 'filter': '0', 'filterResultsForDisplay': '1',
            'questFilter': '7', 'playerClass': last,
        })
        gossip.append(line)
    return [npcs, gossip, vendors]


def gamble_chances(api):
    t = api.Table(api.EXCEL / 'difficultylevels.txt')
    return [tuple(int(r[t.col(c)] or 0) for c in ('GambleUnique', 'GambleSet', 'GambleRare')) for r in t.rows[:3]]


def merchant_bases(api):
    used = set()
    for name, code_col in (('uniqueitems.txt', 'code'), ('setitems.txt', 'item')):
        t = api.Table(api.EXCEL / name)
        for r in t.rows:
            if (r[t.col('disabled')] or '0') != '1' and (r[t.col('spawnable')] or '0') == '1':
                used.add(r[t.col(code_col)].strip())
    bases = []
    for name in ('armor.txt', 'weapons.txt'):
        t = api.Table(api.EXCEL / name)
        for r in t.rows:
            code = r[t.col('code')].strip()
            if not code or code not in used or r[t.col('spawnable')] != '1' or r[t.col('quest')] not in ('', '0'):
                continue
            grade = [r[t.col(c)].strip() for c in ('normcode', 'ubercode', 'ultracode')]
            if code in grade:
                bases.append((code, grade.index(code)))
    bases += [(code, 3) for code in MERCHANT_JEWELRY if code in used]
    return bases


def classes(api, t):
    def add(name, picks, items):
        row = t.blank_row()
        api.set_cells(row, t, {
            'Treasure Class': name, 'Picks': str(picks), 'NoDrop': '0',
            'Unique': '512', 'Set': '654', 'Rare': '972', 'Magic': '1024', '*eol': '0',
        })
        for i, (item, weight) in enumerate(items, 1):
            api.set_cells(row, t, {f'Item{i}': item, f'Prob{i}': str(weight)})
        t.append(row)
    for tier in range(1, len(cfg.TIERS) + 1):
        add(f'RMap Event Raiders {tier}', -7, [(f'RMap T{tier} Loot', 4), (f'RMap Event Sustain {tier}', 1), ('RMap Currency', 1), ('jew', 1)])
        add(f'RMap Event Challenger {tier}', -6, [(f'RMap T{tier} Loot', 4), (f'RMap Event Sustain {tier}', 1), ('RMap Currency', 1)])
        add(f'RMap Event Crafting {tier}', -6, [('Gem', 4), ('jew', 1), ('mor', 1)])
        add(f'RMap Event Equipment {tier}', -6, [(f'RMap T{tier} Loot', 6)])
        add(f'RMap Event Maps {tier}', -3, [(f'RMap Tier {min(tier, cfg.MAX_DROP_TIER)}', 1), ('RMap Currency', 2)])


def header(out, runtime):
    e = runtime['events']
    out.append('inline constexpr uint16_t EventObjectIds[] = { ' + ', '.join(map(str, e['objects'])) + ' };')
    out.append(f"inline constexpr uint16_t EventObjectCount = {e['object_count']};")
    out.append(f"inline constexpr uint16_t EventRaiderId = {e['raider']};")
    out.append(f"inline constexpr uint16_t EventGuardId = {e['guard']};")
    out.append(f"inline constexpr uint16_t EventHoarderId = {e['hoarder']};")
    out.append(f"inline constexpr uint16_t EventMerchantId = {e['merchant']};")
    out.append('inline constexpr uint16_t EventWaveIds[ThemeCount] = { ' + ', '.join(map(str, e['waves'])) + ' };')
    out.append('inline constexpr uint16_t EventKeeperIds[ThemeCount] = { ' + ', '.join(map(str, e['keepers'])) + ' };')
    out.append('inline constexpr uint16_t EventKeeperId = EventKeeperIds[0];')
    out.append('inline constexpr uint16_t ThemeChallengerMonsterIds[ThemeCount] = { ' + ', '.join(map(str, e['challengers'])) + ' };')
    out.append('inline constexpr uint16_t ThemeChallengerSuperUniqueIds[ThemeCount] = { ' + ', '.join(map(str, e['super_ids'])) + ' };')
    out.append('// Gheed: the vendor whose gamble prices the Wandering Gambler charges.')
    out.append(f"inline constexpr uint16_t EventGambleVendorId = {e['gamble_vendor']};")
    out.append('// Gamble bases: four-character code (little-endian, space padded) and grade')
    out.append('// (0 normal, 1 exceptional, 2 elite, 3 ring/amulet).')
    out.append('struct MerchantBase { uint32_t code; uint8_t grade; };')
    out.append('// difficultylevels.txt GambleUnique, GambleSet, GambleRare per difficulty (of 100000).')
    out.append('struct MerchantChance { uint32_t unique, set, rare; };')
    out.append('inline constexpr MerchantChance MerchantGambleChances[] = { ' + ', '.join(
        '{%d,%d,%d}' % c for c in e['gamble_chances']) + ' };')
    def fourcc(code):
        return int.from_bytes(code.ljust(4).encode('ascii'), 'little')
    out.append('inline constexpr MerchantBase MerchantBases[] = { ' + ', '.join(
        '{0x%08X,%d}' % (fourcc(code), grade) for code, grade in e['merchant_bases']) + ' };')
