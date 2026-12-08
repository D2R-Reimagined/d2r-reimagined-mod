# Skill Tooltip Test Checklist

Last updated: 2026-12-08

This tracks live in-game testing for the changes on
`fix/damage-tooltip-mismatches`. A source review or successful build does not
count as an in-game verification.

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
- [x] Necromancer — Golem Mastery: at level 1, current and next life, damage,
  attack rating and movement speed appeared correctly.
- [x] Necromancer — Clay Golem: at level 7, Defiance shows +100% defense and
  previews +110% at level 8, matching the summoned aura progression.

## Implemented; live test still needed

### Sorceress

- [ ] Warmth.
- [ ] Fire Bolt.
- [ ] Ice Bolt.
- [ ] Ice Blast.
- [ ] Fire Ball.
- [ ] Glacial Spike.
- [ ] Frozen Armor.
- [ ] Shiver Armor.
- [ ] Chilling Armor.
- [ ] Fire Mastery.
- [ ] Lightning Mastery.
- [ ] Cold Mastery.

### Necromancer

- [ ] Poison Explosion: hard-point-limited preview advances correctly up to
  its cap.

### Paladin

- [ ] Resist Fire.
- [ ] Resist Cold.
- [ ] Resist Lightning.
- [ ] Blessed Aim.
- [ ] Conviction.

### Barbarian

- [ ] Iron Skin: hard and bonus-level defense preview.
- [ ] Battle Orders: hard and bonus-level life, mana and stamina preview.

### Druid

- [ ] Spirit of Barbs.
- [ ] Werebear.
- [ ] Cyclone Armor.
- [ ] Summon Grizzly.

### Warlock

- [ ] Ice Barrage.
- [ ] Shock Field.
- [ ] Elemental Covenant.

## Reviewed; no live change to verify

- [x] Necromancer — Skeleton Mastery: gameplay intentionally uses total skill
  level, so the proposed hard-point-only change was reverted.
- [x] Warlock — Titans Covenant: the flagged expression algebraically reduces
  to total skill level, so no preview correction was required.

