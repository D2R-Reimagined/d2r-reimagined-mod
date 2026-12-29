# Mod Studio project: layout, builds and scripts

The mod is a [Reimagined D2R Mod Studio](https://github.com/D2R-Reimagined/reimagined-d2r-mod-studio) project. The
game's excel tables and string catalogs are not kept as `.txt`/`.json` game files any more:

| Path | Holds |
|---|---|
| `source/tables/<name>.json` | one file per excel table. `base/` and top-level copies share one file while they are identical (`treasureclassex` has two, the banks differ). |
| `source/strings/<name>.json` | the `local/lng/strings` catalogs |
| `data/` | every other game file, at its game path (HD json, DS1, sprites, UI layouts...) |
| `compatibility/<profile>/` | what differs per build (see below) |
| `mod-project.json`, `modinfo.json` | project identity, the mod's modinfo |

Rows keep their order and every cell exactly; Mod Studio writes the same TXT bytes the
game has always read. Each row has a `sourceId` that profile rules refer to.

## Two builds from one source

| Profile | For | Deploys to | Differences |
|---|---|---|---|
| `d2rl` | D2RLoader (offline/non-ladder, plugins) | `mods/Reimagined` | none: the shared source as is |
| `ladder` | D2RLoader (ladder, plugins; based on `d2rl`) | `mods/Reimagined` | ladder-only table overrides under `compatibility/ladder/` (e.g. %EXP adjustments, pliers as rare drops instead of vendor stock) |
| `standard` | plain D2R, no loader | `mods/ReimaginedSoft` | own name and savepath (`ReimaginedSoft/`); no maps: the maps cube recipes are removed (`compatibility/standard/maps-soft/cubemain.json`) and the maps strings ship empty (their compact translations in `source/strings`), both written by the maps generator |

Neither build ships anything under `d2rloader/`. The D2RLoader build's plugins, memory
patches, `d2rloader/config/*`, `metadata.json` and the ladder's `.DISABLE_DEBUG` marker
come from their own projects (d2rl-plugins' `scripts/package-ladder-bundle.ps1`) and the
launcher, as before. Plain D2R lacks everything the loader and plugins add (game
rules in d2rloader.toml, the memory patches, every plugin fix), so the soft mod plays
like the mod without them.

Maps cannot work without `d2rl-maps.dll` (a player's first map only comes from the plugin), so
the soft mod leaves out what it can of them. Most maps rows stay as unused data: the mod's own
rows after them (Azmodan, Cydaea) are referenced by position, so a profile may only remove a
table's last rows (`"remove": true` rules), and the map treasure classes, states and Wardens are
still named by the rows that stay. See `scripts/maps/soft_mod.py`.

### String size (soft mod only)

Plain D2R crashes once the combined text of all its string catalogs passes a fixed size, Russian
first (Cyrillic is two bytes per character). D2RLoader lifts the limit. `string_budget.py` adds up
what a build hands the game per locale (the plain game's catalogs with the build's swapped in):

```powershell
python scripts\studio\string_budget.py               # the soft-mod build, from source/strings
python scripts\studio\string_budget.py --mode full   # the D2RLoader build
```

It needs the plain game's `local/lng/strings` (`--game-strings`, `D2R_GAME_STRINGS`, or
`..ase-files\data\data\local\lng\strings`). The limit goes in `string_budget.json`
(`maxBytes`, null until measured in game); `deploy.ps1 -Profile standard` stops when a build is over it.

## Day to day

- **Edit** tables and strings in Mod Studio (or its External editor), or with scripts.
- **Deploy** (replaces `scripts/copy-files.bat`):
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\studio\deploy.ps1                    # d2rl -> mods\Reimagined
  powershell -ExecutionPolicy Bypass -File scripts\studio\deploy.ps1 -Profile ladder    # ladder -> mods\Reimagined
  powershell -ExecutionPolicy Bypass -File scripts\studio\deploy.ps1 -Profile standard  # -> mods\ReimaginedSoft
  ```
  It runs the Mod Studio CLI build (`MOD_STUDIO_CLI`, or `..\d2r-mod-studio\src\ModStudio.Cli\bin\Release\net10.0\ModStudio.Cli.exe`).
- **Maps**: `python scripts/maps/generate_maps.py` writes the Studio tables directly (both
  banks) and refreshes the soft-mod rules; `--check` validates. Tests:
  `python -m unittest discover -p "test_*.py"` in `scripts/maps` and in `scripts/studio`.
- **Merging a branch that still has TXT files** (e.g. `next` before it is converted):
  ```powershell
  git merge --no-commit origin/next
  python scripts/studio/sync_from_txt.py --merge origin/next
  ```
  then keep the TXT/strings files deleted (`git rm` them), review and commit. Conflicting
  tables are written with conflict markers to `.studio/merge-conflicts/` and left alone.
  `--tree <data-root>` applies a whole native tree instead.

## Scripts

- `studio_tables.py`: read/write Studio tables and catalogs by game path, in native shapes
  (keeps row ids, splits/merges banks, writes Studio's exact JSON format).
- `deploy.ps1`, `sync_from_txt.py`, `string_budget.py`: above.
- `test_studio_tables.py`, `test_sync_from_txt.py`, `test_string_budget.py`: their tests.
