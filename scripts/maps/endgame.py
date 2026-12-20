"""Map-only monsters, combat auras, and bank-specific loot progression.

Uses the same table helpers as the layout generator. No Labyrinth row is edited.
"""
from __future__ import annotations

import maps_config as cfg
import update_map_boss_quality


def elite_class(p):
    """Each map owns its elite table. The plugin adds the rolled Gilded or
    Artificer bonus to it when the map is prepared, so reward affixes need no
    monster copies; open maps never share the table."""
    return f"RMap {p['item_code']} Elite"


def monster_class(p, elite):
    return elite_class(p) if elite else f"RMap T{p['tier']} Normal"


def apply_ai_profile(api, monsters, row):
    """Give a map population row the Labyrinth-style AI of cfg.AI_PROFILES:
    the engage distance, the per-AI aip overrides and the speed floors."""
    profile = cfg.AI_PROFILES[row[monsters.col("AI")]]
    cells = {}
    for diff in ("", "(N)", "(H)"):
        cells[f"aidist{diff}"] = str(cfg.MAP_AIDIST)
        cells.update({f"aip{i}{diff}": str(value) for i, value in profile["aip"].items()})
    for col, floor in zip(("Velocity", "Run"), profile["speed"]):
        cells[col] = str(max(int(row[monsters.col(col)] or 0), floor))
    api.set_cells(row, monsters, cells)


def _populate_segment(api, plans, levels, props, monsters, skill_ids, prop_indices, warden_prop_indices):
    def skill_id(name):
        return int(skills_ref["table"].find(skills_ref["table"].col("skill"), cfg.monster_aura(name))[skills_ref["table"].col("*Id")])

    def property_row(name, entries):
        row = props.blank_row()
        api.set_cells(row, props, {"Id": name, "*eol": "0"})
        for diff in ("", " (N)", " (H)"):
            for slot, (skill, level) in enumerate(entries, 1):
                api.set_cells(row, props, {
                    f"prop{slot}{diff}": "aura", f"chance{slot}{diff}": "100",
                    f"par{slot}{diff}": str(skill), f"min{slot}{diff}": str(level),
                    f"max{slot}{diff}": str(level),
                })
        return row

    def warden_property_row(p):
        row = property_row(f"rmap_{p['item_code']}_boss",
                           [(skill_ids["fortune"], p["tier"] * cfg.MAP_MF_PER_TIER)])
        kit = cfg.WARDENS[p["theme"]["key"]]
        step = p["tier"] - 1
        entries = []
        if kit["aura"]:
            skill, level = kit["aura"]
            level += cfg.WARDEN_AURA_PER_TIER * step
            entries.append((cfg.WARDEN_AURA_SLOT, "aura", skill, level, level))
        if kit["on_attack"]:
            skill, chance, level = kit["on_attack"]
            entries.append((cfg.WARDEN_PROC_SLOT, "att-skill", skill, chance,
                            level + cfg.WARDEN_SKILL_PER_TIER * step))
        entries.append((cfg.WARDEN_HASTE_SLOT, "aura", cfg.WARDEN_HASTE_SKILL, 1, 1))
        for slot, prop, skill, lo, hi in entries:
            for diff in ("", " (N)", " (H)"):
                api.set_cells(row, props, {
                    f"prop{slot}{diff}": prop, f"chance{slot}{diff}": "100",
                    f"par{slot}{diff}": str(skill_id(skill)),
                    f"min{slot}{diff}": str(lo), f"max{slot}{diff}": str(hi),
                })
        return row

    for p in plans:
        idx = props.next_index
        prop_indices.append(idx)
        props.append(property_row(f"rmap_{p['item_code']}",
                                  [(skill_ids["fortune"], p["tier"] * cfg.MAP_MF_PER_TIER)]))
        warden_prop_indices.append(props.next_index)
        props.append(warden_property_row(p))
        codes = cfg.MAP_MONSTERS[p["theme"]["key"]]
        if not 0 < len(codes) <= cfg.MAP_MONSTER_LIMIT or len(set(codes)) != len(codes):
            raise ValueError(f"{p['theme']['key']}: MAP_MONSTERS needs 1-{cfg.MAP_MONSTER_LIMIT} distinct types")
        alvl = str(cfg.tier_area_level(p["tier"]))
        for i, code in enumerate(codes):
            source = monsters.find(monsters.col("Id"), code)
            row = list(source)
            name = f"rmap_{p['item_code']}_{i}"
            api.set_cells(row, monsters, {
                "Id": name, "*hcIdx": str(api.next_monster_index(monsters)), "NextInClass": "",
                "MonProp": f"rmap_{p['item_code']}", "noAura": "0",
                "noRatio": "0", "boss": "0", "primeevil": "0",
                "MinGrp": "3", "MaxGrp": "5", "enabled": "1",
                "spawn": source[monsters.col("spawn")] if code in cfg.MAP_KEEP_SPAWN else "",
                "minion1": "", "minion2": "",
                "TCQuestId": "", "TCQuestCP": "",
            })
            for diff in ("", "(N)", "(H)"):
                row[monsters.col("Level" + diff)] = alvl
                for stem in ("MinHP", "MaxHP", "AC", "Exp", "A1MinD", "A1MaxD",
                             "A1TH", "A2MinD", "A2MaxD", "A2TH", "S1MinD", "S1MaxD",
                             "S1TH", "El1MinD", "El1MaxD", "El2MinD", "El2MaxD",
                             "El3MinD", "El3MaxD"):
                    target = stem + diff
                    if target not in monsters.header:
                        target = target[0].lower() + target[1:]
                    value = int(source[monsters.col(stem + "(H)")] or 0)
                    factor = 1.0 if stem in ("Exp", "AC", "A1TH", "A2TH", "S1TH") else p["spec"]["scale"]
                    if stem in ("MinHP", "MaxHP"):
                        factor *= 1.5
                    row[monsters.col(target)] = str(round(value * factor))
                for resistance in ("ResDm", "ResMa", "ResFi", "ResLi", "ResCo", "ResPo"):
                    row[monsters.col(resistance + diff)] = source[monsters.col(resistance + "(H)")]
                for kind in ("", "Champ", "Unique", "Quest", "Desecrated",
                             "DesecratedChamp", "DesecratedUnique", "Herald"):
                    row[monsters.col("TreasureClass" + kind + diff)] = monster_class(p, bool(kind))
            apply_ai_profile(api, monsters, row)
            monsters.append(row)
        body = levels.find(levels.col("Id"), str(p["body_id"]))
        for group in ("mon", "nmon", "umon"):
            for i in range(1, 26):
                body[levels.col(f"{group}{i}")] = f"rmap_{p['item_code']}_{i-1}" if i <= len(codes) else ""
        body[levels.col("NumMon")] = str(len(codes))
        for lid in (p["body_id"], p["boss_id"]):
            level = levels.find(levels.col("Id"), str(lid))
            for col in ("MonLvl", "MonLvl(N)", "MonLvl(H)", "MonLvlEx", "MonLvlEx(N)", "MonLvlEx(H)"):
                level[levels.col(col)] = alvl


