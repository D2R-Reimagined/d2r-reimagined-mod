"""Design data for the Reimagined mapping system.

This module is the single source of truth. `generate_maps.py` reads it and
rewrites the generated blocks in data/global/excel/*.txt. Nothing here is
written by hand into the game files - re-run the generator instead.

The static population, baseline combat MF, drops and recipes work without the
plugin. Rolled effects require the matching plugin and generated header.
"""

# --------------------------------------------------------------------------
# Sentinels
# --------------------------------------------------------------------------
# Every generated row is tagged so the generator can remove its own previous
# output and stay idempotent. Nothing else in the mod uses these prefixes.

ROW_TAG = "RMAP"          # levels.txt / lvlmaze.txt / lvlprest.txt Name column
CUBE_TAG = "rmap"         # cubemain.txt description column
ITEM_TAG = "RMap"         # misc.txt name column
AFFIX_TAG = "rmapaffix"   # magicprefix/magicsuffix name column

# --------------------------------------------------------------------------
# Level id allocation (Option B: 10 reusable theme level pairs + 100 reserved stubs)
# --------------------------------------------------------------------------
# The Forsaken Labyrinth occupies 138-165. Maps start immediately after.
# Two active level ids per theme (166-185): a body and a boss room.
# Levels 186-285 hold 100 disabled reserved stubs so Azmodan (286), Cydaea (287),
# and Season 2 Pinnacle arenas (288-291) NEVER shift IDs.

FIRST_LEVEL_ID = 166
RESERVED_LEVEL_FIRST = 186
RESERVED_LEVEL_COUNT = 100
RESERVED_LEVEL_STRING_KEY = "RMapReserved"

# lvlprest.txt Def ids. The labyrinth presets used 1092-1104.
# Option B uses 1105-1114 for the 10 theme boss presets, 1115-1164 for 50
# disabled reserved stubs, and 1165-1310 for the 146 exterior presets so
# Azmodan (1311), Cydaea (1312) and Season 2 arenas (1313-1316) stay fixed.
FIRST_PREST_DEF = 1105
RESERVED_PREST_FIRST = 1115
RESERVED_PREST_COUNT = 50

# monpreset.txt Act 5 slots 58-67 hold the 10 theme Wardens, and slots 68-117
# hold 50 place_nothing stubs so azmodan stays frozen at Act 5 slot 118
# (hardcoded in data/global/tiles/Maps/azmodan_core.ds1).
RESERVED_MONPRESET_COUNT = 50

# Balanced room count offset for shared theme bodies in lvlmaze.txt
# (base + BALANCED_ROOM_TIER_OFFSET * per_tier -> Worldstone 48 rooms, Infernal 26).
BALANCED_ROOM_TIER_OFFSET = 4

# Shared Warden kit tier configuration (T5 unlocks full theme spell kits while
# keeping Sk<n>lvl at base 1 for runtime tier scaling by d2rl-maps).
WARDEN_KIT_UNLOCK_TIER = 5
WARDEN_KIT_BASE_LEVEL = 1

# The native automap save routine uses a fixed 100-entry DWORD directory.
# Layer is an array index, not an extensible level ID. Using 100+ reads past
# that directory and can hang when an area is saved during a transition.
# Both bodies and arenas retain their stock template's layer. Independent
# exploration across tiers needs a separately validated runtime solution.
AUTOMAP_LAYER_COUNT = 100

# --------------------------------------------------------------------------
# World placement
# --------------------------------------------------------------------------
# Every level of an act owns its own rectangle of the act's coordinate space
# (OffsetX/OffsetY/Size, in tiles). Stock D2R never overlaps two of them (the
# only exception is two Act 1 outdoor levels the engine places at run time).
# Maps used to copy the template's offset, so every tier of a theme sat on the
# same rectangle, which in turn sat on a Labyrinth or stock Act 5 level. With a
# T1 and a T5 arena both loaded in one game, the T5 arena showed two Wardens.
# Each map level now gets its own cell past the Labyrinth (which ends at
# y 4137). Unit positions are 16-bit subtiles (5 per tile), so stay well under
# 13107 tiles. generate_maps.py refuses any Act 5 overlap.
MAP_WORLD_ORIGIN = (400, 4300)    # top-left of the 10-theme Option B band (Y=4300..4700)
MAP_BODY_CELL = 220               # bodies are at most 200x200 tiles
MAP_BODY_COLUMNS = 20
MAP_ARENA_CELL = 130              # arena templates are up to 120x120 (custom ones shrink to 23x23)
MAP_ARENA_COLUMNS = 30

# --------------------------------------------------------------------------
# Tiers
# --------------------------------------------------------------------------
# Tiers 1-6 stay in Segment 0 (frozen legacy/v2 IDs and codes); Tiers 7-11
# append in Segment 1 after Azmodan/Cydaea/Season 2 rows. Tier 11 is only
# reachable by corrupting a Tier 10 map with a Horadric Astrolabe.
#
# Area levels span 100-106 so Champions (alvl+2 <= 108) and Uniques/Wardens
# (alvl+3 <= 109) never hit monlvl.txt row 110's Uber/DClone cliff or rows
# 111+ double-scaling, and T1 normal monsters avoid row 99's L-DM=150 spike.

LEGACY_MAX_TIER = 6
MAX_DROP_TIER = 10
CORRUPTED_TIER = 11

MONLVL_BASE_ROW = 110      # the existing flat cap row we scale from
FIRST_MONLVL_ROW = 111     # tier 1 lands here

TIERS = [
    # tier, area level, hp/dmg scale, density, unique min/max, RMap Loot NoDrop, Act 5 (H) Good weight
    # Old T6 (scale 3.0, density 2000, NoDrop 6) lands around T7-T8; T11 is the corrupted cliff.
    {"tier": 1,  "alvl": 100, "scale": 1.20, "density": 1100, "umin": 20, "umax": 26, "loot_nodrop": 36, "loot_good": 5},
    {"tier": 2,  "alvl": 100, "scale": 1.40, "density": 1250, "umin": 22, "umax": 29, "loot_nodrop": 32, "loot_good": 5},
    {"tier": 3,  "alvl": 101, "scale": 1.60, "density": 1400, "umin": 23, "umax": 31, "loot_nodrop": 28, "loot_good": 5},
    {"tier": 4,  "alvl": 101, "scale": 1.80, "density": 1550, "umin": 25, "umax": 34, "loot_nodrop": 24, "loot_good": 5},
    {"tier": 5,  "alvl": 102, "scale": 2.00, "density": 1700, "umin": 27, "umax": 36, "loot_nodrop": 20, "loot_good": 5},
    {"tier": 6,  "alvl": 102, "scale": 2.30, "density": 1850, "umin": 28, "umax": 38, "loot_nodrop": 16, "loot_good": 6},
    {"tier": 7,  "alvl": 103, "scale": 2.65, "density": 1950, "umin": 30, "umax": 40, "loot_nodrop": 12, "loot_good": 7},
    {"tier": 8,  "alvl": 103, "scale": 3.00, "density": 2050, "umin": 32, "umax": 42, "loot_nodrop":  8, "loot_good": 8},
    {"tier": 9,  "alvl": 104, "scale": 3.50, "density": 2150, "umin": 34, "umax": 45, "loot_nodrop":  4, "loot_good": 9},
    {"tier": 10, "alvl": 105, "scale": 4.00, "density": 2250, "umin": 36, "umax": 48, "loot_nodrop":  2, "loot_good": 10},
    # Corrupted. Deliberately a cliff, not a step.
    {"tier": 11, "alvl": 106, "scale": 6.00, "density": 2550, "umin": 40, "umax": 52, "loot_nodrop":  0, "loot_good": 12},
]

TIER_BY_NUM = {spec["tier"]: spec for spec in TIERS}


def tier_area_level(tier: int) -> int:
    return TIER_BY_NUM[tier]["alvl"]

# Experience is held flat across the tier block so tiers scale difficulty and
# loot without turning into an xp ladder. Set to None to let it scale with
# `scale` instead.
MONLVL_FLAT_XP = True

