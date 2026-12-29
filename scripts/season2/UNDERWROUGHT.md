# Underwrought Hellrift encounters

Activate a natural Hellrift in the Blood Moor or a map body in a fresh local D2RDS game. The debug HUD preview does not spawn a wave. Positions rotate with each wave. Ordinary area populations retain their original units.

## Campaign progression

**One craft is available on timeout even with zero kills.** The first two goals add a second and third choice. The last goal stops the waves and opens the altar early. Kills anywhere in the same area count while the rift is active. Drop odds, craft weights and source restrictions are unchanged. The five campaign crafts reroll a rare, reroll a magic item, reroll sockets, add a magic equipment affix or add a charm/jewel affix.

| Stage | Underwrought median HP vs local | Wave size | Two choices | Three choices | Finish | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Normal Act I, area levels 1–6 | 55% | 2 | 1 | 3 | 4 | 12–18 |
| Normal Act I, Tower and area levels 7+ | 65% | 2 | 2 | 4 | 6 | 12–18 |
| Normal Act II | 75% | 3 | 3 | 6 | 8 | 12–18 |
| Normal Act III | 85% | 3 | 4 | 8 | 10 | 12–18 |
| Normal Act IV | 95% | 4 | 5 | 10 | 13 | 12–18 |
| Normal Act V | 105% | 5 | 6 | 12 | 16 | 12–18 |
| Nightmare | 115% | 5 | 7 | 15 | 20 | 15–18 |
| Hell | Original stats, about 133% | 5 | 8 | 18 | 25 | 18 |
| Maps | Original stats | 5 | 8 | 18 | 30 | 12–18 |

**Timing.** The first wave appears immediately and the next waves arrive every three seconds until expiry or completion. On the shortest timer, Nightmare has six seconds after wave four and Hell has six seconds after wave five. A blocked spawn can reduce the available kills. In Normal Act I the next wave waits while more than one wave's worth of successful placements remain uncredited. At zero kills Blood Moor stops at four enemies. Map timers and rewards retain the original rules, including the need for nearby kills to reach 30 on shorter timers.

**Health.** The [375-row area audit](../../outputs/season2_campaign.csv) estimates HP from the midpoint of each MonStats range and expansion MonLvl multipliers, before player-count bonuses and rounding. Each area compares the median across all 18 family/body combinations with the median of its ordinary monster slots, counting repeats. The table above rounds the median of those ratios for each stage. The audit lists the local copies separately. Individual packs vary. Basic hit estimates exclude specials, extra damage types, critical hits and mitigation. Three areas lack local slots and the Ancients are excluded as a boss-only comparison.

**How to tune.** Edit PACING and the Normal groups in apply_underwrought.py. Normal uses monster row levels. Nightmare monsters use area levels, so the generator groups comparable local HP coefficients across the five acts. In both difficulties the multiplier preserves differences among bodies and families within each group. The 18 original rows remain at full strength for Hell and maps. The server uses the selected difficulty and area at activation for both the opening wave and the HUD. If the custom AI is unavailable, campaign waves fill the Underwrought slots from the area's local pool. Maps retain their stock family fallback.

## Campaign monsters

| Stage | Local copies | Underwrought |
| --- | ---: | ---: |
| Normal I | 1 | 1 |
| Normal II | 2 | 1 |
| Normal III | 1 | 2 |
| Normal IV | 2 | 2 |
| Normal V, Nightmare and Hell | 2 | 3 |

Blood Moor rotates Zombies, Fallen and Quill Rats. Each area uses up to three ordinary melee types and one ranged type from its own mon or nmon slots. If no safe type is available the generator takes up to two from the same act. The audit names each pool and its source. The local versions use the original model and AI, have no additional pack or death properties, and are never added to the ambient population. Their Normal levels and HP are capped by the encounter band. In Nightmare and Hell their HP midpoints are capped at approximately 125% and 140% of the lightest local median they share.

When a guest is listed, every third object ID allows a single demon to replace one local on wave three. Only Goatmen, Corrupt Rogues and Act V Minions qualify. Early Normal has no guest. The two Underwrought in Act III allow the Coven pair to work.

Campaign states 309 through 314 apply only to wave spawns. They use HD color shifts 111 through 116 with the family palette, matching light and the original ring or ripple. Blood is crimson, Iron orange, Storm blue, Quicksilver gold, Coven green and Aether violet. Priority 40 lets cold, poison and other status effects take precedence. Compare a spawned unit against an ambient one in HD and check a second client. The server wave log reports how many marks the SDK accepted. Maps retain their original auras and pools.

## Family progression

- **Act I** uses the emergence animation followed by basic attacks. No family specials, regeneration, bonus attack effects or running approach.
- **Act II** introduces family casts with 40 extra ticks between specials, reduced skill ranks and no Aether repeat, sidestep or Coven pairing.
- **Act III** enables Nailjack pursuit, Quicksilver sidesteps and paired Coven attacks. Special cooldowns still have 20 extra ticks.
- **Act IV onward** uses full behavior, including ranged retreats and the delayed Aether repeat. Normal Coven uses a lower poison rate throughout the campaign. Nightmare, Hell and maps use the original spell.

For playtesting, compare a fresh melee character and a starter caster in Blood Moor, Stony Field and the Tower. Record time to two choices, surviving monsters at timeout, and potions used. Check the paired Coven attack in Act III and the first Aether repeat in Act IV. In Nightmare and Hell, test the shortest timer in a cleared area. Verify that a zero-kill timeout gives one craft in every difficulty.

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

The server plugin resolves both deployed TSVs and filters the Brute and QuillRat AI callbacks by exact monster ID. Check the server log for `Underwrought active` with 28 campaign monster bands and the first `rise` and `special` results per variant. Status 0 indicates acceptance. Use `underwrought = false` in season2-crafting.toml to test the fallback pools. Disable the old Act I prototype plugin on this profile.

## Rebuild

Run from the mod root with the sibling base-files extraction present. The authoring pass edits the Studio tables, strings, HD mappings, projectile definitions and event tracks of the existing model bundles. Rerun it after exporting new animation timelines.

```powershell
python scripts/season2/apply_underwrought.py
python scripts/maps/generate_maps.py
python scripts/season2/audit_hellrifts.py outputs/season2_campaign.csv
python scripts/season2/apply_underwrought.py --check
python scripts/season2/test_underwrought.py
.\scripts\studio\deploy.ps1 -Profile d2rl -WhatIf
```

Ship the mod and the matching season2-crafting plugin together. Keep the generated map header in sync with plugins/maps/src/map_tables.gen.h. Run season2_runtime_handle_tests.exe with the built monstats.txt, skills.txt and crafting_config.json paths in that order. The launcher refreshes the local ladder mirror at startup.
