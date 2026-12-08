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

- [ ] Warmth: check at base level 3, recording current and next values.
- [ ] Fire Bolt: check at base level 3, recording current and next values.
- [ ] Ice Bolt: check at base level 3, recording current and next values.
- [ ] Ice Blast: check at base level 3, recording current and next values.
- [ ] Fire Ball: check at base level 3, recording current and next values.
- [ ] Glacial Spike: check at base level 3, recording current and next values.
- [ ] Frozen Armor: check at base level 3, first without +skills and then with
  a +skill item, recording current and next values.
- [ ] Shiver Armor: check at base level 3, first without +skills and then with
  a +skill item, recording current and next values.
- [ ] Chilling Armor: check at base level 3, first without +skills and then with
  a +skill item, recording current and next values.
- [ ] Fire Mastery: check at base level 3, first without +skills and then with
  a +skill item, recording current and next values.
- [ ] Lightning Mastery: check at base level 3, first without +skills and then
  with a +skill item, recording current and next values.
- [ ] Cold Mastery: check at base level 3, first without +skills and then with
  a +skill item, recording current and next values.

### Necromancer

- [ ] Poison Volley (internal name: Poison Explosion): check at base level 14;
  pierce should show 14% current and 15% next. Then check level 15; current
  and next should both remain capped at 15%. Level 25 has already confirmed
  that the current value remains capped at 15%.

### Paladin

- [ ] Resist Fire: check at base level 3, recording current and next values.
- [ ] Resist Cold: check at base level 3, recording current and next values.
- [ ] Resist Lightning: check at base level 3, recording current and next
  values.
- [ ] Blessed Aim: check at base level 3, recording current and next values.
- [ ] Conviction: check at base level 3, first without +skills and then with a
  +skill item, recording current and next values.

### Barbarian

- [ ] Iron Skin: check at base level 3, first without +skills and then with a
  +skill item; compare current and next defense values.
- [ ] Battle Orders: check at base level 4, first without +skills and then with
  a +skill item; compare current and next life, mana and stamina values.

### Druid

- [ ] Spirit of Barbs: check at base level 3, recording current and next values.
- [ ] Werebear: check at base level 3, first without +skills and then with a
  +skill item, recording current and next values.
- [ ] Cyclone Armor: check at base level 3, first without +skills and then with
  a +skill item, recording current and next values.
- [ ] Summon Grizzly: check at base level 3, first without +skills and then with
  a +skill item, recording current and next values.

### Warlock

- [ ] Ice Barrage: check at base level 3, recording current and next values.
- [ ] Shock Field: check at base level 3, recording current and next values.
- [ ] Elemental Covenant: check at base level 3, first without +skills and then
  with a +skill item, recording current and next values.

## Reviewed; no live change to verify

- [x] Necromancer — Skeleton Mastery: gameplay intentionally uses total skill
  level, so the proposed hard-point-only change was reverted.
- [x] Warlock — Titans Covenant: the flagged expression algebraically reduces
  to total skill level, so no preview correction was required.