# --------------------------------------------------------------------------
# Themes
# --------------------------------------------------------------------------
# A theme is a maze body plus a Warden arena, each described by an existing
# level whose rows already run in this mod or in stock D2R. Nothing here
# requires the two to be neighbours anywhere else: the generator links them
# itself and validates the link against the tileset's own warp pieces.
#
#   body_template   maze level (DrlgType 1) whose layout and tileset the body
#                   reuses. lvlmaze.txt must carry a row for it.
#   body_exits      (Vis slot, lvlwarp id) pair(s) that become the stairs down
#                   into the arena. Normally exactly one: the arena has a single
#                   return warp, and a second simultaneous way in has no room on
#                   the arena side, which asserts hDungeonRoomOther in the
#                   client on mouse-over (Frozen Depths, 2026-10-06). Set
#                   exclusive_exits=True only for orientation-exclusive tilesets
#                   or stock pieces where at most one exit ever spawns per map
#                   (Durance of Hate LevelType 22: E/N slot 0 vs W/S slot 1;
#                   Highlands cliff caves: N wall 24 slot 4 vs W wall 25 slot 3).
#                   Maze DRLG only places a warp piece when the tileset ships
#                   one for that slot, so these mirror stock transitions.
#
#                   Stock maze routines hardcode stairs-down placement for some
#                   tilesets by level id (Act 2 Tomb only for ids 55-58, Durance
#                   of Hate only for ids 100-101, Act 2/3 Sewers only for stock
#                   ids). Sandswept Tomb (LevelType 17) works via plugin id-56
#                   swapping during special-room placement; Corrupted Durance
#                   (LevelType 22) works via plugin Next-room locking in
#                   special-room POST.
#   arena_template  preset level (DrlgType 2) whose levels.txt/lvlprest.txt
#                   rows supply LevelType, palette, size, Dt1Mask and flags.
#   arena_ds1       the room to clone. A repo path under data/global/tiles/,
#                   or "stock:<path>" for an unmodified D2R file (see
#                   STOCK_DATA). A list selects one file per tier.
#                   "custom:<name>" is a purpose-built room from arenas.py
#                   (DS1 and HD scene generated together); its level size
#                   comes from the room, the rest of the row from
#                   arena_template.
#   arena_return    (Vis slot, lvlwarp id) the arena DS1's warp tile answers
#                   to. The player arrives on that tile and can leave by it.
#   body_entry      (Vis slot, lvlwarp id) the room the cube portal drops the
#                   player in. Its Vis points at the body itself, so the
#                   stairs are a live warp that goes nowhere.
#
#                   Why a warp at all: the red portal lands on the first room
#                   of the level's room list that owns a warp tile whose Vis
#                   slot has a lvlwarp. A body whose only live warp is the
#                   arena stairs therefore starts the player beside the
#                   Warden's door. In game (2026-09-21) D2R picks the special
#                   room whose preset the maze routine ASSIGNED first, not the
#                   first in the room list, so the entry slot is that room
#                   per maze routine:
#                     Baal Temple / Catacombs / Tomb
#                                              Prev, the origin room at the
#                                              level centre; Next is a leaf.
#                     Maggot Lair              Next (trapdoor), then Prev.
#                     Flayer Dungeon           Prev, then Next.
#                     Ice Caves                Prev, then Next, then Down.
#                   Only the origin-room cases guarantee real distance; the
#                   leaf cases give two random leaves, which body_rooms makes
#                   worth walking between.
#   body_presets    optional {lvlprest Def: Def} applied when a body room is
#                   constructed (plugin hook; the maze routine and campaign
#                   levels are untouched). Used where the tileset's first
#                   assigned room is the wrong piece for an arrival point.
#                   Swapped rows must match in size, door side and flags.
#   body_rooms      optional (normal, nightmare, hell) room counts replacing
#                   the template's lvlmaze Rooms before the per-tier growth.
#   body_rooms_per_tier
#                   optional rooms added per tier above 1 (default 4). Room
#                   footprints differ per tileset (Lair 10x10, Ice 16x16), so
#                   this is how themes are kept to a similar walkable area.
#                   Every body is 200x200 tiles, so even 10x10 rooms have space
#                   for a few hundred.
#
# The arena_ds1 must contain at least one monster record: the Warden replaces
# the monster nearest the room centre, which is a known walkable position.

THEMES = [
    {
        "key": "desert",
        "name": "Sandswept Tomb",
        # Act 2 Tomb tileset (LevelType 17, Halls of the Dead 1) instead of
        # Maggot Lair (LevelType 18). Stock Tomb only places its stairs-down
        # room (Next, 448-451) for ids 55-58; the plugin shapes a royal-
        # processional spine (15-20 room walk) in PRE/POST maze hooks and
        # temporarily swaps body 166's level id to 56 so native special-room
        # placement drops the Tomb stairs down onto the tip.
        "body_template": 56,     # Halls of the Dead 1, LevelType 17 Tomb maze
        # Tomb makes the origin room the Prev room (444-447, slot 0, lvlwarp
        # 45), so the portal always arrives on stairs up without DS1 swaps.
        # Next (448-451, slot 4, lvlwarp 46) carries the stairs down into
        # the Warden's sanctum.
        "body_exits": [(4, 46)], # Act 2 Tomb Down: slot 4, as Halls 1 -> 2
        "body_entry": (0, 45),   # Act 2 Tomb Up: slot 0, origin Prev room
        # 24 rooms (16x16 tiles each, ~58k walkable subtiles): the plugin's
        # PRE-stage shaped builder builds 24 rooms before BuildBasicMaze runs
        # (which returns immediately once nRooms >= Rooms), while keeping a
        # playable 24-room fallback if the plugin ever aborts before attaching.
        "body_rooms": (24, 24, 24),
        "body_rooms_per_tier": 0,
        # Merge 1000 is required for exact ring closing in the plugin builder.
        "body_merge": 1000,
        # The Warden's sanctum is purpose-built (arenas.py): a 26x26 tomb hall
        # in the Tomb tileset. Level 138 only supplies the row: LevelType 17,
        # Dt1Mask 639 and the slot-2 red portal (lvlwarp 83) the room keeps.
        "arena_template": 138,
        "arena_ds1": "custom:sandswept",
        "arena_return": (2, 83),
    },
    {
        "key": "kurast",
        "name": "Corrupted Durance",
        # Durance of Hate, LevelType 22 (12x12 rooms, 8-tile doorways). Stock
        # PlaceAct3MephistoStuff only places Next stairs for ids 100-101, so
        # the maps plugin locks one Durance Next room (788-791) in special-room
        # POST alongside its Necklace maze builder. Only one Prev room and one
        # Next room ever spawn per map; each orientation uses one of two
        # mutually exclusive wall slots (matching stock levels 100-101):
        #   Next (788-791): E/N -> slot 0 (lvlwarp 67), W/S -> slot 1 (lvlwarp 68)
        #   Prev (784-787): E/N -> slot 2 (lvlwarp 65), W/S -> slot 3 (lvlwarp 66)
        "body_template": 101,    # Durance of Hate 2, LevelType 22 maze
        "body_exits": [(0, 67), (1, 68)],  # Act 3 Mephisto Down L / Down R (exclusive)
        "exclusive_exits": True,
        "body_entry": (2, 65),   # Act 3 Mephisto Up L (primary entry)
        "body_entries": [(2, 65), (3, 66)], # Act 3 Mephisto Up L / Up R (Prev rooms)
        # 20 + BALANCED_ROOM_TIER_OFFSET(4) * per_tier(2) = 28 rooms of 12x12
        # (~2,450 walkable tiles, supporting a 15-20 room Necklace walk).
        "body_rooms": (20, 20, 20),
        "body_merge": 1000,
        # The Warden's council chamber is purpose-built (arenas.py), 20x20 in
        # the Durance of Hate's tiles. Durance of Hate 3 (102) supplies the
        # row: LevelType 22, Dt1Mask 53256 and slot 2 = Mephisto Up (lvlwarp
        # 65), the stock Durance 2 -> 3 stairs, on the room's west wall.
        "arena_template": 102,
        "arena_ds1": "custom:durance",
        "arena_return": (2, 65),
    },
    {
        "key": "catacombs",
        "name": "Forsaken Catacombs",
        "body_template": 157,    # Forsaken Labyrinth 19, LevelType 10 maze
        "body_merge": 1000,
        "body_exits": [(1, 18)], # Act 1 Catacombs Down
        # Catacombs makes the origin room the Prev room: level centre.
        "body_entry": (0, 17),   # Act 1 Catacombs Up (as Catacombs 2 -> 1)
        # The Warden's ossuary chapel is purpose-built (arenas.py), 20x20 in
        # the Catacombs' own tiles. Catacombs 4 (37, Andariel's Lair)
        # supplies the level: LevelType 10, Dt1Mask 57 (base walls, stairs
        # up, floor) and slot 0 = Catacombs Up (lvlwarp 17), the stock
        # Catacombs 3 -> 4 transition the body's stairs down already use.
        "arena_template": 37,
        "arena_ds1": "custom:catacombs",
        "arena_return": (0, 17),
    },
    {
        "key": "frozen",
        "name": "Frozen Depths",
        "body_template": 159,    # Forsaken Labyrinth 21, LevelType 33 maze
        # Pinned so Labyrinth floor tuning doesn't resize this map.
        "body_rooms": (12, 18, 36),
        # Merge 1000 guarantees rung links for the plugin Glacier Run builder
        # (tightening the walk to 15-19 rooms, mean 17.21).
        "body_merge": 1000,
        # Ice assigns Prev, then Next, then Down, so the portal lands in the
        # Prev room and the arena keeps the Down floor warp. Next's stock stairs
        # look like a way down but cannot be clicked (linking them into the arena
        # crashed on hover with BC_ASSERT hDungeonRoomOther). Swap Next (1022-1025)
        # with the stock warp-free Ice Theme rooms (1030-1033) at construction:
        # same size, door side and flags, turning the fake stairs into a treasure room.
        "body_presets": {1022: 1030, 1023: 1031, 1024: 1032, 1025: 1033,
                         1030: 1022, 1031: 1023, 1032: 1024, 1033: 1025},
        "body_exits": [(2, 75)], # Act 5 Ice Caves Down Floor
        "body_entry": (0, 73),   # Act 5 Ice Caves Up: the Prev room's stairs
        # The Warden's glacier hall is purpose-built (arenas.py), 20x20 in the
        # Ice Caves tileset. Level 160 only supplies the row: LevelType 33,
        # Dt1Mask 1 and the slot-0 Ice Caves Up stairs (lvlwarp 73), which
        # the room carries in its north wall.
        "arena_template": 160,
        "arena_ds1": "custom:frozen",
        "arena_return": (0, 73),
    },
    {
        "key": "worldstone",
        "name": "Worldstone Keep",
        "body_template": 164,    # Forsaken Labyrinth 24, LevelType 34 maze
        # Pinned so Labyrinth floor tuning doesn't resize this map (40 + 8 = 48 in Hell).
        "body_rooms": (12, 18, 40),
        "body_merge": 1000,
        "body_exits": [(1, 82)], # Act 5 Baal Temple Down
        # Baal Temple makes the origin room the Prev room: level centre.
        "body_entry": (0, 81),   # Act 5 Baal Temple Up
        # The Warden's throne hall is purpose-built (arenas.py), 20x20 in the
        # Keep's own tiles. The Throne of Destruction row (131) supplies the
        # level: LevelType 34 and slot 0 = Baal Temple Up (lvlwarp 81), the
        # same transition the stock Keep makes from its last maze level.
        # arenas.PRESET widens its Dt1Mask to the Keep's walls and floor.
        "arena_template": 131,
        "arena_ds1": "custom:worldstone",
        "arena_return": (0, 81),
    },
]

