"""Custom modular sunlit Zakarum temple courtyard kit for Fallen Travincal.

Fallen Travincal (body level 180, DrlgType 1, LevelType 22) uses a bespoke set
of 16x16 open-air sunlit temple courtyards with full-height 0x07
(walk + LOS + missile) Travincal stone walls, wide 6-tile arched gateways,
creeping jungle overgrowth, and distinct plaza / colonnade / blood-altar
shrine / arrival / Council exit layouts.

All 38 private lvlprest rows (15 ordinary x 2 variants + 15 blood-altar shrine
theme rooms + 4 arrival plazas + 4 Council exit sanctums) are allocated inside
the existing 50-slot reserved preset band (Def 1115..1152, leaving 1153..1164 as
reserved stubs) so exterior presets (1165..1310) and Azmodan / Cydaea / Season
2 arenas (1311..1316) never shift IDs.
"""
from __future__ import annotations

import copy
import random
import struct
from pathlib import Path

import arenas
import exterior

ROOM_SIZE = 16
GRID_SIZE = ROOM_SIZE + 1  # 17x17 DS1 grid; KillEdge=1 owns tiles 0..15

# Courtyard interior bounds (inclusive) inside [0..15]:
# Walls sit on BACK=2 (north/west edges) and FRONT=14 (south/east edges),
# leaving a 2-tile exterior jungle/masonry margin on every closed side so
# unconnected adjacent rooms are separated by two full 0x07 stone walls and
# 4 full tiles (20 subtiles = 40 HD units) of void.
BACK = 2
FRONT = 14
GATE_LO = 5
GATE_HI = 10  # 6-tile-wide gateway (tiles 5..10; 29 walkable subtiles)

# Stock LevelType 22 (Act 3 - Kurast) preset ranges swapped for body 180.
STOCK_ORDINARY_FIRST = 754  # 754..768 (15 masks, W=1, E=2, S=4, N=8)
STOCK_THEME_FIRST = 769     # 769..783 (15 masks, DRLGMAZE_AddThemeRooms)
STOCK_PREV_FIRST = 784      # 784..787 (W, E, S, N arrival plazas)
STOCK_NEXT_FIRST = 788      # 788..791 (W, E, S, N Council exit sanctums)
PRESET_COUNT = 38           # 15 + 15 + 4 + 4 (fits inside 50 reserved stubs)

DOOR_W = 1
DOOR_E = 2
DOOR_S = 4
DOOR_N = 8

SPECIAL_DOORS = (
    ("w", DOOR_W),
    ("e", DOOR_E),
    ("s", DOOR_S),
    ("n", DOOR_N),
)

# LevelType 22 DT1 mask matching stock Meph/Travincal wall & floor sets:
# Kurast/Floors (bit 3 = 8) | Travincal/Floors (bit 12 = 4096) |
# Travincal/Terraces (bit 14 = 16384) | Travincal/Walls (bit 15 = 32768).
TRAV_COURTYARD_DT1_MASK = 53256
TRAV_COURTYARD_DT1S = [
    r"\d2\data\global\tiles\act3\kurast\floors.dt1",
    r"\d2\data\global\tiles\act3\travincal\floors.dt1",
    r"\d2\data\global\tiles\act3\travincal\terraces.dt1",
    r"\d2\data\global\tiles\act3\travincal\walls.dt1",
]
TRAV_COURTYARD_SCENES = ("travn", "travs", "travnw")
TRAV_COURTYARD_BIOME = "data/hd/env/biome/act3_travincal_outdoors.json"

# DS1 cells:
# - Floors: Kurast/Floors.dt1 main 20 subs 0..2 and Travincal/Floors.dt1 main 46
#   subs 16/18/19/20 (all zero-collision open stone plaza tiles).
# - Walls: Travincal/Walls.dt1 main 48 (0x3000081 | sub<<8): EVERY subtile of
#   orients 1, 2, 3, 5, 6, 7 sets 0x07 (walk + LOS + missile blocking).
# - Columns: Travincal/Floors.dt1 main 46 sub 0 orient 12 (3x3 subtile pillar).
FLOOR_PLAZA = 0x14000C2
FLOOR_STONE_VARIANTS = (
    0x14000C2, 0x14000C2, 0x14000C2,
    0x14001C2, 0x14002C2,
    0x2E010C2, 0x2E012C2, 0x2E013C2,
)
FLOOR_CAUSEWAY = 0x2E010C2
WALL_STONE = 0x3000081
COLUMN_STONE = 0x2E00081

ORIENT_LEFT = 1
ORIENT_TOP = 2
ORIENT_CORNER = 3
ORIENT_SE_POST = 7
ORIENT_WARP_L = 10
ORIENT_WARP_R = 11
ORIENT_COLUMN = 12

# Act 3 objpreset indices (remapped to Act 5 via object_presets.remap).
OBJ_JUNGLE_BRAZIER = 0       # JungleBrazier (Act 3)
OBJ_DURANCE_BRAZIER = 4      # FloorBrazier (Act 3)
OBJ_UNFOLDING_STAIR_R = 14   # UnfoldingStairRight (objects.txt 195, OpenWarp=1)

# Entry / Exit warp & object placement inside sub-room (1, 1) (tiles 8..15,
# subtiles 40..79) so warp tile, OpenWarp object, and ExitWalk all share the
# same 8x8 D2R sub-room when bSingleRoom is false (16x16 rooms).
ENTRY_WARP_TILE = (9, 9)
ENTRY_LANDING_TILE = (10, 10)
EXIT_WARP_TILE = (10, 10)
EXIT_STAIR_SUBTILE = (EXIT_WARP_TILE[0] * 5 - 1, EXIT_WARP_TILE[1] * 5 - 2)  # (49, 48)

UNIT_SCALE = {"x": 1.0, "y": 1.0, "z": 1.0}


def mask_label(mask: int) -> str:
    parts = []
    if mask & DOOR_N:
        parts.append("n")
    if mask & DOOR_S:
        parts.append("s")
    if mask & DOOR_E:
        parts.append("e")
    if mask & DOOR_W:
        parts.append("w")
    return "".join(parts) or "none"