skills_ref = {}


def generate(api, plans, levels):
    Table, set_cells, EXCEL = api.Table, api.set_cells, api.EXCEL
    skills = Table(EXCEL / "skills.txt")
    states = Table(EXCEL / "states.txt")
    props = Table(EXCEL / "monprop.txt")
    monsters = Table(EXCEL / "monstats.txt")
    skills_ref["table"] = skills
    import normal_shamans
    normal_shamans.remove_generated(monsters)
    for table, key in ((skills, "skill"), (states, "state"),
                       (props, "Id"), (monsters, "Id")):
        table.drop_tagged(table.col(key), "rmap_")

    # Separate states avoid overwriting player equipment auras, curses, and
    # each other. Nearby monsters refresh one state rather than stacking it.
    effects = {
        "sapping": [("damagepercent", "-15")],
        "withering": [("damagepercent", "-30")],
        "unhallowed": [("item_allskills", "-2")],
        "frailty": [(x, "-30") for x in
                    ("fireresist", "coldresist", "lightresist", "poisonresist")],
        "ruin": [(x, "-60") for x in
                 ("fireresist", "coldresist", "lightresist", "poisonresist")],
        "agony": [("damageresist", "-25")],
        "fortune": [("item_magicbonus", "lvl")],
    }
    skill_ids = {}
    for name, stats in effects.items():
        key = "rmap_" + name
        state = states.blank_row()
        set_cells(state, states, {"state": key, "*ID": str(states.next_index),
                                 "aura": "1", "*eol": "0"})
        states.append(state)
        # Generic periodic stat aura. Conviction's enemy filter targets the
        # players fighting the carrier; no inventory item or saved stat exists.
        row = skills.blank_row()
        sid = skills.next_index
        set_cells(row, skills, {
            "skill": key, "*Id": str(sid), "srvdofunc": "65",
            "aurafilter": "42371", "aurastate": key,
            "auratargetstate": key, "aurarangecalc": "40",
            "auralencalc": "50", "immediate": "1", "range": "none",
            "monanim": "xx", "aura": "1", "perdelay": "25",
            "InGame": "1", "HitShift": "8", "*eol": "0",
        })
        for i, (stat, calc) in enumerate(stats, 1):
            set_cells(row, skills, {f"aurastat{i}": stat, f"aurastatcalc{i}": calc})
        skills.append(row)
        skill_ids[name] = sid

    # Monster-only copies of stock auras (see MONSTER_AURA_CLONES). The skill
    # and its states are copied whole so calcs, overlays and sounds match the
    # stock aura; only the state names change. No charclass, so the clone never
    # joins a class skill list or answers +skills.
    for source_name, key in cfg.MONSTER_AURA_CLONES.items():
        row = list(skills.find(skills.col("skill"), source_name))
        renamed = {}
        for col in ("aurastate", "auratargetstate"):
            original = row[skills.col(col)]
            if not original:
                continue
            if original not in renamed:
                renamed[original] = key if not renamed else f"{key}_target"
                state = list(states.find(states.col("state"), original))
                set_cells(state, states, {"state": renamed[original],
                                          "*ID": str(states.next_index)})
                states.append(state)
            row[skills.col(col)] = renamed[original]
        set_cells(row, skills, {"skill": key, "*Id": str(skills.next_index),
                                "charclass": "", "reqskill1": "", "reqskill2": "",
                                "reqskill3": ""})
        skills.append(row)

    # Warden haste: attackrate and other_animrate are the stats monster Frenzy
    # raises and Holy Freeze lowers. Might's ally filter and a 1-subtile radius
    # keep it on the Warden (an escort pressed against it may share it). Added
    # after the clones so the skill IDs the plugin header carries do not move.
    key = cfg.WARDEN_HASTE_SKILL
    state = states.blank_row()
    set_cells(state, states, {"state": key, "*ID": str(states.next_index), "aura": "1", "*eol": "0"})
    states.append(state)
    row = skills.blank_row()
    set_cells(row, skills, {
        "skill": key, "*Id": str(skills.next_index), "srvdofunc": "65",
        "aurafilter": skills.find(skills.col("skill"), "Might")[skills.col("aurafilter")],
        "aurastate": key, "auratargetstate": key, "aurarangecalc": "1",
        "auralencalc": "50", "immediate": "1", "range": "none",
        "monanim": "xx", "aura": "1", "perdelay": "25",
        "InGame": "1", "HitShift": "8", "*eol": "0",
        "aurastat1": "attackrate", "aurastatcalc1": str(cfg.WARDEN_HASTE_PERCENT),
        "aurastat2": "other_animrate", "aurastatcalc2": str(cfg.WARDEN_HASTE_PERCENT),
    })
    skills.append(row)

    def skill_id(name):
        return int(skills.find(skills.col("skill"), cfg.monster_aura(name))[skills.col("*Id")])

    all_affixes = cfg.AFFIX_PREFIXES + cfg.AFFIX_SUFFIXES
    for affix in all_affixes:
        if affix["kind"] == "aura":
            skill_ids[affix["key"]] = skill_id(affix["aura_skill"])

    # Probe has distinct values in every slot and difficulty. The plugin must
    # verify the complete supported compiled layout before it writes a byte.
    probe_index = props.next_index
    probe = props.blank_row()
    set_cells(probe, props, {"Id": "rmap_probe", "*eol": "0"})
    for d, diff in enumerate(("", " (N)", " (H)")):
        for i in range(1, 7):
            set_cells(probe, props, {
                f"prop{i}{diff}": "aura", f"chance{i}{diff}": "100",
                f"par{i}{diff}": str(skill_ids["fortune"]),
                f"min{i}{diff}": str(11 + d * 6 + i),
                f"max{i}{diff}": str(11 + d * 6 + i),
            })
    props.append(probe)

    prop_indices = []
    warden_prop_indices = []
    _populate_segment(api, plans, levels, props, monsters, skill_ids, prop_indices, warden_prop_indices)

    metadata = {"prop_indices": prop_indices, "warden_prop_indices": warden_prop_indices,
                "probe_index": probe_index,
                "fortune_skill": skill_ids["fortune"], "skills": skill_ids,
                "prop_count": len(props.rows)}
    # Isolate entry drops by level population rather than shared TC groups:
    # level-85 monsters in earlier acts can upgrade into Act 5 TC groups too.
    entries = {}
    for level in levels.rows:
        if level[levels.col("Id")] not in ("118", "119", "128", "129", "130", "131"):
            continue
        for group in ("nmon", "umon"):
            for i in range(1, 26):
                col = levels.col(f"{group}{i}")
                code = level[col].removeprefix("rmap_e_")
                if not code:
                    continue
                if code not in entries:
                    source = monsters.find(monsters.col("Id"), code)
                    row = list(source)
                    api.set_cells(row, monsters, {"Id": f"rmap_e_{code}",
                        "*hcIdx": str(api.next_monster_index(monsters)), "NextInClass": ""})
                    for c, heading in enumerate(monsters.header):
                        if heading.startswith("TreasureClass") and heading.endswith("(H)") and row[c]:
                            name = f"RMap Entry {source[monsters.col('*hcIdx')]} {c}"
                            entries.setdefault(code, []).append((name, row[c]))
                            row[c] = name
                    entries.setdefault(code, [])
                    monsters.append(row)
                level[col] = f"rmap_e_{code}"
    metadata["entry_classes"] = [entry for values in entries.values() for entry in values]
    import expansion
    expansion.generate(api, plans, monsters, props, metadata, emit_probe=True)
    return [skills, states, props, monsters], metadata


