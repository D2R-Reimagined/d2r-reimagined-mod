"""Season 2 Pinnacle & Uber Boss Arenas Generator (idempotent + --check).

Reuses `scripts/maps/arenas.py` (Room, Kit, Scene, tileset wall/pillar recipes)
and `scripts/studio/studio_tables.py` (StudioProject, dumps) to emit:
  1. 4 custom v18 DS1 rooms under `data/global/tiles/Season2/`:
       - s2_sanguine_reliquary.ds1  (Bloodwright, CATACOMBS, 24x24, 3 anchors)
       - s2_sundered_foundry.ds1    (Anvil Lord, INFERNAL, 24x24, 3 anchors)
       - s2_shattered_spire.ds1     (Tempest Choir, WORLDSTONE, 24x24, 3 anchors)
       - s2_quicksilver_mirror.ds1  (The Mercurial Uber, WORLDSTONE, 26x26, 4 anchors)
  2. 4 matching HD preset scenes under `data/hd/env/preset/season2/*.json`.
  3. Trailing Act 5 rows in `source/tables/levels.json` (288..291),
     `source/tables/lvlprest.json` (1313..1316), and `source/strings/levels.json`
     (12 keys with empty `standardTranslations` so soft-mod string budget adds 0 bytes).

Usage:
  python scripts/season2/build_s2_arenas.py
  python scripts/season2/build_s2_arenas.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
MOD_ROOT = SCRIPT_DIR.parents[1]
MANIFEST_PATH = SCRIPT_DIR / "season2_visuals.json"

sys.path.insert(0, str(MOD_ROOT / "scripts" / "maps"))
sys.path.insert(0, str(MOD_ROOT / "scripts" / "studio"))

import arenas as map_arenas  # noqa: E402
from studio_tables import StudioProject, dumps as studio_dumps  # noqa: E402

# Verified Act 5 objpreset.txt indices (all DS1 rooms are stamped Act 5, act=4).
ACT5_OBJ_CANDLES = (10, 11)        # Candles1, Candles2
ACT5_OBJ_FLOOR_BRAZIER = 13        # FloorBrazier
ACT5_OBJ_BAAL_TORCH = 94           # BaalTorch1
ACT5_OBJ_BAAL_BRAZIER = 95         # BaalTorch2
ACT5_OBJ_BRAZIER = 163             # Brazier
ACT5_OBJ_TIKI_TORCH = 164          # TikiTorch1
ACT5_OBJ_BLOOD_POOL = 165          # BubblingBloodPool
ACT5_OBJ_HELL_BRAZIER1 = 172       # HellBrazier1
ACT5_OBJ_HELL_BRAZIER2 = 173       # HellBrazier2
ACT5_OBJ_HELLFIRES = (174, 175, 176)
ACT5_OBJ_HELL_BRAZIER4 = 181       # HellBrazier4

ARENA_ROW_PREFIX = "S2Arena "
STRING_ID_BASE = 59001


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _anchor_tiles(arena_spec: dict) -> List[Tuple[int, int]]:
    pts = [
        (arena_spec["boss_spawn_subtile"][0] // 5, arena_spec["boss_spawn_subtile"][1] // 5),
        (arena_spec["return_warp_subtile"][0] // 5, arena_spec["return_warp_subtile"][1] // 5),
    ]
    for a in arena_spec["fissure_anchors_subtile"]:
        pts.append((a["x"] // 5, a["y"] // 5))
    return pts


def _is_clear_of_anchors(tx: int, ty: int, arena_spec: dict, min_chebyshev: int = 3) -> bool:
    for ax, ay in _anchor_tiles(arena_spec):
        if max(abs(tx - ax), abs(ty - ay)) < min_chebyshev:
            return False
    return True


def _add_red_return_portal(room: map_arenas.Room, scene: map_arenas.Scene, arena_spec: dict) -> None:
    px = arena_spec["return_warp_subtile"][0] // 5
    py = arena_spec["return_warp_subtile"][1] // 5
    # Slot-0 red portal warp tile (lvlwarp 83, Vis0 = self, matching Azmodan & Infernal).
    room.set_wall(px, py, map_arenas.ORIENT_WARP, 0x81)
    portal = {
        "type": "Entity",
        "name": "FX_TownPortal_Red_01",
        "id": 4123456789,
        "components": [
            {
                "type": "TransformDefinitionComponent",
                "name": "FX_TownPortal_Red_01_Transform",
                "position": {"x": 10 * px + 5.22, "y": 0, "z": 10 * py + 5.0},
                "scale": {"x": 1, "y": 1, "z": 1},
                "orientation": {"x": 0, "y": 0, "z": 0, "w": 1},
                "inheritOnlyPosition": False,
            },
            {
                "type": "VfxDefinitionComponent",
                "name": "FX_TownPortal_Red_01_Vfx",
                "filename": map_arenas.RED_PORTAL_PARTICLES,
                "hardKillOnDestroy": False,
            },
        ],
    }
    scene.add_raw(portal, [("particles", map_arenas.RED_PORTAL_PARTICLES)])


def _build_sanguine_reliquary(spec: dict) -> Tuple[bytes, bytes]:
    """Bloodwright arena: 24x24 Catacombs blood chapel with 3 obstacle-free fissure alcoves."""
    cells = spec["size_tiles"][0]
    back, lo, hi, front = 2, 3, cells - 2, cells - 1
    rng = random.Random(202601)
    room = map_arenas.Room(cells, cells, 4, map_arenas.CAT_DT1S, void=0)
    kit = map_arenas.Kit("act1/catacomb", map_arenas.CAT_SCENES, map_arenas.TERRAIN_SCENE)
    scene = map_arenas.Scene(kit, "data/hd/env/biome/act1_catacombs.json", cells, cells)

    for y in range(back, front):
        for x in range(back, front):
            room.set_floor(x, y, map_arenas.CAT_FLOOR)

    room.set_wall(back, back, map_arenas.ORIENT_CORNER, map_arenas.CAT_WALL)
    room.set_wall(front, back, map_arenas.ORIENT_EAST_END, map_arenas.CAT_WALL)
    room.set_wall(back, front, map_arenas.ORIENT_WEST_END, map_arenas.CAT_WALL)
    room.set_wall(front, front, map_arenas.ORIENT_SOUTH_CORNER, map_arenas.CAT_WALL)
    for t in range(lo, hi + 1):
        room.set_wall(t, back, map_arenas.ORIENT_TOP, map_arenas.CAT_WALL)
        room.set_wall(back, t, map_arenas.ORIENT_LEFT, map_arenas.CAT_WALL)
        room.set_wall(t, front, map_arenas.ORIENT_TOP, map_arenas.CAT_WALL)
        room.set_wall(front, t, map_arenas.ORIENT_LEFT, map_arenas.CAT_WALL)

    # HD walls
    map_arenas._cat_pillar(scene, back, back)
    scene.add("corner_column01.model", 10 * back + 4, 10 * back + 4, 0)
    map_arenas._cat_panel(scene, map_arenas.CAT_PANELS[0], back, back, True)
    map_arenas._cat_panel(scene, map_arenas.CAT_PANELS[0], back, back, False)
    dressed_north = {5, 9, 15, 19}
    dressed_west = {5, 8, 16, 19}
    for t in range(lo, hi + 1):
        map_arenas._cat_panel(scene, rng.choice(map_arenas.CAT_DRESSED if t in dressed_north else map_arenas.CAT_PANELS), t, back, True)
        map_arenas._cat_panel(scene, rng.choice(map_arenas.CAT_DRESSED if t in dressed_west else map_arenas.CAT_PANELS), t, back, False)
        map_arenas._cat_panel(scene, rng.choice(map_arenas.CAT_PANELS), t, front, True)
        map_arenas._cat_panel(scene, rng.choice(map_arenas.CAT_PANELS), t, front, False)
    for x, y in ((front, back), (back, front), (front, front)):
        map_arenas._cat_pillar(scene, x, y)
    map_arenas._cat_panel(scene, map_arenas.CAT_PANELS[1], back, front, True)
    map_arenas._cat_panel(scene, map_arenas.CAT_PANELS[0], back, front, False)

    # Bone throne & crimson blood bath behind Bloodwright spawn
    tz = 10 * 12.5
    scene.add("bonethrone01.model", 10 * back + 5, tz, 90)
    scene.add("pf_bonebanner01.json", 10 * back + 3, tz + 11, 90)
    scene.add("pf_bonebanner02.json", 10 * back + 3, tz - 8, 90)
    scene.add("bloodbath01.model", 10 * lo + 32, tz, 90)
    for dz in (-16, 16):
        room.add_object(2, rng.choice(ACT5_OBJ_CANDLES), 5 * back + 4, int((tz + dz) // 2))

    # Flanking cathedral pillars — strictly respecting 5x5 anchor clearance!
    for x, y in ((8, 8), (8, 16), (15, 8), (15, 16)):
        if _is_clear_of_anchors(x, y, spec):
            room.set_wall(x, y, map_arenas.ORIENT_COLUMN, map_arenas.CAT_WALL)
            map_arenas._cat_pillar(scene, x, y)
            room.add_object(2, ACT5_OBJ_TIKI_TORCH, 5 * x + 2, 5 * y + 7)

    # Decorative blood pools & corner braziers (non-blocking)
    for sx, sy in ((55, 62), (72, 62)):
        room.add_object(2, ACT5_OBJ_BLOOD_POOL, sx, sy)
    for x, y in ((lo + 1, lo + 1), (hi - 1, lo + 1), (lo + 1, hi - 1)):
        room.add_object(2, ACT5_OBJ_BRAZIER, 5 * x + 2, 5 * y + 2)

    for _ in range(6):
        scene.add("FX_Catacombs_FloorHaze_40x40.particles", rng.uniform(10 * lo, 10 * hi + 10), rng.uniform(10 * lo, 10 * hi + 10))
    for _ in range(8):
        scene.add("FX_Catacombs_DustMotes_20x20.particles", rng.uniform(10 * lo, 10 * hi + 10), rng.uniform(10 * lo, 10 * hi + 10))

    _add_red_return_portal(room, scene, spec)
    # No preset monster here: Act 5 monpreset index 0 is Larzuk. The plugin spawns the boss.
    return room.to_bytes(), scene.to_bytes()


def _build_sundered_foundry(spec: dict) -> Tuple[bytes, bytes]:
    """Anvil Lord arena: 24x24 Act 4 Lava/Fortress foundry with 3 obstacle-free forge bays."""
    cells = spec["size_tiles"][0]
    back, lo, hi, front = 2, 3, cells - 2, cells - 1
    rng = random.Random(202602)
    room = map_arenas.Room(cells, cells, 4, map_arenas.LAVA_DT1S, void=0)
    kit = map_arenas.Kit("act4", map_arenas.LAVA_SCENES, map_arenas.TERRAIN_SCENE)
    scene = map_arenas.Scene(kit, "data/hd/env/biome/act4_lava.json", cells, cells)

    for y in range(back, front):
        for x in range(back, front):
            room.set_floor(x, y, map_arenas.LAVA_FLOOR | rng.randrange(8) << 8)

    # Back corner stacks north + west wall in two layers (matching arenas.py:build_infernal)
    room.set_wall(back, back, map_arenas.ORIENT_TOP, map_arenas.LAVA_WALL | 10 << 8, layer=0)
    room.set_wall(back, back, map_arenas.ORIENT_LEFT, map_arenas.LAVA_WALL | 10 << 8, layer=1)
    map_arenas._lava_wall(room, scene, back, back, True, legacy=False)
    map_arenas._lava_wall(room, scene, back, back, False, legacy=False)
    for t in range(lo, hi + 1):
        map_arenas._lava_wall(room, scene, t, back, True)
        map_arenas._lava_wall(room, scene, t, back, False)
        map_arenas._lava_wall(room, scene, t, front, True)
        map_arenas._lava_wall(room, scene, t, front, False)
    room.set_wall(front, back, map_arenas.ORIENT_LEFT, map_arenas.LAVA_WALL | 10 << 8)
    room.set_wall(back, front, map_arenas.ORIENT_TOP, map_arenas.LAVA_WALL | 10 << 8)
    room.set_wall(front, front, map_arenas.ORIENT_TOP, map_arenas.LAVA_WALL | 10 << 8, layer=0)
    room.set_wall(front, front, map_arenas.ORIENT_LEFT, map_arenas.LAVA_WALL | 10 << 8, layer=1)

    # 4 sturdy anvil foundry pillars (strictly clear of all 3 forge bays & boss court)
    for x, y in ((9, 8), (15, 8), (9, 15), (15, 15)):
        if _is_clear_of_anchors(x, y, spec):
            room.set_wall(x, y, map_arenas.ORIENT_COLUMN, map_arenas.LAVA_COLUMN)
            scene.add("pillar02_blank.model", 10 * x + 3.7, 10 * y + 7.0, 0)
            room.add_object(2, ACT5_OBJ_HELL_BRAZIER4, 5 * x + 2, 5 * y + 7)

    # Perimeter hellfires & braziers framing the foundry
    for x, y in ((lo + 1, lo + 1), (hi - 1, lo + 1), (lo + 1, hi - 1)):
        room.add_object(2, rng.choice(ACT5_OBJ_HELLFIRES), 5 * x + 2, 5 * y + 2)
    for x, y in ((12, lo + 1), (lo + 1, 12), (hi - 1, 12)):
        room.add_object(2, ACT5_OBJ_HELL_BRAZIER1, 5 * x + 2, 5 * y + 2)

    for _ in range(5):
        if "FX_Act4Expansion_lavaglow_30x30.particles" in kit.templates:
            scene.add(
                "FX_Act4Expansion_lavaglow_30x30.particles",
                rng.uniform(10 * lo, 10 * hi + 10),
                rng.uniform(10 * lo, 10 * hi + 10),
            )

    _add_red_return_portal(room, scene, spec)
    # No preset monster here: Act 5 monpreset index 0 is Larzuk. The plugin spawns the boss.
    return room.to_bytes(), scene.to_bytes()


def _build_worldstone_arena(spec: dict, seed: int, pillar_coords: List[Tuple[int, int]]) -> Tuple[bytes, bytes]:
    """Shared Worldstone Keep builder for Shattered Spire (24x24) & Quicksilver Mirror (26x26)."""
    cells = spec["size_tiles"][0]
    back, lo, hi, front = 2, 3, cells - 2, cells - 1
    rng = random.Random(seed)
    room = map_arenas.Room(cells, cells, 4, map_arenas.KEEP_DT1S, void=0)
    kit = map_arenas.Kit("expansion/baallair", map_arenas.KEEP_SCENES, map_arenas.TERRAIN_SCENE)
    scene = map_arenas.Scene(kit, "data/hd/env/biome/expansion_baallair.json", cells, cells)

    for y in range(back, front):
        for x in range(back, front):
            room.set_floor(x, y, map_arenas.KEEP_FLOOR)

    room.set_wall(back, back, map_arenas.ORIENT_CORNER, map_arenas.KEEP_CORNER)
    for t in range(lo, hi + 1):
        sub = (t % 4) << 8
        room.set_wall(t, back, map_arenas.ORIENT_TOP, 0x81 | sub)
        room.set_wall(back, t, map_arenas.ORIENT_LEFT, 0x81 | sub)
        room.set_wall(t, front, map_arenas.ORIENT_TOP, 0x100081 | (1 + t % 2) << 8)
        room.set_wall(front, t, map_arenas.ORIENT_LEFT, 0x100081 | (1 + t % 2) << 8)
    room.set_wall(front, back, map_arenas.ORIENT_LEFT, 0x100581)
    room.set_wall(back, front, map_arenas.ORIENT_TOP, 0x100581)
    room.set_wall(front, front, map_arenas.ORIENT_SOUTH_CORNER, 0x100081)

    # HD walls
    scene.add("pillar_corner_wtrim.model", 10 * back + 1.8, 10 * back + 2.0, 0)
    for t in range(lo, hi + 1):
        map_arenas._keep_wall(scene, t, back, True)
        map_arenas._keep_wall(scene, t, back, False)
        map_arenas._keep_wall(scene, t, front, True)
        map_arenas._keep_wall(scene, t, front, False)
    for x, y in ((front, back), (back, front)):
        scene.add("pillar01a.model", 10 * x + 1.8, 10 * y + 1.5, 0)
    scene.add("pillar_corner_wtrim.model", 10 * front + 1.8, 10 * front + 2.0, 0)

    # Symmetrical interior pillars (strictly clear of fissure pylons, boss & return portal)
    for x, y in pillar_coords:
        if _is_clear_of_anchors(x, y, spec):
            room.set_wall(x, y, map_arenas.ORIENT_COLUMN, map_arenas.KEEP_COLUMN)
            scene.add("pillar01a.model", 10 * x + 1.8, 10 * y + 1.5, 0)
            room.add_object(2, ACT5_OBJ_BAAL_BRAZIER, 5 * x + 2, 5 * y + 7)

    # Back-wall torches & corner braziers
    for t in range(lo + 2, hi, 4):
        room.add_object(2, ACT5_OBJ_BAAL_TORCH, 5 * t + 2, 5 * back + 4)
        room.add_object(2, ACT5_OBJ_BAAL_TORCH, 5 * back + 4, 5 * t + 2)
    for x, y in ((lo + 1, lo + 1), (hi - 1, lo + 1), (lo + 1, hi - 1)):
        room.add_object(2, ACT5_OBJ_FLOOR_BRAZIER, 5 * x + 2, 5 * y + 2)

    # Subtle ambient floor decals/cracks if present in kit
    for key in ("decal_crack01", "decal_crack02"):
        if key in kit.named:
            bx, by = spec["boss_spawn_subtile"]
            scene.add_named(key, bx * 2.0, by * 2.0, rng.uniform(0, 360))

    _add_red_return_portal(room, scene, spec)
    # No preset monster here: Act 5 monpreset index 0 is Larzuk. The plugin spawns the boss.
    return room.to_bytes(), scene.to_bytes()


def build_arena_geometry(manifest: dict) -> Dict[Path, bytes]:
    outputs: Dict[Path, bytes] = {}
    for spec in manifest["pinnacle_arenas"]["arenas"]:
        key = spec["key"]
        if key == "s2_bloodwright":
            ds1, scene = _build_sanguine_reliquary(spec)
        elif key == "s2_anvil_lord":
            ds1, scene = _build_sundered_foundry(spec)
        elif key == "s2_tempest_choir":
            ds1, scene = _build_worldstone_arena(spec, 202603, [(8, 8), (16, 8), (8, 16), (16, 16)])
        elif key == "s2_mercurial":
            ds1, scene = _build_worldstone_arena(spec, 202604, [(8, 8), (18, 8), (8, 18), (18, 18)])
        else:
            raise ValueError(f"Unknown Season 2 arena key: {key}")

        outputs[MOD_ROOT / "data/global/tiles" / spec["ds1_rel"]] = ds1
        outputs[MOD_ROOT / spec["hd_scene_rel"]] = scene
    return outputs


def _check_act5_world_overlap(levels_header: List[str], levels_rows: List[List[str]], new_specs: List[dict]) -> None:
    col = {h: i for i, h in enumerate(levels_header)}
    existing: List[Tuple[str, int, int, int, int]] = []
    new_ids = {str(s["level_id"]) for s in new_specs}
    for row in levels_rows:
        if len(row) <= col["OffsetY"]:
            continue
        lid = row[col["Id"]].strip()
        if lid in new_ids or row[col["Act"]].strip() != "4":
            continue
        try:
            ox, oy = int(row[col["OffsetX"]]), int(row[col["OffsetY"]])
            sx = int(row[col["SizeX"]] or 0)
            sy = int(row[col["SizeY"]] or 0)
        except ValueError:
            continue
        if sx > 0 and sy > 0:
            existing.append((f"{lid}:{row[col['Name']]}", ox, oy, sx, sy))

    placed = list(existing)
    for s in new_specs:
        ox, oy = s["act5_offset"]["x"], s["act5_offset"]["y"]
        sx, sy = s["size_tiles"]
        label = f"{s['level_id']}:{s['display_name']}"
        if ox % 4 != 0 or oy % 4 != 0:
            raise ValueError(f"Arena {label} Act 5 offset ({ox},{oy}) must be 4-aligned")
        if ox + sx >= 13000 or oy + sy >= 13000:
            raise ValueError(f"Arena {label} exceeds 16-bit subtile ceiling")
        for ename, ex, ey, esx, esy in placed:
            if ox < ex + esx and ox + sx > ex and oy < ey + esy and oy + sy > ey:
                raise ValueError(f"Act 5 world overlap between {label} ({ox},{oy},{sx}x{sy}) and {ename} ({ex},{ey},{esx}x{esy})")
        placed.append((label, ox, oy, sx, sy))


def stage_studio_tables_and_strings(manifest: dict, project: StudioProject) -> Dict[Path, bytes]:
    """Stage levels.txt, lvlprest.txt, and source/strings/levels.json updates."""
    arenas = manifest["pinnacle_arenas"]["arenas"]

    # 1) levels.txt (clone Azmodan Core of Arreat row 286 for exact Act 5 preset/portal flags;
    #    insert immediately after Cydaea row 287 so higher-tier map levels 292+ stay in Id order,
    #    and mirror to base/levels.txt so LoD & RotW banks stay identical)
    l_hdr, l_rows = project.read_table("global/excel/levels.txt")
    l_col = {h: i for i, h in enumerate(l_hdr)}
    s2_level_ids = {str(a["level_id"]) for a in arenas}
    l_rows = [
        r for r in l_rows
        if r[l_col["Id"]].strip() not in s2_level_ids and not r[l_col["Name"]].startswith(ARENA_ROW_PREFIX)
    ]
    _check_act5_world_overlap(l_hdr, l_rows, arenas)
    template_lvl = next(r for r in l_rows if r[l_col["Id"]].strip() == "286")
    lvl_insert = next(
        (i + 1 for i, r in enumerate(l_rows) if r[l_col["Id"]].strip() == "287"),
        len(l_rows),
    )

    arena_lvl_rows = []
    for a in arenas:
        row = list(template_lvl)
        skey = a["string_key"]
        updates = {
            "Name": f"{ARENA_ROW_PREFIX}{a['display_name']}",
            "*StringName": a["display_name"],
            "Id": str(a["level_id"]),
            "Act": "4",
            "SizeX": str(a["size_tiles"][0] - 1),
            "SizeY": str(a["size_tiles"][1] - 1),
            "SizeX(N)": str(a["size_tiles"][0] - 1),
            "SizeY(N)": str(a["size_tiles"][1] - 1),
            "SizeX(H)": str(a["size_tiles"][0] - 1),
            "SizeY(H)": str(a["size_tiles"][1] - 1),
            "OffsetX": str(a["act5_offset"]["x"]),
            "OffsetY": str(a["act5_offset"]["y"]),
            "LevelType": str(a["level_type"]),
            "DrlgType": "2",
            "Layer": str(a["automap_layer"]),
            "Vis0": str(a["level_id"]),
            "Warp0": str(manifest["pinnacle_arenas"]["return_portal_lvlwarp"]),
            "SoundEnv": str(a["sound_env"]),
            "LevelName": skey,
            "LevelWarp": f"{skey}Warp",
            "LevelEntry": f"{skey}Entry",
        }
        for k, v in updates.items():
            if k in l_col:
                row[l_col[k]] = v
        arena_lvl_rows.append(row)
    l_rows[lvl_insert:lvl_insert] = arena_lvl_rows
    project.write_table("global/excel/levels.txt", l_hdr, l_rows)
    project.write_table("global/excel/base/levels.txt", l_hdr, l_rows)

    # 2) lvlprest.txt (clone Azmodan Core of Arreat preset row 1311; insert after Cydaea 1312
    #    and mirror to base/lvlprest.txt)
    p_hdr, p_rows = project.read_table("global/excel/lvlprest.txt")
    p_col = {h: i for i, h in enumerate(p_hdr)}
    s2_defs = {str(a["lvlprest_def"]) for a in arenas}
    p_rows = [
        r for r in p_rows
        if r[p_col["Def"]].strip() not in s2_defs and not r[p_col["Name"]].startswith(ARENA_ROW_PREFIX)
    ]
    template_prest = next(r for r in p_rows if r[p_col["Def"]].strip() == "1311")
    prest_insert = next(
        (i + 1 for i, r in enumerate(p_rows) if r[p_col["Def"]].strip() == "1312"),
        len(p_rows),
    )

    arena_prest_rows = []
    for a in arenas:
        row = list(template_prest)
        updates = {
            "Name": f"{ARENA_ROW_PREFIX}{a['display_name']}",
            "Def": str(a["lvlprest_def"]),
            "LevelId": str(a["level_id"]),
            "SizeX": str(a["size_tiles"][0] - 1),
            "SizeY": str(a["size_tiles"][1] - 1),
            "File1": a["ds1_rel"],
            "Dt1Mask": str(a["dt1_mask"]),
        }
        for k, v in updates.items():
            if k in p_col:
                row[p_col[k]] = v
        arena_prest_rows.append(row)
    p_rows[prest_insert:prest_insert] = arena_prest_rows
    project.write_table("global/excel/lvlprest.txt", p_hdr, p_rows)
    project.write_table("global/excel/base/lvlprest.txt", p_hdr, p_rows)

    # 3) source/strings/levels.json (12 keys with empty standardTranslations => 0 bytes in soft mod!)
    str_path = MOD_ROOT / "source/strings/levels.json"
    str_doc = json.loads(str_path.read_text(encoding="utf-8-sig"))
    locales = str_doc["schema"]["locales"]
    wanted_keys = {}
    next_id = STRING_ID_BASE
    for a in arenas:
        skey = a["string_key"]
        name = a["display_name"]
        for k, text in (
            (skey, name),
            (f"{skey}Warp", f"To the {name}"),
            (f"{skey}Entry", f"Entering the {name}"),
        ):
            wanted_keys[k] = (next_id, text)
            next_id += 1

    records = [r for r in str_doc["records"] if r["Key"] not in wanted_keys]
    for k, (sid, text) in wanted_keys.items():
        h = _sha256(text)
        records.append(
            {
                "id": sid,
                "Key": k,
                "translations": {loc: text for loc in locales},
                "standardTranslations": {loc: "" for loc in locales},
                "standardReviewedAgainst": {loc: h for loc in locales},
            }
        )
    str_doc["records"] = records
    return {str_path: studio_dumps(str_doc).encode("utf-8")}


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="Verify all generated arena files & Studio tables match without writing.")
    args = ap.parse_args(argv)

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8-sig"))
    geom_files = build_arena_geometry(manifest)
    project = StudioProject(MOD_ROOT)
    extra_studio_files = stage_studio_tables_and_strings(manifest, project)

    if args.check:
        mismatches = []
        for path, data in sorted({**geom_files, **extra_studio_files}.items()):
            if not path.exists():
                mismatches.append(f"MISSING: {path.relative_to(MOD_ROOT)}")
            elif path.read_bytes() != data:
                mismatches.append(f"DRIFT:   {path.relative_to(MOD_ROOT)}")
        studio_drift = project.check()
        for p in studio_drift:
            mismatches.append(f"STUDIO:  {p.relative_to(MOD_ROOT)}")
        if mismatches:
            for m in mismatches:
                print(m, file=sys.stderr)
            print(f"Arena check FAILED: {len(mismatches)} file(s) out of sync.", file=sys.stderr)
            return 1
        print(f"Arena check PASSED: {len(geom_files)} DS1/HD files + Studio tables/strings verified.")
        return 0

    for path, data in sorted({**geom_files, **extra_studio_files}.items()):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    project.flush()
    print(f"Generated {len(geom_files)} Pinnacle Arena DS1/HD files + updated levels/lvlprest/strings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