# Unmodified D2R files referenced with "stock:". The generator copies each one
# it uses into scripts/maps/stock/ (committed) so a checkout without the
# extracted game data still regenerates. Override with D2R_STOCK_DATA.
STOCK_DATA = r"C:\dev\d2r\base-files\data\data"

# --------------------------------------------------------------------------
# Map items
# --------------------------------------------------------------------------
# One misc.txt item per (theme, tier) because a cube recipe matches on an
# item code and has to resolve to one specific level id. Codes are
# "m" + theme letter + tier digit.

ITEM_CODE_PREFIX = "m"
THEME_CODE_LETTERS = {
    "desert": "d",
    "kurast": "k",
    "catacombs": "c",
    "frozen": "f",
    "worldstone": "w",
    "dunes": "s", "highlands": "h", "travincal": "t", "steppes": "e", "infernal": "i",
}

# Append only: the first thirty maps retain their IDs, codes and roll themes.
THEMES += [
    dict(key="dunes", name="Sunscar Dunes", body_template=42, exterior=True,
         # Arrival uses a plain walkable desert cell (dunes_388_1..4 cloned from
         # 404 Desert2/3) with a hidden bit-31 slot-0 marker on NoInteract
         # lvlwarp 50 so the red portal lands in open desert with zero entrance
         # mound and zero self-teleport click box. Slots 1-3 also use lvlwarp 50
         # so cloned Act 2 desert presets 389/412 remain linked and inert.
         # 80x64 (10x8 cells, -20% area vs 80x80) is built by the plugin's
         # Layouts::Dunes::Build (bypassing stock 42's hardcoded 10x10 cliffs);
         # WarpDist=400 (20 subtiles = 4-tile radius vs template 42's 2025/9-tile
         # dead zone) keeps monsters spawning around the Warden exit while the
         # arrival cell remains safe via Populate=0 (DRLGROOMFLAG_POPULATION_ZERO).
         body_size=(80,64), body_level_overrides={"WarpDist": "400"},
         body_entries=[(0,50),(1,50),(2,50),(3,50)], body_entry=(0,50),
         # TombEnt1.ds1 only: the other three mounds' warp tiles use lvlwarps
         # 34-36 (other click boxes and exit walks), not slot 7's 33.
         body_exits=[(7,33)], exit_preset=388, exit_files=1, entry_preset=388, initializer=0x3fbd10,
         arena_template=138, arena_ds1="custom:dunes", arena_return=(2,83)),
    dict(key="highlands", name="Forsaken Highlands", body_template=7, exterior=True,
         body_size=(80,80), body_position=1, body_entries=[], body_entry=None,
         entry_landing_tile=(4,4),
         # Template 7's wilderness initializer always places exactly one cliff
         # cave on the north (24, slot 4, lvlwarp 1) or west (25, slot 3,
         # lvlwarp 0) cliff wall, never both. Both link to the Warden arena;
         # red-portal arrival uses Position=1 with a hidden RED_PORTAL_LANDING
         # (main 33, 0x82100081) tile stamped onto open Act 1 grass clearing
         # Circle.ds1 (Def 1255, preset 51) — zero cave mound, zero clickable
         # dummy entrance, zero self-linked Vis/Warp slots. Keep a disabled stub
         # row where the retired cloned 52 exit sat (Def 1256) so later exterior
         # presets and Azmodan (1311)..Season 2 arenas (1316) stay frozen.
         body_exits=[(3,0),(4,1)], exclusive_exits=True,
         stock_exit_presets=(24,25), reserved_exit_stub=True, initializer=0x3fac10,
         entry_preset=51,
         # Purpose-built Fallen war camp in the wilderness (arenas.py). Level
         # 158 only supplies the row and its slot-2 red portal; arenas.LEVEL
         # switches it to the Act 1 wilderness tiles.
         arena_template=158, arena_ds1="custom:highlands", arena_return=(2,83)),
    dict(key="travincal", name="Fallen Travincal", body_template=101,
         # Custom modular 16x16 sunlit Zakarum temple courtyards (travincal_rooms.py):
         # 38 private lvlprest rows allocated inside reserved slots 1115..1152
         # (ordinary x2 + blood-altar shrine themes + entry plazas + Council exit
         # sanctums), paired with a plugin-shaped winding temple procession.
         # Keeps 6 disabled reserved stubs at Def 1257..1262 where the retired
         # outdoor Travincal copies sat so 1263..1316 stay frozen.
         custom_maze_rooms="travincal", retired_exterior_presets=6,
         body_rooms=(18, 18, 18), body_rooms_per_tier=0, body_merge=1000,
         body_room_size=(16, 16),
         body_level_overrides={"Intensity": "0", "Red": "0", "Green": "0", "Blue": "0",
                               "Layer": "57", "SoundEnv": "25",
                               # Travincal's (83) critters, object groups and level
                               # group; template 101 carries the indoor Durance ones.
                               "cmon1": "snake", "cmon2": "parrot", "cpct2": "30",
                               "ObjGrp0": "31", "ObjGrp2": "40", "ObjGrp3": "42",
                               "ObjGrp4": "69", "ObjGrp5": "62",
                               "ObjPrb0": "33", "ObjPrb2": "50", "ObjPrb3": "33",
                               "ObjPrb4": "33", "ObjPrb5": "35",
                               "LevelGroup": "Act 3 - Travincal",
                               # Also Travincal's: 101 has the indoor 3700 and 1.
                               "WarpDist": "2025", "LOSDraw": "0"},
         # Hidden NoInteract lvlwarp 50 on slot 6 + RED_PORTAL_LANDING (main 33)
         # gives a clean open-plaza arrival with zero phantom self-teleport click box.
         body_entry=(6, 50), body_exits=[(0, 64)],
         # Purpose-built High Council courtyard walled by Travincal's stone
         # terraces (arenas.py). Level 148 supplies the row and its slot-2 red
         # portal; arenas.PRESET adds Kurast's terraces to its Dt1Mask.
         arena_template=148, arena_ds1="custom:travincal", arena_return=(2,83)),
    dict(key="steppes", name="Ashen Steppes", body_template=104, exterior=True,
         # Outer Steppes has no stock dungeon entrance: entry_preset adds a
         # mesa entrance as the arrival. 88x64 (11x8 cells, within MAP_BODY_CELL
         # 220) keeps walkable area (~2,883 tiles) for Field::Serpent's 3-lane S-route.
         body_size=(88,64), body_entry=(1,69), body_exits=[(7,69)], exit_preset=811, entry_preset=811,
         # Purpose-built ruined bastion on the mesa (arenas.py). Level 165 only
         # supplies the row and its slot-0 red portal; arenas.LEVEL switches it
         # to the Mesa tileset.
         initializer=0x3fdc00, arena_template=165, arena_ds1="custom:steppes", arena_return=(0,83)),
    # Abaddon's own maze routine (LevelType 35) ignores lvlmaze Rooms and
    # always builds three rooms in a line, so bodies generate as LevelType 28
    # instead: River of Flame's lava maze, same Act 4 lava tiles, grown to
    # Rooms by the native basic maze. The engine keeps the maze's bounding
    # box within 200x200 (8x8 rooms of 24x24) wherever it drifts, which always
    # leaves room for both stairs up to 32 rooms. The plugin
    # then adds River of Flame's stairs room (stairs_preset, one doorway,
    # north) twice: the self-linked entry, and the Warden exit as far from it
    # as the maze allows. Both are real DT1 warps, visible and clickable.
    dict(key="infernal", name="Infernal Rift", body_template=125, exterior=True,
         body_level_type=28, body_size=(200,200), body_rooms=(22,22,22), body_rooms_per_tier=1,
         body_merge=1000,
         body_entry=(6,70), body_exits=[(7,70)], stairs_preset=852, initializer=0,
         # Purpose-built hellforge in the Infernal Pit's fortress style
         # (arenas.py). Level 165 supplies the row: Act 4 Lava tiles and its
         # slot-0 red portal; arenas.PRESET adds Intwalls to its Dt1Mask.
         arena_template=165, arena_ds1="custom:infernal", arena_return=(0,83)),
]

