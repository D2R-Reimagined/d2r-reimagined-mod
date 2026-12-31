"""Sandswept Tomb Warden, the Dune Serpent: a Claw Viper on the Vampire AI.

The Warden keeps the Claw Viper body. Its own ClawViper AI only charges
(Skill1). It first ran the Dark Lancer's CorruptLancer AI, and a Warden on
that AI cast nothing in game (2026-09-30, tiers 1 and 5): every stock CorruptLancer skill
is a melee attack, and nothing showed that AI casting a projectile from its
slots. It now runs the Vampire AI, which D2R's monai.txt documents as melee
plus three spells switched on by aip5 bit flags (1 = Skill1, 2 = Skill2,
4 = Skill3) and a Skill4, and which the Infernal Warden showed casting live
from a non-SC mode:

    Skill1  flag 1   Sandstorm, slow dust devils fanned toward the target
                     (two, three from tier 5); the signature
    Skill2  flag 2   Burrowing Rush, the viper's own SerpentCharge toward the
                     target
    Skill3  flag 4   Bone Spears, a fan at the target; bit always off, because
                     only the encounter clock may cast it
    Skill4           repeats Sandstorm (every stock Vampire row fills Skill4)

aip1 is the melee chance, aip2 the chance to use a skill, aip3 the active
range and aip4 the spell chance. The Claw Viper swings A1 (action frame 6).
Sandstorm plays its own 24-tick sequence, released on tick 13 with the model's
cast clip; in A2 it looked like a melee hook. The charge keeps the viper's own
seq_serpentcharge. The DT-mode death portal sits in Skill8. Holy Shock and the
random Dust Devils proc are gone.
"""
import maps_config as cfg
import warden_kits

AI = 'Vampire'
BODY_CODE = 'SD'
CAST = 'seq_rw_desert_cast'   # emitted by warden_encounters.sequences
CAST_FRAMES = 14              # the viper's A1 length, for the Legacy body
RUSH_MODE = 'seq_serpentcharge'
SANDSTORM_SLOT, RUSH_SLOT, SPARE_SLOT, REPEAT_SLOT, DEATH_SLOT = 1, 2, 3, 4, 8
FLAGS = {SANDSTORM_SLOT: 1, RUSH_SLOT: 2, SPARE_SLOT: 4}

SANDSTORM = 'rmap_sandstorm'
SANDSTORM_DEVIL = 'rmap_sandstorm_devil'
RUSH = 'SerpentCharge'
FAN = 'rwart_bone_fan'         # its rows close the tables with the other rwart_ ones
FAN_SPEAR = 'rwart_bone_spear'

# Tier: (Rush in the kit, aip2 use-skill chance). Sandstorm fans three devils
# from tier 5 (calc1, level = tier). aip2/aip4 sit near
# 100 (see infernal.py). The viper's speed comes from the
# population row (AI_PROFILES ClawViper, labviper's 10/14). Rush from tier 1:
# a one-spell Warden reads as "normal attacks" in game.
TIERS = {
    1: (True, 85),  2: (True, 85),
    3: (True, 88),  4: (True, 88),
    5: (True, 90),  6: (True, 90),
    7: (True, 93),  8: (True, 93),
    9: (True, 95), 10: (True, 95),
    11: (True, 98),
}
DEVILS = '(lvl < 5) ? 2 : ((lvl < 9) ? 3 : 4)'
DEVIL_SPEED = 6        # stock 10: slow enough to walk between
DEVIL_FRAMES = 80      # stock 50
MELEE_CHANCE = 80      # aip1
ACTIVE_RANGE = 40      # aip3, the Infernal Warden's (labvampire's)
SPELL_CHANCE = 100     # aip4, labvampire's (was 50)
AI_DELAY = 8           # aidel; WARDEN_PACE makes it 6, like Hell Duriel and Mephisto (was 10-12)

# Physical damage per devil hit (HitShift 8, whole), level = tier. The stock
# skill is 500-1000 +500/+1000 a level, which the old tier-scaled proc hit hard.
DEVIL_DAMAGE = dict(min=200, max=300, per_level=(40, 60))