def _strip_physics(entity: dict) -> dict:
    entity["components"] = [
        c for c in entity["components"]
        if c.get("type") != "PhysicsBodyDefinitionComponent"
    ]
    return entity


def _add_ground(scene: arenas.Scene, key: str, x: float, z: float,
                yaw: float = 0.0, y: float = 0.0, scale=UNIT_SCALE,
                keep_physics: bool = False) -> dict:
    ent = scene.add(key, x, z, yaw=yaw, y=y, scale=scale)
    if not keep_physics:
        _strip_physics(ent)
    return ent


def _wall_h_hd(scene: arenas.Scene, tx: int, line: int, *,
               pillar: bool = False, pilaster: bool = False,
               front_side: bool = False) -> None:
    """Place a 10-unit horizontal sunlit Travincal stone wall segment along
    tile (tx, line) (blocking z = 10*line), finished on both north/south faces."""
    x0 = 10.0 * tx
    z0 = 10.0 * line
    # North-facing and south-facing back-to-back weathered stone wall segments
    # spanning x=[x0, x0+10], z=[z0+0.1, z0+2.9], seated flush at y=0.0.
    scene.add("wall_stone01.model", x0, z0 + 3.0, yaw=270.0, y=0.0, scale=UNIT_SCALE)
    scene.add("wall_stone01.model", x0 + 10.0, z0, yaw=90.0, y=0.0, scale=UNIT_SCALE)
    scene.add("spikes_stone01.model", x0, z0 + 3.0, yaw=270.0, y=0.0, scale=UNIT_SCALE)
    if pillar:
        scene.add("round_pillar_stone01.model", x0 + 1.5, z0 + 1.5, yaw=270.0, y=0.0, scale=UNIT_SCALE)
        scene.add("pillar_top_stone01.model", x0 + 1.5, z0 + 1.5, yaw=270.0, y=0.0, scale=UNIT_SCALE)
    elif pilaster and not front_side:
        scene.add("square_pillar_stone01.model", x0 + 3.5, z0 + 4.5, yaw=270.0, y=0.0, scale=UNIT_SCALE)


def _wall_v_hd(scene: arenas.Scene, line: int, ty: int, *,
               pillar: bool = False, pilaster: bool = False,
               front_side: bool = False) -> None:
    """Place a 10-unit vertical sunlit Travincal stone wall segment along
    tile (line, ty) (blocking x = 10*line), finished on both west/east faces."""
    x0 = 10.0 * line
    z0 = 10.0 * ty
    scene.add("wall_stone01.model", x0 + 3.0, z0 + 10.0, yaw=0.0, y=0.0, scale=UNIT_SCALE)
    scene.add("wall_stone01.model", x0, z0, yaw=180.0, y=0.0, scale=UNIT_SCALE)
    scene.add("spikes_stone01.model", x0 + 3.0, z0 + 10.0, yaw=0.0, y=0.0, scale=UNIT_SCALE)
    if pillar:
        scene.add("round_pillar_stone01.model", x0 + 1.5, z0 + 1.5, yaw=0.0, y=0.0, scale=UNIT_SCALE)
        scene.add("pillar_top_stone01.model", x0 + 1.5, z0 + 1.5, yaw=0.0, y=0.0, scale=UNIT_SCALE)
    elif pilaster and not front_side:
        scene.add("square_pillar_stone01.model", x0 + 4.5, z0 + 3.5, yaw=0.0, y=0.0, scale=UNIT_SCALE)


def _corner_tower_hd(scene: arenas.Scene, cx: int, cy: int, yaw: float,
                     front_side: bool = False) -> None:
    x = 10.0 * cx + 1.5
    z = 10.0 * cy + 1.5
    scene.add("round_pillar_stone01.model", x, z, yaw=yaw, y=0.0, scale=UNIT_SCALE)
    if front_side:
        # Use WallTransparency-enabled stone cap on south/east corners so front
        # corners fade seamlessly alongside their walls when walking behind them.
        scene.add("pillar_top_stone01.model", x, z, yaw=yaw, y=0.0, scale=UNIT_SCALE)
    else:
        _add_ground(scene, "pillar_top_corner_stone_ext01.model", x, z, yaw=yaw, y=0.0, scale=UNIT_SCALE)


def _jamb_pillar_hd(scene: arenas.Scene, tx: int, ty: int, yaw: float) -> None:
    x = 10.0 * tx + 1.5
    z = 10.0 * ty + 1.5
    scene.add("round_pillar_stone01.model", x, z, yaw=yaw, y=0.0, scale=UNIT_SCALE)
    scene.add("pillar_top_stone01.model", x, z, yaw=yaw, y=0.0, scale=UNIT_SCALE)
    _add_ground(scene, "spikes_stone01.model", x, z, yaw=yaw, y=0.0, scale=UNIT_SCALE)


def _interior_pillar(room: arenas.Room, scene: arenas.Scene, tx: int, ty: int, *,
                     ornate: bool = False) -> None:
    room.set_wall(tx, ty, ORIENT_COLUMN, COLUMN_STONE)
    x = 10.0 * tx + 3.0
    z = 10.0 * ty + 3.0
    scene.add("round_pillar_stone01.model", x, z, yaw=0.0, y=0.0, scale=UNIT_SCALE)
    scene.add("pillar_top_stone01.model", x, z, yaw=0.0, y=0.0, scale=UNIT_SCALE)
    _add_ground(scene, "spikes_stone01.model", x + 0.5, z - 0.5, yaw=0.0, y=0.0, scale=UNIT_SCALE)
    if ornate:
        _add_ground(scene, "kurast_gold_ornate01.model", x, z + 2.5, yaw=0.0, y=0.02, scale=UNIT_SCALE)