# Base item level per tier, used for item presentation and the item's own
# required level.
MAP_ITEM_LEVEL = {
    1: 70, 2: 73, 3: 76, 4: 79, 5: 81, 6: 83,
    7: 85, 8: 87, 9: 89, 10: 91, 11: 93,
}

# Supporting currency. These are plain misc items. `asset` names both the
# inventory sprite (data/hd/global/ui/items/misc/<asset>[1-3][.lowend].sprite)
# and the ground model (data/hd/items/misc/<asset>.json). `desc` is the
# tooltip usage text, top line first, and must match the cube recipes.
CURRENCY = [
    {"code": "mor", "name": "Horadric Sextant", "asset": "map/horadric_sextant",
     "desc": ["Cube with a Tier 1-9 Map", "to upgrade it to the next tier"], "level": 70},
    {"code": "mws", "name": "Horadric Astrolabe", "asset": "map/horadric_astrolabe",
     "desc": ["Cube with a Tier 10 Map", "to corrupt it into Tier 11"], "level": 91},
    {"code": "mrl", "name": "Vizjerei Prism", "asset": "map/vizjerei_prism",
     "desc": ["Cube with a Map", "to reroll its modifiers"], "level": 70},
]

# Map Juicing Relics (1x1 stackable mrel items, Equiv1 = mcur).
# Cube 1 Map + 1..maxSlots unique Relics to juice the opened portal; cube any
# 3 Relics -> 1 random Relic weighted by reroll_weight. Detailed per-relic
# tooltip descriptions render via the maps plugin to preserve ruRU string budget.
RELIC_DESC_KEY = "mrelDescription"
RELIC_DESC_FALLBACK = ["Cube with a Map to enhance it"]
RELIC_HOARDER_DROPS = 8
RELIC_SLOTS_BY_TIER = {
    1: 1, 2: 1, 3: 1,
    4: 2, 5: 2, 6: 2,
    7: 3, 8: 3, 9: 3, 10: 3,
    11: 4,
}
RELIC_WARDEN_DROP_CHANCE = {
    1: 10, 2: 11, 3: 12, 4: 14, 5: 16, 6: 18,
    7: 20, 8: 22, 9: 24, 10: 26, 11: 30,
}
RELICS = [
    {"code": "mra", "key": "swarming", "name": "Relic of Swarming",
     "asset": "map/relic_swarming", "level": 70, "min_tier": 1,
     "drop_weight": 30, "reroll_weight": 30},
    {"code": "mrb", "key": "hoards", "name": "Relic of Hoards",
     "asset": "map/relic_hoards", "level": 70, "min_tier": 1,
     "drop_weight": 30, "reroll_weight": 30},
    {"code": "mrc", "key": "ambush", "name": "Relic of Ambush",
     "asset": "map/relic_ambush", "level": 79, "min_tier": 4,
     "drop_weight": 16, "reroll_weight": 15},
    {"code": "mrd", "key": "fortune", "name": "Relic of Fortune",
     "asset": "map/relic_fortune", "level": 79, "min_tier": 4,
     "drop_weight": 16, "reroll_weight": 15},
    {"code": "mre", "key": "twins", "name": "Relic of the Twins",
     "asset": "map/relic_twins", "level": 85, "min_tier": 7,
     "drop_weight": 8, "reroll_weight": 5},
    {"code": "mrf", "key": "overlord", "name": "Relic of the Overlord",
     "asset": "map/relic_overlord", "level": 85, "min_tier": 7,
     "drop_weight": 8, "reroll_weight": 5},
    {"code": "mrg", "key": "pandemonium", "name": "Relic of Pandemonium",
     "asset": "map/relic_pandemonium", "level": 85, "min_tier": 7,
     "drop_weight": 8, "reroll_weight": 5},
]


def currency_desc_key(code: str) -> str:
    return f"{code}Description"

# --------------------------------------------------------------------------
# Affixes
# --------------------------------------------------------------------------
# These are written into magicprefix.txt / magicsuffix.txt with spawnable=0,
# so D2R never rolls them on its own. Offline, maps stay plain and nothing
# advertises an effect the game cannot deliver. With the plugin loaded, the
# plugin derives the actual roll from the map item seed.
#
#   kind    "world"  applied by rewriting the live Levels row (density,
#                    rarity, aura carrier). No save footprint.
#           "player" hostile aura granted to map monsters by the plugin.
#                    Applies to nearby players; no sigil or saved item.
#   strength  contribution to the map's total modifier strength, which
#             raises density and monster rarity on top of the tier baseline.
#   tiers     which map tiers may roll it.
#
# `mod1code` values are Properties.txt codes. Player affixes carry real
# properties so the line renders natively and reads correctly even offline.

AFFIX_PREFIXES = [
    {
        "key": "teeming", "display": "Teeming",
        "kind": "world", "strength": 2, "tiers": list(range(1, 12)),
        "density_bonus": 250, "rarity_bonus": 0,
        "props": [],
    },
    {
        "key": "swarming", "display": "Swarming",
        "kind": "world", "strength": 4, "tiers": list(range(5, 12)),
        "density_bonus": 500, "rarity_bonus": 1,
        "props": [],
    },
    {
        "key": "storied", "display": "Storied",
        "kind": "world", "strength": 3, "tiers": list(range(3, 12)),
        "density_bonus": 0, "rarity_bonus": 4,
        "props": [],
    },
    {
        "key": "legendary", "display": "Legendary",
        "kind": "world", "strength": 5, "tiers": list(range(7, 12)),
        "density_bonus": 100, "rarity_bonus": 8,
        "props": [],
    },
    {
        "key": "sapping", "display": "Sapping",
        "kind": "player", "strength": 3, "tiers": list(range(1, 12)),
        "density_bonus": 0, "rarity_bonus": 0,
        # -15 percentage points of physical attack damagepercent, not spell damage
        "props": [("dmg%", 0, -15, -15)],
    },
    {
        "key": "withering", "display": "Withering",
        "kind": "player", "strength": 5, "tiers": list(range(5, 12)),
        "props": [("dmg%", 0, -30, -30)],
        "density_bonus": 0, "rarity_bonus": 0,
    },
    {
        "key": "unhallowed", "display": "Unhallowed",
        "kind": "player", "strength": 4, "tiers": list(range(3, 12)),
        # -2 to all skills, which is how aura strength is reduced. D2R has no
        # "reduced aura effect" stat; see docs/maps-design.md.
        "props": [("allskills", 0, -2, -2)],
        "density_bonus": 0, "rarity_bonus": 0,
    },
]

