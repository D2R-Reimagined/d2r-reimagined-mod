#!/usr/bin/env python3
"""Generate the Reimagined mapping system rows into the mod's excel tables (Option B).

Option B uses 10 reusable theme level pairs (166-185) + 100 disabled reserved
stubs (186-285) so Azmodan (286), Cydaea (287), and Season 2 arenas (288-291)
never shift IDs. Runtime tier/affix/drop/aura scaling is driven by d2rl-maps
using Reimagined Loader ServerGame V16/V17 services.

    python scripts/maps/generate_maps.py            # write
    python scripts/maps/generate_maps.py --check    # validate only, no writes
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
import mobs

REPO = Path(__file__).resolve().parents[2]
EXCEL = REPO / "data" / "global" / "excel"
STRINGS = REPO / "data" / "local" / "lng" / "strings"

sys.path.insert(0, str(REPO / "scripts" / "studio"))
from studio_tables import StudioProject  # noqa: E402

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

# Rows of the custom map monsters (scripts/maps/mobs): one block at the end of each table.
MOB_TAGS = ("rmob_", "seq_rmob_")


class Table:
    # Set while build() runs. Row counts and "last row" ids go into the plugin
    # header, so a run must not see the mob block the previous run appended.
    generating = False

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
        self.insert_at: int | None = None
        for i, r in enumerate(self.rows, start=2):
            if len(r) != self.width:
                raise SystemExit(
                    f"{path.name}: line {i} has {len(r)} cells, header has {self.width}")
        self.mob_count = 0
        self.mob_next: list[str] | None = None
        if Table.generating:
            self._strip_mobs()

    def _strip_mobs(self) -> None:
        """Drop the mob block and remember the row that follows it."""
        block = [i for i, r in enumerate(self.rows) if r[0].startswith(MOB_TAGS)]
        if block:
            self.mob_count = len(block)
            self.mob_next = next(iter(self.rows[block[-1] + 1:]), None)
            self.rows = [r for r in self.rows if not r[0].startswith(MOB_TAGS)]

    def mob_tail(self) -> None:
        """Append from here on where the mob block belongs: at the end of the
        table, or where it was if rows have been added after it by hand."""
        self.insert_at = None
        if self.mob_next is not None:
            self.insert_at = next(i for i, r in enumerate(self.rows) if r is self.mob_next)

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
# Layout planning (Option B: 10 theme level pairs + 110 map item codes).
# ---------------------------------------------------------------------------

def theme_plans() -> list[dict]:
    """The 10 reusable theme level pairs (levels 166..185, lvlprest 1105..1114)."""
    out = []
    base_spec = cfg.TIERS[0]
    for idx, theme in enumerate(cfg.THEMES):
        stem = f"RMap{theme['key'].capitalize()}"
        out.append({
            "theme_index": idx,
            "theme": theme,
            "tier": 1,
            "spec": base_spec,
            "body_id": cfg.FIRST_LEVEL_ID + idx * 2,
            "boss_id": cfg.FIRST_LEVEL_ID + idx * 2 + 1,
            "prest_def": cfg.FIRST_PREST_DEF + idx,
            "body_key": stem,
            "boss_key": f"{stem}Boss",
            # Preserves the 10 kept Maps/m<letter>1_boss.{ds1,json} filenames.
            "item_code": cfg.map_item_code(theme["key"], 1),
        })
    return out


def item_plans() -> list[dict]:
    """All 110 (theme x tier) map item definitions, mapped onto the 10 theme levels."""
    out = []
    for idx, theme in enumerate(cfg.THEMES):
        body_id = cfg.FIRST_LEVEL_ID + idx * 2
        boss_id = body_id + 1
        for spec in cfg.TIERS:
            tier = spec["tier"]
            code = cfg.map_item_code(theme["key"], tier)
            out.append({
                "theme_index": idx,
                "theme": theme,
                "tier": tier,
                "spec": spec,
                "segment": 0 if tier <= cfg.LEGACY_MAX_TIER else 1,
                "body_id": body_id,
                "boss_id": boss_id,
                "item_code": code,
                "expansion_code": cfg.expansion_code(code),
            })
    return out


def plan() -> list[dict]:
    """Alias for item_plans() (110 item definitions across 10 themes x 11 tiers)."""
    return item_plans()


# ---------------------------------------------------------------------------
# levels.txt
# ---------------------------------------------------------------------------

def gen_levels(themes: list[dict]) -> Table:
    t = Table(EXCEL / "levels.txt")
    c_name, c_id = t.col("Name"), t.col("Id")
    t.drop_tagged(c_name, cfg.ROW_TAG)

    vis = [t.col(f"Vis{i}") for i in range(8)]
    warp = [t.col(f"Warp{i}") for i in range(8)]
    null_row = list(t.find(c_id, "0"))

    for tp in themes:
        theme = tp["theme"]
        body_tpl = t.find(c_id, str(theme["body_template"]))
        boss_tpl = t.find(c_id, str(theme["arena_template"]))
        exterior = theme.get("exterior", False)
        if body_tpl[t.col("DrlgType")] not in (("1", "3") if exterior else ("1",)) or boss_tpl[t.col("DrlgType")] != "2":
            raise SystemExit(
                f"theme {theme['key']}: body_template must be a maze (DrlgType 1) "
                f"and arena_template a preset level (DrlgType 2)")

        c_type, c_drlg = t.col("LevelType"), t.col("DrlgType")
        siblings = [r for r in t.rows
                    if r[c_type] == body_tpl[c_type] and r[c_drlg] == "1"
                    and not r[c_name].startswith(cfg.ROW_TAG)]
        exclusive_exits = bool(theme.get("exclusive_exits", False))
        exit_slots = [slot for slot, _ in theme["body_exits"]]
        if not theme["body_exits"] or (len(theme["body_exits"]) != 1 and not exclusive_exits):
            raise SystemExit(
                f"theme {theme['key']}: body_exits must be exactly one warp "
                f"(or set exclusive_exits=True for mutually exclusive orientation slots); "
                f"the arena has one return, so another way in crashes the client")
        if len(exit_slots) != len(set(exit_slots)):
            raise SystemExit(
                f"theme {theme['key']}: duplicate Vis slot in body_exits")
        body_entry = theme.get("body_entry")
        if body_entry is None:
            if theme.get("body_position") != 1 or not theme.get("entry_landing_tile"):
                raise SystemExit(
                    f"theme {theme['key']}: body_entry=None requires body_position=1 and entry_landing_tile")
            entries = theme.get("body_entries", [])
            if entries:
                raise SystemExit(
                    f"theme {theme['key']}: body_entries must be empty when body_entry is None")
            entry_slots = []
        else:
            entry_slot, entry_warp = body_entry
            entries = theme.get("body_entries", [(entry_slot, entry_warp)])
            entry_slots = [slot for slot, _ in entries]
            if (entry_slot, entry_warp) not in entries or len(entry_slots) != len(set(entry_slots)):
                raise SystemExit(
                    f"theme {theme['key']}: body_entries must contain unique slots including body_entry")
        overlap = set(entry_slots) & set(exit_slots)
        if overlap:
            raise SystemExit(
                f"theme {theme['key']}: body_entry slot(s) {sorted(overlap)} also in "
                f"body_exits; the entry room must be a different warp piece")
        for slot, warp_id in ([] if (exterior or theme.get("custom_maze_rooms")) else [*theme["body_exits"], *entries]):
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
        spec = tp["spec"]
        mlvl = str(cfg.tier_area_level(1))

        for row, is_boss in ((body, False), (boss, True)):
            for i in range(8):
                row[vis[i]] = "0"
                row[warp[i]] = "-1"
            for col in ("MonLvl", "MonLvl(N)", "MonLvl(H)",
                        "MonLvlEx", "MonLvlEx(N)", "MonLvlEx(H)"):
                row[t.col(col)] = mlvl
            den = "0" if is_boss else str(theme.get("body_density", spec["density"]))
            for col in ("MonDen", "MonDen(N)", "MonDen(H)"):
                row[t.col(col)] = den
            umin = "0" if is_boss else str(spec["umin"])
            umax = "0" if is_boss else str(spec["umax"])
            for col in ("MonUMin", "MonUMin(N)", "MonUMin(H)"):
                row[t.col(col)] = umin
            for col in ("MonUMax", "MonUMax(N)", "MonUMax(H)"):
                row[t.col(col)] = umax
            set_cells(row, t, {
                "Act": "4",
                "DrawEdges": "0",
                "Teleport": "1",
                "MonWndr": "0",
                "Waypoint": "255",
                "SaveMonsters": "1",
                "QuestFlag": "",
                "QuestFlagEx": "",
                "Quest": "0",
            })
            if not 0 <= int(row[t.col("Layer")]) < cfg.AUTOMAP_LAYER_COUNT:
                raise ValueError(f"Map template has an unsafe automap Layer: {row[t.col('Layer')]}")

        set_cells(body, t, {
            "Name": f"{cfg.ROW_TAG} {theme['key']}",
            "*StringName": tp["body_key"],
            "Id": str(tp["body_id"]),
            "LevelName": tp["body_key"],
            "LevelWarp": f"RMap{theme['key'].capitalize()}Warp",
            "LevelEntry": f"RMap{theme['key'].capitalize()}Entry",
        })
        for slot, warp_id in theme["body_exits"]:
            body[vis[slot]] = str(tp["boss_id"])
            body[warp[slot]] = str(warp_id)
        for slot, warp_id in entries:
            body[vis[slot]] = str(tp["body_id"])
            body[warp[slot]] = str(warp_id)
        if theme.get("body_position") is not None:
            body[t.col("Position")] = str(theme["body_position"])
        if theme.get("body_level_type"):
            body[c_type] = str(theme["body_level_type"])
        if theme.get("body_level_overrides"):
            set_cells(body, t, theme["body_level_overrides"])
            if not 0 <= int(body[t.col("Layer")]) < cfg.AUTOMAP_LAYER_COUNT:
                raise ValueError(f"Map override has an unsafe automap Layer: {body[t.col('Layer')]}")
        if exterior:
            width, height = theme["body_size"]
            set_cells(body, t, {"Depend": "0", "SubWaypoint": "-1", "SubShrine": "-1"})
            for suffix in ("", "(N)", "(H)"):
                set_cells(body, t, {"SizeX" + suffix: str(width), "SizeY" + suffix: str(height)})

        set_cells(boss, t, {
            "Name": f"{cfg.ROW_TAG} {theme['key']} boss",
            "*StringName": tp["boss_key"],
            "Id": str(tp["boss_id"]),
            "LevelName": tp["boss_key"],
            "LevelWarp": f"RMap{theme['key'].capitalize()}WarpBoss",
            "LevelEntry": f"RMap{theme['key'].capitalize()}Entry",
        })
        boss[vis[ret_slot]] = str(tp["body_id"])
        boss[warp[ret_slot]] = str(ret_warp)
        for row, (x, y) in ((body, world_offset(tp, False)), (boss, world_offset(tp, True))):
            set_cells(row, t, {"OffsetX": str(x), "OffsetY": str(y)})

        t.append(body)
        t.append(boss)

    # 100 disabled reserved stubs (186..285) so Azmodan (286), Cydaea (287),
    # and Season 2 Pinnacle arenas (288..291) never shift IDs.
    for n in range(1, cfg.RESERVED_LEVEL_COUNT + 1):
        rid = cfg.RESERVED_LEVEL_FIRST + n - 1
        stub = list(null_row)
        set_cells(stub, t, {
            "Name": f"{cfg.ROW_TAG} reserved {n}",
            "*StringName": "",
            "Id": str(rid),
            "LevelName": cfg.RESERVED_LEVEL_STRING_KEY,
            "LevelWarp": cfg.RESERVED_LEVEL_STRING_KEY,
            "LevelEntry": cfg.RESERVED_LEVEL_STRING_KEY,
        })
        t.append(stub)

    check_world_layout(t, themes)
    return t


def world_offset(tp: dict, arena: bool) -> tuple[int, int]:
    """Each theme's body and arena cell in Act 5 (Y = 4300..4700)."""
    x0, y0 = cfg.MAP_WORLD_ORIGIN
    count = len(cfg.THEMES)
    index = tp["theme_index"]
    body_rows = -(-count // cfg.MAP_BODY_COLUMNS)
    if not arena:
        return (x0 + index % cfg.MAP_BODY_COLUMNS * cfg.MAP_BODY_CELL,
                y0 + index // cfg.MAP_BODY_COLUMNS * cfg.MAP_BODY_CELL)
    return (x0 + index % cfg.MAP_ARENA_COLUMNS * cfg.MAP_ARENA_CELL,
            y0 + body_rows * cfg.MAP_BODY_CELL + index // cfg.MAP_ARENA_COLUMNS * cfg.MAP_ARENA_CELL)


def level_rects(t: Table, act: str) -> list[tuple[str, int, int, int, int]]:
    """(id, x, y, w, h) of every level of `act` with a fixed position."""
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


def check_world_layout(t: Table, themes: list[dict] | None = None) -> None:
    """No active map level may share coordinates with any other Act 5 level."""
    ours = {str(tp[k]) for tp in (theme_plans() if themes is None else themes) for k in ("body_id", "boss_id")}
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
    """Level Ids and lvlprest Defs follow row order."""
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

def gen_lvlmaze(themes: list[dict]) -> Table:
    t = Table(EXCEL / "lvlmaze.txt")
    c_name, c_level = t.col("Name"), t.col("Level")
    t.drop_tagged(c_name, cfg.ROW_TAG)
    for tp in themes:
        if tp["theme"].get("initializer"):
            continue
        tpl = t.find(c_level, str(tp["theme"]["body_template"]))
        row = list(tpl)
        set_cells(row, t, {
            "Name": f"{cfg.ROW_TAG} {tp['theme']['key']}",
            "Level": str(tp["body_id"]),
        })
        base_rooms = tp["theme"].get("body_rooms")
        per_tier = tp["theme"].get("body_rooms_per_tier", 2)
        for i, col in enumerate(("Rooms", "Rooms(N)", "Rooms(H)")):
            base = base_rooms[i] if base_rooms else int(tpl[t.col(col)] or 0)
            row[t.col(col)] = str(base + cfg.BALANCED_ROOM_TIER_OFFSET * per_tier)
        if tp["theme"].get("body_merge") is not None:
            row[t.col("Merge")] = str(tp["theme"]["body_merge"])
        if tp["theme"].get("body_room_size") is not None:
            sx, sy = tp["theme"]["body_room_size"]
            set_cells(row, t, {"SizeX": str(sx), "SizeY": str(sy)})
        t.append(row)
    return t


def gen_lvlprest(themes: list[dict]) -> Table:
    t = Table(EXCEL / "lvlprest.txt")
    c_name, c_level, c_def = t.col("Name"), t.col("LevelId"), t.col("Def")
    t.drop_tagged(c_name, cfg.ROW_TAG)
    none_row = list(t.find(c_def, "0"))
    for tp in themes:
        tpl = t.find(c_level, str(tp["theme"]["arena_template"]))
        row = list(tpl)
        set_cells(row, t, {
            "Name": f"{cfg.ROW_TAG} {tp['theme']['key']} boss",
            "LevelId": str(tp["boss_id"]),
            "Def": str(tp["prest_def"]),
        })
        t.append(row)
    # 50 disabled reserved preset stubs (1115..1164) so Exterior presets stay at
    # 1165..1310 and Azmodan (1311), Cydaea (1312), S2Arenas (1313..1316) stay frozen.
    for n in range(1, cfg.RESERVED_PREST_COUNT + 1):
        stub = list(none_row)
        set_cells(stub, t, {
            "Name": f"{cfg.ROW_TAG} reserved preset {n}",
            "Def": str(cfg.RESERVED_PREST_FIRST + n - 1),
            "LevelId": "0",
        })
        t.append(stub)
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
    owned = {MAP_ITEM_TYPE, MAP_CURRENCY_TYPE, MAP_RELIC_TYPE}
    t.rows = [r for r in t.rows if r[c_code] not in owned]

    tpl = t.find(c_code, "char")
    for code, name in ((MAP_ITEM_TYPE, "Map"), (MAP_CURRENCY_TYPE, "Map Currency"), (MAP_RELIC_TYPE, "Map Relic")):
        row = list(tpl)
        set_cells(row, t, {
            "ItemType": name,
            "Code": code,
            "Equiv1": MAP_CURRENCY_TYPE if code == MAP_RELIC_TYPE else "misc",
            "Magic": "1" if code == MAP_ITEM_TYPE else "0",
            "Rare": "1" if code == MAP_ITEM_TYPE else "0",
            "Normal": "0" if code == MAP_ITEM_TYPE else "1",
            "Beltable": "0",
            "StaffMods": "",
            "Class": "",
            "UICategory": MAP_UI_CATEGORY,
            "VarInvGfx": "0" if code in (MAP_ITEM_TYPE, MAP_RELIC_TYPE) else tpl[t.col("VarInvGfx")],
        })
        if code in (MAP_ITEM_TYPE, MAP_RELIC_TYPE):
            for slot in range(1, 7):
                row[t.col(f"InvGfx{slot}")] = ""
        t.append(row)
    return t


def gen_misc(items: list[dict]) -> Table:
    t = Table(EXCEL / "misc.txt")
    c_name, c_code = t.col("name"), t.col("code")
    t.drop_tagged(c_name, cfg.ITEM_TAG)
    tpl = t.find(c_code, "cm1")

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
            "levelreq": "0",
            "rarity": "1",
            "spawnable": "0",
            "cost": "5000",
            "gamble cost": "0",
            "type": itype,
            "type2": "",
            "invwidth": "1",
            "invheight": "1",
            "useable": "0",
            "stackable": "0",
            "unique": "0",
            "auto prefix": "",
            "Transmogrify": "0",
            "TMogType": "xxx",
        })
        t.append(row)
        existing.add(code)

    # Preserve exact row emission order (legacy m* -> currency -> x* -> y* -> relics)
    # so existing Studio sourceIds and trailing Season 2 misc rows never move.
    seg0 = [p for p in items if p["segment"] == 0]
    seg1 = [p for p in items if p["segment"] == 1]
    for p in seg0:
        make(p["item_code"],
             f"{p['theme']['name']} T{p['tier']}",
             p["item_code"],
             cfg.MAP_ITEM_LEVEL[p["tier"]],
             MAP_ITEM_TYPE)
    for cur in cfg.CURRENCY:
        make(cur["code"], cur["name"], cur["code"], cur["level"], MAP_CURRENCY_TYPE)
        desc = cfg.currency_desc_key(cur["code"])
        set_cells(t.last, t, {
            "spelldesc": "2",
            "spelldescstr": desc,
            "spelldescstr2": desc,
            "AdvancedStashStackable": "1",
        })
    for p in seg0 + seg1:
        v2 = p["expansion_code"]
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
# ---------------------------------------------------------------------------

def gen_affixes(kind: str, affixes: list[dict]) -> Table:
    fname = "magicprefix.txt" if kind == "prefix" else "magicsuffix.txt"
    t = Table(EXCEL / fname)
    c_name = t.col("name")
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
# cubemain.txt (Option B: upgrade + infuse + corrupt; NO activate or mrl reroll)
#
# Map activation (all 170 codes, bare or Relic-juiced) is owned by d2rl-maps
# via PRE_TRANSMUTE + spawn_red_portal(dest_level = 166 + theme * 2).
# Map rolling (mrl + crafting currencies) is owned by d2rl-maps map_crafting.
# ---------------------------------------------------------------------------

MAP_QUALITIES = ("mag", "rar")


def gen_cubemain(items: list[dict]) -> Table:
    t = Table(EXCEL / "cubemain.txt")
    c_desc = t.col("description")
    t.drop_tagged(c_desc, cfg.CUBE_TAG)

    c_in = [t.col(f"input {n}") for n in range(1, 8)]
    c_out = t.col("output")

    by_theme_tier = {(p["theme"]["key"], p["tier"]): p for p in items}
    ordered = [p for p in items if p["segment"] == 0] + [p for p in items if p["segment"] == 1]

    def recipe(desc: str, inputs: list[str], output: str, numinputs: int) -> list[str]:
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
        row[-1] = "0"
        return row

    def keep_quality(desc: str, code: str, material: str, output: str) -> None:
        for quality in MAP_QUALITIES:
            t.append(recipe(f"{desc} {quality}", [f'"{code},{quality}"', material],
                            f'"{output},{quality}"', 2))

    # Upgrade T1..T9 -> T2..T10 (mor: Horadric Sextant)
    for p in ordered:
        higher = by_theme_tier.get((p["theme"]["key"], p["tier"] + 1))
        if higher is None or p["tier"] >= cfg.MAX_DROP_TIER:
            continue
        keep_quality(f"upgrade {p['theme']['key']} T{p['tier']}", p["item_code"], "mor",
                     higher["expansion_code"])

    # Infuse magic -> rare (ooi: Orb of Infusion)
    for p in ordered:
        t.append(recipe(f"infuse {p['theme']['key']} T{p['tier']}",
                        [f'"{p["item_code"]},mag"', "ooi"],
                        f'"{p["expansion_code"]},rar"', 2))

    # Corrupt T10 -> T11 (mws: Horadric Astrolabe)
    for p in ordered:
        if p["tier"] != cfg.MAX_DROP_TIER:
            continue
        corrupted = by_theme_tier[(p["theme"]["key"], cfg.CORRUPTED_TIER)]
        keep_quality(f"corrupt {p['theme']['key']}", p["item_code"], "mws",
                     corrupted["expansion_code"])

    # V2 x* alias recipes for T1-T6 (T7-T11 are V2-only y* codes).
    originals = list(t.rows)
    aliases = {p["item_code"]: p["expansion_code"] for p in ordered
               if p["item_code"] != p["expansion_code"]}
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

    return t


# ---------------------------------------------------------------------------
# Localisation
# ---------------------------------------------------------------------------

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
    target = studio_target(STRINGS / name)
    if target is not None:
        return studio().read_strings(target) == data
    path = STRINGS / name
    return path.exists() and path.read_bytes() == string_bytes(name, data)


def string_catalogs() -> dict[str, list[dict]]:
    project = studio()
    if project is not None:
        return {Path(t).name: project.read_strings(t) for t in project.catalog_targets()}
    return {p.name: json.loads(p.read_text(encoding="utf-8-sig")) for p in STRINGS.glob("*.json")}


def string_bytes(name: str, data: list[dict]) -> bytes:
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


def item_string_keys(items: list[dict]) -> set[str]:
    known = {code for p in items for code in (p["item_code"], p["expansion_code"])} | {c["code"] for c in cfg.CURRENCY}
    known.update(cfg.currency_desc_key(c["code"]) for c in cfg.CURRENCY)
    known.update(r["code"] for r in cfg.RELICS)
    known.add(cfg.RELIC_DESC_KEY)
    known.update((f"{cfg.AFFIX_TAG}_quality_prefix", f"{cfg.AFFIX_TAG}_quality_suffix"))
    return known


def generated_string(name: str, key: str, item_keys: set[str]) -> bool:
    if name == "levels.json":
        return key.startswith("RMap")
    if name == "item-names.json":
        return key in item_keys
    if name == "monsters.json":
        return key.startswith(("RMapEvent", "RMapBoss", "RMapTreasure", "RMapMob"))
    return False


def generated_string_keys(items: list[dict]) -> dict[str, set[str]]:
    item_keys = item_string_keys(items)
    return {name: {e["Key"] for e in entries if generated_string(name, e.get("Key", ""), item_keys)}
            for name, entries in string_catalogs().items()
            if name in ("levels.json", "item-names.json", "monsters.json")}


def gen_strings(themes: list[dict], items: list[dict]) -> dict[str, list[dict]]:
    out = {}

    def _split_owned(entries: list[dict], predicate):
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

    # Static theme-only level names (no hardcoded "Tier 1").
    levels_raw = load_strings("levels.json")
    lvl_head, lvl_tail, lvl_taken, next_id = _split_owned(
        levels_raw, lambda e: generated_string("levels.json", str(e.get("Key", "")), set()))
    lvl_gen = []
    for tp in themes:
        theme = tp["theme"]["name"]
        next_id = _alloc(lvl_taken, next_id)
        lvl_gen.append(string_entry(next_id, tp["body_key"], f"{theme} Map"))
        next_id += 1
        next_id = _alloc(lvl_taken, next_id)
        lvl_gen.append(string_entry(next_id, tp["boss_key"], f"{theme} Sanctum"))
        next_id += 1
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
    next_id = _alloc(lvl_taken, next_id)
    lvl_gen.append(string_entry(next_id, cfg.RESERVED_LEVEL_STRING_KEY, "Reserved"))
    out["levels.json"] = lvl_head + lvl_gen + lvl_tail

    items_raw = load_strings("item-names.json")
    known = item_string_keys(items)
    quality_names = {f"{cfg.AFFIX_TAG}_quality_prefix": "Charted",
                     f"{cfg.AFFIX_TAG}_quality_suffix": "of Exploration"}
    itm_head, itm_tail, itm_taken, next_id = _split_owned(
        items_raw, lambda e: generated_string("item-names.json", e.get("Key", ""), known))
    itm_gen = []
    seg0 = [p for p in items if p["segment"] == 0]
    seg1 = [p for p in items if p["segment"] == 1]
    for p in seg0:
        next_id = _alloc(itm_taken, next_id)
        itm_gen.append(string_entry(
            next_id, p["item_code"],
            f"{p['theme']['name']} Map (Tier {p['tier']})"))
        next_id += 1
    for cur in cfg.CURRENCY:
        next_id = _alloc(itm_taken, next_id)
        itm_gen.append(string_entry(next_id, cur["code"], cur["name"]))
        next_id += 1
    for p in seg0 + seg1:
        next_id = _alloc(itm_taken, next_id)
        itm_gen.append(string_entry(next_id, p["expansion_code"],
                                    f"{p['theme']['name']} Map (Tier {p['tier']})"))
        next_id += 1
    for key, text in quality_names.items():
        next_id = _alloc(itm_taken, next_id)
        itm_gen.append(string_entry(next_id, key, text))
        next_id += 1
    for cur in cfg.CURRENCY:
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
    out["item-names.json"] = itm_head + itm_gen + itm_tail

    import starter_events
    gossip_keys = {key for _, key, _ in starter_events.MERCHANT_GOSSIP}
    mon_raw = load_strings("monsters.json")
    mon_head, mon_tail, mon_taken, next_id = _split_owned(
        mon_raw,
        lambda e: (generated_string("monsters.json", str(e.get("Key", "")), set())
                   or e.get("Key") in gossip_keys))
    mon_gen = []
    for tp in themes:
        key = tp["theme"]["key"]
        next_id = _alloc(mon_taken, next_id)
        mon_gen.append(string_entry(next_id, f"RMapBoss{key.capitalize()}",
                                    f"{tp['theme']['name']} Warden"))
        next_id += 1
    for spec in cfg.TREASURE_MONSTERS:
        next_id = _alloc(mon_taken, next_id)
        mon_gen.append(string_entry(next_id, "RMapTreasure" + spec["key"], spec["name"]))
        next_id += 1
    for key, text in starter_events.NAMES.items():
        next_id = _alloc(mon_taken, next_id)
        mon_gen.append(string_entry(next_id, key, text))
        next_id += 1
    # After every older generated name, so none of their ids move.
    for creature in mobs.creatures():
        next_id = _alloc(mon_taken, next_id)
        mon_gen.append(string_entry(next_id, creature.name_key, creature.name))
        next_id += 1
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
# Generated C++ header for the plugin (Option B schema)
# ---------------------------------------------------------------------------

DEFAULT_PLUGIN_HEADER = REPO / "outputs" / "map_tables.gen.h"


def gen_plugin_header(themes: list[dict], items: list[dict], path: Path, runtime: dict, write=True) -> str:
    levels = Table(EXCEL / "levels.txt")
    c_id = levels.col("Id")
    groups = [["MonDen", "MonDen(N)", "MonDen(H)"],
              ["MonUMin", "MonUMin(N)", "MonUMin(H)"],
              ["MonUMax", "MonUMax(N)", "MonUMax(H)"]]
    cols = [[levels.col(n) for n in g] for g in groups]

    # Exclude both active map levels (166..185) and reserved stubs (186..285).
    excluded_levels = set(range(cfg.FIRST_LEVEL_ID, cfg.RESERVED_LEVEL_FIRST + cfg.RESERVED_LEVEL_COUNT))
    calib = []
    for r in levels.rows:
        raw = r[c_id].strip()
        if not raw.isdigit() or int(raw) in excluded_levels:
            continue
        vals = [[r[c].strip() for c in group] for group in cols]
        if not all(v.isdigit() for group in vals for v in group):
            continue
        calib.append((int(raw), [[int(v) for v in g] for g in vals]))

    out = []
    out.append("// Generated by d2r-reimagined-mod/scripts/maps/generate_maps.py (Option B)")
    out.append("// Do not edit by hand. Re-run the generator instead.")
    out.append("#pragma once")
    out.append("")
    out.append("#include <cstdint>")
    out.append("#include <span>")
    out.append("")
    out.append("namespace RMap {")
    out.append("")
    out.append(f"inline constexpr uint32_t ThemeCount = {len(cfg.THEMES)};")
    out.append(f"inline constexpr uint32_t TierCount = {len(cfg.TIERS)};")
    out.append(f"inline constexpr uint32_t MapItemCount = {len(items)};")
    out.append(f"inline constexpr uint16_t FirstMapLevel = {themes[0]['body_id']};")
    out.append(f"inline constexpr uint16_t LastMapLevel = {themes[-1]['boss_id']};")
    out.append(f"inline constexpr uint16_t FirstReservedMapLevel = {cfg.RESERVED_LEVEL_FIRST};")
    out.append(f"inline constexpr uint16_t LastReservedMapLevel = {cfg.RESERVED_LEVEL_FIRST + cfg.RESERVED_LEVEL_COUNT - 1};")
    out.append(f"inline constexpr uint32_t StrengthDensityPerPoint = {cfg.STRENGTH_DENSITY_PER_POINT};")
    out.append(f"inline constexpr uint32_t StrengthRarityPerPoint = {cfg.STRENGTH_RARITY_PER_POINT};")
    out.append(f"inline constexpr uint32_t MagicFindPerTier = {cfg.MAP_MF_PER_TIER};")
    out.append(f"inline constexpr uint32_t MagicFindPerStrength = {cfg.MAP_MF_PER_STRENGTH};")
    out.append("")
    names = ", ".join(f'"{t["name"]}"' for t in cfg.THEMES)
    keys = ", ".join(f'"{t["key"]}"' for t in cfg.THEMES)
    out.append(f"inline constexpr const char* ThemeNames[ThemeCount] = {{ {names} }};")
    out.append(f"inline constexpr const char* ThemeKeys[ThemeCount] = {{ {keys} }};")
    out.append("")
    out.append("struct ThemeLevelPair {")
    out.append("\tuint16_t bodyLevel;")
    out.append("\tuint16_t bossLevel;")
    out.append("};")
    out.append("inline constexpr ThemeLevelPair ThemeLevels[ThemeCount] = {")
    for tp in themes:
        out.append(f"\t{{ {tp['body_id']}, {tp['boss_id']} }},")
    out.append("};")
    out.append("")
    out.append("struct MapItemDef {")
    out.append("\tuint8_t theme;")
    out.append("\tuint8_t tier;")
    out.append("\tchar    itemCode[5];")
    out.append("\tchar    expansionCode[5];")
    out.append("};")
    out.append("inline constexpr MapItemDef MapItems[MapItemCount] = {")
    for p in items:
        out.append(
            f'\t{{ {p["theme_index"]}, {p["tier"]}, "{p["item_code"]}", "{p["expansion_code"]}" }},')
    out.append("};")
    out.append("")
    out.append("struct TierSpec {")
    out.append("\tuint8_t  tier;")
    out.append("\tuint8_t  alvl;")
    out.append("\tuint16_t hpDmgScaleMilli;")
    out.append("\tuint16_t baseDensity;")
    out.append("\tuint16_t baseUniqueMin;")
    out.append("\tuint16_t baseUniqueMax;")
    out.append("\tuint16_t mfBase;")
    out.append("\tuint16_t lootNoDrop;")
    out.append("\tuint16_t lootGood;")
    out.append("};")
    out.append("inline constexpr TierSpec TierSpecs[TierCount] = {")
    for s in cfg.TIERS:
        tier = s["tier"]
        scale_milli = int(round(s["scale"] * 1000))
        mf_base = tier * cfg.MAP_MF_PER_TIER
        out.append(
            f"\t{{ {tier}, {s['alvl']}, {scale_milli}, {s['density']}, "
            f"{s['umin']}, {s['umax']}, {mf_base}, {s['loot_nodrop']}, {s['loot_good']} }},")
    out.append("};")
    out.append("")
    out.append("// Calibration samples per stock level, used to locate density/rarity fields if needed.")
    out.append("struct LevelSample {")
    out.append("\tuint16_t levelId;")
    out.append("\tuint16_t density[3];    // normal, nightmare, hell")
    out.append("\tuint16_t uniqueMin[3];")
    out.append("\tuint16_t uniqueMax[3];")
    out.append("};")
    out.append("inline constexpr LevelSample LevelSamples[] = {")
    for lid, (den, umin, umax) in calib:
        def trio(values: list[int]) -> str:
            return "{ " + ", ".join(str(v) for v in values) + " }"
        out.append(f"\t{{ {lid}, {trio(den)}, {trio(umin)}, {trio(umax)} }},")
    out.append("};")
    out.append(f"inline constexpr uint32_t LevelSampleCount = {len(calib)};")
    out.append("")
    out.append("// MonProp (Option B: 10 theme Warden static kit rows only; no rmap_fortune MF rows).")
    out.append(f"inline constexpr uint32_t MonPropCount = {runtime['prop_count']};")
    out.append(f"inline constexpr uint32_t FortuneSkill = {runtime['fortune_skill']};")
    out.append(f"inline constexpr uint32_t WardenHasteSkill = {runtime['warden_haste_skill']};")
    out.append("inline constexpr uint32_t ThemeWardenMonProps[ThemeCount] = { " +
               ", ".join(map(str, runtime["warden_prop_indices"])) + " };")
    out.append("inline constexpr uint16_t ThemeWardenMonsterIds[ThemeCount] = { " +
               ", ".join(map(str, runtime["warden_ids"])) + " };")
    out.append("inline constexpr uint16_t ThemeWardenSuperUniqueIds[ThemeCount] = { " +
               ", ".join(map(str, runtime["warden_super_ids"])) + " };")
    out.append("")
    out.append("// Per-theme Warden kit & scaling metadata for runtime tier scaling.")
    out.append("struct WardenKitMeta {")
    out.append("\tuint16_t auraSkillId;           // 0 if none (cloned monster aura skill ID)")
    out.append("\tuint8_t  auraBaseLevel;         // static T1 aura level in monprop")
    out.append("\tuint8_t  auraPerTier;           // +level per tier above T1")
    out.append("\tuint16_t procSkillId;           // 0 if none (att-skill proc ID)")
    out.append("\tuint8_t  procBaseChance;        // T1 proc chance %")
    out.append("\tuint8_t  procMaxChance;         // T11 proc chance %")
    out.append("\tuint8_t  procBaseLevel;         // T1 proc skill level")
    out.append("\tuint8_t  procPerTier;           // +level per tier above T1")
    out.append("\tuint8_t  escortBaseMin;")
    out.append("\tuint8_t  escortBaseMax;")
    out.append("\tuint8_t  escortStepTiers;")
    out.append("\tuint8_t  escortCorruptedBonus;")
    out.append("\tuint16_t accuracyBaseMilli;")
    out.append("\tuint16_t accuracyPerTierMilli;")
    out.append("};")
    w_meta = runtime["warden_kit_meta"]
    out.append("inline constexpr uint16_t WardenAuraSkills[ThemeCount] = { " +
               ", ".join(str(m["aura_skill"]) for m in w_meta) + " };")
    out.append("inline constexpr WardenKitMeta WardenKitMetadata[ThemeCount] = {")
    for m in w_meta:
        out.append(
            f"\t{{ {m['aura_skill']}, {m['aura_base']}, {m['aura_per_tier']}, "
            f"{m['proc_skill']}, {m['proc_base_chance']}, {m['proc_max_chance']}, "
            f"{m['proc_base_level']}, {m['proc_per_tier']}, "
            f"{m['escort_min']}, {m['escort_max']}, {cfg.WARDEN_ESCORT_STEP_TIERS}, "
            f"{cfg.WARDEN_CORRUPTED_ESCORT_BONUS}, {round(cfg.WARDEN_ACCURACY_BASE * 1000)}, "
            f"{round(cfg.WARDEN_ACCURACY_PER_TIER * 1000)} }},")
    out.append("};")
    out.append("")
    out.append("struct PlayerPenaltySkill {")
    out.append("\tuint8_t  affixIndex;")
    out.append("\tuint16_t skillId;")
    out.append("\tuint16_t stateId;")
    out.append("};")
    penalties = [
        (idx, runtime["skills"][a["key"]], runtime["states"][a["key"]])
        for idx, a in enumerate(cfg.all_affixes()) if a["kind"] == "player"
    ]
    out.append("inline constexpr PlayerPenaltySkill PlayerPenaltySkills[] = {")
    for idx, sid, stid in penalties:
        out.append(f"\t{{ {idx}, {sid}, {stid} }},")
    out.append("};")
    out.append(f"inline constexpr uint32_t PlayerPenaltySkillCount = {len(penalties)};")
    out.append("inline constexpr uint32_t AffixSkills[] = { " + ", ".join(
        str(runtime["skills"].get(a["key"], 0)) for a in cfg.all_affixes()) + " };")
    out.append("inline constexpr uint8_t AffixFamilies[] = { " +
               ", ".join(map(str, cfg.AFFIX_FAMILIES + [a["family"] for a in cfg.EXPANSION_AFFIXES])) + " };")
    out.append("")
    expansion.header(out, themes, runtime)
    out.append("")
    import treasure
    treasure.header(out, runtime)
    out.append("")
    import starter_events
    starter_events.header(out, runtime)
    out.append("")
    import exterior
    exterior.header(out, runtime)
    out.append("")
    out.append("inline constexpr uint32_t MapBaseAutomapLayers[ThemeCount][2] = { " + ", ".join(
        "{" + ",".join(map(str, layers)) + "}" for layers in runtime["automap_layers"]) + " };")
    out.append("struct MapWarpLink {")
    out.append("\tuint16_t bodyLevel, bossLevel;")
    out.append("\tuint8_t  bodyEntrySlot, bodyExitSlot, arenaReturnSlot;")
    out.append("\tint16_t  bodyEntryWarp, bodyExitWarp, arenaReturnWarp;")
    out.append("};")
    out.append("inline constexpr MapWarpLink MapWarpLinks[ThemeCount] = {")
    for tp in themes:
        th = tp["theme"]
        e_slot, e_warp = th["body_entry"] if th.get("body_entry") is not None else (0, -1)
        x_slot, x_warp = th["body_exits"][0]
        r_slot, r_warp = th["arena_return"]
        out.append(
            f"\t{{ {tp['body_id']}, {tp['boss_id']}, {e_slot}, {x_slot}, {r_slot}, "
            f"{e_warp}, {x_warp}, {r_warp} }},")
    out.append("};")
    out.append("// Act 5 tile rectangles {x, y, w, h} of each theme body and arena (OffsetX/Y, largest Size).")
    out.append("struct WorldRect { int32_t x, y, w, h; };")
    out.append("inline constexpr WorldRect MapWorldRects[ThemeCount][2] = { " + ", ".join(
        "{" + ", ".join("{%d,%d,%d,%d}" % tuple(r) for r in pair) + "}" for pair in runtime["world_rects"]) + " };")
    import warden_encounters
    warden_encounters.header(out, themes, runtime)
    out.append("")
    out.append("// Map Juicing Relics (Cube-as-Map-Device).")
    out.append(f"inline constexpr uint32_t RelicCount = {len(cfg.RELICS)};")
    out.append(f"inline constexpr uint32_t RelicHoarderDrops = {cfg.RELIC_HOARDER_DROPS};")
    out.append("inline constexpr const char* RelicCodes[RelicCount] = { " + ", ".join(f'"{r["code"]}"' for r in cfg.RELICS) + " };")
    out.append("inline constexpr const char* RelicNames[RelicCount] = { " + ", ".join(f'"{r["name"]}"' for r in cfg.RELICS) + " };")
    out.append("inline constexpr uint8_t RelicMinTiers[RelicCount] = { " + ", ".join(str(r["min_tier"]) for r in cfg.RELICS) + " };")
    out.append("inline constexpr uint32_t RelicDropWeights[RelicCount] = { " + ", ".join(str(r["drop_weight"]) for r in cfg.RELICS) + " };")
    out.append("inline constexpr uint32_t RelicRerollWeights[RelicCount] = { " + ", ".join(str(r["reroll_weight"]) for r in cfg.RELICS) + " };")
    out.append("inline constexpr uint32_t RelicWardenDropChance[TierCount] = { " + ", ".join(
        str(cfg.RELIC_WARDEN_DROP_CHANCE[t["tier"]]) for t in cfg.TIERS) + " };")
    out.append("inline constexpr uint32_t RelicMaxSlotsByTier[TierCount] = { " + ", ".join(
        str(cfg.RELIC_SLOTS_BY_TIER[t["tier"]]) for t in cfg.TIERS) + " };")
    out.append("")
    out.append("} // namespace RMap")
    out.append("")

    text = "\n".join(out)
    if not write:
        return text
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return f"wrote {path} ({len(calib)} calibration samples)"


def build(themes: list[dict], items: list[dict]) -> tuple[list[Table], dict, dict, dict]:
    """Every generated table, string catalog, asset and the header data, in memory."""
    Table.generating = True
    try:
        return _build(themes, items)
    finally:
        Table.generating = False


def _build(themes: list[dict], items: list[dict]) -> tuple[list[Table], dict, dict, dict]:
    tables = [
        gen_levels(themes),
        gen_lvlmaze(themes),
        gen_lvlprest(themes),
        gen_monlvl(),
        gen_uicategories(),
        gen_itemtypes(),
        gen_misc(items),
        gen_affixes("prefix", cfg.AFFIX_PREFIXES),
        gen_affixes("suffix", cfg.AFFIX_SUFFIXES),
        gen_cubemain(items),
    ]
    combat, runtime = endgame.generate(sys.modules[__name__], themes, tables[0])
    rooms, assets = boss_rooms.generate(sys.modules[__name__], themes, tables[0], tables[2], combat[-1])
    obj_presets = boss_rooms.ObjectPresets(sys.modules[__name__], rooms[3])
    import treasure
    treasure.generate(sys.modules[__name__], combat[-1], combat[2], rooms[1], runtime)
    import starter_events
    event_objects = starter_events.generate(
        sys.modules[__name__], themes, combat[-1], combat[2], rooms[1], rooms[2], runtime)
    import normal_shamans
    normal_shamans.generate(sys.modules[__name__], combat[-1], tables[0], runtime)

    import exterior
    assets.update(exterior.generate(sys.modules[__name__], themes, tables[2], runtime, tables[0], obj_presets))
    import travincal_rooms
    trav_assets, trav_swaps = travincal_rooms.generate(
        sys.modules[__name__], themes, tables[2], tables[0], obj_presets)
    assets.update(trav_assets)
    runtime["maze_presets"].extend(trav_swaps)
    tables.append(event_objects)
    tables.extend(runtime.get("extra_tables", []))

    levels = tables[0]
    runtime["automap_layers"] = [
        [int(levels.find(levels.col("Id"), str(tp[key]))[levels.col("Layer")]) for key in ("body_id", "boss_id")]
        for tp in themes
    ]
    native_monsters = monster_indices(combat[-1])
    runtime["warden_ids"] = [native_monsters[f"rmap_{tp['theme']['key']}_boss"] for tp in themes]

    import warden_kits
    kit_missiles, missile_sources, kit_procs = warden_kits.generate(sys.modules[__name__], themes, combat, runtime)
    import warden_encounters
    sequences = warden_encounters.sequences(sys.modules[__name__], rooms[1], themes)

    # Build per-theme Warden kit metadata (aura skill ID + base/step, proc skill ID + base/max/step, escort).
    skills_tbl = combat[0]
    def skill_id_of(name: str) -> int:
        return int(skills_tbl.find(skills_tbl.col("skill"), cfg.monster_aura(name))[skills_tbl.col("*Id")])

    w_meta = []
    for tp in themes:
        key = tp["theme"]["key"]
        kit = cfg.WARDENS[key]
        aura_skill = skill_id_of(kit["aura"][0]) if kit["aura"] else 0
        aura_base = kit["aura"][1] if kit["aura"] else 0
        aura_step = cfg.WARDEN_AURA_PER_TIER if kit["aura"] else 0
        if key in kit_procs:
            p_sid, p_bch, p_mch, p_blvl, p_step = kit_procs[key]
        elif kit["on_attack"]:
            p_name, p_ch, p_lvl = kit["on_attack"]
            p_sid, p_bch, p_mch, p_blvl, p_step = skill_id_of(p_name), p_ch, p_ch, p_lvl, cfg.WARDEN_SKILL_PER_TIER
        else:
            p_sid = p_bch = p_mch = p_blvl = p_step = 0
        _, _, emin, emax = kit["escort"]
        w_meta.append({
            "aura_skill": aura_skill, "aura_base": aura_base, "aura_per_tier": aura_step,
            "proc_skill": p_sid, "proc_base_chance": p_bch, "proc_max_chance": p_mch,
            "proc_base_level": p_blvl, "proc_per_tier": p_step,
            "escort_min": emin, "escort_max": emax,
        })
    runtime["warden_kit_meta"] = w_meta

    # Last of all rows: nothing generated above can move behind the mob block.
    mob_sources, mob_units = mobs.generate(
        sys.modules[__name__], themes, combat, rooms[1], kit_missiles, sequences, runtime)
    assets.update([warden_kits.hd_missiles(sys.modules[__name__], missile_sources, mob_sources, mob_units)])

    import presentation
    assets.update(presentation.generate(sys.modules[__name__], themes, items, combat[-1], runtime))
    check_world_layout(levels, themes)
    check_ascending(levels, "Id")
    check_ascending(tables[2], "Def")
    super_names = [r[rooms[2].col("Superunique")] for r in starter_events.native_rows(rooms[2])]
    runtime["warden_super_ids"] = [super_names.index(f"rmap_{tp['theme']['key']}_warden") for tp in themes]
    rects = {r[0]: r[1:] for r in level_rects(levels, "4")}
    runtime["world_rects"] = [[rects[str(tp[key])] for key in ("body_id", "boss_id")] for tp in themes]

    tables.extend(combat)
    tables.extend(rooms)
    tables.append(kit_missiles)
    tables.append(sequences)
    for path in (EXCEL / "treasureclassex.txt", EXCEL / "base" / "treasureclassex.txt"):
        tables.append(endgame.treasure_classes(sys.modules[__name__], items, path, runtime))
    return tables, gen_strings(themes, items), assets, runtime


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="validate and report without writing files")
    ap.add_argument("--plugin-header", type=Path, default=DEFAULT_PLUGIN_HEADER,
                    help="where to emit the generated C++ table for the plugin")
    args = ap.parse_args()

    themes = theme_plans()
    items = item_plans()
    tables, strings, assets, runtime = build(themes, items)

    print(f"themes      {len(themes)} (active levels {themes[0]['body_id']}-{themes[-1]['boss_id']}, "
          f"reserved {cfg.RESERVED_LEVEL_FIRST}-{cfg.RESERVED_LEVEL_FIRST + cfg.RESERVED_LEVEL_COUNT - 1})")
    print(f"tiers       {len(cfg.TIERS)}")
    print(f"map items   {len(items)}")
    print(f"prest defs  {themes[0]['prest_def']}-{themes[-1]['prest_def']} "
          f"(reserved {cfg.RESERVED_PREST_FIRST}-{cfg.RESERVED_PREST_FIRST + cfg.RESERVED_PREST_COUNT - 1})")
    print(f"monlvl rows {cfg.FIRST_MONLVL_ROW}-{cfg.FIRST_MONLVL_ROW + len(cfg.TIERS) - 1}")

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
            import ladder_pliers
            import soft_mod
            from studio_tables import dumps
            stale += [str(p) for p in soft_mod.write(studio(), REPO, dumps, generated_string_keys(items), check=True)]
            stale += [str(p) for p in ladder_pliers.write(studio(), REPO, dumps, check=True)]
        header = gen_plugin_header(themes, items, args.plugin_header, runtime, write=False)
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
        import ladder_pliers
        import soft_mod
        from studio_tables import dumps
        rules = soft_mod.write(studio(), REPO, dumps, generated_string_keys(items))
        print(f"soft-mod build (rules and empty maps strings): {len(rules)} file(s) changed")
        rules = ladder_pliers.write(studio(), REPO, dumps)
        print(f"ladder build (map pliers): {len(rules)} file(s) changed")
    for path, data in assets.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print(gen_plugin_header(themes, items, args.plugin_header, runtime))

    print("\nGenerated tables mirrored to base; treasure classes generated independently for both banks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
