#!/usr/bin/env python3
"""Generate the Reimagined mapping system rows into the mod's excel tables.

Idempotent: every row this writes is tagged, and each run removes the previous
tagged rows before appending fresh ones. Run it again after editing
maps_config.py rather than hand-editing the game files.

    python scripts/maps/generate_maps.py            # write
    python scripts/maps/generate_maps.py --check    # validate only, no writes

Tables are addressed by their game path (data/global/excel/levels.txt). In a
Mod Studio project (source/tables present) those paths are read from and
written to the Studio files through scripts/studio/studio_tables.py, and both
banks (excel/ and excel/base/) are written by this script. Without one, the
native TXT and string JSON files are read and written directly.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import maps_config as cfg  # noqa: E402
import endgame
import boss_rooms
import expansion

REPO = Path(__file__).resolve().parents[2]
EXCEL = REPO / "data" / "global" / "excel"
STRINGS = REPO / "data" / "local" / "lng" / "strings"

sys.path.insert(0, str(REPO / "scripts" / "studio"))
from studio_tables import StudioProject  # noqa: E402

# The Mod Studio project holding EXCEL/STRINGS, or None for a native TXT tree.
# One instance per process, so a table saved earlier in a run is what later
# reads see, exactly as if it had been written to disk.
_STUDIO: StudioProject | None = None


def studio() -> StudioProject | None:
    global _STUDIO
    if _STUDIO is None and (REPO / "source" / "tables").is_dir():
        _STUDIO = StudioProject(REPO)
    return _STUDIO


def studio_target(path: Path) -> str | None:
    """The Studio target for a path under this repo's data/, or None to use the file."""
    project = studio()
    if project is None:
        return None
    try:
        relative = Path(path).resolve().relative_to((REPO / "data").resolve()).as_posix()
    except ValueError:
        return None
    if relative.lower().startswith("global/excel/") and project.has_table(relative):
        return relative
    if relative.lower().startswith("local/lng/strings/") and project.has_catalog(relative):
        return relative
    return None


def native_bytes(path: Path) -> bytes:
    """What the game file at `path` holds (for a Studio project: what the build emits)."""
    target = studio_target(path)
    if target is None:
        return Path(path).read_bytes()
    if target.lower().startswith("local/lng/strings/"):
        return string_bytes(Path(target).name, studio().read_strings(target))
    return studio().native_bytes(target)


# ---------------------------------------------------------------------------
# TSV helpers. These files are CRLF, no BOM, and every row must carry exactly
# the same cell count as the header or D2R drops the table.
# ---------------------------------------------------------------------------

class Table:
    def __init__(self, path: Path):
        self.path = path
        raw = native_bytes(path)
        if raw.startswith(b"\xef\xbb\xbf"):
            raise SystemExit(f"{path.name}: unexpected BOM")
        text = raw.decode("utf-8")
        lines = text.split("\r\n")
        if lines and lines[-1] == "":
            lines.pop()
        if not lines:
            raise SystemExit(f"{path.name}: empty")
        self.header = lines[0].split("\t")
        self.rows = [ln.split("\t") for ln in lines[1:]]
        self.width = len(self.header)
        # Where append() inserts; None means the end. drop_tagged sets it to
        # where the generated block sat (see there).
        self.insert_at: int | None = None
        for i, r in enumerate(self.rows, start=2):
            if len(r) != self.width:
                raise SystemExit(
                    f"{path.name}: line {i} has {len(r)} cells, header has {self.width}")

    # Column index by exact header name. Several files repeat a header name
    # (cubemain has seven "input" columns); nth picks which one.
    def col(self, name: str, nth: int = 0) -> int:
        found = [i for i, h in enumerate(self.header) if h == name]
        if len(found) <= nth:
            raise SystemExit(f"{self.path.name}: no column {name!r} #{nth}")
        return found[nth]

    def blank_row(self) -> list[str]:
        return [""] * self.width

    def find(self, col: int, value: str) -> list[str]:
        for r in self.rows:
            if r[col] == value:
                return r
        raise SystemExit(f"{self.path.name}: no row with {self.header[col]}={value!r}")

    # Rows are referenced by position (level Ids, lvlprest Defs, skill and
    # missile ids, MonProp and MonPreset slots), so the regenerated block goes
    # back where it was: hand rows added after it keep their positions, as do
    # the maps. Appending it at the end instead deleted nothing but shifted
    # Cydaea's level and Azmodan's arena preset onto the wrong ids.
    def drop_tagged(self, col: int, prefix: str) -> int:
        before = len(self.rows)
        first = next((i for i, r in enumerate(self.rows) if r[col].startswith(prefix)), None)
        self.rows = [r for r in self.rows if not r[col].startswith(prefix)]
        if first is not None:
            self.insert_at = first
        return before - len(self.rows)

    @property
    def next_index(self) -> int:
        """The row index the next append() lands at."""
        return len(self.rows) if self.insert_at is None else min(self.insert_at, len(self.rows))

    def head(self) -> list[list[str]]:
        """The rows before the insertion point (hand rows after it excluded)."""
        return self.rows[:self.next_index]

    def append(self, row: list[str]) -> None:
        if len(row) != self.width:
            raise SystemExit(
                f"{self.path.name}: attempted to append {len(row)} cells, need {self.width}")
        at = self.next_index
        self.rows.insert(at, row)
        if self.insert_at is not None:
            self.insert_at = at + 1

    @property
    def last(self) -> list[str]:
        """The row the latest append() inserted."""
        return self.rows[self.next_index - 1]

    def save(self, path: Path | None = None) -> None:
        """Write to this table's path, or to another bank of the same table."""
        path = path or self.path
        target = studio_target(path)
        if target is None:
            path.write_bytes(self.to_bytes())
        else:
            studio().write_table(target, self.header, self.rows)

    def to_bytes(self) -> bytes:
        out = [self.header] + self.rows
        text = "\r\n".join("\t".join(r) for r in out) + "\r\n"
        return text.encode("utf-8")


def set_cells(row: list[str], table: Table, values: dict[str, str]) -> None:
    for name, value in values.items():
        row[table.col(name)] = value


def monster_indices(table: Table) -> dict[str, int]:
    """Native MonStats IDs exclude the TXT Expansion separator (*hcIdx is a comment)."""
    names = (row[table.col('Id')] for row in table.rows)
    return {name: index for index, name in enumerate(
        name for name in names if name.lower() != 'expansion')}


def next_monster_index(table: Table) -> int:
    """The native MonStats ID the next append() receives."""
    return sum(row[table.col('Id')].lower() != 'expansion' for row in table.head())


# ---------------------------------------------------------------------------
# Layout planning. Level and Def ids are assigned deterministically so a
# re-run produces identical ids and saved characters keep working.
# ---------------------------------------------------------------------------

def plan() -> list[dict]:
    plans = []
    # Segment 0 (Tiers 1-6): frozen IDs 166-285 / Defs 1105-1164 so Azmodan,
    # Cydaea and Season 2 rows immediately after them never move.
    # Segment 1 (Tiers 7-11): appended at 292-391 / Defs 1317-1366.
    segments = (
        (0, cfg.TIERS[:cfg.LEGACY_MAX_TIER], cfg.FIRST_LEVEL_ID, cfg.FIRST_PREST_DEF),
        (1, cfg.TIERS[cfg.LEGACY_MAX_TIER:], cfg.SECOND_LEVEL_ID, cfg.SECOND_PREST_DEF),
    )
    for segment, tiers, level_id, prest_def in segments:
        seg_index = 0
        for theme in cfg.THEMES:
            for spec in tiers:
                tier = spec["tier"]
                plans.append({
                    "theme": theme,
                    "tier": tier,
                    "spec": spec,
                    "segment": segment,
                    "seg_index": seg_index,
                    "body_id": level_id,
                    "boss_id": level_id + 1,
                    "prest_def": prest_def,
                    "body_key": f"RMap{theme['key'].capitalize()}T{tier}",
                    "boss_key": f"RMap{theme['key'].capitalize()}T{tier}Boss",
                    "item_code": cfg.map_item_code(theme["key"], tier),
                })
                level_id += 2
                prest_def += 1
                seg_index += 1
    return plans