AFFIX_SUFFIXES = [
    {
        "key": "conviction", "display": "of Conviction",
        "kind": "aura", "strength": 6, "tiers": list(range(5, 12)),
        "aura_skill": "Conviction", "aura_level": 10,
        "density_bonus": 0, "rarity_bonus": 2,
        "props": [],
    },
    {
        "key": "might", "display": "of Might",
        "kind": "aura", "strength": 4, "tiers": list(range(3, 12)),
        "aura_skill": "Might", "aura_level": 12,
        "density_bonus": 0, "rarity_bonus": 1,
        "props": [],
    },
    {
        "key": "fanaticism", "display": "of Fanaticism",
        "kind": "aura", "strength": 6, "tiers": list(range(7, 12)),
        "aura_skill": "Fanaticism", "aura_level": 10,
        "density_bonus": 0, "rarity_bonus": 2,
        "props": [],
    },
    {
        "key": "frailty", "display": "of Frailty",
        "kind": "player", "strength": 4, "tiers": list(range(1, 12)),
        # -30 to all resistances
        "props": [("res-all", 0, -30, -30)],
        "density_bonus": 0, "rarity_bonus": 0,
    },
    {
        "key": "ruin", "display": "of Ruin",
        "kind": "player", "strength": 6, "tiers": list(range(7, 12)),
        "props": [("res-all", 0, -60, -60)],
        "density_bonus": 0, "rarity_bonus": 0,
    },
    {
        "key": "agony", "display": "of Agony",
        "kind": "player", "strength": 5, "tiers": list(range(5, 12)),
        # D2R has no "increased damage taken" property. Negative physical
        # damage reduction is the equivalent. See docs/maps-design.md for the
        # clamping caveat - itemstatcost lists damageresist with a 0 floor,
        # so this needs confirming in game before it is trusted.
        "props": [("red-dmg%", 0, -25, -25)],
        "density_bonus": 0, "rarity_bonus": 0,
    },
]

# Monster copies of player skills keep their own cap when the player cap changes.
MONSTER_SKILL_MAXLVL = "25"

# Stock Conviction, Might and Fanaticism use one state as both aurastate and
# auratargetstate, and a unit holds one stat list per state. A player's own
# copy of the aura (Infinity, a paladin, a merc) therefore replaces the map
# monster's list on that state and the monster aura silently stops working.
# Map monsters carry clones on their own states instead. endgame.py builds the
# clones from the stock rows; affix and Warden auras name the stock skill and
# go through monster_aura().
MONSTER_AURA_CLONES = {
    "Conviction": "rmap_conviction",
    "Might": "rmap_might",
    "Fanaticism": "rmap_fanaticism",
}


def monster_aura(skill):
    """skills.txt name a map monster actually carries for `skill`."""
    return MONSTER_AURA_CLONES.get(skill, skill)


# Every point of total affix strength adds this much on top of the tier's
# baseline. The plugin applies these; offline they are simply not present.
STRENGTH_DENSITY_PER_POINT = 40
STRENGTH_RARITY_PER_POINT = 1


# --------------------------------------------------------------------------
# Testing shortcuts
# --------------------------------------------------------------------------
# Cube recipes that hand you map items directly, for testing without the item
# spawner. Set to False (and re-run the generator) to strip them for release.
#
#   N town portal scrolls + 1 identify scroll  ->  tier N map, first theme
#   any map + 1 town portal scroll             ->  same tier, next theme
#
# The identify scroll is not decoration: "1 town portal scroll" on its own is
# already the mod's `lab enter` recipe, and 2-6 identify scrolls are lab5
# through lab25. Adding one isc makes every tier a distinct input set, so the
# count still equals the tier and nothing existing is shadowed.
TEST_RECIPES = False

# Mapping has its own combat population; Labyrinth monsters depend on its
# resistance-breaking mechanics and deliberately do not carry normal loot.
#
# Every listed type spawns in every body (NumMon = list length). The native
# monster region holds at most 13 types, so keep lists to 10 or fewer; the
# first entry is the Warden's archetype, the Warden escort must be listed, and
# the last entry is the one population affixes replace. Picks come from each
# theme's source areas in levels.txt, preferring types no other theme uses.
# At most one Vampire and one BloodLord type per theme, and neither twice across
# themes: five of ten maps used to roll "Blood Lords" or Death Lords (#1453).
# Mix the variants' immunities too: no element should be useless on half a map.
# Replace a type in its own slot; adding or removing one shifts later row ids.
MAP_MONSTERS = {
    # Tal Rasha's tombs, Claw Viper Temple and the Maggot Lair.
    "desert": ["clawviper5", "unraveler5", "sandmaggot5", "swarm4", "sandleaper3",
               "mummy4", "skmage_pois5", "batdemon5", "wraith5"],
    # Durance of Hate, Flayer Dungeon and the Kurast sewers.
    "kurast": ["councilmember3", "batdemon3", "blunderbore4", "bonefetish5",
               "fetishshaman5", "frogdemon3", "thornhulk4", "zealot3"],
    # The greater mummy leads so the Warden gets its body, whose SC cast has an
    # action frame; catacombs.py then runs it on the Summoner AI. The Mummy AI
    # never uses its skill slots, so a mummy5 Warden cannot cast anything.
    "catacombs": ["unraveler5", "mummy5", "sk_archer5", "vampire5", "bighead4",
                  "skmage_fire4", "zombie5", "arach4", "corruptrogue4"],
    "frozen": ["frozenhorror5", "succubus5", "snowyeti4", "skmage_cold5",
               "succubuswitch6", "bloodlord1", "wraith6", "cr_lancer7", "goatman6"],
    "worldstone": ["hellbovine", "willowisp3", "minion11", "bloodlord5", "imp7",
                   "dkmag2", "skmage_ltng6", "cr_lancer8", "wraith8"],
    "dunes": ["scarab5", "sandleaper2", "vulture4", "pantherwoman5", "slinger5",
              "sandmaggot4", "brute4", "sandraider5"],
    "highlands": ["goatman5", "corruptrogue5", "cr_archer5", "cr_lancer4", "fallen5",
                  "fallenshaman5", "skmage_fire6", "brute5", "quillrat5"],
    "travincal": ["councilmember3", "zealot3", "cantor3", "baboon5", "fetish3",
                  "fetishblow5", "arach5", "mosquito3", "vulture5"],
    "steppes": ["megademon1", "vilemother1", "fingermage1", "doomknight1", "doomknight2",
                "goatman8", "batdemon4", "regurgitator1"],
    "infernal": ["minion1", "succubus4", "overseer1", "megademon4", "blunderbore6",
                 "fingermage3", "bonefetish6", "skmage_ltng5", "imp5"],
}
# How often a type is picked and how many come in a pack (#1453). The native
# region picks a type per pack with odds Rarity / total Rarity. Every map row
# used to take packs of 3-5 and its source's Rarity (1, or 2 for some trash and
# for Crushers), so Council Members and Blood Lords (2-4 at source) came in the
# same numbers as trash (6-10 at source), and Balrogs, Maulers, Overseers and
# vampires made up 40% of the Infernal Rift.
#
#   trash   weak or slow bodies that fill the packs
#   line    everything not listed below
#   elite   very high health, or a dangerous caster, summoner or reviver
#
# Average pack size stays near the old 4, so map density and loot do not move.
MAP_ROLES = {                   # (Rarity, MinGrp, MaxGrp)
    "trash": (3, 4, 6),
    "line": (3, 3, 5),
    "elite": (2, 2, 3),
}
MAP_TRASH = {
    "swarm4", "scarab5", "mummy4", "mummy5", "zombie5", "sandleaper2", "sandleaper3",
    "bonefetish5", "bonefetish6", "fetish3", "pantherwoman5", "mosquito3", "vulture5",
    "corruptrogue4", "corruptrogue5", "cr_lancer4", "fallen5", "quillrat5",
    "minion1", "minion11", "goatman6",
}
MAP_ELITES = {
    # Health: 330+ in Hell before map scaling.
    "blunderbore4", "blunderbore6", "brute4", "brute5", "hellbovine", "bloodlord5",
    "megademon4", "overseer1", "vilemother1", "regurgitator1", "unraveler5",
    # Dangerous casters and leaders with less health.
    "councilmember3", "cantor3", "vampire5", "dkmag2", "willowisp3", "megademon1",
    "bloodlord1", "fetishshaman5", "fallenshaman5",
}


def map_role(code):
    return "trash" if code in MAP_TRASH else "elite" if code in MAP_ELITES else "line"


def spawn_cells(role):
    """monstats cells that decide how often a map monster appears, and in what numbers."""
    rarity, low, high = MAP_ROLES[role]
    return {"Rarity": str(rarity), "MinGrp": str(low), "MaxGrp": str(high)}


# Population affixes promise their monster, so the substitute row always
# spawns as "line" whatever its source would be in a normal population.
EXPANSION_ROLE = "line"

# Sand maggots lay eggs that hatch into larvae; that is the Maggot Lair. Their
# native spawn column is kept (eggs/larvae are stock rows with no map loot).
# Every other map row clears spawn so no new offspring mechanic appears.
MAP_KEEP_SPAWN = {"sandmaggot4", "sandmaggot5"}
# The monster region the native population routine fills has 13 entries.
MAP_MONSTER_LIMIT = 10
MAP_AREA_LEVEL = 100  # Base area level (Tiers 1-11 span 100-106 via tier_area_level()).

