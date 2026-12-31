# Season 2 skill balance before the test ladder

**Recommended first build** — Test faster Blade Sentinel travel and shorter Leap airtime. Start a separate cold Sorceress prototype now. Include it only if two Sorceresses can reliably see and consume their own marks. Keep each change independently reversible.

The first ladder should answer three questions. Is a moving blade worth a trap slot? Can a Barbarian land and act in time to dodge? Does switching cold spells reward aiming at survivors enough to be worth another keybind?

Snapshot on 29 December 2026 · [D2RR Season 2](https://github.com/orgs/D2R-Reimagined/projects/2/views/1) · [mod `next` at ab879aa5](https://github.com/D2R-Reimagined/d2r-reimagined-mod/tree/ab879aa579d41d6633f47f5ec0a0a4d2b3764af2) · [plugins at bc50c4b9](https://github.com/D2R-Reimagined/d2rl-plugins/tree/bc50c4b9) · BaftDastard’s 26 December feedback.

The board has 84 items, including 61 drafts. Its statuses are 16 Testing, 6 Pending Revision, 2 Confirmed, 59 Ideas and 1 On Hold. It has no priority field. The order below is a recommendation based on board readiness, what players will notice on a fresh character, and whether we can undo each change independently. All trial numbers are starting hypotheses. No in-game results are assumed.

**Skill cap update.** The trials below use 20 hard points per skill. Bonus ranks can still raise effective levels above 20. When comparing builds, record where the five points saved per maxed skill go. For example, Ice Blast with Glacial Spike and Blizzard maxed now costs 60 points across the three skills, down from 75. Its synergy bonus falls from +400% to +320%, and it still fires five missiles.

### Hard-point checks before the ladder

Check the tooltip and the actual cast separately. Give a character with 19 hard points a bonus rank from gear, then replace it with the twentieth hard point. Only the invested point should unlock these bonuses.

| Skill | Expected result |
| --- | --- |
| Lightning Bolt | Start with one projectile. Lightning Fury and Charged Strike each unlock one more at 20 hard points. Try both orders and an older save with more than 20 points. |
| Feral Rage and Maul | Start with two charges. Gain one at ranks 3, 5, 8, 10, 13, 15, 18 and 20. At ten charges and no bonus ranks, expect +200% and +400% enhanced damage respectively, down from +220% and +450% at rank 25. |
| Ice Barrage | Gain a projectile at 5, 10, 15 and 20 hard points, up to five. Confirm the radius and next-rank preview at each step. |
| Firestorm | The maker missile's range value reaches 45 at rank 20. Compare coverage on a clear lane with the previous 25-point build. The skill now creates nine missiles, down from eleven. |

Compare the following changes at equal point budgets. Values are contributions from the named skills before equipment and final stat caps.

| Class | Previous maximum → 20-point maximum |
| --- | --- |
| Amazon | Jab physical damage reduction 30% → 25%. With at least five bonus ranks, Elemental Covenant's maximum resistance penalty grows from 10 to 15 points and Titans Covenant's attack and movement speed penalties grow from 25% to 30%. |
| Assassin | Charged Bolt, Wake of Fire, Snowlash, Lightning, Flameburst, Glacial Burst and Death Sentry each fire 10 → 9 shots. Shock Field spikes 10 → 9, Blade Shield missiles 6 → 5, Claw Mastery physical pierce 25 → 20. |
| Barbarian | Melee Mastery critical strike chance 35% → 30%. |
| Druid | Twister missiles 8 → 7. Check Firestorm coverage and fully charged attacks as above. |
| Necromancer | Clay Golem's Defiance level 13 → 11, Skeleton Mastery's Open Wounds chance for skeleton warriors 5% → 4%, Revive summons 10 → 9. |
| Paladin | Resist Fire, Cold and Lightning each grant +25 → +20 maximum resistance while active and +12 → +10 passively. |
| Sorceress | Warmth life after each kill 25 → 20, Static Field life reduction 25% → 22%. |

## Pickup order

| Order | Work and board status | Deliverable and dependency |
| --- | --- | --- |
| 0 | Retest the six Pending Revision cards and relevant Testing cards | QA records a clean baseline on the intended bundle. Resolve reproducible progression or multiplayer regressions first. |
| 1 | [Blade Sentinel](https://github.com/D2R-Reimagined/d2r-reimagined-mod/issues/1413) · Confirmed | Mod data. One speed comparison after checking Claw Mastery. Smallest independent change. |
| 2 | [Leap][leap] · Ideas | Mod data. Compare landing times independently of damage. Preserve both skill IDs for this test. |
| 3 | [Ice Blast / Glacial Spike][cold] · Ideas | Gameplay and UI. Start the ownership test alongside 1 and 2. This is the one new interaction worth trying before opening. |
| 4 | [Zeal][zeal] and [Sacrifice][sac] · Ideas | Next candidate if there is another full test cycle. Compare shorter commitments and measure splash before adding a new attack. |
| 5 | [Death Sentry][death] then [Shadows][shadows] · Ideas | Isolated experiments after the first build. Test trap economics before adding more AI-controlled casters. |
| 6 | [Two-handed combat][twohand], [Charge][charge] and [auras][offense] · Ideas | Prototype one attack against the measured melee baseline. Decide its tree slot and synergies together. |

If time is short, take **0 and 1**, then any passing independent change. A failed experiment stays out. Do not delay opening to fill a class quota.

## 0 · Establish what actually needs fixing

All six Pending Revision issues are closed in the repository. Start from what merged. Record a pass or a specific failure before spending another balance change on them.

| Card | First check on the candidate bundle |
| --- | --- |
| [War Cry #1447](https://github.com/D2R-Reimagined/d2r-reimagined-mod/issues/1447) | [#1445](https://github.com/D2R-Reimagined/d2r-reimagined-mod/pull/1445) adjusted Cloaker Beast and Deus et Diabolus. Compare starter and geared Singer clear times in the open and against a wall. Separate a wall-echo outlier from baseline damage before cutting Battle Cry synergy. |
| [Prayer #1450](https://github.com/D2R-Reimagined/d2r-reimagined-mod/issues/1450) | [#1449](https://github.com/D2R-Reimagined/d2r-reimagined-mod/pull/1449) kept dual Prayer. With only item Prayer, adding Meditation and Cleansing should give zero extra healing per pulse. Repeat on a Paladin with one invested Prayer point and verify the extra heal returns. |
| [Claw Mastery #1448](https://github.com/D2R-Reimagined/d2r-reimagined-mod/issues/1448) | Check equivalent claw and non-claw setups at 1 and 20 hard points. Verify actual Blade Sentinel hits against physical resistance separately from the player’s physical pierce display. |
| [Skeletons #1451](https://github.com/D2R-Reimagined/d2r-reimagined-mod/issues/1451) | Fresh Normal character, first five Mastery ranks. Check warrior survival and hits to kill, then confirm the flat damage bonus stops growing at +5. |
| [Max resistances #1456](https://github.com/D2R-Reimagined/d2r-reimagined-mod/issues/1456) | Verify reduced item rolls and the intended 90% player and mercenary ceiling separately. Include active and passive Resist auras. |
| [Map variety #1453](https://github.com/D2R-Reimagined/d2r-reimagined-mod/issues/1453) | Smoke-test dangerous packs and record map, density and modifiers. Use a fixed campaign encounter for primary comparisons so a different spawn mix cannot masquerade as a skill buff. |

Carry forward the board’s **Testing** controls for mana [#1401](https://github.com/D2R-Reimagined/d2r-reimagined-mod/issues/1401), Wake of Fire range [#1434](https://github.com/D2R-Reimagined/d2r-reimagined-mod/issues/1434) and Blade Shield range [#1400](https://github.com/D2R-Reimagined/d2r-reimagined-mod/issues/1400). Keep those values fixed during these trials.

## 1 · Blade Sentinel should reach a fight before it ends

At level 6 the player should be able to throw a blade down a lane, move, and see it cut through the next group. A faster blade could cross between eligible hits and actually lose damage.

- **Change one variable.** Compare `monstats.bladecreeper` Velocity/Run **15/15 → 18/18**. First prove these fields change travel time. Keep `blade creeper` missile NextDelay 15, duration, weapon fraction, synergies and trap cap fixed. If speed is unchanged, identify what controls movement before touching damage.
- **Test.** Time release to first contact on the same lane, then count hits over one full lifetime against a stationary elite and a moving pack. Compare one blade, a full trap field and spending the same attack time on Blade Fury. Repeat with Blade Shield and check the displayed casting delay against actual recasting.
- **Take it if** median first contact is at least 10% earlier, single-target lifetime damage stays within 10% of baseline and testers find a reason to recast while moving. If travel improves but sustained damage falls, inspect missed return passes first.

## 2 · Give Leap a responsive landing

The draft and feedback agree on a single damaging Leap. The immediate complaint is time spent helpless in the air. Separate those decisions.

- **Timing trial.** Change only the minimum airborne frames (`Param5`) on Leap **8 → 6** and Leap Attack **12 → 8**. Measure input to landing and input to first accepted move or attack at short, medium and maximum valid distance. Check 1 and 20 hard points in Leap, blocked landings, stairs, repeated jumps and a remote client. If long jumps still float, test speed separately. The two skills currently gain 5 and 1 speed points per hard Leap rank respectively.
- **Take it if** short jumps return control at least two simulation frames sooner on each changed skill, with no missed hits, extra landing damage, rubber-banding or repeatable knockback lock. If animation recovery dominates, stop reducing the airborne floor.
- **Merger follow-up.** Try one physical landing pulse on Leap in isolation. Avoid pushing enemies out before it connects. Measure it against [Tectonic Slam and Carnage][slam]. Before retiring ID 143, migrate Whirlwind’s prerequisite and 5% per-point damage synergy, Leap Attack’s reciprocal scaling, Dragoon’s Shank and Grimleaper. Cover old saves, refunds, hotkeys, monster variants and tree layout. Preserve IDs and row order. [PR #1273](https://github.com/D2R-Reimagined/d2r-reimagined-mod/pull/1273) conflicts with `next` and describes a Taunt variant. Use it for comparison only.

## 3 · Glacial Spike marks the pack, Ice Blast shatters survivors

Keep Ice Blast useful alone from level 6. At level 18, Glacial Spike freezes a group and leaves visible cracks. A player can keep controlling the crowd or aim Ice Blast through the survivors for a payoff. Spike travels faster than Blast (18 vs 12), which helps the setup arrive first at range.

**First prove the interaction.** In a two-player test, distinguish marks by caster and target, display the right cue, consume exactly once on a valid hit and expire cleanly. If those operations cannot be kept in sync, leave the live spells alone. A generic frozen check would allow mercenaries, Blizzard and other players to supply the setup and would fail against unfreezable bosses.

| Event | Proposed rule |
| --- | --- |
| Spike deals cold damage | Mark each damaged enemy for 2 seconds. Refresh only, one per caster per target. Freeze immunity alone does not stop a mark. A fully resisted hit gives none. |
| That caster’s Blast hits a marked enemy | Consume once for **+35% of that Blast hit** as cold damage on that target, with a short shatter cue. No extra freeze, secondary projectiles, proc rolls or chain reactions. Other projectiles can consume marks on different targets. |
| Miss, expiry, death, despawn or departure | A miss leaves the mark until expiry. Clear stale state on the other events, including caster departure. No saved marks. |

**Why try 35%?** Both skills already scale off one another and Blizzard. Blast reaches five missiles at 20 hard points, Spike three at 16. Both missiles have NextDelay 3. Multiplying tooltip damage by missile count would overstate what hits one target.

| Hard points in each spell / Blizzard | Effective pair level | Blast | Spike | Spike then boosted Blast vs two stronger hits |
| --- | ---: | ---: | ---: | ---: |
| 1 / 0 | 1 | 11.34 | 22.55 | −16.1% |
| 8 / 0 | 8 | 83.23 | 109.35 | +1.4% |
| 20 / 0 | 20 | 602.55 | 617.25 | +15.9% |
| 20 / 20 | 20 | 973.35 | 1,028.75 | +13.9% |
| 20 / 20 | 35 | 2,715.30 | 2,460.00 | +12.8% |

These are average damage estimates for one connecting hit per cast, before engine rounding, mastery, resistances and other bonuses. Use the [skill table](../source/tables/skills.json) min/max increments through levels 8, 16, 22 and 28, average and halve for HitShift 7, then apply 8% per synergy point to Blast and 10% to Spike. The last column is `(Spike + 1.35 × Blast) / (2 × max(Spike, Blast)) − 1`.

**The unlock is the weak spot.** At character level 18 with 10 points in Blast, one in Spike and no bonus levels, the same estimate gives 82.35 and 41 damage. The combo trails two Blasts by 7.6% on one enemy. Let the area freeze earn its place here. Ask a fresh character to try a mixed pack and a lone elite before explaining the combo. If the mark goes unnoticed, improve the cue before raising the bonus at every rank.

**Take it if** invested characters see roughly 5–15% faster elite kills than repeating their better spell, either spell still handles ordinary packs alone, and a second Sorceress cannot steal or multiply the payoff. Check controller targeting, high cast rates, unfreezable bosses, cold immunes and overlapping volleys. Compare Blizzard with and without weaving the pair. Hold the change if it turns every Blizzard build into a mandatory three-button rotation. Keep existing mana, freeze and synergy values fixed. Run one test without Phoenix or aura gear for the [sustain draft][sustain].

## 4 · Paladin melee before a new tree

**[Zeal][zeal]** — First compare the current 2–5 swings against a three-swing cap (`Param6`). Release after the first hit to dodge a telegraph. Measure time to move, damage and mana per second while holding attack, with slow and fast weapons, Fanaticism on and off, mouse and controller. Advance if the worst lock drops by at least 25% and sustained damage stays within 10%. If players still get trapped, try one input per attack with single hit → narrow arc → wide arc, allowing movement between inputs. Defer auto-chaining with growing range, speed and damage because it also takes control of positioning.

**[Sacrifice][sac]** — Compare midgame and geared splash against Tectonic Slam, Fire Claws and Vengeance with comparable weapons and investment. Separate main hit, pack damage, life spent and sustain. The `pala_bloodsplash` missile already scales with max life, Zeal, Redemption and enhanced damage. Test a Prayer investment trade only after the healing retest. Hold the flail idea until life scaling is understood.

## 5 · Assassin utility and companion choices

**[Death Sentry][death]** — The existing trap fires a magic swirl (`mon death sentry` → `ds_swirl_spawn` → `ds_swirl_bolt`) and gains damage from all three elemental trap branches. The board proposes a resistance zone. Compare five damage traps with four plus one support sentry using the same point budget. In a prototype, trade the swirl for a visible stationary zone that reduces fire, cold and lightning resistance by **1 point per 2 hard ranks, rounded up, capped at 10**. Strongest zone wins across casters. Keep the shared trap limit, remove the effect on exit or replacement, and prevent immunity breaking. Test overlap with Conviction, gear pierce, party casters and [minion inheritance][minions]. Proceed only if setup helps against resistant packs and a fifth damage trap still wins on ordinary pulls. Retain a magic-damage build path before replacing the current skill.

**[Shadow Warrior and Master][shadows]** — The draft favors one fixed blade specialist with predictable scaling and deleting the other summon. First test the supporter’s two-role alternative. Warrior mirrors eligible selected skills with hard investment. Master chooses independently among legal skills, favoring invested ones. Compare against a fixed blade loadout at equal stats. Keep a basic attack fallback and exclude recursive summons. Check whether each AI can access the owner’s hard ranks and chosen skills before promising weighting.

Record 100 decisions per variant for trap, blade and martial builds, including idle turns, skill mix, trap displacement and boss damage. Repeat after respec and with Shadow Dancer and Sin Sister. Warrior and Master share a pet type, but only Master reads extra-shadow gear. Keep both only if switching the summon changes how the player fights and extra Masters stay manageable. Coordinate with [Martial Arts and Mosaic][mosaic] before granting finishers.

## 6 · Choose one two-handed Paladin prototype

| [Two-handed skill][twohand] | Decision and reason |
| --- | --- |
| **Condemn** | Prototype first. A two-handed hammer lands one physical weapon hit in an area. A visible circle erupts once for magic damage one second later. A player can pin a pack in the circle or risk losing the second hit. Test stationary elites and moving packs against Charge and Sacrifice. Keep the delay legible and fixed. |
| **Vindicate** | Reserve for a directional alternative if the delayed circle feels unreliable. A two-handed sword or hammer sends a physical wave through a cross-shaped magic area. Count the intersection once per component. Keep the Holy Shield variant for a separate shield decision. |
| **Final Decree** | Revisit after Zeal. Its physical arc, magic echo and third-hit detonation on the original target require clear target-switch, death and reset rules. Two new three-step attacks would make the comparison hard to interpret. |

The [Charge draft][charge] discourages offensive-aura damage synergies outside Vengeance. Start Condemn with **Sacrifice for physical damage and Holy Bolt for magic**, keeping both components useful without four maxed synergies. Compare Meditation as a utility investment later. Leave Charge radius, Blessed Hammer eruption frequency and Vindicate’s Might/Sanctuary hooks out of the first comparison. Resolve the [Combat & Magic slot][combat] before committing a new skill. [#1175](https://github.com/D2R-Reimagined/d2r-reimagined-mod/issues/1175) records the broader tree discussion.

**Charge dependency.** Test replacing Might with the chosen two-handed skill for damage only after that slot exists. Keep Vigor. Audit both `calc1` and `DmgSymPerCalc`, the tooltip and [plugin radius scaling](https://github.com/D2R-Reimagined/d2rl-plugins/blob/bc50c4b9/plugins/charge-rework/src/charge_rework_core.cpp#L215-L220). Might also increases shockwave radius. Explicitly decide whether to move that bonus. Compare point-blank and full-distance hits on old and respecced characters before merging either side.

| Draft | First comparison | Hold for later |
| --- | --- | --- |
| [Might / Concentration / Fanaticism][offense] | Trade some Might enhanced damage for capped flat damage from invested Strength if base investment can be isolated. Test Concentration as attack reliability, scaling its current 20% interruption protection with hard points. Keep Fanaticism focused on speed and accuracy, trying bounded on-hit attack rating with Blessed Aim. Compare self-cast, item and mercenary sources. | Avoid universal cast speed or guaranteed interruption protection in the first trial. Retaliation nova, interruption absorb and Thorns conversion are competing designs. Check Blessed Hammer’s existing Concentration contribution and Prayer synergy before replacing either. |
| [Defensive incentives][defense] | Compare one versus 10 and 20 hard points. Test one link at a time, starting with Prayer and Sacrifice, then Meditation and Condemn. Try a capped Cleansing cure on a successful melee hit only after testing poison and curse uptime. | Defiance physical reduction needs a mitigation audit. Keep passive cure and damage thresholds separate so getting hit cannot clear packs while walking. |
| [Replace elemental Resist auras][resists] | First try retaining all three and using hard points to specialize Vengeance’s **existing** fire, cold and lightning impacts. Compare single-element and split allocations. Exclude Salvation. Check [#1341](https://github.com/D2R-Reimagined/d2r-reimagined-mod/pull/1341) conversion, proc counts and max resistance together. | Before deleting auras, audit Holy Fire, Holy Freeze, Holy Shock, item grants and Tainted. Summon Tainted already calls the separate Tainted Resist Fire skill (420), which shares the resist-fire description and state. Verify these references before changing the summon. |

## Release and test record

1. Record the mod and plugin revisions, ladder profile, gear, hard and bonus ranks, mercenary, difficulty, player count and encounter. Run five matched attempts per variant, alternating order. Compare medians and record the worst loss of control. Repeat borderline results before acting.
2. Keep one independently revertible change per trial. Use [Mod Studio source and profiles](../scripts/studio/README.md). For ladder-only table trials register guarded overrides in [the ladder profile](../compatibility/ladder/profile.json) and verify unchanged `d2rl` and `standard` output. Match skill descriptions, next-rank previews, localized strings and visible cues to the active implementation. If runtime support is required, verify server and joined client together and keep the default behavior available when disabled.
3. Hold any trial with a crash, stale state, desync, doubled proc, incorrect preview or save regression. Revert that trial, rebuild the matching bundle and rerun the failing case. Capture the result against the linked card before moving on.

**Tester note template** — Build / variant · character and gear · hard + bonus ranks · encounter and party · median time or frames · mana or life spent · worst failure · which action you chose and why · keep, adjust or drop.

[leap]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307464759
[cold]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307471616
[zeal]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307467402
[sac]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307467245
[death]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307463770
[shadows]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307461516
[twohand]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307467565
[charge]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307467819
[offense]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307468308
[slam]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307464652
[sustain]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307472380
[minions]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307475505
[mosaic]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307462000
[combat]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307469388
[defense]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307468676
[resists]: https://github.com/orgs/D2R-Reimagined/projects/2/views/1?pane=issue&itemId=307469124
