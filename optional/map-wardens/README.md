# Map Warden HD overlay

This directory contains the ten opt-in Warden rigs, animations, effects and registrations for the matching Season 2 mod tables. It stays outside the default Studio build. The regular build still uses the existing models and stock AI.

For a test package, merge this folder's `data` tree over a **separate copy** of the matching d2rl Studio build's `Reimagined.mpq/data` tree. Keep the relative paths. Use the matching Maps plugin from the `reimagined-loader` branch with `-WardenMode Markers` or `-WardenMode Damage`. Ordinary attacks can hurt players in either mode. See `docs/map-wardens/combat.md` in the plugins repository for the test commands and encounter details.

The overlay contains full character, missile and model LOD registries. Rebuild it when merging other changes to those registries. The authoring command `python -B scripts/maps/stage_warden_models.py` reads the sibling model job, extracted game files and current Studio output. It writes to the plugins workspace under `build/warden-models/data`. Run it again with `--check` before refreshing this folder. An existing checkout of this overlay needs no model authoring tools.

Only code and asset checks have run. In-game visuals, performance and balance are unverified.
