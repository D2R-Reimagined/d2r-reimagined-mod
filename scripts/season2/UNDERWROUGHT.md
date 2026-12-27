# Underwrought Hellrift encounters

Activate a natural Hellrift in the Blood Moor or a map body in a fresh local D2RDS game. The debug HUD preview does not spawn a wave. Each fully placed wave has five monsters. Their positions rotate with each wave. Normal area populations retain their original units.

| Family | Nailjack | Cairnback | Choirgrate | How to read the wave |
| --- | --- | --- | --- | --- |
| Blood | Vein Hook | Red Wake | Arterial Pin | Watch for red vents. Break contact to deny life steal. |
| Iron | Chisel Fan | Anvil Ring | Rivet Driver | Two heavies. The ten-tick brace fixes the aim. Move sideways or clear the ring. |
| Storm | Forked Rake | Thunder Cross | Split Choir | Two shooters. Close the distance through gaps in the forks. |
| Quicksilver | Flashcut | Gilt Scatter | Needle Rain | Lateral step before the volley. Leave the spot where the step began. |
| Coven | Briar Kiss | Thorn Circle | Twinned Thorns | Separate monsters from the same wave by more than ten subtiles to suppress their specials. |
| Aether | Aftercut | Ghost Fault | Echo Lance | Two shooters. Stay clear of the previous firing line for the delayed repeat. |

## Timing and tuning

One tick lasts 40 ms. The entrance uses a harmless SQ clip on skill 621. Its HD events are cosmetic. Skill damage comes from the server. Preview the three attack releases against their HTH action flags.

| Body | Emergence | First attack recovery | A2 release | Movement |
| --- | ---: | ---: | ---: | --- |
| Nailjack | 30 ticks | 3–9 ticks | 8 | One short running approach when the target is 6–14 subtiles away |
| Cairnback | 46 ticks | 9–15 ticks | 9 | Plants left then right, loads its wrists, breaks the soil and slams |
| Choirgrate | 38 ticks | 12–18 ticks | 5 | Can back off once after a close volley. Iron holds ground and Coven stays near allies |

The server plugin resolves both deployed TSVs and registers all 18 providers together. Check the server log for `Underwrought active` and the first `rise` and `special` results per variant. Status 0 indicates acceptance. Use `underwrought = false` in season2-crafting.toml for stock pools. Disable the old Act I prototype plugin on this profile.

## Rebuild

Run from the mod root with the sibling base-files extraction present. The authoring pass edits the Studio tables, strings, HD mappings, projectile definitions and event tracks of the existing model bundles. Rerun it after exporting new animation timelines.

```powershell
python scripts/season2/apply_underwrought.py
python scripts/season2/apply_underwrought.py --check
python scripts/season2/test_underwrought.py
.\scripts\studio\deploy.ps1 -Profile d2rl -WhatIf
```

The plugins repository contains the server AI in plugins/season2-crafting/src/underwrought.cpp. Run season2_runtime_handle_tests.exe with paths to the compiled monstats.txt and skills.txt to test those tables. The launcher refreshes the local ladder mirror at startup.
