"""Map-only monsters, combat auras, and bank-specific loot progression (Option B).

Option B emits 1x base T1 monster set per theme (10 themes), 10 theme Warden
static monprop rows (no rmap_fortune aura MF rows — IIR is handled at runtime
via ServerGame V16 set_area_drop_override), and all 11 tier TC chains without
any per-map Elite TC copies.
"""
from __future__ import annotations

import maps_config as cfg
import mobs
import update_map_boss_quality


def monster_class(tier, elite):
    return f"RMap T{tier} Elite" if elite else f"RMap T{tier} Normal"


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


SCALED = ("MinHP", "MaxHP", "AC", "Exp", "A1MinD", "A1MaxD", "A1TH", "A2MinD", "A2MaxD", "A2TH",
          "S1MinD", "S1MaxD", "S1TH", "El1MinD", "El1MaxD", "El2MinD", "El2MaxD", "El3MinD", "El3MaxD")


def population_row(api, monsters, source, name, role, spawn=""):
    """A map population row built from `source`: its Hell stats at tier 1 scale on
    every difficulty, map loot, and none of its campaign ties. The AI is the caller's."""
    row = list(source)
    api.set_cells(row, monsters, {
        "Id": name, "*hcIdx": str(api.next_monster_index(monsters)), "NextInClass": "",
        "MonProp": "", "noAura": "0",
        "noRatio": "0", "boss": "0", "primeevil": "0",
        **cfg.spawn_cells(role), "enabled": "1",
        "spawn": spawn, "minion1": "", "minion2": "",
        "TCQuestId": "", "TCQuestCP": "",
    })
    for diff in ("", "(N)", "(H)"):
        row[monsters.col("Level" + diff)] = str(cfg.tier_area_level(1))
        for stem in SCALED:
            target = stem + diff
            if target not in monsters.header:
                target = target[0].lower() + target[1:]
            value = int(source[monsters.col(stem + "(H)")] or 0)
            factor = 1.0 if stem in ("Exp", "AC", "A1TH", "A2TH", "S1TH") else cfg.TIERS[0]["scale"]
            if stem in ("MinHP", "MaxHP"):
                factor *= 1.5
            row[monsters.col(target)] = str(round(value * factor))
        for resistance in ("ResDm", "ResMa", "ResFi", "ResLi", "ResCo", "ResPo"):
            row[monsters.col(resistance + diff)] = source[monsters.col(resistance + "(H)")]
        for kind in ("", "Champ", "Unique", "Quest", "Desecrated",
                     "DesecratedChamp", "DesecratedUnique", "Herald"):
            row[monsters.col("TreasureClass" + kind + diff)] = monster_class(1, bool(kind))
    return row