# --------------------------------------------------------------------------
# Monster AI
# --------------------------------------------------------------------------
# Stock Hell AI is paced for the campaign: monsters circle, wander, back off
# and pause between skills. The Forsaken Labyrinth rows (lab* in monstats)
# were hand-tuned to fight instead, and map monsters follow them after
# reports (2026-10-12) that map monsters and Wardens were not aggressive:
#
#   aidist  every map row engages from MAP_AIDIST tiles, the Labyrinth's value
#           (blank defaults to 35 per the D2R data guide). Wardens inherit it
#           from the population row they are built on.
#   aip     per-AI overrides, keyed by the monstats AI and written to every
#           difficulty. Labyrinth values where a lab row runs the same AI
#           with the same skills; otherwise set from the parameter meanings in
#           D2R's monai.txt: approach/attack chances up, circle-walk, wander
#           and run-away down, AI delays shortened. Unlisted parameters keep
#           the archetype's own. Warden kits overwrite all eight.
#   speed   (Velocity, Run) floors. A faster archetype keeps its own speed.
#           Labyrinth rows move about 1.5-2x stock; these sit at or below.
#
# Every AI in MAP_MONSTERS and EXPANSION_POPULATIONS needs an entry (a test
# enforces it); an empty aip dict deliberately keeps the stock AI.
MAP_AIDIST = 50
AI_PROFILES = {
    # Rebuffed Bone Armor 80% of the time at full life and circled 40%.
    "AbyssKnight": dict(aip={2: 30, 3: 100, 7: 90, 8: 10}, speed=(10, 10)),
    # labarach: always attack and approach, never circle or flee when hurt.
    "Arach": dict(aip={1: 100, 2: 0, 3: 100, 4: 0, 5: 0}, speed=(12, 16)),
    # Circle walk 35 -> 10, attack 85 -> 100.
    "Baboon": dict(aip={2: 10, 3: 100}, speed=(10, 14)),
    # Ran away when hit 20%; attack 85-90 -> 100.
    "BatDemon": dict(aip={2: 5, 3: 100}, speed=(12, 12)),
    # labtaint: always in the hurt branch, which always shoots; no circling.
    "Bighead": dict(aip={1: 100, 2: 0, 3: 100, 4: 100}, speed=(8, 14)),
    # labmoonlord: always approach, always Frenzy, AI delay 10 -> 5.
    "BloodLord": dict(aip={2: 100, 3: 100, 4: 5}, speed=(13, 16)),
    # labsnowyeti: attack instead of circling.
    "Brute": dict(aip={3: 100}, speed=(10, 12)),
    # labviper: always attack between charges.
    "ClawViper": dict(aip={3: 100}, speed=(10, 14)),
    # cr_archer5 has no skills and ran away 60% of the time (labcorruptarcher 10).
    "CorruptArcher": dict(aip={4: 10}, speed=(8, 12)),
    # labcorruptlancer approaches always; the skilled lancers ran 60%.
    "CorruptLancer": dict(aip={1: 100, 4: 75}, speed=(8, 12)),
    # labcorruptrogue.
    "CorruptRogue": dict(aip={1: 100, 3: 100}, speed=(8, 12)),
    # Approach 90 -> 100, AI delay 10 -> 5.
    "DoomKnight": dict(aip={3: 100, 4: 5}, speed=(9, 10)),
    # labfallen: no wandering between commands.
    "Fallen": dict(aip={1: 100, 2: 0, 3: 100}, speed=(10, 10)),
    # labfallenshaman: attack instead of circling, fireballs from further.
    "FallenShaman": dict(aip={3: 100, 5: 30}, speed=(10, 10)),
    # labflayer: AI delay 8 -> 5, attack loop until 50% life.
    "Fetish": dict(aip={2: 5, 4: 50}, speed=(12, 14)),
    # Fled anything within 30; now only point blank.
    "FetishBlowgun": dict(aip={2: 5}, speed=(12, 12)),
    # Circle walk 66 -> 10.
    "FetishShaman": dict(aip={4: 10}, speed=(12, 12)),
    # labstormcaster: always fights, almost never runs, short ranged delay.
    "FingerMage": dict(aip={1: 80, 2: 100, 3: 100, 4: 1, 5: 30, 6: 1, 8: 5}, speed=(10, 16)),
    # Melee/ranged circle walk 85/75 -> 10, AI delay 8 -> 5.
    "FrogDemon": dict(aip={3: 10, 4: 10, 7: 5}, speed=(12, 12)),
    # labfrozenterror: always approach (stock walks at 3).
    "FrozenHorror": dict(aip={1: 100, 2: 100}, speed=(9, 9)),
    # labgoat.
    "Goatman": dict(aip={1: 100, 2: 5, 3: 100}, speed=(11, 11)),
    # labunraveler: raise more, always shoot.
    "GreaterMummy": dict(aip={2: 60, 4: 100}, speed=(9, 9)),
    # labcouncilmember: skill delay 75 -> 30.
    "HighPriest": dict(aip={3: 30}, speed=(10, 12)),
    # imp5 has no aip at all; labimp casts its skills.
    "Imp": dict(aip={1: 5, 2: 10, 3: 100, 4: 100}, speed=(12, 12)),
    # labbalrog: always approach, no circling, Inferno delay 45 -> 15.
    "Megademon": dict(aip={2: 80, 4: 100, 5: 0, 6: 15}, speed=(13, 16)),
    # Approach 60 -> 100, AI delay 15 -> 8.
    "Minion": dict(aip={3: 100, 4: 8}, speed=(10, 12)),
    # Approach 55 -> 100.
    "Mosquito": dict(aip={3: 100}, speed=(9, 12)),
    # labmummy: always approach (stock walks at 3).
    "Mummy": dict(aip={1: 30, 2: 100}, speed=(7, 7)),
    # laboblivionknight: always cast and approach, from further.
    "OblivionKnight": dict(aip={2: 40, 5: 100, 6: 50, 7: 100, 8: 20}, speed=(10, 12)),
    # Its AI serves its pack (Cry Help, Healing Vortex, Whip); only faster.
    "Overseer": dict(aip={}, speed=(7, 7)),
    # labslinger.
    "PantherJavelin": dict(aip={1: 100, 2: 100, 6: 40}, speed=(10, 15)),
    # labcat.
    "PantherWoman": dict(aip={1: 100, 2: 100}, speed=(12, 15)),
    # Approach 95 -> 100.
    "PinHead": dict(aip={3: 100}, speed=(10, 10)),
    # labquilrat.
    "QuillRat": dict(aip={1: 35}, speed=(8, 8)),
    # Approach 50 -> 100; stops to eat corpses far less.
    "Regurgitator": dict(aip={2: 5, 3: 100, 4: 10, 5: 0}, speed=(9, 12)),
    # Leap 25 -> 50, approach 30 -> 100, circle walk 50 -> 10.
    "SandLeaper": dict(aip={1: 50, 3: 100, 4: 10}, speed=(11, 11)),
    # Burrowing egg layers; stock AI.
    "SandMaggot": dict(aip={}, speed=(4, 4)),
    # labraider.
    "SandRaider": dict(aip={1: 15, 2: 5, 4: 100, 5: 5}, speed=(12, 12)),
    # Stock waits 70 frames between decisions.
    "Scarab": dict(aip={1: 100, 3: 15}, speed=(9, 9)),
    # labcow keeps the stock Hell Bovine AI and only runs faster.
    "Skeleton": dict(aip={}, speed=(12, 12)),
    # labskelearcher.
    "SkeletonBow": dict(aip={1: 100, 2: 5, 3: 100, 4: 1, 5: 3}, speed=(9, 9)),
    # labskelemage*: always cast, approach from further, no circling.
    "SkeletonMage": dict(aip={1: 100, 2: 30, 3: 40, 5: 20, 6: 100, 7: 0}, speed=(8, 8)),
    # labsuccubus: cast more, from further, shorter ranged delay.
    "Succubus": dict(aip={3: 80, 4: 40, 6: 10}, speed=(13, 13)),
    # Its skill roll's else branch is run away; approach 25 -> 60.
    "SuccubusWitch": dict(aip={2: 60, 3: 80, 6: 8}, speed=(12, 12)),
    # Approach 60 -> 100, attack 70 -> 100.
    "Swarm": dict(aip={1: 100, 2: 6, 3: 100}, speed=(10, 10)),
    # labthornhulk: Frenzy more, never circle (stock walks at 3).
    "ThornHulk": dict(aip={2: 15, 3: 0}, speed=(8, 10)),
    # Toward labvampire: cast more, from further. The aip5 spell bits stay.
    "Vampire": dict(aip={2: 75, 3: 40}, speed=(12, 12)),
    # Circle walk 30 -> 10.
    "VileMother": dict(aip={6: 10}, speed=(9, 9)),
    # Circle walk 20 -> 5, approach 80 -> 100, AI delay 8 -> 5.
    "Vulture": dict(aip={2: 5, 4: 5, 5: 100}, speed=(9, 9)),
    # labgloam/labburningsoul approach 80.
    "WillOWisp": dict(aip={3: 80}, speed=(17, 17)),
    # labwraith.
    "Wraith": dict(aip={3: 100}, speed=(10, 14)),
    # labheirophant: Blizzard 22 -> 40, teleport every 120 -> 50 frames.
    "ZakarumPriest": dict(aip={2: 40, 5: 50}, speed=(10, 10)),
    # labzealot: always attack, hurt state at 30% instead of 50%.
    "ZakarumZealot": dict(aip={1: 100, 3: 30}, speed=(12, 14)),
    # labzombie: notices players from further.
    "Zombie": dict(aip={2: 40}, speed=(5, 10)),
}