def _build_perimeter(room: arenas.Room, scene: arenas.Scene, mask: int,
                     rng: random.Random, brazier_act5: int) -> None:
    """Build airtight 0x07 Travincal stone perimeter walls, 6-tile sunlit
    gateways, corner towers, gateway braziers, and exterior jungle foliage."""
    open_n = bool(mask & DOOR_N)
    open_s = bool(mask & DOOR_S)
    open_w = bool(mask & DOOR_W)
    open_e = bool(mask & DOOR_E)

    # ---- Walkable courtyard floor (2..13 x 2..13) + open gateway avenues ---
    for y in range(BACK, FRONT):
        for x in range(BACK, FRONT):
            on_cross = (GATE_LO <= x <= GATE_HI) or (GATE_LO <= y <= GATE_HI)
            cell = FLOOR_CAUSEWAY if (on_cross and rng.random() < 0.35) else rng.choice(FLOOR_STONE_VARIANTS)
            room.set_floor(x, y, cell)
    if open_n:
        for y in range(0, BACK):
            for x in range(GATE_LO, GATE_HI + 1):
                room.set_floor(x, y, FLOOR_CAUSEWAY if x in (7, 8) else FLOOR_PLAZA)
    if open_s:
        for y in range(FRONT, ROOM_SIZE):
            for x in range(GATE_LO, GATE_HI + 1):
                room.set_floor(x, y, FLOOR_CAUSEWAY if x in (7, 8) else FLOOR_PLAZA)
    if open_w:
        for y in range(GATE_LO, GATE_HI + 1):
            for x in range(0, BACK):
                room.set_floor(x, y, FLOOR_CAUSEWAY if y in (7, 8) else FLOOR_PLAZA)
    if open_e:
        for y in range(GATE_LO, GATE_HI + 1):
            for x in range(FRONT, ROOM_SIZE):
                room.set_floor(x, y, FLOOR_CAUSEWAY if y in (7, 8) else FLOOR_PLAZA)

    # ---- DS1 0x07 stone perimeter walls & gateway throat walls -------------
    # NW corner (2, 2): both north and west walls.
    room.set_wall(BACK, BACK, ORIENT_CORNER, WALL_STONE)
    _corner_tower_hd(scene, BACK, BACK, 0.0)
    _wall_h_hd(scene, BACK, BACK)
    _wall_v_hd(scene, BACK, BACK)

    # North wall along y = BACK (x = 3..13)
    if not open_n:
        for x in range(BACK + 1, FRONT):
            sub = 2 if (x % 2 == 0) else 3
            room.set_wall(x, BACK, ORIENT_TOP, WALL_STONE | (sub << 8))
            _wall_h_hd(scene, x, BACK, pillar=(x % 2 == 0), pilaster=(x % 4 == 1))
    else:
        for x in range(BACK + 1, GATE_LO):
            room.set_wall(x, BACK, ORIENT_TOP, WALL_STONE | ((2 if x % 2 == 0 else 3) << 8))
            _wall_h_hd(scene, x, BACK, pillar=(x % 2 == 0))
        # Jamb corner (5, 2) seals subtile (25, 10) where N wall meets N gateway W wall.
        room.set_wall(GATE_LO, BACK, ORIENT_SE_POST, WALL_STONE)
        for x in range(GATE_HI + 1, FRONT):
            room.set_wall(x, BACK, ORIENT_TOP, WALL_STONE | ((2 if x % 2 == 0 else 3) << 8))
            _wall_h_hd(scene, x, BACK, pillar=(x % 2 == 0))
        # North gateway passage walls (y = 0..1 at x = 5 and x = 11)
        for y in range(0, BACK):
            room.set_wall(GATE_LO, y, ORIENT_LEFT, WALL_STONE | ((2 if y % 2 == 0 else 3) << 8))
            room.set_wall(GATE_HI + 1, y, ORIENT_LEFT, WALL_STONE | ((2 if y % 2 == 0 else 3) << 8))
            _wall_v_hd(scene, GATE_LO, y, pillar=(y == 0))
            _wall_v_hd(scene, GATE_HI + 1, y, pillar=(y == 0), front_side=True)
        _jamb_pillar_hd(scene, GATE_LO, BACK, 270.0)
        _jamb_pillar_hd(scene, GATE_HI + 1, BACK, 270.0)
        _add_ground(scene, "kurast_gold_ornate01.model", 10.0 * GATE_LO + 3.0, 10.0 * BACK + 3.5, yaw=0.0, y=0.02)
        _add_ground(scene, "kurast_gold_ornate01.model", 10.0 * (GATE_HI + 1) - 1.5, 10.0 * BACK + 3.5, yaw=0.0, y=0.02)
        room.add_object(2, brazier_act5, 5 * (GATE_LO - 1) + 2, 5 * (BACK + 1) + 2)
        room.add_object(2, brazier_act5, 5 * (GATE_HI + 1) + 2, 5 * (BACK + 1) + 2)

    # West wall along x = BACK (y = 3..13)
    if not open_w:
        for y in range(BACK + 1, FRONT):
            sub = 2 if (y % 2 == 0) else 3
            room.set_wall(BACK, y, ORIENT_LEFT, WALL_STONE | (sub << 8))
            _wall_v_hd(scene, BACK, y, pillar=(y % 2 == 0), pilaster=(y % 4 == 1))
    else:
        for y in range(BACK + 1, GATE_LO):
            room.set_wall(BACK, y, ORIENT_LEFT, WALL_STONE | ((2 if y % 2 == 0 else 3) << 8))
            _wall_v_hd(scene, BACK, y, pillar=(y % 2 == 0))
        # Jamb corner (2, 5) seals subtile (10, 25).
        room.set_wall(BACK, GATE_LO, ORIENT_SE_POST, WALL_STONE)
        for y in range(GATE_HI + 1, FRONT):
            room.set_wall(BACK, y, ORIENT_LEFT, WALL_STONE | ((2 if y % 2 == 0 else 3) << 8))
            _wall_v_hd(scene, BACK, y, pillar=(y % 2 == 0))
        for x in range(0, BACK):
            room.set_wall(x, GATE_LO, ORIENT_TOP, WALL_STONE | ((2 if x % 2 == 0 else 3) << 8))
            room.set_wall(x, GATE_HI + 1, ORIENT_TOP, WALL_STONE | ((2 if x % 2 == 0 else 3) << 8))
            _wall_h_hd(scene, x, GATE_LO, pillar=(x == 0))
            _wall_h_hd(scene, x, GATE_HI + 1, pillar=(x == 0), front_side=True)
        _jamb_pillar_hd(scene, BACK, GATE_LO, 0.0)
        _jamb_pillar_hd(scene, BACK, GATE_HI + 1, 0.0)
        _add_ground(scene, "kurast_gold_ornate01.model", 10.0 * BACK + 3.5, 10.0 * GATE_LO + 3.0, yaw=90.0, y=0.02)
        _add_ground(scene, "kurast_gold_ornate01.model", 10.0 * BACK + 3.5, 10.0 * (GATE_HI + 1) - 1.5, yaw=90.0, y=0.02)
        room.add_object(2, brazier_act5, 5 * (BACK + 1) + 2, 5 * (GATE_LO - 1) + 2)
        room.add_object(2, brazier_act5, 5 * (BACK + 1) + 2, 5 * (GATE_HI + 1) + 2)

    # South wall along y = FRONT (x = 2..13)
    if not open_s:
        for x in range(BACK, FRONT):
            sub = 2 if (x % 2 == 0) else 3
            room.set_wall(x, FRONT, ORIENT_TOP, WALL_STONE | (sub << 8))
            _wall_h_hd(scene, x, FRONT, pillar=(x % 2 == 0 and x > BACK), front_side=True)
    else:
        for x in range(BACK, GATE_LO):
            room.set_wall(x, FRONT, ORIENT_TOP, WALL_STONE | ((2 if x % 2 == 0 else 3) << 8))
            _wall_h_hd(scene, x, FRONT, pillar=(x % 2 == 0 and x > BACK), front_side=True)
        for y in range(FRONT, ROOM_SIZE):
            room.set_wall(GATE_LO, y, ORIENT_LEFT, WALL_STONE | ((2 if y % 2 == 0 else 3) << 8))
            _wall_v_hd(scene, GATE_LO, y, pillar=(y == ROOM_SIZE - 1), front_side=True)
        # (11, 14) owns both the south wall going east and gateway east wall going south.
        room.set_wall(GATE_HI + 1, FRONT, ORIENT_CORNER, WALL_STONE)
        room.set_wall(GATE_HI + 1, FRONT + 1, ORIENT_LEFT, WALL_STONE | (3 << 8))
        _wall_h_hd(scene, GATE_HI + 1, FRONT, front_side=True)
        _wall_v_hd(scene, GATE_HI + 1, FRONT, front_side=True)
        _wall_v_hd(scene, GATE_HI + 1, FRONT + 1, pillar=True, front_side=True)
        for x in range(GATE_HI + 2, FRONT):
            room.set_wall(x, FRONT, ORIENT_TOP, WALL_STONE | ((2 if x % 2 == 0 else 3) << 8))
            _wall_h_hd(scene, x, FRONT, pillar=(x % 2 == 0), front_side=True)
        _jamb_pillar_hd(scene, GATE_LO, FRONT, 270.0)
        _jamb_pillar_hd(scene, GATE_HI + 1, FRONT, 270.0)
        room.add_object(2, brazier_act5, 5 * (GATE_LO - 1) + 2, 5 * (FRONT - 2) + 2)
        room.add_object(2, brazier_act5, 5 * (GATE_HI + 1) + 2, 5 * (FRONT - 2) + 2)

    # East wall along x = FRONT (y = 2..13)
    if not open_e:
        for y in range(BACK, FRONT):
            sub = 2 if (y % 2 == 0) else 3
            room.set_wall(FRONT, y, ORIENT_LEFT, WALL_STONE | (sub << 8))
            _wall_v_hd(scene, FRONT, y, pillar=(y % 2 == 0 and y > BACK), front_side=True)
    else:
        for y in range(BACK, GATE_LO):
            room.set_wall(FRONT, y, ORIENT_LEFT, WALL_STONE | ((2 if y % 2 == 0 else 3) << 8))
            _wall_v_hd(scene, FRONT, y, pillar=(y % 2 == 0 and y > BACK), front_side=True)
        for x in range(FRONT, ROOM_SIZE):
            room.set_wall(x, GATE_LO, ORIENT_TOP, WALL_STONE | ((2 if x % 2 == 0 else 3) << 8))
            _wall_h_hd(scene, x, GATE_LO, pillar=(x == ROOM_SIZE - 1), front_side=True)
        # (14, 11) owns both the east wall going south and gateway south wall going east.
        room.set_wall(FRONT, GATE_HI + 1, ORIENT_CORNER, WALL_STONE)
        room.set_wall(FRONT + 1, GATE_HI + 1, ORIENT_TOP, WALL_STONE | (3 << 8))
        _wall_v_hd(scene, FRONT, GATE_HI + 1, front_side=True)
        _wall_h_hd(scene, FRONT, GATE_HI + 1, front_side=True)
        _wall_h_hd(scene, FRONT + 1, GATE_HI + 1, pillar=True, front_side=True)
        for y in range(GATE_HI + 2, FRONT):
            room.set_wall(FRONT, y, ORIENT_LEFT, WALL_STONE | ((2 if y % 2 == 0 else 3) << 8))
            _wall_v_hd(scene, FRONT, y, pillar=(y % 2 == 0), front_side=True)
        _jamb_pillar_hd(scene, FRONT, GATE_LO, 0.0)
        _jamb_pillar_hd(scene, FRONT, GATE_HI + 1, 0.0)
        room.add_object(2, brazier_act5, 5 * (FRONT - 2) + 2, 5 * (GATE_LO - 1) + 2)
        room.add_object(2, brazier_act5, 5 * (FRONT - 2) + 2, 5 * (GATE_HI + 1) + 2)

    # SE corner (14, 14) seals exact corner subtile (70, 70) + NE/SW/SE towers.
    room.set_wall(FRONT, FRONT, ORIENT_SE_POST, WALL_STONE)
    _corner_tower_hd(scene, FRONT, BACK, 90.0, front_side=True)
    _corner_tower_hd(scene, BACK, FRONT, 270.0, front_side=True)
    _corner_tower_hd(scene, FRONT, FRONT, 180.0, front_side=True)

    # ---- Stone causeway stamps along open gateways & courtyard center ------
    causeway_scl = {"x": 58.0, "y": 16.0, "z": 58.0}
    _add_ground(scene, "act3_travincal_outdoor_stonepath01_causeway_STAMP.texture",
                80.0, 80.0, yaw=rng.choice((0.0, 90.0, 180.0, 270.0)), y=0.0, scale=causeway_scl)
    if open_n:
        _add_ground(scene, "act3_travincal_outdoor_stonepath01_causeway_STAMP.texture",
                    80.0, 25.0, yaw=0.0, y=0.0, scale={"x": 54.0, "y": 16.0, "z": 48.0})
    if open_s:
        _add_ground(scene, "act3_travincal_outdoor_stonepath01_causeway_STAMP.texture",
                    80.0, 135.0, yaw=0.0, y=0.0, scale={"x": 54.0, "y": 16.0, "z": 48.0})
    if open_w:
        _add_ground(scene, "act3_travincal_outdoor_stonepath01_causeway_STAMP.texture",
                    25.0, 80.0, yaw=90.0, y=0.0, scale={"x": 54.0, "y": 16.0, "z": 48.0})
    if open_e:
        _add_ground(scene, "act3_travincal_outdoor_stonepath01_causeway_STAMP.texture",
                    135.0, 80.0, yaw=90.0, y=0.0, scale={"x": 54.0, "y": 16.0, "z": 48.0})

    # ---- Jungle overgrowth along wall feet and outside closed walls --------
    plants = ("cinchona02.model", "act3_clover01.model", "act3_epiphyte01.model",
              "act3_fern01.model", "act3_fern04.model", "act3_fern07.model")
    for t in (3, 12):
        _add_ground(scene, rng.choice(plants), 10.0 * t + rng.uniform(1, 7), 10.0 * BACK + 5.5,
                    yaw=rng.uniform(0, 360), y=0.0)
        _add_ground(scene, rng.choice(plants), 10.0 * BACK + 5.5, 10.0 * t + rng.uniform(1, 7),
                    yaw=rng.uniform(0, 360), y=0.0)
    if not open_n:
        for tx in (4, 8, 12):
            _add_ground(scene, "act3_ivy_climbing02.model", 10.0 * tx + 5.0, 10.0 * BACK + 3.2,
                        yaw=0.0, y=0.0)
            _add_ground(scene, "pf_foliage_ferns05.json", 10.0 * tx + 5.0, 10.0,
                        yaw=rng.uniform(0, 360), y=0.0)
    if not open_w:
        for ty in (4, 8, 12):
            _add_ground(scene, "act3_ivy_climbing02.model", 10.0 * BACK + 3.2, 10.0 * ty + 5.0,
                        yaw=90.0, y=0.0)
            _add_ground(scene, "pf_foliage_ferns05.json", 10.0, 10.0 * ty + 5.0,
                        yaw=rng.uniform(0, 360), y=0.0)
    if not open_s:
        for tx in (4, 8, 12):
            _add_ground(scene, "pf_foliage_ferns05.json", 10.0 * tx + 5.0, 150.0,
                        yaw=rng.uniform(0, 360), y=0.0)
    if not open_e:
        for ty in (4, 8, 12):
            _add_ground(scene, "pf_foliage_ferns05.json", 150.0, 10.0 * ty + 5.0,
                        yaw=rng.uniform(0, 360), y=0.0)

    # Jungle cypress trees tucked into completely closed exterior corners only.
    if not open_n and not open_w:
        _add_ground(scene, "pf_act3_tree_cypress02_02.json", 8.0, 8.0, yaw=rng.uniform(0, 360), y=0.0)
    if not open_n and not open_e:
        _add_ground(scene, "pf_act3_tree_cypress02_02.json", 152.0, 8.0, yaw=rng.uniform(0, 360), y=0.0)
    if not open_s and not open_w:
        _add_ground(scene, "pf_act3_tree_cypress02_02.json", 8.0, 152.0, yaw=rng.uniform(0, 360), y=0.0)

    # Sunlit Zakarum courtyard atmosphere (motes, drifting leaves, light mist).
    for fx, count, y in (
        ("FX_Act3Travincal_Motes_30x30.particles", 3, 6.0),
        ("FX_Act3Travincal_Leaves_30x30.particles", 3, 2.0),
        ("FX_Act3Travincal_Fog_20x20.particles", 2, 0.0),
    ):
        for _ in range(count):
            _add_ground(scene, fx, rng.uniform(35.0, 125.0), rng.uniform(35.0, 125.0), y=y)