def _populate_themes(api, themes, levels, props, monsters, skills, warden_prop_indices):
    def skill_id(name):
        return int(skills.find(skills.col("skill"), cfg.monster_aura(name))[skills.col("*Id")])

    def warden_property_row(tp):
        """Static theme Warden kit monprop row (no rmap_fortune MF aura)."""
        key = tp["theme"]["key"]
        row = props.blank_row()
        api.set_cells(row, props, {"Id": f"rmap_{key}_boss", "*eol": "0"})
        kit = cfg.WARDENS[key]
        entries = []
        if kit["aura"]:
            skill, level = kit["aura"]
            entries.append((cfg.WARDEN_AURA_SLOT, "aura", skill, level, level))
        if kit["on_attack"]:
            skill, chance, level = kit["on_attack"]
            entries.append((cfg.WARDEN_PROC_SLOT, "att-skill", skill, chance, level))
        entries.append((cfg.WARDEN_HASTE_SLOT, "aura", cfg.WARDEN_HASTE_SKILL, 1, 1))
        for slot, prop, skill, lo, hi in entries:
            for diff in ("", " (N)", " (H)"):
                api.set_cells(row, props, {
                    f"prop{slot}{diff}": prop, f"chance{slot}{diff}": "100",
                    f"par{slot}{diff}": str(skill_id(skill)),
                    f"min{slot}{diff}": str(lo), f"max{slot}{diff}": str(hi),
                })
        return row

    alvl = str(cfg.tier_area_level(1))
    for tp in themes:
        key = tp["theme"]["key"]
        warden_prop_indices.append(props.next_index)
        props.append(warden_property_row(tp))

        codes = cfg.MAP_MONSTERS[key]
        if not 0 < len(codes) <= cfg.MAP_MONSTER_LIMIT or len(set(codes)) != len(codes):
            raise ValueError(f"{key}: MAP_MONSTERS needs 1-{cfg.MAP_MONSTER_LIMIT} distinct types")

        for i, code in enumerate(codes):
            source = monsters.find(monsters.col("Id"), code)
            row = population_row(api, monsters, source, f"rmap_{key}_{i}", cfg.map_role(code),
                                 source[monsters.col("spawn")] if code in cfg.MAP_KEEP_SPAWN else "")
            apply_ai_profile(api, monsters, row)
            monsters.append(row)

        body = levels.find(levels.col("Id"), str(tp["body_id"]))
        names = mobs.population_names(key)
        if len(names) > cfg.MAP_MONSTER_LIMIT:
            raise ValueError(f"{key}: {len(names)} monster types, the limit is {cfg.MAP_MONSTER_LIMIT}")
        for group in ("mon", "nmon", "umon"):
            for i in range(1, 26):
                body[levels.col(f"{group}{i}")] = names[i-1] if i <= len(names) else ""
        body[levels.col("NumMon")] = str(len(names))
        for lid in (tp["body_id"], tp["boss_id"]):
            level = levels.find(levels.col("Id"), str(lid))
            for col in ("MonLvl", "MonLvl(N)", "MonLvl(H)", "MonLvlEx", "MonLvlEx(N)", "MonLvlEx(H)"):
                level[levels.col(col)] = alvl