# --------------------------------------------------------------------------
# Wardens
# --------------------------------------------------------------------------
# A Warden is a superunique built on one of the theme's MAP_MONSTERS archetypes
# (the first, unless the kit names a `body`) with its own combat kit. Most kits
# are applied through channels that do not depend on the archetype's AI:
# monprop entries (an aura, plus an att-skill proc that fires when the Warden
# attacks), the El1 melee element, and a superuniques.txt escort. Themes in
# warden_kits.KITS go further and move the Warden onto a stock caster AI with a
# per-tier skill kit. The superunique route is
# what places the escort: minion1/minion2 on a monstats row only spawn for
# level-population monsters, and a DS1-preset monster skips that path (stock
# Diablo lists leviathan and never brings one). Bishibosh, Corpsefire, the Cow
# King and this mod's own Skeleton King all spawn their packs this way. A
# skill-slot aura (Duriel's pattern) was tried first and did not activate on
# these AIs, so the aura is a monprop entry like the map affix auras.
#
# The Warden's monprop row keeps slot 1 for the plugin's combat-MF aura and
# slots 2-3 for the map's rolled affix auras; slot 4 is the Warden's aura, slot
# 5 its attack proc and slot 6 the Warden haste aura. The plugin fills any
# slot left empty with rolled affix auras, and every Warden keeps at least two.
# The random when-struck procs were removed on 2026-09-30 to make room for the
# haste aura; bosses get deliberate casts instead (warden_kits.py).
#
#   aura         skills.txt name and base level; +WARDEN_AURA_PER_TIER per tier.
#                Names in MONSTER_AURA_CLONES are swapped for their clone.
#   on_attack    (skill, chance %, base level); level +WARDEN_SKILL_PER_TIER
#   escort       (minion1 archetype, minion2 archetype, min, max) drawn from the
#                theme's MAP_MONSTERS; counts grow by WARDEN_ESCORT_PER_TIER
#   melee        El1 override: (type, hell min, hell max, duration) or None to
#                keep the archetype's own element
#   drain        life drain override, or None
#   body         optional MAP_MONSTERS archetype to build the Warden on

WARDENS = {
    # The Sun Scarab: dunes.py runs the Scarab on the CorruptLancer AI
    # (Sunfall, Static Spray, Scorch Pulse by tier). Holy Shock and the
    # random Dust Devils proc are gone; the lightning melee stays.
    "dunes": dict(aura=None, on_attack=None,
                  escort=("scarab5","sandraider5",3,4), melee=("ltng",80,180,0), drain=None),
    # The Fallen Huntress: highlands.py keeps the Flesh Archer's CorruptArcher
    # AI (Ember Volley, Cinder Shot by tier) while goatmen and rogues screen
    # her. Might, the random stomp proc and the stun melee are gone.
    "highlands": dict(aura=None, on_attack=None,
                      escort=("goatman5","corruptrogue5",3,5), melee=None, drain=None, body="cr_archer5"),
    # The High Inquisitor: travincal.py turns the Council Member into a
    # lightning commander (Judgment, Heaven's Wrath by tier). Fanaticism stays
    # on purpose: it drives the Zealot escort. The firewall proc and the
    # healing Heirophants are gone; Temple Guards replace them.
    "travincal": dict(aura=("Fanaticism",6), on_attack=None,
                      escort=("zealot3","baboon5",3,5), melee=("ltng",90,160,0), drain=None),
    # The Ashen Knight: steppes.py runs the Abyss Knight on the Vampire AI
    # (Ash Skull, Ash Spirit, Ashen Curse by tier) and procs Ember Burst on
    # its swings. Holy Fire and the random Fire Wall proc are gone; the
    # Warden is no longer a second Balrog, but Balrogs still escort it.
    "steppes": dict(aura=None, on_attack=None,
                    escort=("megademon1","fingermage1",3,4), melee=("fire",100,180,0), drain=None,
                    body="doomknight2"),
    # The Forgemaster: infernal.py runs a Balrog on the Vampire AI (melee plus
    # Brimstone, Hellfire Bolt and Magma Rift by tier). Its fire melee stays;
    # the Might aura and random procs are gone. Imps teleport in beside it.
    "infernal": dict(aura=None, on_attack=None, escort=("minion1","imp5",4,6),
                     melee=("fire",120,190,0), drain=None, body="megademon4"),
    "desert": {
        # The Dune Serpent: sandswept.py runs the Claw Viper on the
        # CorruptLancer AI (Sandstorm, Burrowing Rush by tier). The Holy Shock
        # aura and the random Dust Devils proc are gone.
        "aura": None,
        "on_attack": None,
        "escort": ("clawviper5", "unraveler5", 2, 3),
        "melee": ("cold", 110, 185, 150),
        "drain": None,
    },
    "kurast": {
        # The Pyre Hierarch: durance.py runs the Council Member on the
        # OblivionKnight AI, which keeps its distance and blinks away while it
        # casts Pyre Bolt, Burning Divide and Flame Sentinel totems. The Holy
        # Fire aura, firewall proc and healing Council escort are gone; Zealots
        # and Maulers pin you in the fire instead.
        "aura": None,
        "on_attack": None,
        "escort": ("zealot3", "blunderbore4", 2, 3),
        "melee": ("fire", 90, 160, 0),
        "drain": None,
    },
    "catacombs": {
        "aura": None,
        # The Plague Abbot: catacombs.py gives it the Summoner AI and a cast
        # kit (Blight Bolt, Plague Pulse, Miasma, Lower Resist). That AI never
        # melees, so there is no melee element, drain, aura or proc. Greater
        # mummy escorts revive the fallen mummies around it.
        "on_attack": None,
        "escort": ("unraveler5", "mummy5", 3, 5),
        "melee": None,
        "drain": None,
    },
    "frozen": {
        # The Rime Matron: frozen.py runs a Dominus on the ZakarumPriest AI
        # (Glacial Orb, Blink, Blizzard, Glacial Mend by tier). The permanent
        # Holy Freeze and the random Frozen Orb proc are gone; the cold melee
        # chills for 3 s instead of 6.
        "aura": None,
        "on_attack": None,
        "escort": ("frozenhorror5", "snowyeti4", 2, 4),
        "melee": ("cold", 90, 160, 75),
        "drain": None,
        "body": "succubuswitch6",
    },
    "worldstone": {
        # The Worldbreaker: worldstone.py runs the Hell Bovine on the PinHead
        # AI (Seismic Slam, Rift Wave by tier). Fanaticism, the random stomp
        # proc and the repeated melee stun are gone; the melee is physical.
        "aura": None,
        "on_attack": None,
        "escort": ("hellbovine", "willowisp3", 4, 6),
        "melee": None,
        "drain": None,
    },
}
# Warden health is a per-tier ratio independent of the archetype: Hell Bovine
# carries three times the base health of the other archetypes, which made the
# Worldstone Warden a 3x outlier under the old 12x-archetype rule. The ratio
# goes through the same 1.5 x tier scale as the population, then this
# multiplier. Hell uniques receive a further +100% (monumod constant 9), so 6
# here lands where 12x used to for a mid archetype; raised 50% to 9 after
# feedback that Wardens were too easy.
WARDEN_HP_RATIO = (300, 360)
WARDEN_HP_MULTIPLIER = 9
# Applied on top of the archetype's tier-scaled physical and elemental attacks,
# including the WARDENS melee override. Proc and aura skills are unaffected.
WARDEN_DAMAGE_MULTIPLIER = 1.2
# Attack rating (A1TH/A2TH/S1TH) multiplier: +20% at tier 1 and +6% more per
# tier (x1.20 ... x1.80 across T1-T11), after reports that Wardens rarely hit
# high-defence characters.
WARDEN_ACCURACY_BASE = 1.2
WARDEN_ACCURACY_PER_TIER = 0.06
# Wardens swing and cast this much faster: a self aura (radius 1) raising
# attackrate and other_animrate, the two stats monster Frenzy speeds up and Holy
# Freeze slows down. The item IAS/FCR stats are player breakpoint stats.
# 56 = the original +20% x WARDEN_PACE.
WARDEN_HASTE_PERCENT = 56
# Every Warden runs this much faster than its kit's own numbers after reports
# that they were "still somewhat slow" (2026-10-12): Velocity/Run x PACE, and
# aidel plus every aip D2R's monai.txt documents as a delay or interval
# (warden_kits.TIMER_AIPS) / PACE. Swings and casts speed up through
# WARDEN_HASTE_PERCENT above. Applied once by warden_kits after every kit.
WARDEN_PACE = 1.3
WARDEN_HASTE_SKILL = "rmap_warden_haste"
WARDEN_HASTE_SLOT = 6
# Regeneration is a share of max health per frame, so it grew with the health
# multiplier. Act bosses run 0; Wardens do too.
WARDEN_DAMAGE_REGEN = 0
WARDEN_UTRANS = 3               # superunique palette shift
WARDEN_AURA_SLOT = 4            # monprop slot for the Warden's own aura
WARDEN_PROC_SLOT = 5            # monprop slot for the Warden's attack proc
WARDEN_AURA_PER_TIER = 1        # Travincal Fanaticism: lvl 6 (T1) .. lvl 16 (T11)
WARDEN_SKILL_PER_TIER = 2
WARDEN_ESCORT_STEP_TIERS = 2    # +1 escort every 2 tiers above T1 (+0..+4 across T1-T10)
WARDEN_CORRUPTED_ESCORT_BONUS = 2  # the T11 corruption cliff, on top of the per-tier step
# Source archetypes carry 99% immunities; a Warden is capped so no build is
# locked out of a theme. Escorts keep their native values.
WARDEN_RESIST_CAP = 75