# ---------------------------------------------------------------------------
# levels.txt
# ---------------------------------------------------------------------------

def gen_levels(plans: list[dict]) -> Table:
    t = Table(EXCEL / "levels.txt")
    c_name, c_id = t.col("Name"), t.col("Id")
    t.drop_tagged(c_name, cfg.ROW_TAG)

    vis = [t.col(f"Vis{i}") for i in range(8)]
    warp = [t.col(f"Warp{i}") for i in range(8)]

    for p in plans:
        theme = p["theme"]
        body_tpl = t.find(c_id, str(theme["body_template"]))
        boss_tpl = t.find(c_id, str(theme["arena_template"]))
        exterior = theme.get('exterior', False)
        if body_tpl[t.col("DrlgType")] not in (("1","3") if exterior else ("1",)) or boss_tpl[t.col("DrlgType")] != "2":
            raise SystemExit(
                f"theme {theme['key']}: body_template must be a maze (DrlgType 1) "
                f"and arena_template a preset level (DrlgType 2)")

        # The stairs down are placed by the maze DRLG only where the tileset
        # ships a warp piece for that exact slot. Demand that some maze of the
        # same tileset already uses the slot with that lvlwarp, so a typo
        # cannot produce a body with no way into the arena.
        c_type, c_drlg = t.col("LevelType"), t.col("DrlgType")
        siblings = [r for r in t.rows
                    if r[c_type] == body_tpl[c_type] and r[c_drlg] == "1"
                    and not r[c_name].startswith(cfg.ROW_TAG)]
        # The arena answers with a single return warp. A second exit into it
        # has no room on the arena side and the client asserts
        # hDungeonRoomOther as soon as the cursor touches that tile.
        if len(theme["body_exits"]) != 1:
            raise SystemExit(
                f"theme {theme['key']}: body_exits must be exactly one warp; the "
                f"arena has one return, so another way in crashes the client")
        entry_slot, entry_warp = theme["body_entry"]
        if entry_slot in {slot for slot, _ in theme["body_exits"]}:
            raise SystemExit(
                f"theme {theme['key']}: body_entry slot {entry_slot} is also an "
                f"arena exit; the entry room must be a different warp piece")
        for slot, warp_id in ([] if exterior else [*theme["body_exits"], (entry_slot, entry_warp)]):
            if not any(r[warp[slot]] == str(warp_id) and r[vis[slot]] != "0"
                       for r in siblings):
                raise SystemExit(
                    f"theme {theme['key']}: no LevelType {body_tpl[c_type]} maze "
                    f"links slot {slot} through lvlwarp {warp_id}; body_exits and "
                    f"body_entry must mirror a stock transition of that tileset")
        ret_slot, ret_warp = theme["arena_return"]
        if boss_tpl[warp[ret_slot]] != str(ret_warp) or boss_tpl[vis[ret_slot]] == "0":
            raise SystemExit(
                f"theme {theme['key']}: level {theme['arena_template']} does not "
                f"answer slot {ret_slot} with lvlwarp {ret_warp}; arena_return must "
                f"match a warp tile the arena DS1 actually contains")

        body = list(body_tpl)
        boss = list(boss_tpl)
        spec = p["spec"]
        mlvl = str(cfg.tier_area_level(spec["tier"]))

        for row, is_boss in ((body, False), (boss, True)):
            # Clear every warp, then re-link only this map's two levels.
            for i in range(8):
                row[vis[i]] = "0"
                row[warp[i]] = "-1"
            for col in ("MonLvl", "MonLvl(N)", "MonLvl(H)",
                        "MonLvlEx", "MonLvlEx(N)", "MonLvlEx(H)"):
                row[t.col(col)] = mlvl
            den = "0" if is_boss else str(spec["density"])
            for col in ("MonDen", "MonDen(N)", "MonDen(H)"):
                row[t.col(col)] = den
            umin = "0" if is_boss else str(spec["umin"])
            umax = "0" if is_boss else str(spec["umax"])
            for col in ("MonUMin", "MonUMin(N)", "MonUMin(H)"):
                row[t.col(col)] = umin
            for col in ("MonUMax", "MonUMax(N)", "MonUMax(H)"):
                row[t.col(col)] = umax
            # Maps are self-contained instances: no waypoint, monsters do not
            # persist, and quest state must not leak in from the template.
            # Every map lives in Act 5 whatever tileset it borrows, as the
            # Labyrinth does: the cube portal opens from Harrogath and a town
            # portal inside must lead back there, not to the tileset's act.
            set_cells(row, t, {
                "Act": "4",
                # Act 5 has no default edge tile cache (native 0x327090).
                # Borrowed Act 1/2/3 DrawEdges=1 asks the client to draw that
                # null tile outside the visible rooms, even while standing
                # inside a map. Keep authored perimeter tiles, as Act 5 does.
                "DrawEdges": "0",
                # Do not inherit campaign teleport restrictions or roaming spawns.
                "Teleport": "1",
                "MonWndr": "0",
                "Waypoint": "255",
                "SaveMonsters": "1",
                "QuestFlag": "",
                "QuestFlagEx": "",
                "Quest": "0",
            })
            if not 0 <= int(row[t.col('Layer')]) < cfg.AUTOMAP_LAYER_COUNT:
                raise ValueError(f"Map template has an unsafe automap Layer: {row[t.col('Layer')]}")

        set_cells(body, t, {
            "Name": f"{cfg.ROW_TAG} {theme['key']} T{p['tier']}",
            "*StringName": p["body_key"],
            "Id": str(p["body_id"]),
            # LevelName/LevelWarp/LevelEntry are the columns D2R actually
            # reads. Without these the clone keeps the template's keys and
            # every map is announced as the template level.
            "LevelName": p["body_key"],
            "LevelWarp": f"RMap{theme['key'].capitalize()}Warp",
            "LevelEntry": f"RMap{theme['key'].capitalize()}Entry",
        })
        for slot, warp_id in theme["body_exits"]:
            body[vis[slot]] = str(p["boss_id"])
            body[warp[slot]] = str(warp_id)
        # The entry stairs point at the body itself. The portal lands on the
        # first room in the level's list that owns a live warp, and this room
        # is placed before the arena stairs by the tileset's maze routine (see
        # body_entry in maps_config.py). Pointing the Vis at another level
        # would either open a second way into the arena or leave a clickable
        # warp with no destination room; a self-link resolves to its own tile.
        for slot, warp_id in theme.get('body_entries', [(entry_slot,entry_warp)]):
            body[vis[slot]] = str(p["body_id"])
            body[warp[slot]] = str(warp_id)
        if theme.get('body_level_type'):
            # A maze generator of the same tiles; see the infernal theme.
            body[c_type] = str(theme['body_level_type'])
        if exterior:
            width,height=theme['body_size']
            set_cells(body,t,{'Depend':'0','SubWaypoint':'-1','SubShrine':'-1'})
            for suffix in ('','(N)','(H)'):
                set_cells(body,t,{'SizeX'+suffix:str(width),'SizeY'+suffix:str(height)})

        set_cells(boss, t, {
            "Name": f"{cfg.ROW_TAG} {theme['key']} T{p['tier']} boss",
            "*StringName": p["boss_key"],
            "Id": str(p["boss_id"]),
            "LevelName": p["boss_key"],
            "LevelWarp": f"RMap{theme['key'].capitalize()}WarpBoss",
            "LevelEntry": f"RMap{theme['key'].capitalize()}Entry",
        })
        boss[vis[ret_slot]] = str(p["body_id"])
        boss[warp[ret_slot]] = str(ret_warp)
        for row, (x, y) in ((body, world_offset(p, False)), (boss, world_offset(p, True))):
            set_cells(row, t, {"OffsetX": str(x), "OffsetY": str(y)})

        if p["segment"] == 1:
            t.insert_at = None
        t.append(body)
        t.append(boss)
    check_world_layout(t, plans)
    return t