def generate_extra_segment(api, plans, levels, combat, runtime):
    """Append Segment 1 (T7-T11) monsters and monprops after Azmodan/Cydaea/Season 2 rows."""
    skills, _, props, monsters = combat
    skills_ref["table"] = skills
    _populate_segment(api, plans, levels, props, monsters, runtime["skills"],
                      runtime["prop_indices"], runtime["warden_prop_indices"])
    import expansion
    expansion.generate(api, plans, monsters, props, runtime, emit_probe=False)
    runtime["prop_count"] = len(props.rows)


def protect_map_drops(table, plans):
    """Preserve forced-drop rolls on rows that award raw map items."""
    codes = {code for plan in plans
             for code in (plan["item_code"], cfg.expansion_code(plan["item_code"]))}
    codes.update(currency["code"] for currency in cfg.CURRENCY)
    codes.update(relic["code"] for relic in cfg.RELICS)
    name = table.col("Treasure Class")
    flag = table.col("noAlwaysSpawn")
    slots = [(table.col(f"Item{i}"), table.col(f"Prob{i}")) for i in range(1, 11)]
    for row in table.rows:
        # Infusion orbs also appear in shared campaign jewelry tables.
        targets = codes | {"ooi", "1oi"} if row[name].startswith("RMap ") else codes
        if any(row[item] in targets and int(row[weight] or 0) > 0 for item, weight in slots):
            row[flag] = "1"


