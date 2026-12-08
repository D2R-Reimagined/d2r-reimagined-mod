# Skill Tooltip Test Checklist

Last updated: 2026-12-08

This tracks live in-game testing for the changes on
`fix/damage-tooltip-mismatches`. A source review or successful build does not
count as an in-game verification.

For all remaining tests, keep the +2-skills Shako equipped unless an entry
explicitly says to remove it. A requested base level of 3 should therefore
appear as `Current Skill Level: 5 (Base: 3)`.

Final patch notes must use the player-facing English skill names shown in
game. Internal data names may appear in this test record for traceability, but
must not replace names such as Poison Volley or Shock Web in release notes.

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
- [x] Paladin — Resist Fire, Resist Cold and Resist Lightning: each at base
  level 3 with +2 skills showed 92% resistance, +3% active maximum resistance
  and +1.5% passive maximum resistance current; next showed 98%, +4% and +2%.
- [x] Paladin — Blessed Aim: base level 3 with +2 skills showed 135% active and
  15% passive attack rating current, then 150% active and 20% passive next.
- [x] Paladin — Conviction: base level 3 with +2 skills showed -19% defense
  and -35% all resistance current, then -20% and -37% next.
- [x] Druid — Spirit of Barbs: base level 3 with +2 skills showed -7% enemy
  all and physical resistance current, then -9% next.
- [x] Druid — Werebear: base level 3 with +2 skills showed 60% damage and 69%
  defense current, then 70% damage and 74% defense next.
- [x] Druid — Cyclone Armor: base level 3 with +2 skills absorbed 88 damage
  current and 93 damage next.
- [x] Druid — Summon Grizzly: base level 3 with +2 skills showed the expected
  total-level summon values, and every current value advanced in the next
  hard-point preview without losing the two bonus levels.
- [x] Assassin — Ice Barrage: base level 3 with +2 skills showed one projectile
  current and next, correctly retaining its one-projectile-per-six-hard-points
  progression while damage advanced from 12–16 to 14–19.
- [x] Assassin — Shock Web (internal name: Shock Field): base level 3 with +2
  skills showed five spikes current and next, correctly retaining its
  one-spike-per-five-hard-points progression while damage advanced from 1–11
  to 1–13 per second.
- [x] Amazon — Elemental Covenant: base level 3 with +2 skills showed -12% to
  the Amazon's maximum elemental resistances and -10% to enemy elemental
  resistances current, then -11% enemy resistance next.

## Implemented; live test still needed

### Amazon

- [ ] Titans Covenant: with Shako equipped, check at base level 3 (total level
  5). Damage should show 9% current and 10% next; crushing blow should show 0%
  current and 1% next.

## Reviewed; no live change to verify

- [x] Necromancer — Skeleton Mastery: gameplay intentionally uses total skill
  level, so the proposed hard-point-only change was reverted.