def generate(api, themes, levels):
    Table, set_cells, EXCEL = api.Table, api.set_cells, api.EXCEL
    skills = Table(EXCEL / "skills.txt")
    states = Table(EXCEL / "states.txt")
    props = Table(EXCEL / "monprop.txt")
    monsters = Table(EXCEL / "monstats.txt")
    import normal_shamans
    normal_shamans.remove_generated(monsters)
    for table, key in ((skills, "skill"), (states, "state"),
                       (props, "Id"), (monsters, "Id")):
        table.drop_tagged(table.col(key), "rmap_")

    # Separate states avoid overwriting player equipment auras, curses, and
    # each other. Keep all 7 effects (including rmap_fortune) in skills.txt /
    # states.txt so Azmodan (azm_molt1/2, rmap_warden_haste=550) and Season 2
    # skill/state indices NEVER shift.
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
    state_ids = {}
    for name, stats in effects.items():
        key = "rmap_" + name
        stid = states.next_index
        state = states.blank_row()
        set_cells(state, states, {"state": key, "*ID": str(stid),
                                 "aura": "1", "*eol": "0"})
        states.append(state)
        state_ids[name] = stid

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

    # Monster-only copies of stock auras (see MONSTER_AURA_CLONES).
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
                                "reqskill3": "", "maxlvl": cfg.MONSTER_SKILL_MAXLVL})
        skills.append(row)

    # Warden haste aura (must stay at skill ID 550 for azmodan_prop1..3 par3!).
    key = cfg.WARDEN_HASTE_SKILL
    state = states.blank_row()
    set_cells(state, states, {"state": key, "*ID": str(states.next_index), "aura": "1", "*eol": "0"})
    states.append(state)
    haste_sid = skills.next_index
    row = skills.blank_row()
    set_cells(row, skills, {
        "skill": key, "*Id": str(haste_sid), "srvdofunc": "65",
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

    warden_prop_indices = []
    _populate_themes(api, themes, levels, props, monsters, skills, warden_prop_indices)

    metadata = {
        "warden_prop_indices": warden_prop_indices,
        "fortune_skill": skill_ids["fortune"],
        "warden_haste_skill": haste_sid,
        "skills": skill_ids,
        "states": state_ids,
        "prop_count": len(props.rows),
    }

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
    expansion.generate(api, themes, monsters, props, metadata)
    return [skills, states, props, monsters], metadata


def protect_map_drops(table, items):
    """Preserve forced-drop rolls on rows that award raw map items."""
    codes = {code for item in items
             for code in (item["item_code"], cfg.expansion_code(item["item_code"]))}
    codes.update(currency["code"] for currency in cfg.CURRENCY)
    codes.update(relic["code"] for relic in cfg.RELICS)
    name = table.col("Treasure Class")
    flag = table.col("noAlwaysSpawn")
    slots = [(table.col(f"Item{i}"), table.col(f"Prob{i}")) for i in range(1, 11)]
    for row in table.rows:
        targets = codes | {"ooi", "1oi"} if row[name].startswith("RMap ") else codes
        if any(row[item] in targets and int(row[weight] or 0) > 0 for item, weight in slots):
            row[flag] = "1"


def treasure_classes(api, items, path, runtime):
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
        tc(f"RMap Tier {tier}", 1, [(cfg.expansion_code(p["item_code"]), 1) for p in items if p["tier"] == tier])
    tc("RMap Currency", 1, [("mor", 5), ("mrl", 4), ("mws", 1)])
    for spec in cfg.TIERS:
        tier = spec["tier"]
        eligible = [(r["code"], r["drop_weight"]) for r in cfg.RELICS if tier >= r["min_tier"]]
        tc(f"RMap T{tier} Relics", 1, eligible, preserve_nodrop=True)
    tc("RMap Entry", 1, [("RMap Tier 1", 1)], 249, preserve_nodrop=True)
    for row in t.rows:
        name = row[key]
        if not (name.startswith("Act 5 (H) ") and name.endswith((" B", " C"))
                and any(x in name for x in ("H2H", "Cast", "Miss"))):
            continue
        for i in range(1, 11):
            if row[t.col(f"Item{i}")] in ("RMap Entry", "RMap Tier 1"):
                api.set_cells(row, t, {f"Item{i}": "", f"Prob{i}": ""})
    for name, original in runtime["entry_classes"]:
        t.find(key, original)
        tc(name, -2, [(original, 1), ("RMap Entry", 1)])
    elite_quality = {"Unique": "512", "Set": "654", "Rare": "972", "Magic": "1024"}
    # Shared reward bonus tables (also referenced by per-tier names below).
    tc("RMap Bonus Gilded", 1,
       [("Gold 1x", 120), ("Gem", 40), ("mor", 3), ("mrl", 3)], 338)
    tc("RMap Bonus Artificer", 1,
       [("jew", 20), ("Gem", 20), ("Act 5 (H) Equip C", 44)], 168)
    for spec in cfg.TIERS:
        tier = spec["tier"]
        tc(f"RMap T{tier} Gilded Bonus", 1,
           [("Gold 1x", 120), ("Gem", 40), ("mor", 3), ("mrl", 3)], 338)
        tc(f"RMap T{tier} Artificer Bonus", 1,
           [("jew", 20), ("Gem", 20), ("Act 5 (H) Equip C", 44)], 168)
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
        tc(f"RMap T{tier} Normal", -2,
           [(f"RMap T{tier} Loot", 1), (f"RMap T{tier} Sustain", 1)])
        tc(f"RMap T{tier} Elite", -4,
           [(f"RMap T{tier} Loot", 3), (f"RMap T{tier} Sustain", 1)], quality=elite_quality)
        tc(f"RMap T{tier} Boss", -6,
           [(f"RMap T{tier} Loot", 4), (f"RMap Tier {min(tier, cfg.MAX_DROP_TIER)}", 1),
            ("RMap Currency", 1)])
    update_map_boss_quality.apply_boss_quality(t.header, t.rows)
    import starter_events
    starter_events.classes(api, t)
    protect_map_drops(t, items)
    return t