def _dress_plaza(room: arenas.Room, scene: arenas.Scene, mask: int,
                 rng: random.Random, floor_brazier: int) -> None:
    """Variant 1 (File1): Open sunlit Zakarum stone plaza with golden floor trim,
    corner offerings, and wide unobstructed combat lanes."""
    # Golden stone trim outlining the central 4x4 ceremonial square (tiles 6..9).
    for t in (6, 8):
        _add_ground(scene, "trim_stone_a.model", 10.0 * t + 5.0, 58.0, yaw=0.0, y=0.0)
        _add_ground(scene, "trim_stone_a.model", 10.0 * t + 5.0, 102.0, yaw=0.0, y=0.0)
        _add_ground(scene, "trim_stone_a.model", 58.0, 10.0 * t + 5.0, yaw=90.0, y=0.0)
        _add_ground(scene, "trim_stone_a.model", 102.0, 10.0 * t + 5.0, yaw=90.0, y=0.0)
    for x, z, yaw in ((60.0, 60.0, 0.0), (100.0, 60.0, 90.0),
                      (60.0, 100.0, 270.0), (100.0, 100.0, 180.0)):
        _add_ground(scene, "trim_detail01.model", x, z, yaw=yaw, y=0.05)

    # Corner floor braziers (tucked cleanly into courtyard corners 3..4 / 11..12).
    if not (mask & (DOOR_N | DOOR_W)):
        room.add_object(2, floor_brazier, 5 * 3 + 2, 5 * 3 + 2)
    if not (mask & (DOOR_S | DOOR_E)):
        room.add_object(2, floor_brazier, 5 * 12 + 2, 5 * 12 + 2)
    room.add_object(2, floor_brazier, 5 * 4 + 2, 5 * 11 + 2)
    room.add_object(2, floor_brazier, 5 * 11 + 2, 5 * 4 + 2)

    # Zakarum idols & offering bowls near closed walls.
    for cx, cz in ((36.0, 36.0), (124.0, 36.0), (36.0, 124.0)):
        _add_ground(scene, rng.choice(("idol01.model", "idol02.model", "idol03.model")),
                    cx, cz, yaw=rng.uniform(0, 360), y=0.0)
        _add_ground(scene, rng.choice(("bowl01.model", "bowl04.model")),
                    cx + rng.uniform(-4, 4), cz + rng.uniform(-4, 4), yaw=rng.uniform(0, 360), y=0.0)
    _add_ground(scene, "act3_kurast_dirt_interior01_STAMP.texture",
                rng.uniform(45, 115), rng.uniform(45, 115),
                yaw=rng.uniform(0, 360), y=0.0, scale={"x": 38.0, "y": 24.0, "z": 38.0})


