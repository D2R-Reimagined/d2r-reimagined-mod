# Blade Sentinel | Season 2 balance decision

**Test physical pierce inheritance first.** Blade Sentinel now copies the Assassin’s accumulated physical resistance pierce on summon. Keep base damage, weapon scaling, movement and hit delay fixed. Investigate the delay display and measure whether a blade is worth placing while playing Blade Fury. A speed increase needs evidence that the blade arrives too late. A damage increase needs evidence that it connects reliably and still loses to the attack it replaces.

[Issue #1413](https://github.com/D2R-Reimagined/d2r-reimagined-mod/issues/1413) is Confirmed on [D2RR Season 2](https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307461250). It asks for speed and a reason to keep blades active. It contains no timings, builds or hit counts. [Prodigy’s Blade Fury build](https://github.com/D2R-Reimagined/wiki-content/blob/f2a9a955fa0a189f65d254ff4da17f738607e4a8/en/builds/assassin/prodigybladefurysin.md) invests 25 points but describes Sentinel as a synergy and omits it from the rotation. That is one example of the concern. Skill allocations alone cannot tell us how often anyone casts it.

**Evidence boundary** — 29 December 2026, [next at ab879aa5](https://github.com/D2R-Reimagined/d2r-reimagined-mod/tree/ab879aa579d41d6633f47f5ec0a0a4d2b3764af2). The ladder profile built locally. Both exported table banks matched the four Sentinel source rows. Apart from the new passive slot 13 and its formula, these rows match [3.1.1](https://github.com/D2R-Reimagined/d2r-reimagined-mod/tree/3.1.1) on named non-comment fields. The build produced 18 unrelated unresolved item references. The 20-point update changes only `maxlvl` in the Sentinel row. The comparisons below use file data and explicit models. There are no measured casts, player usage rates or in-game DPS samples here.

## What has already changed

| Reference | Velocity / Run | NextDelay | One-hand weapon contribution | Flat gain per rank above 28 |
| --- | ---: | ---: | ---: | ---: |
| Local stock D2R extract | 12 / 12 | 25 | 75% | 5 |
| Reimagined v1.21.1 | 10 / 10 | 25 | — | — |
| Reimagined v.2.0.0 | 15 / 15 | 15 | 75% | 5 |
| v2.1.0, 3.1.1 and current ladder | 15 / 15 | 15 | 100% | 17 |

The [wiki’s 50% move speed increase](https://github.com/D2R-Reimagined/wiki-content/blob/f2a9a955fa0a189f65d254ff4da17f738607e4a8/en/assassin.md#L26-L36) matches the historical 10 → 15 change. The current movement fields are 25% above the local stock values. Actual travel time depends on the BladeCreeper AI. The summon flies. Its collision missile has no simple velocity value to raise.

**Check the tooltip first.** [Skill 257](../source/tables/skills.json) has no `delay` or `localdelay`. The [description](../source/tables/skilldesc.json) still requests a 25 / 25 second casting-delay line. The [missile’s](../source/tables/missiles.json) 15-frame repeat-hit field is a separate mechanic. Record the actual tooltip and successive releases with two attack speeds. If the one-second line appears and faster recasts work, remove just that line and verify current and next ranks. If an actual lock persists, isolate animation time from any cooldown before changing movement.

## What one placement has to buy

| Effective rank | Mean Sentinel flat | Mean Fury flat | Sentinel duration | Sentinel / Fury mana | Fury primary count |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 8.5 | 7.5 | 4.00 s | 3 / 5 | 2 |
| 16 | 61.5 | 37.5 | 11.20 s | 4.875 / 8.75 | 2 |
| 20 | 81.5 | 51.5 | 13.12 s | 5.375 / 9.75 | 2 |
| 25 | 118.5 | 73.5 | 15.52 s | 6 / 11 | 3 |
| 40 | 349.5 | 160.5 | 22.72 s | 7.875 / 14.75 | 5 |
| 50 | 519.5 | 220.5 | 27.52 s | 9.125 / 17.25 | 6 |

Duration is `(100 + 12 × (rank − 1)) / 25` seconds. At rank 25 a three-second pack exposes at most **19.3%** of the blade’s lifetime if the player moves on. More duration would do little there. Across ranks 25–40 Sentinel’s flat component rises 195%, Fury’s 118%. Soft ranks already reward Sentinel strongly.

For a normalized physical comparison, take the mean base damage from the five level bands, multiply by `1 + 0.10 × hard points in the other two blade skills`, then add 100% of one-hand weapon damage for Sentinel or 75% for Fury. Both use HitShift 8. The table excludes accuracy, block, critical hits, attributes, off-weapon bonuses, resistance, procs, rounding of final damage and time spent attacking. These are **successful direct-hit comparisons**, with one Fury primary as the unit. Fury can pierce and create follow-up missiles. A cast can land fewer or more hits than its primary count.

| Hard ranks Sentinel / Fury / Shield | Bonus ranks | [Weapon](../source/tables/weapons.json) and mean | Sentinel | Fury | Sentinel hits to beat two / four Fury hits |
| --- | ---: | --- | ---: | ---: | ---: |
| 1 / 0 / 0 | 0 | Katar 5.5 | 14.00 | locked | — |
| 10 / 1 / 0 | 0 | Blade Talons 12 | 53.25 | 24.00 | 1 / 2 |
| 1 / 10 / 0 | 0 | Blade Talons 12 | 29.00 | 37.05 | 3 / 6 |
| 15 / 15 / 5 | 0 | Hand Scythe 26.5 | 199.00 | 126.38 | 2 / 3 |
| 20 / 20 / 20 | 0 | Feral Claws 37.5 | 445.00 | 285.63 | 2 / 3 |
| 20 / 20 / 20 | 15 | Full Suffering 143.5 | 1,466.00 | 760.13 | 2 / 3 |

The last row uses the top physical rolls on [Full Suffering](../source/tables/uniqueitems.json) and +15 **total** bonus ranks. Low rolls give 1,417.50 vs 723.75. The other bases are plain weapons for reproducibility. Equal time is the important comparison. If a placement costs 1.5 Fury attacks and each attack lands four primary-equivalent hits, the rank-20 example needs four Sentinel hits to win. If placed during otherwise idle time, even one hit helps.

**Trap slot test.** Sentinel shares `assassintrap` with the other traps, capped at five plus equipment. Use a feasible hybrid with 20 each in Sentinel, Fury and Lightning Sentry, one each in Shock Field and Charged Bolt Sentry, no Blade Shield or soft ranks, and Feral Claws. A Sentinel hit scores 282 versus 130.65 per lightning bolt. On a Hell bovine with 50% physical and lightning resistance, three Sentinel hits cover five successful bolt hits and five cover all nine. This assumes one target, no pierce or added bonuses. Compare five sentries against four plus one blade in the same fight, counting actual bolts lost before the pack dies. A dedicated blade build with spare slots pays no displacement cost.

## Two ways a bigger number could miss the problem

### Physical resistance and accuracy

**Before the change**, the 3.4.95032 engine trace and offline test showed that Blade Sentinel did not inherit the Assassin’s physical resistance pierce through the normal cast and hit path. [Claw Mastery #1452](https://github.com/D2R-Reimagined/d2r-reimagined-mod/pull/1452) now grants 20 points at 20 hard ranks and 25 with 15 additional ranks. The engine uses the blade’s own stats when applying resistance. A live test is still needed to check for any additional effects in a running ladder bundle.

#### Why ownership matters

1. [Claw Mastery](../source/tables/skills.json) has the claw filter `h2h` and grants `passive_dmg_pierce` (stat 366). [Blade Sentinel](../source/tables/skills.json) grants its summon `item_pierce_damage_immunity` (192) in passive slot 2. These have separate lookups in the [stat table](../source/tables/itemstatcost.json). The original Sentinel row had no slot for 366. Slot 13 now copies `stat('passive_dmg_pierce'.accr)` once, so the blade gets the same total as its owner. Claw Mastery retains its own weapon requirement and soft-rank cap. Gear that grants `pierce-dmg` still contributes independently. The blade AI separately transfers attack rating stats 19 and 119.
2. Skill 257 summons `bladecreeper`. Its [BladeCreeper AI](../source/tables/monai.json) initially uses the summoner when creating the missile, then **reassigns the missile owner to the blade**. This explains why using the Assassin’s weapon damage does not establish whose pierce is applied. The missile’s hit function 37 allows normal damage processing.
3. On a successful missile hit, the damage path resolves that reassigned owner. In the RotW ruleset, the physical component specifies resistance 36, immunity piercing 192 and resistance piercing 366. The final pierce lookup reads the damage attacker, which is the summoned blade. It does not walk up to the Assassin. The loader’s default resistance bridge and unit stat reader preserve that distinction.

#### Controlled offline results

Fixed 1,000 physical damage before mitigation, successful hit, ordinary monster, no block, flat reduction, curses or absorb. The baseline removes only slot 13. The direct player case checks the resistance calculation. The Assassin’s pierce inputs are simulated.

| Physical resistance | Mastery pierce | Gear pierce | Baseline | New Sentinel | Direct player |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 50% | 0 | 0 | 500 | 500 | 500 |
| 50% | 20 | 0 | 500 | 700 | 700 |
| 50% | 0 | 10 | 500 | 600 | 600 |
| 50% | 20 | 10 | 500 | 800 | 800 |
| 50% | 25 | 0 | 500 | 750 | 750 |
| 50% | 30 | 10 | 500 | 900 | 900 |
| 75% | 20 | 10 | 250 | 550 | 550 |

The [offline check](../scripts/balance/check_sentinel_pierce.py) passed 54 cases for each exported ladder bank across three resistances, six loadouts and three attacker or transfer conditions. It uses a hash-pinned local image captured on 9 November 2026, the exported ladder rows, and the loader mapping in `core_gameplay_loop.cpp` (slot 1128) checked against Loader `e78f051`. It executes isolated portions of the native passive loop, AI, owner reassignment, owner resolution, damage dispatch and resistance math under Unicorn. The test supplies synthetic units and stat lists, substitutes formula results, missile allocation, ancillary game services and callbacks, and starts the impact check after collision. It does not run a live game, simulate every plugin or verify actual Claw Mastery activation on the player.

Run from the repository root with a ladder build and the matching local capture. The checker uses no game process and writes no gameplay files.

```powershell
uv run --no-project --with unicorn==2.1.4 python scripts/balance/check_sentinel_pierce.py 'C:\dev\d2r\runtime-baselines\loader-1.3.1-beta-game-3.4.95032\image.bin'
```

**Balance decision.** Adding 20 points of pierce raises a physical hit by 40% against 50% resistance and 80% against 75%. With 10 more from gear, those gains reach 60% and 120%. Remeasure placement value with the fix before considering more damage or speed.

**Live confirmation.** Use a claw and a Hell bovine with 50% physical resistance. Turn off mercenaries, other traps, curses and procs. Try zero and 20 hard Mastery ranks without bonus ranks, each with zero and 10 gear pierce. Recast after each change. Stallion Hooves grants 10 pierce and also changes damage and deadly strike. Compare the physical damage retained on ordinary hits, since raw damage can change across loadouts. Log player and blade stat 366, missile owner, attacker, defender stat 36 and physical damage before and after mitigation. Expect 50%, 60%, 70% and 80% retained at 0, 10, 20 and 30 total pierce. Repeat without a claw to check gear alone. Test equipment swaps on an existing blade separately.

#### Blade Fury and Blade Shield

Both skills use the Assassin as the attacker when applying physical resistance. Leave their gameplay rows unchanged. Copying the player's pierce is necessary for Sentinel because its summon owns the hit.

| Skill | Server path | Attacker at mitigation |
| --- | --- | --- |
| Fury | Skill 266, server function 8, primary 789, then follow-ups 790 and 791 via hit function 20 | Assassin on all three |
| Shield | Skill 277, server function 124, [bladeshield state](../source/tables/states.json) active function 146, attachment 553, then damaging missile 552 via hit function 20 | Assassin on 552 |

The [missile table](../source/tables/missiles.json) lists Blade Fury in the Skill column for 552. This does not assign the attacker. Hit function 20 takes the parent's resolved owner into the new missile's creation record. The test checks the owner passed into creation, executes the native owner assignment, then verifies both the attacker and the unit consulted for stat 366 during mitigation.

Append `--player-blades` to the offline command above. The 72 cases per bank cover four damaging projectiles, three resistances and the same six loadouts. All passed in both ladder exports. At 50% resistance the four projectiles each retained 500, 600, 700 and 800 of 1,000 physical damage with zero, gear only (10), Mastery only (20) and both (30). Each projectile is normalized independently. These values cannot be added to estimate a cast.

The probe begins Fury at cast and Shield at an active state tick. It substitutes spatial selection, formula values and allocation, and supplies fixed physical damage after collision and skill-specific damage processing. The remaining in-game check is to confirm the Assassin's actual stat with a claw equipped, a gear swap and a non-claw control. Isolate Shield from Fury and compare retained fractions on ordinary hits, including a secondary Fury target.

#### Roster sensitivity

| [Hell roster](../source/tables/levels.json) | Unique IDs | Median physical resistance | At least 50% | Rank-35 Sentinel hit loses to one Fury hit if only Fury gets 25 pierce |
| --- | ---: | ---: | ---: | ---: |
| Campaign level IDs 1–132 | 343 | 33% | 97 | 29 |
| RMAP rows | 97 | 35% | 34 | 7 |

Each distinct `nmon*` ID counts once using [monstats](../source/tables/monstats.json) `ResDm(H)`, blank as zero. These are roster counts, not spawn frequencies. At 50% resistance, a 25-point difference changes the rank-35 ratio from 1.93 to **1.29**. At 75%, it falls to **0.96**. Matching a missing 25 points at 50% resistance with raw damage would require +50% and would grossly overpay on easier monsters. Compare low and high resistance with identical gear, controlling for Mastery’s damage and attack rating. Record contacts separately from landed hits. Use a controlled local variant isolating only the pierce term if changing hard points would confound the result.

### Earlier contact can cost return hits

Assume travel speed scales linearly, instant turns, one point target halfway along a straight lane, a guaranteed hit on each eligible crossing and no startup. Going 15 → 18 cuts transit time by **16.7%**. It saves only 2 frames (80 ms) on a 12-frame transit. A fixed startup makes the percentage gain from button press smaller.

| Baseline one-way time | Current eligible frames in 3 s | Speed 18 eligible frames | Difference |
| ---: | --- | --- | ---: |
| 16 frames | 8, 24, 40, 56, 72 | 7, 34, 60 | −2 |
| 20 frames | 10, 30, 50, 70 | 9, 25, 42, 59 | 0 |
| 24 frames | 12, 36, 60 | 10, 30, 50, 70 | +1 |

Sweep all 33 integer one-way times from 8 through 40 frames. Round each crossing up, allow hits at least 15 or 16 frames apart and exclude the window endpoint. The two spacing assumptions bracket the boundary described for stock Sentinel by [The Amazon Basin](https://www.theamazonbasin.com/wiki/index.php?title=Blade_Sentinel). [Blizzard’s 2.7 notes](https://news.blizzard.com/en-gb/article/23938388/diablo-ii-resurrected-ladder-season-4-has-concluded) motivate testing simultaneous casts separately.

| Speed 18 vs 15 | More / same / fewer eligible hits at 15-frame spacing | At 16-frame spacing |
| --- | --- | --- |
| First second | 4 / 27 / 2 | 3 / 28 / 2 |
| First three seconds | 16 / 13 / 4 | 14 / 15 / 4 |

These timings are sensitivity checks. Actual turn pauses, collision width, moving enemies and repeated blades could change the result. The sweep supplies counterexamples to a guaranteed improvement. It cannot predict the share of real fights affected.

## Test order and decision rules

1. **Baseline mechanics.** Capture tooltip, input, release, first overlap, first life loss, turn and next damage frame. Test 1, 2 and 5 blades on a stationary target, then add extra trap gear. Confirm actual spacing and whether different casts interfere. Keep Blade Shield, mercenary, shadows and procs off for isolation. Check a controller placement and a joined client for targeting or position errors.
2. **Cost of placement.** At unlock compare with ordinary attacks. At effective ranks 15, 20 and 35 compare A, uninterrupted Fury, with B, one Sentinel then Fury. Same skill allocation, attack speed, gear, player count and encounter. Start the clock on first input. Run a moving campaign pack, a stationary elite and a dense map lane. Repeat the hybrid comparison above. Restore normal gear and Shield for the final comparison. Keep pre-casting separate.
3. **Diagnose the loss.** Record each missed blade as late arrival, wrong path, overlap without damage, or early replacement when observable. Keep unknowns separate. If the target dies before contact, record zero hits and a late arrival. Never discard those runs. If blades land and make a useful difference on elites or lanes, keep the niche even if Fury wins short fights.
4. **Only if arrival is the recurring failure**, test one isolated local change to Velocity and Run together, first 15 → 16, then 18 only if necessary. Check that transit actually changes. Freeze damage, delay, cap, targeting and AI. Check the 16- and 24-frame routes above, a two-handed weapon (`Half2HSrc`), extra traps and Swarming Blades’ 15% level-50 on-striking proc.
5. **Ship or hold.** Proposed thresholds below are engineering decisions for this trial. They are not measured outcomes.

| Result | Action |
| --- | --- |
| Unclear data, meaningful niche, or only the tooltip is wrong | Keep balance unchanged. Correct a reproduced display defect independently. |
| At least 5 of 20 baseline placements arrive after the target dies in a repeatable lane | Qualifies for a speed experiment. Require the candidate to halve late arrivals, improve median paired clear time by at least 5% with 16/20 faster pairs, and preserve elite damage within 10%. Repeat the winning setup on a second lane. Reject desync or repeatable short-route losses above 10%. |
| Frequent overlap without life loss, resistance-specific deficit or abnormal recast lock | Investigate hit checks, inheritance, repeat-hit delay or animation separately. No global damage increase. |
| Timely reliable hits, but adding Sentinel costs at least 10% median clear time in both its intended lane and elite tests at two investment levels, with at least 16/20 losses per setup | Reopen damage tuning only after ruling out the above. Estimate the deficit from displaced Fury damage divided by actual useful Sentinel damage over equal time. Retest the affected rank band first and protect the level-50 proc. |

### Reproduce and record

From the worktree root with Python 3 and the historical tags available, run the following. Omit `--verify-build` without a local Mod Studio ladder build, or `--release` on a shallow clone. Add `--stock <path-to-stock-global-excel>` for the optional stock comparison.

```powershell
python scripts/balance/blade_sentinel.py --release --verify-build
python -m unittest discover -s scripts/balance -v
python scripts/balance/blade_trials.py .studio/lane-20-clear.csv --create 20
python scripts/balance/blade_trials.py .studio/lane-20-clear.csv --better lower
```

Fill the CSV before the last command. Use one file per endpoint and setup. A is control and B is trial, even when run in BA order. Record seconds for clear time, frames for timings or counts for hits. Use `--better higher` for hits or damage. Keep late arrivals as a separate binary endpoint. In notes capture build, rank, weapon, target, distance, party size, input device and clip reference. Use matched fresh packs, alternate order and avoid repeatedly treating one recording as independent evidence.

The tool reports paired changes, wins, ties and a two-sided sign test excluding ties. With 16 wins and four losses the nominal p-value is 0.0118. Preselect the primary lane and endpoint before the trial. Treat extra comparisons as exploratory, and replicate before deciding. A zero control suppresses percentage output. The script never edits game files.
