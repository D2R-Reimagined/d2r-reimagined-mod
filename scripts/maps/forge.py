"""Shared visual carriers and the original Forgemaster proof's skill rows."""
import infernal


# One refresh per lifetime. Names identify stock HD and Legacy art only.
MARKERS = (('Warning', 'firesmall', 8), ('Steam', 'icebreaksmoke', 7), ('Band', 'fireexplode', 7))


def impact(kit, name, values):
    # Direct target cast. No sub-missile, item target or knockback/stun roll.
    # Telekinesis uses par1 as cast range. Cover the arena diagonal so the
    # plugin's locked geometry, not the caster's position, decides who is hit.
    # Verify actual mitigation, target isolation and attribution in game.
    return kit.skill('Telekinesis', name, {
        'monanim': infernal.CAST, 'TargetItem': '', 'InTown': '', 'rightskill': '',
        'stsound': '', 'dosound': '', 'castoverlay': '', 'Param1': '160', 'Param2': '0',
        # cast_skill runs the engine's item-skill path. It asserts on a blank
        # ItemEffect and refuses the cast. 1 means run the skill's own srvdofunc.
        'ItemEffect': '1',
        'HitClass': '', 'EType': '', 'EMin': '', 'EMax': '',
        **{f'E{kind}Lev{i}': '' for kind in ('Min', 'Max') for i in range(1, 6)},
        **values})


def elemental(element, dmg):
    lo, hi = dmg['per_level']
    return {'EType': element, 'HitShift': str(dmg.get('shift', 8)),
            'EMin': str(dmg['min']), 'EMax': str(dmg['max']),
            **{f'EMinLev{i}': str(lo) for i in range(1, 6)},
            **{f'EMaxLev{i}': str(hi) for i in range(1, 6)}}


POSE_BASE = {'monanim': infernal.CAST, 'srvmissile': '', 'cltmissile': '', 'InTown': ''}


def marker(kit, name, source, frames):
    skill = kit.skill('VampireFireball', name, {
        **POSE_BASE, 'srvmissilea': name, 'cltmissilea': name})
    # Allowlist animation fields. Never inherit collision, damage, audio,
    # movement, sub-missiles or explosion callbacks from the stock art.
    keep = ('CelFile', 'animrate', 'AnimLen', 'AnimSpeed', 'NumDirections', 'Trans', '*eol')
    kit.missile(source, name, {
        **{c: '' for c in kit.missiles.header if c not in keep and c not in ('Missile', '*ID')},
        'pCltDoFunc': '1', 'pSrvDoFunc': '1', 'Range': str(frames),
        'ClientSend': '1', 'NoMultiShot': '1', 'NoUniqueMod': '1'})
    return skill


def generate(kit, runtime):
    # The original rmap_ blocks precede Azmodan and Fractured. Insert a new
    # block at the tail on first generation, retaining its position thereafter.
    for table in (kit.skills, kit.missiles):
        table.insert_at = None
        table.drop_tagged(0, 'rforge_')

    bolt = kit.skills.find(kit.skills.col('skill'), infernal.HELLFIRE)
    ids = runtime['forge_skills'] = {'Bolt': kit.skills.rows.index(bolt)}
    # VampireFireball supplies S1-compatible cast defaults. Strip the projectile
    # for both the pose and the marker carriers. SPAWN_MISSILE reads srvmissilea.
    for label, source, frames in MARKERS:
        ids[label] = marker(kit, 'rforge_' + label.lower(), source, frames)

    ids['Impact'] = impact(kit, 'rforge_impact', {'HitClass': '32', **elemental('fire', infernal.BOLT_DAMAGE)})
    ids['Pose'] = kit.skill('VampireFireball', infernal.POSE, POSE_BASE)