def _dress_colonnade(room: arenas.Room, scene: arenas.Scene, mask: int,
                     rng: random.Random, floor_brazier: int) -> None:
    """Variant 2 (File2): Pillared Zakarum temple colonnade with wide 4-tile
    inner lanes and 3-tile perimeter aisles."""
    degree = bin(mask).count("1")
    if degree >= 2:
        # Four symmetrical spiked stone pillars at (5,5), (10,5), (5,10), (10,10).
        for px, py in ((5, 5), (10, 5), (5, 10), (10, 10)):
            _interior_pillar(room, scene, px, py, ornate=True)
            _add_ground(scene, "pf_candles01.json", 10.0 * px + 6.5, 10.0 * py + 6.5,
                        yaw=rng.uniform(0, 360), y=0.0)
    else:
        # Single-door courtyard reliquary: twin flanking pillars + open dais.
        for px, py in ((5, 6), (10, 6)):
            _interior_pillar(room, scene, px, py, ornate=True)
        _add_ground(scene, "pf_candles02.json", 80.0, 80.0, yaw=0.0, y=0.0)
    room.add_object(2, floor_brazier, 5 * 7 + 3, 5 * 5 + 2)
    room.add_object(2, floor_brazier, 5 * 7 + 3, 5 * 10 + 2)
    for cx, cz in ((36.0, 124.0), (124.0, 36.0)):
        _add_ground(scene, "kurast_gold_ornate01.model", cx, cz, yaw=rng.choice((0.0, 90.0)), y=0.02)
        _add_ground(scene, "bowl04.model", cx + 3.0, cz - 2.0, yaw=rng.uniform(0, 360), y=0.0)