def world_offset(p: dict, arena: bool) -> tuple[int, int]:
    """The map level's own cell in Act 5 (see MAP_WORLD_ORIGIN / SECOND_WORLD_ORIGIN)."""
    if p["segment"] == 0:
        x0, y0 = cfg.MAP_WORLD_ORIGIN
        count = len(cfg.THEMES) * cfg.LEGACY_MAX_TIER
    else:
        x0, y0 = cfg.SECOND_WORLD_ORIGIN
        count = len(cfg.THEMES) * (len(cfg.TIERS) - cfg.LEGACY_MAX_TIER)
    index = p["seg_index"]
    body_rows = -(-count // cfg.MAP_BODY_COLUMNS)
    if not arena:
        return (x0 + index % cfg.MAP_BODY_COLUMNS * cfg.MAP_BODY_CELL,
                y0 + index // cfg.MAP_BODY_COLUMNS * cfg.MAP_BODY_CELL)
    return (x0 + index % cfg.MAP_ARENA_COLUMNS * cfg.MAP_ARENA_CELL,
            y0 + body_rows * cfg.MAP_BODY_CELL + index // cfg.MAP_ARENA_COLUMNS * cfg.MAP_ARENA_CELL)


def level_rects(t: Table, act: str) -> list[tuple[str, int, int, int, int]]:
    """(id, x, y, w, h) of every level of `act` with a fixed position. The
    largest difficulty size counts. Offset -1 levels are placed at run time."""
    out = []
    for r in t.rows:
        if r[t.col("Act")] != act or not r[t.col("Id")].isdigit():
            continue
        x, y = int(r[t.col("OffsetX")] or -1), int(r[t.col("OffsetY")] or -1)
        w = max(int(r[t.col(c)] or 0) for c in ("SizeX", "SizeX(N)", "SizeX(H)"))
        h = max(int(r[t.col(c)] or 0) for c in ("SizeY", "SizeY(N)", "SizeY(H)"))
        if x >= 0 and y >= 0 and w > 0 and h > 0:
            out.append((r[t.col("Id")], x, y, w, h))
    return out


def check_world_layout(t: Table, plans: list[dict] | None = None) -> None:
    """No map level may share coordinates with any other Act 5 level."""
    ours = {str(p[k]) for p in (plan() if plans is None else plans) for k in ("body_id", "boss_id")}
    rects = level_rects(t, "4")
    placed = {r[0] for r in rects}
    if missing := ours - placed:
        raise SystemExit(f"map levels without a fixed world position: {sorted(missing, key=int)}")
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            if a[0] not in ours and b[0] not in ours:
                continue
            if a[1] < b[1] + b[3] and b[1] < a[1] + a[3] and a[2] < b[2] + b[4] and b[2] < a[2] + a[4]:
                raise SystemExit(f"levels {a[0]} and {b[0]} overlap in Act 5: {a[1:]} vs {b[1:]}")
        if a[0] in ours and max(a[1] + a[3], a[2] + a[4]) * 5 > 0xffff:
            raise SystemExit(f"level {a[0]} lies past 16-bit subtile coordinates")


def check_ascending(t: Table, name: str) -> None:
    """Level Ids and lvlprest Defs follow row order; a hand row placed in
    front of the generated block would answer to the wrong id."""
    col, last = t.col(name), -1
    for r in t.rows:
        if not r[col].isdigit():
            continue
        if int(r[col]) <= last:
            raise SystemExit(f"{t.path.name}: {name} {r[col]} ({r[0]}) follows {last}; "
                             f"hand rows must sit after the generated block")
        last = int(r[col])


# ---------------------------------------------------------------------------
# lvlmaze.txt / lvlprest.txt
# ---------------------------------------------------------------------------

def gen_lvlmaze(plans: list[dict]) -> Table:
    t = Table(EXCEL / "lvlmaze.txt")
    c_name, c_level = t.col("Name"), t.col("Level")
    t.drop_tagged(c_name, cfg.ROW_TAG)
    for p in plans:
        if p['theme'].get('initializer'): continue
        tpl = t.find(c_level, str(p["theme"]["body_template"]))
        row = list(tpl)
        set_cells(row, t, {
            "Name": f"{cfg.ROW_TAG} {p['theme']['key']} T{p['tier']}",
            "Level": str(p["body_id"]),
        })
        # Higher tiers are physically larger, which is most of why they take
        # longer and drop more. A theme may replace the template's base count
        # when the stock maze is too small to put any distance between the
        # entry and the arena stairs.
        base_rooms = p["theme"].get("body_rooms")
        per_tier = p["theme"].get("body_rooms_per_tier", 2)
        for i, col in enumerate(("Rooms", "Rooms(N)", "Rooms(H)")):
            base = base_rooms[i] if base_rooms else int(tpl[t.col(col)] or 0)
            row[t.col(col)] = str(base + (p["tier"] - 1) * per_tier)
        t.append(row)
    return t


def gen_lvlprest(plans: list[dict]) -> Table:
    t = Table(EXCEL / "lvlprest.txt")
    c_name, c_level, c_def = t.col("Name"), t.col("LevelId"), t.col("Def")
    t.drop_tagged(c_name, cfg.ROW_TAG)
    t.exterior_insert_at = None
    for p in plans:
        tpl = t.find(c_level, str(p["theme"]["arena_template"]))
        row = list(tpl)
        set_cells(row, t, {
            "Name": f"{cfg.ROW_TAG} {p['theme']['key']} T{p['tier']} boss",
            "LevelId": str(p["boss_id"]),
            "Def": str(p["prest_def"]),
        })
        if p["segment"] == 1 and t.exterior_insert_at is None:
            t.exterior_insert_at = t.insert_at
            t.insert_at = None
        t.append(row)
    return t


# ---------------------------------------------------------------------------
# monlvl.txt - the tier scaling block
# ---------------------------------------------------------------------------

SCALED_COLS = ("HP", "HP(N)", "HP(H)", "L-HP", "L-HP(N)", "L-HP(H)",
               "DM", "DM(N)", "DM(H)", "L-DM", "L-DM(N)", "L-DM(H)")
XP_COLS = ("XP", "XP(N)", "XP(H)", "L-XP", "L-XP(N)", "L-XP(H)")


def gen_monlvl() -> Table:
    t = Table(EXCEL / "monlvl.txt")
    c_level = t.col("Level")
    first = cfg.FIRST_MONLVL_ROW
    last = first + len(cfg.TIERS) - 1
    t.rows = [r for r in t.rows
              if not (r[c_level].isdigit() and first <= int(r[c_level]) <= last)]

    base = t.find(c_level, str(cfg.MONLVL_BASE_ROW))
    for i, spec in enumerate(cfg.TIERS):
        row = list(base)
        row[c_level] = str(first + i)
        for col in SCALED_COLS:
            idx = t.col(col)
            value = base[idx]
            if value.strip():
                row[idx] = str(int(round(int(value) * spec["scale"])))
        if not cfg.MONLVL_FLAT_XP:
            for col in XP_COLS:
                idx = t.col(col)
                if base[idx].strip():
                    row[idx] = str(int(round(int(base[idx]) * spec["scale"])))
        t.append(row)
    return t


# ---------------------------------------------------------------------------
# itemtypes.txt / misc.txt
# ---------------------------------------------------------------------------

MAP_ITEM_TYPE = "mapi"
MAP_CURRENCY_TYPE = "mcur"
MAP_RELIC_TYPE = "mrel"
MAP_UI_CATEGORY = "maps"


def gen_uicategories() -> Table:
    """Give maps their own filter category rather than hiding under Charms.

    D2RLoader's item spawner groups by itemtypes.txt ItemType, and the game's
    own inventory filters group by this table. Both need to be right for maps
    to show up where a player expects them.
    """
    t = Table(EXCEL / "itemuicategories.txt")
    c_name = t.col("Name")
    t.rows = [r for r in t.rows if r[c_name] != MAP_UI_CATEGORY]
    row = t.blank_row()
    set_cells(row, t, {
        "Name": MAP_UI_CATEGORY,
        "isEquipment": "0",
        "ParentCategory": "misc",
        "QualityFilter": "0",
        "NumColumns": "3",
    })
    t.append(row)
    return t


def gen_itemtypes() -> Table:
    t = Table(EXCEL / "itemtypes.txt")
    c_code = t.col("Code")
    # Tagged by Code, not by ItemType: ItemType is the display name the item
    # spawner shows as its category heading, so it has to stay clean.
    owned = {MAP_ITEM_TYPE, MAP_CURRENCY_TYPE, MAP_RELIC_TYPE}
    t.rows = [r for r in t.rows if r[c_code] not in owned]

    tpl = t.find(c_code, "char")           # charm: 1x1 capable, misc-equivalent
    for code, name in ((MAP_ITEM_TYPE, "Map"), (MAP_CURRENCY_TYPE, "Map Currency"), (MAP_RELIC_TYPE, "Map Relic")):
        row = list(tpl)
        set_cells(row, t, {
            "ItemType": name,
            "Code": code,
            "Equiv1": MAP_CURRENCY_TYPE if code == MAP_RELIC_TYPE else "misc",
            # Match rare-capable misc items (rings/amulets): magic minimum,
            # rare allowed, with no normal-only override.
            "Magic": "1" if code == MAP_ITEM_TYPE else "0",
            "Rare": "1" if code == MAP_ITEM_TYPE else "0",
            "Normal": "0" if code == MAP_ITEM_TYPE else "1",
            "Beltable": "0",
            "StaffMods": "",
            "Class": "",
            "UICategory": MAP_UI_CATEGORY,
            # Each map and relic code selects a single asset in the HD lookup.
            "VarInvGfx": "0" if code in (MAP_ITEM_TYPE, MAP_RELIC_TYPE) else tpl[t.col("VarInvGfx")],
        })
        if code in (MAP_ITEM_TYPE, MAP_RELIC_TYPE):
            for slot in range(1, 7):
                row[t.col(f"InvGfx{slot}")] = ""
        t.append(row)
    return t


def gen_misc(plans: list[dict]) -> Table:
    t = Table(EXCEL / "misc.txt")
    c_name, c_code = t.col("name"), t.col("code")
    t.drop_tagged(c_name, cfg.ITEM_TAG)
    tpl = t.find(c_code, "cm1")            # small charm: 1x1, no side effects

    existing = {r[c_code] for r in t.rows if r[c_code]}

    def make(code: str, name: str, namestr: str, level: int, itype: str) -> None:
        if code in existing:
            raise SystemExit(f"misc.txt: item code {code!r} is already taken")
        row = list(tpl)
        set_cells(row, t, {
            "name": f"{cfg.ITEM_TAG} {name}",
            "code": code,
            "namestr": namestr,
            "normcode": code,
            "ubercode": code,
            "ultracode": code,
            "level": str(level),
            "ShowLevel": "1",
            # Maps and their currency are cube reagents, not equipment: the
            # recipes have no level gate, so neither should the items.
            "levelreq": "0",
            # rarity must be non-zero or the item is invisible to the
            # generation path D2RLoader's spawner uses. spawnable=0 below
            # is what actually keeps maps out of random drops.
            "rarity": "1",
            "spawnable": "0",       # only placed deliberately, via TC or cube
            "cost": "5000",
            "gamble cost": "0",
            "type": itype,
            "type2": "",
            "invwidth": "1",
            "invheight": "1",
            "useable": "0",
            "stackable": "0",
            "unique": "0",
            "auto prefix": "",    # do not inherit the small charm's automagic
            # Match every other misc row rather than blanking these. TMogType
            # is a code field and "xxx" is its no-op sentinel; an empty string
            # is not the same thing and is a candidate for the row being
            # rejected at load.
            "Transmogrify": "0",
            "TMogType": "xxx",
        })
        t.append(row)
        existing.add(code)

    for p in plans:
        if p["segment"] == 0:
            make(p["item_code"],
                 f"{p['theme']['name']} T{p['tier']}",
                 p["item_code"],
                 cfg.MAP_ITEM_LEVEL[p["tier"]],
                 MAP_ITEM_TYPE)
    for cur in cfg.CURRENCY:
        make(cur["code"], cur["name"], cur["code"], cur["level"], MAP_CURRENCY_TYPE)
        # Usage tooltip under the name, the same way the crafting orbs do it,
        # and AdvancedStashStackable so the Maps tab can host 1x1 Materials-style
        # stacking slots respecting the loader's materials storage limit.
        desc = cfg.currency_desc_key(cur["code"])
        set_cells(t.last, t, {
            "spelldesc": "2",
            "spelldescstr": desc,
            "spelldescstr2": desc,
            "AdvancedStashStackable": "1",
        })
    for p in plans:
        v2 = cfg.expansion_code(p["item_code"])
        make(v2,
             f"{p['theme']['name']} T{p['tier']} V2", v2,
             cfg.MAP_ITEM_LEVEL[p["tier"]], MAP_ITEM_TYPE)
    for rel in cfg.RELICS:
        make(rel["code"], rel["name"], rel["code"], rel["level"], MAP_RELIC_TYPE)
        set_cells(t.last, t, {
            "spelldesc": "2",
            "spelldescstr": cfg.RELIC_DESC_KEY,
            "spelldescstr2": cfg.RELIC_DESC_KEY,
            "AdvancedStashStackable": "1",
        })
    return t


# ---------------------------------------------------------------------------
# magicprefix.txt / magicsuffix.txt
#
# spawnable=0 throughout. D2R never rolls these on its own, so an offline
# game never produces a map that promises an effect it cannot deliver. The
# plugin creates affixed maps explicitly and reads them back by affix id.
# ---------------------------------------------------------------------------

def gen_affixes(kind: str, affixes: list[dict]) -> Table:
    fname = "magicprefix.txt" if kind == "prefix" else "magicsuffix.txt"
    t = Table(EXCEL / fname)
    c_name = t.col("name")
    # Items save affix ids by row; drop_tagged keeps the block where it sits.
    t.drop_tagged(c_name, cfg.AFFIX_TAG)

    for a in affixes:
        row = t.blank_row()
        set_cells(row, t, {
            "name": f"{cfg.AFFIX_TAG}_{a['key']}",
            "version": "100",
            "spawnable": "0",
            "rare": "0",
            "level": str(min(cfg.MAP_ITEM_LEVEL[x] for x in a["tiers"])),
            "maxlevel": "",
            "levelreq": "0",
            "frequency": "0",
            "group": "",
            "itype1": MAP_ITEM_TYPE,
            "multiply": "0",
            "add": "0",
        })
        for slot, prop in enumerate(a.get("props", [])[:3], start=1):
            code, param, lo, hi = prop
            set_cells(row, t, {
                f"mod{slot}code": code,
                f"mod{slot}param": str(param),
                f"mod{slot}min": str(lo),
                f"mod{slot}max": str(hi),
            })
        t.append(row)
    # Native rare generation needs an eligible affix pool. These map-only
    # quality labels deliberately grant no item stats: combat rolls belong to
    # the plugin's item-seed roll, not to carried-item properties.
    row = t.blank_row()
    set_cells(row, t, {
        "name": f"{cfg.AFFIX_TAG}_quality_{kind}", "version": "100",
        "spawnable": "1", "rare": "1", "level": "1", "levelreq": "0",
        "frequency": "1", "group": "2000" if kind == "prefix" else "2001",
        "itype1": MAP_ITEM_TYPE, "multiply": "0", "add": "0",
    })
    t.append(row)
    return t


# ---------------------------------------------------------------------------
# cubemain.txt
#
# Five recipe families, all plain TXT so they work with no plugin:
#   activate  map                     -> Red Portal to that theme+tier
#   upgrade   map + Horadric Sextant  -> the same theme one tier higher
#   reroll    map + Vizjerei Prism    -> the same map and quality, modifiers rerolled
#   infuse    magic map + Orb of Infusion -> the same map as a rare
#   corrupt   T5 map + Horadric Astrolabe -> T6
# ---------------------------------------------------------------------------

MAP_QUALITIES = ("mag", "rar")


def gen_cubemain(plans: list[dict]) -> Table:
    t = Table(EXCEL / "cubemain.txt")
    c_desc = t.col("description")
    t.drop_tagged(c_desc, cfg.CUBE_TAG)

    c_in = [t.col(f"input {n}") for n in range(1, 8)]
    c_out = t.col("output")

    by_theme_tier = {(p["theme"]["key"], p["tier"]): p for p in plans}

    def recipe(desc: str, inputs: list[str], output: str,
               numinputs: int) -> list[str]:
        row = t.blank_row()
        set_cells(row, t, {
            "description": f"{cfg.CUBE_TAG} {desc}",
            "enabled": "1",
            "version": "100",
            "numinputs": str(numinputs),
            "min diff": "2",
        })
        for i, spec in enumerate(inputs):
            row[c_in[i]] = spec
        row[c_out] = output
        # Trailing "*eol" style column in this file is a literal 0.
        row[-1] = "0"
        return row

    for p in plans:
        t.append(recipe(
            f"activate {p['theme']['key']} T{p['tier']}",
            [p["item_code"]],
            f'"Red Portal,lvl={p["body_id"]},qty=1"',
            1,
        ))

    # A bare output code makes the cube roll a fresh quality, so a rare map
    # could upgrade into a magic one. One row per map quality (itemtypes
    # allow only magic and rare) keeps it.
    def keep_quality(desc: str, code: str, material: str, output: str) -> None:
        for quality in MAP_QUALITIES:
            t.append(recipe(f"{desc} {quality}", [f'"{code},{quality}"', material],
                            f'"{output},{quality}"', 2))

    for p in plans:
        higher = by_theme_tier.get((p["theme"]["key"], p["tier"] + 1))
        if higher is None or p["tier"] >= cfg.MAX_DROP_TIER:
            continue          # corrupted tier is corruption-only, never an upgrade
        keep_quality(f"upgrade {p['theme']['key']} T{p['tier']}", p["item_code"], "mor",
                     cfg.expansion_code(higher["item_code"]))

    for p in plans:
        keep_quality(f"reroll {p['theme']['key']} T{p['tier']}", p["item_code"], "mrl",
                     cfg.expansion_code(p["item_code"]))

    # Magic -> rare only; the rare rolls fresh modifiers like a reroll does.
    for p in plans:
        t.append(recipe(f"infuse {p['theme']['key']} T{p['tier']}",
                        [f'"{p["item_code"]},mag"', "ooi"],
                        f'"{cfg.expansion_code(p["item_code"])},rar"', 2))

    for p in plans:
        if p["tier"] != cfg.MAX_DROP_TIER:
            continue
        corrupted = by_theme_tier[(p["theme"]["key"], cfg.CORRUPTED_TIER)]
        keep_quality(f"corrupt {p['theme']['key']}", p["item_code"], "mws",
                     cfg.expansion_code(corrupted["item_code"]))

    # Alias recipes point at the same levels; item codes carry only roll schema.
    # Tiers 7-11 are V2-only (item_code == expansion_code), so only T1-T6 alias.
    originals = list(t.rows)
    aliases = {p["item_code"]: cfg.expansion_code(p["item_code"]) for p in plans
               if p["item_code"] != cfg.expansion_code(p["item_code"])}
    for original in originals:
        quoted = original[c_in[0]].startswith('"')
        code, *quality = original[c_in[0]].strip('"').split(",", 1)
        if not original[c_desc].startswith(cfg.CUBE_TAG + " ") or code not in aliases:
            continue
        row = list(original)
        row[c_desc] += " V2"
        row[c_in[0]] = ",".join([aliases[code], *quality])
        if quoted:
            row[c_in[0]] = f'"{row[c_in[0]]}"'
        t.append(row)

    if getattr(cfg, "TEST_RECIPES", False):
        first = cfg.THEMES[0]["key"]
        for spec in cfg.TIERS:
            tier = spec["tier"]
            target = by_theme_tier[(first, tier)]
            scrolls = "tsc" if tier == 1 else f"tsc,qty={tier}"
            t.append(recipe(
                f"test tier{tier}",
                [scrolls, "isc"],
                target["item_code"],
                tier + 1,
            ))

        # Rotate through themes at a fixed tier, so testing is not stuck on
        # whichever theme the scroll count happens to hand out.
        for index, theme in enumerate(cfg.THEMES):
            nxt = cfg.THEMES[(index + 1) % len(cfg.THEMES)]
            for spec in cfg.TIERS:
                tier = spec["tier"]
                source = by_theme_tier[(theme["key"], tier)]
                dest = by_theme_tier[(nxt["key"], tier)]
                t.append(recipe(
                    f"test cycle {theme['key']} T{tier}",
                    [source["item_code"], "tsc"],
                    dest["item_code"],
                    2,
                ))
    return t


# ---------------------------------------------------------------------------
# Localisation
# ---------------------------------------------------------------------------

# These files do not all end the same way: levels.json carries a trailing
# blank line and item-names.json does not. Remember each file's tail so a
# 30-entry addition stays a 30-entry diff instead of reformatting 100k lines.
_STRING_TAILS: dict[str, str] = {}


def load_strings(name: str) -> list[dict]:
    target = studio_target(STRINGS / name)
    if target is not None:
        return studio().read_strings(target)
    raw = (STRINGS / name).read_bytes().decode("utf-8-sig")
    _STRING_TAILS[name] = raw[raw.rindex("]") + 1:]
    return json.loads(raw)


def save_strings(name: str, data: list[dict]) -> None:
    target = studio_target(STRINGS / name)
    if target is not None:
        studio().write_strings(target, data)
    else:
        (STRINGS / name).write_bytes(string_bytes(name, data))


def strings_current(name: str, data: list[dict]) -> bool:
    """Whether the catalog already holds `data` (for --check)."""
    target = studio_target(STRINGS / name)
    if target is not None:
        return studio().read_strings(target) == data
    path = STRINGS / name
    return path.exists() and path.read_bytes() == string_bytes(name, data)


def string_catalogs() -> dict[str, list[dict]]:
    """Every catalog by file name, for id collision checks."""
    project = studio()
    if project is not None:
        return {Path(t).name: project.read_strings(t) for t in project.catalog_targets()}
    return {p.name: json.loads(p.read_text(encoding="utf-8-sig")) for p in STRINGS.glob("*.json")}


def string_bytes(name: str, data: list[dict]) -> bytes:
    # Match the existing files byte for byte: 4-space indent, raw non-ASCII,
    # CRLF throughout, and whatever tail the file already had.
    text = json.dumps(data, indent=4, ensure_ascii=False)
    text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    return (text + _STRING_TAILS.get(name, "\r\n")).encode("utf-8")


LANGS = ["enUS", "zhTW", "deDE", "esES", "frFR", "itIT", "koKR", "plPL",
         "esMX", "jaJP", "ptBR", "ruRU", "zhCN"]


def string_entry(next_id: int, key: str, text: str) -> dict:
    entry = {"id": next_id, "Key": key}
    for lang in LANGS:
        entry[lang] = text
    return entry


def item_string_keys(plans: list[dict]) -> set[str]:
    """The item-names.json keys gen_strings writes: map items, currency, relics and their texts."""
    known = {code for p in plans for code in (p["item_code"], cfg.expansion_code(p["item_code"]))} | {c["code"] for c in cfg.CURRENCY}
    known.update(cfg.currency_desc_key(c["code"]) for c in cfg.CURRENCY)
    known.update(r["code"] for r in cfg.RELICS)
    known.add(cfg.RELIC_DESC_KEY)
    known.update((f"{cfg.AFFIX_TAG}_quality_prefix", f"{cfg.AFFIX_TAG}_quality_suffix"))
    return known


def generated_string(name: str, key: str, item_keys: set[str]) -> bool:
    """Whether gen_strings owns a catalog entry: it drops and rewrites these on every run."""
    if name == "levels.json":
        return key.startswith("RMap")
    if name == "item-names.json":
        return key in item_keys
    if name == "monsters.json":
        return key.startswith(("RMapEvent", "RMapBoss", "RMapTreasure"))
    return False


def generated_string_keys(plans: list[dict]) -> dict[str, set[str]]:
    """Per catalog, the keys of the generator's own entries as the catalogs stand now."""
    item_keys = item_string_keys(plans)
    return {name: {e["Key"] for e in entries if generated_string(name, e.get("Key", ""), item_keys)}
            for name, entries in string_catalogs().items()
            if name in ("levels.json", "item-names.json", "monsters.json")}


def gen_strings(plans: list[dict]) -> dict[str, list[dict]]:
    out = {}

    def _split_owned(entries: list[dict], predicate):
        """Strip owned entries while remembering where the first one sat."""
        insert_at = next((i for i, e in enumerate(entries) if predicate(e)), len(entries))
        kept = [e for e in entries if not predicate(e)]
        head = kept[:insert_at]
        tail = kept[insert_at:]
        taken = {int(e["id"]) for e in kept}
        next_id = max((int(e["id"]) for e in head), default=0) + 1
        return head, tail, taken, next_id

    def _alloc(taken: set[int], next_id: int) -> int:
        while next_id in taken:
            next_id += 1
        taken.add(next_id)
        return next_id

    levels_raw = load_strings("levels.json")
    lvl_head, lvl_tail, lvl_taken, next_id = _split_owned(
        levels_raw, lambda e: generated_string("levels.json", str(e.get("Key", "")), set()))
    lvl_gen = []
    join = chr(10) if cfg.LEVEL_NAME_TWO_LINE else " ("
    tail = "" if cfg.LEVEL_NAME_TWO_LINE else ")"
    for p in plans:
        theme = p["theme"]["name"]
        next_id = _alloc(lvl_taken, next_id)
        lvl_gen.append(string_entry(
            next_id, p["body_key"], f"{theme} Map{join}Tier {p['tier']}{tail}"))
        next_id += 1
        next_id = _alloc(lvl_taken, next_id)
        lvl_gen.append(string_entry(
            next_id, p["boss_key"], f"{theme} Sanctum{join}Tier {p['tier']}{tail}"))
        next_id += 1

    # Shared per theme: the "To ..." text on a warp and the banner shown on
    # entering. Neither needs the tier, so they are not duplicated per tier.
    for theme in cfg.THEMES:
        stem = f"RMap{theme['key'].capitalize()}"
        for key, text in (
            (f"{stem}Warp", f"To the {theme['name']}"),
            (f"{stem}WarpBoss", f"To the {theme['name']} Sanctum"),
            (f"{stem}Entry", f"Entering the {theme['name']}"),
        ):
            next_id = _alloc(lvl_taken, next_id)
            lvl_gen.append(string_entry(next_id, key, text))
            next_id += 1
    out["levels.json"] = lvl_head + lvl_gen + lvl_tail

    items_raw = load_strings("item-names.json")
    known = item_string_keys(plans)
    quality_names = {f"{cfg.AFFIX_TAG}_quality_prefix": "Charted",
                     f"{cfg.AFFIX_TAG}_quality_suffix": "of Exploration"}
    itm_head, itm_tail, itm_taken, next_id = _split_owned(
        items_raw, lambda e: generated_string("item-names.json", e.get("Key", ""), known))
    itm_gen = []
    for p in plans:
        if p["segment"] == 0:
            next_id = _alloc(itm_taken, next_id)
            itm_gen.append(string_entry(
                next_id, p["item_code"],
                f"{p['theme']['name']} Map (Tier {p['tier']})"))
            next_id += 1
    for cur in cfg.CURRENCY:
        next_id = _alloc(itm_taken, next_id)
        itm_gen.append(string_entry(next_id, cur["code"], cur["name"]))
        next_id += 1
    for p in plans:
        next_id = _alloc(itm_taken, next_id)
        itm_gen.append(string_entry(next_id, cfg.expansion_code(p["item_code"]),
                                    f"{p['theme']['name']} Map (Tier {p['tier']})"))
        next_id += 1
    for key, text in quality_names.items():
        next_id = _alloc(itm_taken, next_id)
        itm_gen.append(string_entry(next_id, key, text))
        next_id += 1
    for cur in cfg.CURRENCY:
        # Tooltips stack lines bottom-up, so store them in reverse order.
        next_id = _alloc(itm_taken, next_id)
        itm_gen.append(string_entry(next_id, cfg.currency_desc_key(cur["code"]),
                                    "ÿc4" + "\n".join(reversed(cur["desc"]))))
        next_id += 1
    for rel in cfg.RELICS:
        next_id = _alloc(itm_taken, next_id)
        itm_gen.append(string_entry(next_id, rel["code"], rel["name"]))
        next_id += 1
    next_id = _alloc(itm_taken, next_id)
    itm_gen.append(string_entry(next_id, cfg.RELIC_DESC_KEY,
                                "ÿc4" + "\n".join(reversed(cfg.RELIC_DESC_FALLBACK))))
    next_id += 1
    out["item-names.json"] = itm_head + itm_gen + itm_tail

    import starter_events
    gossip_keys = {key for _, key, _ in starter_events.MERCHANT_GOSSIP}
    mon_raw = load_strings("monsters.json")
    mon_head, mon_tail, mon_taken, next_id = _split_owned(
        mon_raw,
        lambda e: (generated_string("monsters.json", str(e.get("Key", "")), set())
                   or e.get("Key") in gossip_keys))
    mon_gen = []
    for p in plans:
        next_id = _alloc(mon_taken, next_id)
        mon_gen.append(string_entry(next_id, f"RMapBoss{p['item_code']}",
                                    f"{p['theme']['name']} Warden"))
        next_id += 1
    for spec in cfg.TREASURE_MONSTERS:
        next_id = _alloc(mon_taken, next_id)
        mon_gen.append(string_entry(next_id, 'RMapTreasure' + spec['key'], spec['name']))
        next_id += 1
    for key, text in starter_events.NAMES.items():
        next_id = _alloc(mon_taken, next_id)
        mon_gen.append(string_entry(next_id, key, text))
        next_id += 1
    # The Gambler's gossip lines: fixed ids, because his gossip table names them.
    taken = set(mon_taken)
    for name, entries in string_catalogs().items():
        if name != "monsters.json":
            taken.update(e.get("id") for e in entries if isinstance(e, dict))
    for string_id, key, text in starter_events.MERCHANT_GOSSIP:
        if string_id in taken:
            raise SystemExit(f"string id {string_id} for {key} is already used")
        mon_gen.append(string_entry(string_id, key, text))
    out["monsters.json"] = mon_head + mon_gen + mon_tail
    return out


# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Generated C++ header for the plugin
#
# The plugin needs two things it cannot discover on its own:
#   - which level ids are maps, and what theme/tier/baseline each one is
#   - a calibration set of known MonDen/MonUMin/MonUMax values, used to locate
#     those fields inside D2R's compiled Levels row at runtime
# Emitting both from the same source that writes the TXT means the two can
# never drift apart.
# ---------------------------------------------------------------------------

DEFAULT_PLUGIN_HEADER = (
    REPO.parent / "d2rl-plugins" / "plugins" / "maps" / "src" / "map_tables.gen.h")


def gen_plugin_header(plans: list[dict], path: Path, runtime: dict, write=True) -> str:
    levels = Table(EXCEL / "levels.txt")
    c_id = levels.col("Id")
    # All three difficulty variants, so the plugin can locate each one
    # independently instead of assuming they sit contiguously in the row.
    groups = [["MonDen", "MonDen(N)", "MonDen(H)"],
              ["MonUMin", "MonUMin(N)", "MonUMin(H)"],
              ["MonUMax", "MonUMax(N)", "MonUMax(H)"]]
    cols = [[levels.col(n) for n in g] for g in groups]

    # Map levels are excluded on purpose: the plugin rewrites their density
    # and rarity at runtime, so calibrating against them would break on the
    # next table reload once a roll had been applied.
    map_levels = {p["body_id"] for p in plans} | {p["boss_id"] for p in plans}

    calib = []
    for r in levels.rows:
        raw = r[c_id].strip()
        if not raw.isdigit() or int(raw) in map_levels:
            continue
        vals = [[r[c].strip() for c in group] for group in cols]
        if not all(v.isdigit() for group in vals for v in group):
            continue
        calib.append((int(raw), [[int(v) for v in g] for g in vals]))

    theme_index = {t["key"]: i for i, t in enumerate(cfg.THEMES)}

    out = []
    out.append("// Generated by d2r-reimagined-mod/scripts/maps/generate_maps.py")
    out.append("// Do not edit by hand. Re-run the generator instead.")
    out.append("#pragma once")
    out.append("")
    out.append("#include <cstdint>")
    out.append("")
    out.append("namespace RMap {")
    out.append("")
    out.append("struct MapDef {")
    out.append("\tuint16_t bodyLevel;")
    out.append("\tuint16_t bossLevel;")
    out.append("\tuint8_t  theme;")
    out.append("\tuint8_t  tier;")
    out.append("\tuint16_t baseDensity;")
    out.append("\tuint16_t baseUniqueMin;")
    out.append("\tuint16_t baseUniqueMax;")
    out.append("\tchar     itemCode[5];")
    out.append("};")
    out.append("")
    out.append("// One calibration sample per stock level, used to locate the")
    out.append("// density and rarity fields inside the compiled Levels row.")
    out.append("struct LevelSample {")
    out.append("\tuint16_t levelId;")
    out.append("\tuint16_t density[3];    // normal, nightmare, hell")
    out.append("\tuint16_t uniqueMin[3];")
    out.append("\tuint16_t uniqueMax[3];")
    out.append("};")
    out.append("")

    names = ", ".join(f'"{t["name"]}"' for t in cfg.THEMES)
    out.append(f"inline constexpr const char* ThemeNames[] = {{ {names} }};")
    out.append(f"inline constexpr uint32_t ThemeCount = {len(cfg.THEMES)};")
    out.append(f"inline constexpr uint32_t TierCount = {len(cfg.TIERS)};")
    out.append(f"inline constexpr uint16_t FirstMapLevel = {min(p['body_id'] for p in plans)};")
    out.append(f"inline constexpr uint16_t LastMapLevel = {max(p['boss_id'] for p in plans)};")
    out.append(f"inline constexpr uint32_t StrengthDensityPerPoint = "
               f"{cfg.STRENGTH_DENSITY_PER_POINT};")
    out.append(f"inline constexpr uint32_t StrengthRarityPerPoint = "
               f"{cfg.STRENGTH_RARITY_PER_POINT};")
    out.append("")
    out.append("inline constexpr MapDef Maps[] = {")
    for p in plans:
        out.append(
            f'\t{{ {p["body_id"]}, {p["boss_id"]}, '
            f'{theme_index[p["theme"]["key"]]}, {p["tier"]}, '
            f'{p["spec"]["density"]}, {p["spec"]["umin"]}, {p["spec"]["umax"]}, '
            f'"{p["item_code"]}" }},')
    out.append("};")
    out.append(f"inline constexpr uint32_t MapCount = {len(plans)};")
    out.append("")
    out.append("inline constexpr LevelSample LevelSamples[] = {")
    for lid, (den, umin, umax) in calib:
        def trio(values: list[int]) -> str:
            return "{ " + ", ".join(str(v) for v in values) + " }"
        out.append(f"\t{{ {lid}, {trio(den)}, {trio(umin)}, {trio(umax)} }},")
    out.append("};")
    out.append(f"inline constexpr uint32_t LevelSampleCount = {len(calib)};")
    out.append(f"inline constexpr uint32_t MonPropProbe = {runtime['probe_index']};")
    out.append(f"inline constexpr uint32_t MonPropCount = {runtime['prop_count']};")
    out.append(f"inline constexpr uint32_t FortuneSkill = {runtime['fortune_skill']};")
    out.append(f"inline constexpr uint32_t MagicFindPerTier = {cfg.MAP_MF_PER_TIER};")
    out.append(f"inline constexpr uint32_t MagicFindPerStrength = {cfg.MAP_MF_PER_STRENGTH};")
    out.append("inline constexpr uint32_t MapMonProps[] = { " +
               ", ".join(map(str, runtime["prop_indices"])) + " };")
    out.append("// Warden rows: slot 1 is the same MF aura, slots 4-6 hold the Warden's procs.")
    out.append("inline constexpr uint32_t WardenMonProps[] = { " +
               ", ".join(map(str, runtime["warden_prop_indices"])) + " };")
    out.append("inline constexpr uint32_t AffixSkills[] = { " + ", ".join(
        str(runtime["skills"].get(a["key"], 0)) for a in cfg.all_affixes()) + " };")
    out.append("inline constexpr uint8_t AffixFamilies[] = { " +
               ", ".join(map(str, cfg.AFFIX_FAMILIES + [a["family"] for a in cfg.EXPANSION_AFFIXES])) + " };")
    expansion.header(out, plans, runtime)
    import treasure
    treasure.header(out, runtime)
    import starter_events
    starter_events.header(out, runtime)
    import exterior
    exterior.header(out, runtime)
    out.append('inline constexpr uint32_t MapBaseAutomapLayers[][2] = { ' + ', '.join(
        '{' + ','.join(map(str, layers)) + '}' for layers in runtime['automap_layers']) + ' };')
    out.append('inline constexpr uint16_t WardenMonsterIds[] = { ' + ', '.join(map(str, runtime['warden_ids'])) + ' };')
    out.append('inline constexpr uint16_t WardenSuperUniqueIds[] = { ' + ', '.join(map(str, runtime['warden_super_ids'])) + ' };')
    out.append('// Act 5 tile rectangles {x, y, w, h} of each map body and arena (OffsetX/Y, largest Size).')
    out.append('struct WorldRect { int32_t x, y, w, h; };')
    out.append('inline constexpr WorldRect MapWorldRects[][2] = { ' + ', '.join(
        '{' + ', '.join('{%d,%d,%d,%d}' % tuple(r) for r in pair) + '}' for pair in runtime['world_rects']) + ' };')
    import warden_encounters
    warden_encounters.header(out, plans, runtime)
    out.append('')
    out.append('// Map Juicing Relics (Cube-as-Map-Device).')
    out.append(f'inline constexpr uint32_t RelicCount = {len(cfg.RELICS)};')
    out.append(f'inline constexpr uint32_t RelicHoarderDrops = {cfg.RELIC_HOARDER_DROPS};')
    out.append('inline constexpr const char* RelicCodes[] = { ' + ', '.join(f'"{r["code"]}"' for r in cfg.RELICS) + ' };')
    out.append('inline constexpr const char* RelicNames[] = { ' + ', '.join(f'"{r["name"]}"' for r in cfg.RELICS) + ' };')
    out.append('inline constexpr uint8_t RelicMinTiers[] = { ' + ', '.join(str(r["min_tier"]) for r in cfg.RELICS) + ' };')
    out.append('inline constexpr uint32_t RelicDropWeights[] = { ' + ', '.join(str(r["drop_weight"]) for r in cfg.RELICS) + ' };')
    out.append('inline constexpr uint32_t RelicRerollWeights[] = { ' + ', '.join(str(r["reroll_weight"]) for r in cfg.RELICS) + ' };')
    out.append('inline constexpr uint32_t RelicWardenDropChance[] = { ' + ', '.join(
        str(cfg.RELIC_WARDEN_DROP_CHANCE[t["tier"]]) for t in cfg.TIERS) + ' };')
    out.append('inline constexpr uint32_t RelicMaxSlotsByTier[] = { ' + ', '.join(
        str(cfg.RELIC_SLOTS_BY_TIER[t["tier"]]) for t in cfg.TIERS) + ' };')
    out.append("")
    out.append("}")
    out.append("")

    text = "\n".join(out)
    if not write:
        return text
    if path.parent.exists():
        path.write_text(text, encoding="utf-8")
        return f"wrote {path} ({len(calib)} calibration samples)"
    return f"SKIPPED {path} (directory does not exist yet)"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="validate and report without writing files")
    ap.add_argument("--plugin-header", type=Path, default=DEFAULT_PLUGIN_HEADER,
                    help="where to emit the generated C++ table for the plugin")
    args = ap.parse_args()

    plans = plan()
    seg0 = [p for p in plans if p["segment"] == 0]
    seg1 = [p for p in plans if p["segment"] == 1]
    tiers0 = cfg.TIERS[:cfg.LEGACY_MAX_TIER]
    tiers1 = cfg.TIERS[cfg.LEGACY_MAX_TIER:]
    tables = [
        gen_levels(plans),
        gen_lvlmaze(plans),
        gen_lvlprest(plans),
        gen_monlvl(),
        gen_uicategories(),
        gen_itemtypes(),
        gen_misc(plans),
        gen_affixes("prefix", cfg.AFFIX_PREFIXES),
        gen_affixes("suffix", cfg.AFFIX_SUFFIXES),
        gen_cubemain(plans),
    ]
    # Segment 0 (T1-T6) fills the original generated blocks in place so
    # Azmodan, Cydaea and Season 2 rows immediately after them keep their
    # exact positional indices.
    combat, runtime = endgame.generate(sys.modules[__name__], seg0, tables[0])
    rooms, assets = boss_rooms.generate(sys.modules[__name__], seg0, tables[0], tables[2], combat[-1])
    obj_presets = boss_rooms.ObjectPresets(sys.modules[__name__], rooms[3])
    import treasure
    treasure.generate(sys.modules[__name__], combat[-1], combat[2], rooms[1], runtime, tiers=tiers0)
    import starter_events
    event_objects = starter_events.generate(
        sys.modules[__name__], seg0, combat[-1], combat[2], rooms[1], rooms[2], runtime,
        tiers=tiers0, init_objects=True)
    import normal_shamans
    normal_shamans.generate(sys.modules[__name__], combat[-1], tables[0], runtime)

    # Segment 1 (T7-T11) appends after Azmodan/Cydaea/Season 2 rows in every
    # positionally-indexed table.
    if seg1:
        for table in (combat[2], combat[-1], rooms[0], rooms[1], rooms[2]):
            table.insert_at = None
        endgame.generate_extra_segment(sys.modules[__name__], seg1, tables[0], combat, runtime)
        boss_rooms.generate_segment(
            sys.modules[__name__], seg1, tables[0], tables[2], combat[-1],
            rooms[0], rooms[1], rooms[2], obj_presets, assets)
        treasure.generate(sys.modules[__name__], combat[-1], combat[2], rooms[1], runtime, tiers=tiers1)
        starter_events.generate(
            sys.modules[__name__], seg1, combat[-1], combat[2], rooms[1], rooms[2], runtime,
            tiers=tiers1, init_objects=False)
        starter_events.generate_hoarders(
            sys.modules[__name__], combat[-1], combat[2], rooms[1], runtime)

    import exterior
    assets.update(exterior.generate(sys.modules[__name__], plans, tables[2], runtime, tables[0], obj_presets))
    tables.append(event_objects)
    tables.extend(runtime.get('extra_tables', []))
    levels=tables[0]
    runtime['automap_layers']=[[int(levels.find(levels.col('Id'), str(p[key]))[levels.col('Layer')])
                              for key in ('body_id','boss_id')] for p in plans]
    native_monsters = monster_indices(combat[-1])
    runtime['warden_ids'] = [native_monsters[f"rmap_{p['item_code']}_boss"] for p in plans]
    import warden_kits
    kit_missiles, hd_missiles = warden_kits.generate(sys.modules[__name__], plans, combat, runtime)
    assets.update([hd_missiles])
    import presentation
    assets.update(presentation.generate(sys.modules[__name__], plans, combat[-1], runtime))
    check_world_layout(levels, plans)  # again, after the arena and exterior sizes are final
    check_ascending(levels, "Id")
    check_ascending(tables[2], "Def")
    # A map reset clears the game's once-per-game superunique bit for the
    # map's Warden and purges stored units inside the map's rectangles.
    super_names = [r[rooms[2].col('Superunique')] for r in starter_events.native_rows(rooms[2])]
    runtime['warden_super_ids'] = [super_names.index(f"rmap_{p['item_code']}_warden") for p in plans]
    rects = {r[0]: r[1:] for r in level_rects(levels, "4")}
    runtime['world_rects'] = [[rects[str(p[key])] for key in ('body_id', 'boss_id')] for p in plans]
    tables.extend(combat)
    tables.extend(rooms)
    tables.append(kit_missiles)
    import warden_encounters
    tables.append(warden_encounters.sequences(sys.modules[__name__], rooms[1], plans))
    # The two banks have different existing treasure classes. Generate against
    # each independently rather than copying RotW loot over the base bank.
    for path in (EXCEL / "treasureclassex.txt", EXCEL / "base" / "treasureclassex.txt"):
        tables.append(endgame.treasure_classes(sys.modules[__name__], plans, path, runtime))
    strings = gen_strings(plans)

    last = plans[-1]
    print(f"themes      {len(cfg.THEMES)}")
    print(f"tiers       {len(cfg.TIERS)}")
    print(f"maps        {len(plans)}")
    print(f"level ids   {cfg.FIRST_LEVEL_ID}-{last['boss_id']}")
    print(f"prest defs  {cfg.FIRST_PREST_DEF}-{last['prest_def']}")
    print(f"monlvl rows {cfg.FIRST_MONLVL_ROW}-"
          f"{cfg.FIRST_MONLVL_ROW + len(cfg.TIERS) - 1}")
    if last["boss_id"] > 254:
        print("WARNING: level ids pass 254; D2R level id headroom is unverified")

    if args.check:
        expected = {t.path: t.to_bytes() for t in tables}
        expected.update({EXCEL / "base" / t.path.name: t.to_bytes() for t in tables
                         if t.path.parent == EXCEL and t.path.name != "treasureclassex.txt"})
        expected.update(assets)

        def current(p: Path) -> bytes | None:
            if studio_target(p) is not None:
                return native_bytes(p)
            return p.read_bytes() if p.exists() else None

        stale = [str(p) for p, data in expected.items() if current(p) != data]
        stale += [str(STRINGS / n) for n, d in strings.items() if not strings_current(n, d)]
        if studio() is not None:
            import soft_mod
            from studio_tables import dumps
            stale += [str(p) for p in soft_mod.write(studio(), REPO, dumps, generated_string_keys(plans), check=True)]
        header = gen_plugin_header(plans, args.plugin_header, runtime, write=False)
        if not args.plugin_header.exists() or args.plugin_header.read_text(encoding="utf-8") != header:
            stale.append(str(args.plugin_header))
        if stale:
            print("Stale generated outputs:\n" + "\n".join(stale))
            return 1
        print("\n--check: all generated tables, banks, strings, rooms and plugin header match; no files written")
        return 0

    for t in tables:
        t.save()
        if t.path.parent == EXCEL and t.path.name != "treasureclassex.txt":
            t.save(EXCEL / "base" / t.path.name)
        print(f"wrote {t.path.relative_to(REPO)} ({len(t.rows)} rows)")
    for name, data in strings.items():
        save_strings(name, data)
        print(f"wrote {(STRINGS / name).relative_to(REPO)} ({len(data)} entries)")
    if studio() is not None:
        changed = studio().flush()
        print(f"Mod Studio: {len(changed)} source file(s) changed"
              + "".join(f"\n  {p.relative_to(REPO)}" for p in changed))
        # Rules name rows by sourceId, so they follow the tables just written.
        import soft_mod
        from studio_tables import dumps
        rules = soft_mod.write(studio(), REPO, dumps, generated_string_keys(plans))
        print(f"soft-mod build (rules and empty maps strings): {len(rules)} file(s) changed")
    for path, data in assets.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print(gen_plugin_header(plans, args.plugin_header, runtime))

    print("\nGenerated tables mirrored to base; treasure classes generated independently for both banks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