def warden_body(theme_key):
    """MAP_MONSTERS archetype a theme's Warden is built on."""
    return WARDENS[theme_key].get("body", MAP_MONSTERS[theme_key][0])


MAP_MF_PER_TIER = 15
MAP_MF_PER_STRENGTH = 5
# Same affix family cannot occur twice; this also prevents two penalties
# targeting the same aura state from competing.
AFFIX_FAMILIES = [0, 0, 1, 1, 2, 2, 3, 4, 5, 6, 7, 7, 8]

# Version 2 uses distinct item codes so saved legacy T1-T6 maps keep their exact
# deterministic rolls. Tiers 7-11 are V2-only with collision-free 3-char "y*"
# codes (x* collides with vanilla exceptional armor such as xh9 = Grim Helm).
EXPANSION_ITEM_PREFIX = "x"
HIGH_TIER_ITEM_PREFIX = "y"
TIER_CODE_CHARS = {
    1: "1", 2: "2", 3: "3", 4: "4", 5: "5", 6: "6",
    7: "7", 8: "8", 9: "9", 10: "a", 11: "b",
}
LEGACY_AFFIX_COUNT = 13
EXPANSION_AFFIXES = [
    dict(key="bovine", display="Bovine Incursion", kind="population", strength=2,
         tiers=list(range(1, 12)), family=9, population=1, weight=10,
         description="Bovine Incursion: some native packs replaced by Hell Bovines"),
    dict(key="coven", display="Witch Coven", kind="population", strength=3,
         tiers=list(range(3, 12)), family=9, population=2, weight=10,
         description="Witch Coven: some native packs replaced by Succubi"),
    dict(key="legion", display="Restless Legion", kind="population", strength=2,
         tiers=list(range(1, 12)), family=9, population=3, weight=10,
         description="Restless Legion: some native packs replaced by skeletal archers"),
    dict(key="frenzy", display="Blood Frenzy", kind="monster", strength=3,
         tiers=list(range(3, 12)), family=10, weight=8,
         monster_props=[("move2", 0, 15, 15), ("swing2", 0, 15, 15)],
         description="Blood Frenzy: Monsters gain 15% movement and attack speed"),
    dict(key="fire_pact", display="Flame Pact", kind="monster", strength=3,
         tiers=list(range(1, 12)), family=11, weight=4,
         monster_props=[("dmg-fire", 0, 20, 40)], scale_with_tier=True,
         description="Flame Pact: Monsters add 20-40 fire attack damage per tier"),
    dict(key="cold_pact", display="Frost Pact", kind="monster", strength=3,
         tiers=list(range(1, 12)), family=11, weight=4,
         monster_props=[("dmg-cold", 25, 15, 30)], scale_with_tier=True,
         description="Frost Pact: Monsters add 15-30 cold attack damage per tier"),
    dict(key="light_pact", display="Storm Pact", kind="monster", strength=3,
         tiers=list(range(1, 12)), family=11, weight=4,
         monster_props=[("dmg-ltng", 0, 5, 60)], scale_with_tier=True,
         description="Storm Pact: Monsters add 5-60 lightning attack damage per tier"),
    dict(key="gilded", display="Gilded", kind="reward", strength=0,
         tiers=list(range(1, 12)), family=12, reward=1, weight=8,
         description="Gilded: elite bonus drop chance for gold, gems and mapping currency"),
    dict(key="artificer", display="Artificer's", kind="reward", strength=0,
         tiers=list(range(1, 12)), family=12, reward=2, weight=8,
         description="Artificer's: elite bonus drop chance for gems, jewels and equipment"),
]

# Each profile preserves the native number of population slots and substitutes
# only the final slot. No resurrection, on-death spawning, or death damage.
EXPANSION_POPULATIONS = [None, "hellbovine", "succubus5", "sk_archer5"]
EXPANSION_REWARDS = [None, "Gilded", "Artificer"]

# One native group is replaced by a single treasure carrier. The plugin owns
# occurrence; these monsters must never enter a random population or summon pool.
TREASURE_MONSTERS = [
    dict(key="jewel", name="Jewel Hoarder", source="goatman5", palette=8,
         item="jew", rare=0),
    dict(key="amulet", name="Amulet Collector", source="corruptrogue5", palette=12,
         item="amu", rare=1024),
    # The mod's own "Gem" TC (gmm..gmo); stock g?? gems are spawnable=0.
    dict(key="gem", name="Gem Smuggler", source="sandraider5", palette=5,
         item="Gem", rare=0),
    # Six rolls of a weighted pool. The entries are the orb wrapper classes, so
    # each bank drops its own form (base/ drops the stacks).
    dict(key="orb", name="Orb Thief", source="zealot5", palette=4,
         item="RMap Orb Pool", rare=0,
         pool=[("Corruption Orb", 30), ("Infusion Orb", 30), ("Socket Orb", 30),
               ("Assemblage Orb", 6), ("Conversion Orb", 6),
               ("Shadow Orb", 1), ("Renewal Orb", 1)]),
]
TREASURE_DROPS = 6
TREASURE_DEFAULT_CHANCE = 8  # Combined encounter chance: one per 12.5 maps on average.
TREASURE_RELEASE_CHANCE = 8


def all_affixes():
    return AFFIX_PREFIXES + AFFIX_SUFFIXES + EXPANSION_AFFIXES


def map_item_code(theme_key, tier):
    letter = THEME_CODE_LETTERS[theme_key]
    if tier <= LEGACY_MAX_TIER:
        return ITEM_CODE_PREFIX + letter + TIER_CODE_CHARS[tier]
    return HIGH_TIER_ITEM_PREFIX + letter + TIER_CODE_CHARS[tier]


def expansion_code(code):
    if code.startswith(ITEM_CODE_PREFIX):
        return EXPANSION_ITEM_PREFIX + code[1:]
    return code


def plan_item_codes(plan):
    """Distinct misc.txt codes for a plan: (legacy, v2) for T1-T6, (v2,) for T7-T11."""
    primary = plan["item_code"]
    exp = expansion_code(primary)
    return (primary, exp) if primary != exp else (primary,)


# --------------------------------------------------------------------------
# Level name presentation
# --------------------------------------------------------------------------
# The in-game area name is driven by the levels.txt LevelName column, which
# points at a levels.json key. Note that *StringName (column 2) is a COMMENT
# column - the leading asterisk makes D2R ignore it entirely - so setting it
# does nothing for what the player sees.
#
# True  -> "Forgotten Dungeon Map\nTier 3"   (two lines, as designed)
# False -> "Forgotten Dungeon Map (Tier 3)"  (single line fallback)
#
# ui.json and item-names.json both use \n freely, but levels.json has no
# existing multi-line entry, so whether the area-name widget honours one is
# unproven. If the newline renders literally, flip this to False and re-run.
LEVEL_NAME_TWO_LINE = True