def _dress_shrine(room: arenas.Room, scene: arenas.Scene, mask: int,
                  rng: random.Random, floor_brazier: int) -> None:
    """Theme room (769..783): Ornate High Council Blood-Altar Shrine Courtyard
    with wide 6-tile central arena, blood offerings, golden inlays, and candles."""
    for px, py in ((4, 4), (11, 4), (4, 11), (11, 11)):
        _interior_pillar(room, scene, px, py, ornate=True)
    # Blood-soaked sacrificial floor mosaic in the open center.
    _add_ground(scene, "act3_temple_blood_puddle_STAMP.texture", 80.0, 80.0,
                yaw=rng.uniform(0, 360), y=0.0, scale={"x": 42.0, "y": 24.0, "z": 42.0})
    for pf, dx, dz in (("pf_bloodyfloor06.json", -12.0, -8.0),
                       ("pf_bloodyfloor13.json", 12.0, 8.0),
                       ("pf_bloodyfloor18.json", 0.0, 0.0)):
        _add_ground(scene, pf, 80.0 + dx, 80.0 + dz, yaw=rng.uniform(0, 360), y=0.08)
    for x, z, yaw in ((65.0, 65.0, 0.0), (95.0, 65.0, 90.0),
                      (65.0, 95.0, 270.0), (95.0, 95.0, 180.0)):
        _add_ground(scene, "kurast_gold_ornate01.model", x, z, yaw=yaw, y=0.02)
        _add_ground(scene, "pf_candles01.json", x + (3.0 if x < 80 else -3.0),
                    z + (3.0 if z < 80 else -3.0), yaw=yaw, y=0.0)
    for tx, ty in ((6, 6), (9, 6), (6, 9), (9, 9)):
        room.add_object(2, floor_brazier, 5 * tx + 2, 5 * ty + 2)
    for cx, cz in ((36.0, 36.0), (124.0, 124.0)):
        _add_ground(scene, rng.choice(("idol01.model", "idol03.model")), cx, cz,
                    yaw=rng.uniform(0, 360), y=0.0)
        _add_ground(scene, "bowl01.model", cx + 4.0, cz + 2.0, yaw=rng.uniform(0, 360), y=0.0)


