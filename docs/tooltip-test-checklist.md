# Skill Tooltip Test Checklist

Last updated: 2026-12-08

This tracks live in-game testing for the changes on
`fix/damage-tooltip-mismatches`. A source review or successful build does not
count as an in-game verification.

For all remaining tests, keep the +2-skills Shako equipped unless an entry
explicitly says to remove it. A requested base level of 3 should therefore
appear as `Current Skill Level: 5 (Base: 3)`.

## Verified in game

- [x] Amazon — Critical Strike: level 4 shows 11% current and 13% next.
- [x] Amazon — Dodge & Avoid: level 4 shows 11% current and 13% next.
- [x] Amazon — Evade: level 4 shows 11% current and 13% next.
- [x] Amazon — Pierce: level 3 shows 13% current and 15% next.
- [x] Amazon — Jab: level 4 shows 9% physical damage reduction current and
  10% next; duration remains fixed at 4 seconds.
- [x] Amazon — Strafe: Magic Arrow is labelled as magic-damage synergy and
  the displayed Strafe magic damage increased consistently with hard points.
- [x] Amazon — Valkyrie: current and next-level hard-point damage previews
  advanced correctly.
- [x] Barbarian — Berserk: Bash and Carnage synergies display 10% magic
  damage per level; tooltip values were checked with synergy investment.
- [x] Barbarian — Frenzy: with total level 9 and base level 7, duration showed
  8.8 seconds current and 9.2 seconds next.
- [x] Barbarian — Melee Mastery: at level 3, current critical chance showed
  13% and the next-level section remained present without duplicate lines.
- [x] Barbarian — Iron Skin: base level 3 showed 40% current and 50% next;
  with +2 bonus levels it showed 46% current and 56% next.
- [x] Barbarian — Battle Orders: base level 4 showed 26% current and 30% next;
  with +2 bonus levels, life, mana and stamina showed 30% current and 34% next.
- [x] Necromancer — Golem Mastery: at level 1, current and next life, damage,
  attack rating and movement speed appeared correctly.
- [x] Necromancer — Clay Golem: at level 7, Defiance shows +100% defense and
  previews +110% at level 8, matching the summoned aura progression.
- [x] Necromancer — Poison Volley (internal name: Poison Explosion): level 14
  showed 14% pierce current and 15% next; at level 15, both current and next
  remained capped at 15%. Level 25 also retained the 15% current-value cap.
- [x] Sorceress — Warmth: base level 3 with +2 skills showed +3 life after
  each kill and 75% mana recovery current, then +4 and 90% next.
- [x] Sorceress — Fire Bolt, Ice Bolt, Ice Blast, Fire Ball and Glacial Spike:
  at base level 3 with +2 skills, current and next damage previews advanced
  correctly while their hard-point projectile counts remained at one.
- [x] Sorceress — Frozen Armor: base level 3 with +2 skills showed 8% physical
  damage reduction and 27% defense current, then 9% and 30% next.
- [x] Sorceress — Shiver Armor: base level 3 with +2 skills showed 8% physical
  damage reduction and 36% defense current, then 9% and 40% next.
- [x] Sorceress — Chilling Armor: base level 3 with +2 skills showed 8%
  physical damage reduction and 45% defense current, then 9% and 50% next.
- [x] Sorceress — Fire, Lightning and Cold Mastery: each at base level 3 with
  +2 skills showed 22% damage and -3% enemy resistance current, then 28%
  damage and -4% resistance next.

## Implemented; live test still needed

### Paladin

- [ ] Resist Fire: with Shako equipped, check at base level 3 (total level 5),
  recording current and next values.
- [ ] Resist Cold: with Shako equipped, check at base level 3 (total level 5),
  recording current and next values.
- [ ] Resist Lightning: with Shako equipped, check at base level 3 (total
  level 5), recording current and next values.
- [ ] Blessed Aim: with Shako equipped, check at base level 3 (total level 5),
  recording current and next values.
- [ ] Conviction: with Shako equipped, check at base level 3 (total level 5),
  recording current and next values.

### Druid

- [ ] Spirit of Barbs: with Shako equipped, check at base level 3 (total level
  5), recording current and next values.
- [ ] Werebear: with Shako equipped, check at base level 3 (total level 5),
  recording current and next values.
- [ ] Cyclone Armor: with Shako equipped, check at base level 3 (total level
  5), recording current and next values.
- [ ] Summon Grizzly: with Shako equipped, check at base level 3 (total level
  5), recording current and next values.

### Warlock

- [ ] Ice Barrage: with Shako equipped, check at base level 3 (total level 5),
  recording current and next values.
- [ ] Shock Field: with Shako equipped, check at base level 3 (total level 5),
  recording current and next values.
- [ ] Elemental Covenant: with Shako equipped, check at base level 3 (total
  level 5), recording current and next values.

## Reviewed; no live change to verify

- [x] Necromancer — Skeleton Mastery: gameplay intentionally uses total skill
  level, so the proposed hard-point-only change was reverted.
- [x] Warlock — Titans Covenant: the flagged expression algebraically reduces
  to total skill level, so no preview correction was required.