def treasure_classes(api, plans, path, runtime):
    t = api.Table(path)
    key = t.col("Treasure Class")
    t.drop_tagged(key, "RMap ")
    import treasure
    treasure.classes(api, t)

    def tc(name, picks, drops, nodrop=0, *, quality=None, preserve_nodrop=False):
        row = t.blank_row()
        api.set_cells(row, t, {"Treasure Class": name, "Picks": str(picks),
                              "NoDrop": str(nodrop),
                              "noAlwaysSpawn": "1" if preserve_nodrop else "",
                              "*eol": "0"})
        for i, (item, weight) in enumerate(drops, 1):
            api.set_cells(row, t, {f"Item{i}": item, f"Prob{i}": str(weight)})
        if quality is not None:
            api.set_cells(row, t, quality)
        t.append(row)

    for tier in range(1, cfg.MAX_DROP_TIER + 1):
        tc(f"RMap Tier {tier}", 1, [(cfg.expansion_code(p["item_code"]), 1) for p in plans if p["tier"] == tier])
    tc("RMap Currency", 1, [("mor", 5), ("mrl", 4), ("mws", 1)])
    # Tier-gated Map Relic pools (referenced by data tools/inspectors and
    # mirrored verbatim in map_tables.gen.h for Warden & Relic Hoarder drops).
    for spec in cfg.TIERS:
        tier = spec["tier"]
        eligible = [(r["code"], r["drop_weight"]) for r in cfg.RELICS if tier >= r["min_tier"]]
        tc(f"RMap T{tier} Relics", 1, eligible, preserve_nodrop=True)
    # Find Item must respect NoDrop on the row that makes the chance roll.
    tc("RMap Entry", 1, [("RMap Tier 1", 1)], 249, preserve_nodrop=True)
    # Remove only the previous generated entry slot, if this is an upgrade
    # from the early shared-TC implementation.
    for row in t.rows:
        name = row[key]
        if not (name.startswith("Act 5 (H) ") and name.endswith((" B", " C"))
                and any(x in name for x in ("H2H", "Cast", "Miss"))):
            continue
        for i in range(1, 11):
            if row[t.col(f"Item{i}")] in ("RMap Entry", "RMap Tier 1"):
                api.set_cells(row, t, {f"Item{i}": "", f"Prob{i}": ""})
    for name, original in runtime["entry_classes"]:
        t.find(key, original)  # bank-specific reference must exist
        tc(name, -2, [(original, 1), ("RMap Entry", 1)])
    elite_quality = {"Unique": "512", "Set": "654", "Rare": "972", "Magic": "1024"}
    for spec in cfg.TIERS:
        tier = spec["tier"]
        # One bounded bonus attempt on elites only. These tables do not wrap
        # the sustain table and never multiply its chance or the Warden loot.
        # Gems roll the mod's own "Gem" TC (gmm..gmo); the vanilla gp* gems
        # are unspawnable in Reimagined and must never drop.
        tc(f"RMap T{tier} Gilded Bonus", 1,
           [("Gold 1x", 120), ("Gem", 40), ("mor", 3), ("mrl", 3)], 338)
        tc(f"RMap T{tier} Artificer Bonus", 1,
           [("jew", 20), ("Gem", 20), ("Act 5 (H) Equip C", 44)], 168)
        # No group: these rows must never auto-upgrade into another tier's TC.
        # D2 resolves a TC referenced as an item only if that row was parsed
        # earlier in the file, so Sustain and Loot precede every row that
        # nests them; the loader asserts "Couldn't parse treasure class item"
        # and leaves the slot empty otherwise.
        # Events retain the original sustain odds. Scale the ordinary roll
        # to 4000 so currency can fall by exactly 25% with integer weights.
        sustain = ([(f"RMap Tier {min(tier, cfg.MAX_DROP_TIER)}", 4), ("RMap Currency", 5)]
                   + ([(f"RMap Tier {tier+1}", 1)] if tier < cfg.MAX_DROP_TIER else []))
        tc(f"RMap Event Sustain {tier}", 1, sustain,
           1000 - sum(weight for _, weight in sustain), preserve_nodrop=True)
        sustain = [(item, weight * (3 if item == "RMap Currency" else 4))
                   for item, weight in sustain]
        tc(f"RMap T{tier} Sustain", 1, sustain,
           4000 - sum(weight for _, weight in sustain), preserve_nodrop=True)
        tc(f"RMap T{tier} Loot", 1,
           [("Act 5 (H) Equip C", 25), ("Act 5 (H) Good", spec["loot_good"]),
            ("Gold 1x", 8), ("Super Potion", 4)], spec["loot_nodrop"])
        # Independent sustain attempt plus tier-scaled loot. Negative picks
        # ensure a map/currency roll cannot consume the equipment reward.
        tc(f"RMap T{tier} Normal", -2,
           [(f"RMap T{tier} Loot", 1), (f"RMap T{tier} Sustain", 1)])
        tc(f"RMap T{tier} Elite", -4,
           [(f"RMap T{tier} Loot", 3), (f"RMap T{tier} Sustain", 1)], quality=elite_quality)
        # Per-map elite tables. Negative picks drop entries in order, each
        # Prob times, until |Picks| drops: at -4 the third entry is never
        # reached, so the baseline equals RMap T<n> Elite. For a Gilded or
        # Artificer roll the plugin sets Picks to -5 and points the third
        # entry at that tier's bonus table; RewardClasses in the header.
        for p in plans:
            if p["tier"] == tier:
                tc(elite_class(p), -4,
                   [(f"RMap T{tier} Loot", 3), (f"RMap T{tier} Sustain", 1),
                    (f"RMap T{tier} Gilded Bonus", 1)], quality=elite_quality)
        tc(f"RMap T{tier} Boss", -6,
           [(f"RMap T{tier} Loot", 4), (f"RMap Tier {min(tier, cfg.MAX_DROP_TIER)}", 1),
            ("RMap Currency", 1)])
    # Set the tier's Unique/Set modifiers and retain this bank's act boss
    # Rare/Magic modifiers. Blank fields use ordinary monster quality.
    update_map_boss_quality.apply_boss_quality(t.header, t.rows)
    # Event rewards nest Loot, Sustain, Currency and Tier rows, so they must
    # follow every one of them. Live 0.8.4 emitted them first: the loader
    # asserted "Couldn't parse treasure class item" on RMap T1 Loot and the
    # Treasure Raider bearer dropped only its jewel slot.
    import starter_events
    starter_events.classes(api, t)
    protect_map_drops(t, plans)
    return t