def _dress_entry(room: arenas.Room, scene: arenas.Scene, mask: int,
                 rng: random.Random, floor_brazier: int) -> None:
    """Entry Arrival Plaza (784..787): Wide sunlit temple forecourt carrying
    self-linked slot-6 warp at (9, 9) and RED_PORTAL_LANDING (main 33) at (10, 10)."""
    wx, wy = ENTRY_WARP_TILE
    lx, ly = ENTRY_LANDING_TILE
    # Hidden slot-6 self-linked warp (Vis6=180, Warp6=50) + RED_PORTAL_LANDING (main 33).
    room.set_wall(wx, wy, ORIENT_WARP_L, 0x80000081 | (6 << 20))
    room.set_wall(lx, ly, ORIENT_WARP_L, 0x80000081 | (exterior.RED_PORTAL_LANDING << 20))

    # Golden arrival square framing (8..11, 8..11) — 100% open walkable floor.
    for t in (8, 10):
        _add_ground(scene, "trim_stone_a.model", 10.0 * t + 5.0, 78.0, yaw=0.0, y=0.0)
        _add_ground(scene, "trim_stone_a.model", 10.0 * t + 5.0, 122.0, yaw=0.0, y=0.0)
        _add_ground(scene, "trim_stone_a.model", 78.0, 10.0 * t + 5.0, yaw=90.0, y=0.0)
        _add_ground(scene, "trim_stone_a.model", 122.0, 10.0 * t + 5.0, yaw=90.0, y=0.0)
    for tx, ty in ((7, 7), (12, 7), (7, 12), (12, 12)):
        room.add_object(2, floor_brazier, 5 * tx + 2, 5 * ty + 2)
    for x, z, yaw in ((78.0, 78.0, 0.0), (122.0, 78.0, 90.0),
                      (78.0, 122.0, 270.0), (122.0, 122.0, 180.0)):
        _add_ground(scene, "pf_candles02.json", x, z, yaw=yaw, y=0.0)
        _add_ground(scene, "kurast_gold_ornate01.model", x, z, yaw=yaw, y=0.02)
    # Framing columns well back from the arrival pad so landing is wide open.
    for px, py in ((4, 4), (4, 11)):
        _interior_pillar(room, scene, px, py, ornate=True)


def _dress_exit(room: arenas.Room, scene: arenas.Scene, mask: int,
                rng: random.Random, floor_brazier: int, stair_act5: int) -> None:
    """Council Exit Sanctum (788..791): Grand High Council Descent Pavilion
    housing clickable UnfoldingStairRight + slot-0 NoInteract warp (lvlwarp 64)
    leading into the Fallen Travincal Warden Sanctum (level 181)."""
    wx, wy = EXIT_WARP_TILE
    sx, sy = EXIT_STAIR_SUBTILE
    # Exact match to stock TravN: hidden slot-0 orient-11 warp + UnfoldingStairRight at (-1, -2) subtiles.
    room.set_wall(wx, wy, ORIENT_WARP_R, 0x80000081)
    room.add_object(2, stair_act5, sx, sy)

    # Grand ceremonial High Council pavilion surrounding (10, 10) with zero collision clutter.
    cx, cz = 10.0 * wx + 5.0, 10.0 * wy + 5.0
    _add_ground(scene, "act3_temple_blood_puddle_STAMP.texture", cx, cz,
                yaw=0.0, y=0.0, scale={"x": 44.0, "y": 24.0, "z": 44.0})
    _add_ground(scene, "pf_bloodyfloor18.json", cx - 8.0, cz + 6.0, yaw=35.0, y=0.08)
    _add_ground(scene, "pf_bloodyfloor06.json", cx + 10.0, cz - 8.0, yaw=140.0, y=0.08)
    for t in (8, 10, 11):
        _add_ground(scene, "gold_thin01.model", 10.0 * t + 5.0, 82.0, yaw=0.0, y=0.02)
        _add_ground(scene, "gold_thin01.model", 10.0 * t + 5.0, 126.0, yaw=0.0, y=0.02)
    for x, z, yaw in ((82.0, 82.0, 0.0), (126.0, 82.0, 90.0),
                      (82.0, 126.0, 270.0), (126.0, 126.0, 180.0)):
        _add_ground(scene, "kurast_gold_ornate01.model", x, z, yaw=yaw, y=0.02)
        _add_ground(scene, "pf_candles01.json", x, z, yaw=yaw, y=0.0)
        _add_ground(scene, "bowl01.model", x + (4.0 if x < cx else -4.0), z, yaw=yaw, y=0.0)
    # Four blazing braziers spotlighting the descending Council staircase.
    for tx, ty in ((8, 8), (12, 8), (8, 12), (12, 12)):
        room.add_object(2, floor_brazier, 5 * tx + 2, 5 * ty + 2)
    # Ceremonial twin idols + back pillars well clear of (8..12, 8..12).
    for px, py in ((4, 4), (4, 11)):
        _interior_pillar(room, scene, px, py, ornate=True)
    _add_ground(scene, "idol03.model", 42.0, 72.0, yaw=90.0, y=0.0)
    _add_ground(scene, "idol01.model", 42.0, 92.0, yaw=90.0, y=0.0)


def build_room(kit: arenas.Kit, mask: int, role: str, variant: int,
               jungle_brazier: int, floor_brazier: int, stair_act5: int) -> tuple[bytes, bytes]:
    """Build one 16x16 sunlit Travincal courtyard room (DS1 bytes, HD JSON bytes)."""
    seed = 71000 + mask * 131 + {"ordinary": 1, "theme": 37, "entry": 73, "exit": 97}[role] * 17 + variant * 1009
    rng = random.Random(seed)
    # Stamp Act 5 (act=4); every placed object ID is already remapped to Act 5.
    room = arenas.Room(GRID_SIZE, GRID_SIZE, 4, TRAV_COURTYARD_DT1S, void=0)
    # Terrain spans exactly ROOM_SIZE * 10 = 160x160 HD units so adjacent 16x16
    # rooms tile edge-to-edge with zero overlap and zero z-fighting.
    scene = arenas.Scene(kit, TRAV_COURTYARD_BIOME, ROOM_SIZE, ROOM_SIZE)

    _build_perimeter(room, scene, mask, rng, jungle_brazier)

    if role == "ordinary":
        if variant == 1:
            _dress_plaza(room, scene, mask, rng, floor_brazier)
        else:
            _dress_colonnade(room, scene, mask, rng, floor_brazier)
    elif role == "theme":
        _dress_shrine(room, scene, mask, rng, floor_brazier)
    elif role == "entry":
        _dress_entry(room, scene, mask, rng, floor_brazier)
    elif role == "exit":
        _dress_exit(room, scene, mask, rng, floor_brazier, stair_act5)
    else:
        raise ValueError(f"Unknown Travincal courtyard role: {role}")

    return room.to_bytes(), scene.to_bytes()