# The fan: Teeth's spread with the Tomb Viper's spears, which pierce. They hit as
# hard as one devil, and slower than the stock 24 a hero can step between them.
SPEARS = '(lvl < 5) ? 3 : ((lvl < 9) ? 4 : 5)'
SPEAR_SPEED = 18
SPEAR_FRAMES = 45


def _physical():
    lo, hi = DEVIL_DAMAGE['per_level']
    return {'HitShift': '8', 'MinDam': str(DEVIL_DAMAGE['min']), 'MaxDam': str(DEVIL_DAMAGE['max']),
            **{f'MinLevDam{i}': str(lo) for i in range(1, 6)},
            **{f'MaxLevDam{i}': str(hi) for i in range(1, 6)}}


def bone_fan(kit):
    """Skill3's rows. warden_art.rows appends them, so that no older ID moves."""
    kit.skill('Teeth', FAN, {
        'anim': 'SQ', 'seqtrans': 'SQ', 'monanim': 'xx', 'seqnum': '', 'maxlvl': '', 'cltstfunc': '',
        'srvmissilea': FAN_SPEAR, 'cltmissilea': FAN_SPEAR, 'cltmissileb': FAN_SPEAR, 'cltmissilec': '',
        'calc1': SPEARS, 'calc2': '', **{f'Param{i}': '' for i in range(1, 9)},
        'EType': '', 'EMin': '', 'EMax': '', 'EDmgSymPerCalc': '',
        **{f'{side}Lev{i}': '' for side in ('EMin', 'EMax') for i in range(1, 6)}, **_physical()})
    kit.missile('viper_bonespear', FAN_SPEAR, {
        'Skill': FAN, 'SrcDamage': '', 'Vel': str(SPEAR_SPEED), 'MaxVel': str(SPEAR_SPEED),
        'Range': str(SPEAR_FRAMES), 'NextHit': '1', 'NextDelay': '4'})


def generate(api, plans, kit, monsters):
    kit.skill('Dust Devils', SANDSTORM, {
        'anim': 'SQ', 'seqtrans': 'SQ', 'monanim': 'xx', 'seqnum': '', 'skilldesc': '', 'srvmissilea': SANDSTORM_DEVIL, 'cltmissilea': SANDSTORM_DEVIL,
        'calc1': DEVILS, 'Param1': '', 'aitype': '',
        **_physical()})
    kit.missile('dust_devils', SANDSTORM_DEVIL, {
        'Skill': SANDSTORM, 'Vel': str(DEVIL_SPEED), 'MaxVel': str(DEVIL_SPEED), 'Range': str(DEVIL_FRAMES)})

    for tp in plans:
        if tp['theme']['key'] != 'desert':
            continue
        unlock = cfg.WARDEN_KIT_UNLOCK_TIER
        lvl = cfg.WARDEN_KIT_BASE_LEVEL
        boss = monsters.find(monsters.col('Id'), 'rmap_desert_boss')
        assert boss[monsters.col('Code')] == BODY_CODE, boss[monsters.col('Code')]
        rush, use_skill = TIERS[unlock]
        sandstorm = (SANDSTORM, CAST, lvl)
        slots = {SANDSTORM_SLOT: sandstorm, SPARE_SLOT: (FAN, CAST, lvl), REPEAT_SLOT: sandstorm,
                 RUSH_SLOT: (RUSH, RUSH_MODE, lvl) if rush else sandstorm,
                 DEATH_SLOT: (warden_kits.death_skill(monsters, boss), 'DT', 1)}
        flags = FLAGS[SANDSTORM_SLOT] | (FLAGS[RUSH_SLOT] if rush else 0)
        warden_kits.layout(api, monsters, boss, AI, slots,
                           (MELEE_CHANCE, use_skill, ACTIVE_RANGE, SPELL_CHANCE, flags, '', '', ''), aidel=AI_DELAY)