def generate(api, themes, presets, levels, object_presets) -> tuple[dict[Path, bytes], list[tuple[int, int, int, int]]]:
    """Generate all 38 private Fallen Travincal courtyard lvlprest rows (inside
    reserved Defs 1115..1152), emit 53 DS1+HD pairs, and return (assets, swaps)."""
    trav_plans = [tp for tp in themes if tp["theme"]["key"] == "travincal"]
    if len(trav_plans) != 1:
        raise ValueError(f"Expected exactly 1 travincal theme plan, got {len(trav_plans)}")
    tp = trav_plans[0]
    body_id = tp["body_id"]
    boss_id = tp["boss_id"]
    body_row = levels.find(levels.col("Id"), str(body_id))
    body_type = int(body_row[levels.col("LevelType")])
    if body_type != 22:
        raise ValueError(f"Travincal body {body_id} must have LevelType 22, got {body_type}")

    # Remap the three Act 3 objects into the Act 5 objpreset namespace.
    if object_presets.object_class(3, OBJ_UNFOLDING_STAIR_R) != "UnfoldingStairRight":
        raise ValueError("Travincal UnfoldingStairRight objpreset witness changed")
    jungle_brazier = object_presets.remap(3, OBJ_JUNGLE_BRAZIER)
    floor_brazier = object_presets.remap(3, OBJ_DURANCE_BRAZIER)
    stair_act5 = object_presets.remap(3, OBJ_UNFOLDING_STAIR_R)
    if any(x is None for x in (jungle_brazier, floor_brazier, stair_act5)):
        raise ValueError("Travincal courtyard objects unexpectedly excluded")

    # Build the template specs in exact stock Def order (754..791).
    specs: list[tuple[int, str, int, str, int, int]] = []
    # (stock_def, role, mask, label, files_count, scan_flag)
    for mask in range(1, 16):
        specs.append((STOCK_ORDINARY_FIRST + mask - 1, "ordinary", mask, mask_label(mask), 2, 0))
    for mask in range(1, 16):
        specs.append((STOCK_THEME_FIRST + mask - 1, "theme", mask, mask_label(mask), 1, 0))
    for i, (label, mask) in enumerate(SPECIAL_DOORS):
        specs.append((STOCK_PREV_FIRST + i, "entry", mask, label, 1, 1))
    for i, (label, mask) in enumerate(SPECIAL_DOORS):
        specs.append((STOCK_NEXT_FIRST + i, "exit", mask, label, 1, 1))
    assert len(specs) == PRESET_COUNT

    kit = arenas.Kit("act3/travincal", TRAV_COURTYARD_SCENES, arenas.TERRAIN_SCENE)
    stock_tpl = presets.find(presets.col("Def"), str(STOCK_ORDINARY_FIRST))

    # Locate the first PRESET_COUNT reserved stub rows (1115..1152) and replace
    # them in place so 1153..1164 stay reserved stubs and 1165..1316 never shift.
    c_def = presets.col("Def")
    first_def = api.cfg.RESERVED_PREST_FIRST
    assets: dict[Path, bytes] = {}
    swaps: list[tuple[int, int, int, int]] = []

    for offset, (stock_def, role, mask, label, file_count, scan_flag) in enumerate(specs):
        target_def = first_def + offset
        row_idx = next(
            (i for i, r in enumerate(presets.rows) if r[c_def] == str(target_def)),
            None,
        )
        if row_idx is None:
            raise ValueError(f"Reserved lvlprest Def {target_def} missing for Travincal courtyard")
        if not presets.rows[row_idx][0].startswith(f"{api.cfg.ROW_TAG} reserved preset "):
            raise ValueError(f"lvlprest Def {target_def} is already occupied by {presets.rows[row_idx][0]!r}")

        row = list(stock_tpl)
        api.set_cells(row, presets, {
            "Name": f"{api.cfg.ROW_TAG} Travincal {role} {label}",
            "Def": str(target_def),
            "LevelId": "0",
            "Populate": "1",
            "Logicals": "0",
            "Outdoors": "1",
            "Animate": "0",
            "KillEdge": "1",
            "FillBlanks": "1",
            "SizeX": str(ROOM_SIZE),
            "SizeY": str(ROOM_SIZE),
            "AutoMap": "0",
            "Scan": str(scan_flag),
            "Pops": "0",
            "PopPad": "0",
            "Files": str(file_count),
            "Dt1Mask": str(TRAV_COURTYARD_DT1_MASK),
            **{f"File{i}": "0" for i in range(1, 7)},
        })

        for v in range(1, file_count + 1):
            stem = f"Maps/Travincal/trav_{role}_{label}_{v}"
            ds1_bytes, hd_bytes = build_room(
                kit, mask, role, v, jungle_brazier, floor_brazier, stair_act5
            )
            # Validate warp slots against body level's Vis/Warp columns.
            markers = list(exterior.warp_markers(ds1_bytes))
            if role in ("ordinary", "theme") and markers:
                raise ValueError(f"{stem}: unexpected warp markers {markers}")
            if role == "entry" and markers != [(ENTRY_WARP_TILE[0], ENTRY_WARP_TILE[1], 6)]:
                raise ValueError(f"{stem}: entry warp mismatch {markers}")
            if role == "exit" and markers != [(EXIT_WARP_TILE[0], EXIT_WARP_TILE[1], 0)]:
                raise ValueError(f"{stem}: exit warp mismatch {markers}")
            for _, _, slot in markers:
                dest = int(body_row[levels.col(f"Vis{slot}")] or 0)
                if dest not in (body_id, boss_id) or int(body_row[levels.col(f"Warp{slot}")] or -1) < 0:
                    raise ValueError(f"{stem}: unlinked warp slot {slot} in level {body_id}")

            assets[api.REPO / f"data/global/tiles/{stem}.ds1"] = ds1_bytes
            assets[api.REPO / f"data/hd/env/preset/{stem.lower()}.json"] = hd_bytes
            row[presets.col(f"File{v}")] = stem + ".ds1"

        presets.rows[row_idx] = row
        swaps.append((body_id, body_type, stock_def, target_def))

    return assets, swaps
