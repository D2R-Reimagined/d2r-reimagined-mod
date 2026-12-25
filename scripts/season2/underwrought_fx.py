"""Contact cues in 25 Hz rig time. Uses game VFS references, no copied base assets."""
import json
from build_bloodwright_vfx import MOD_DATA, _harvest_particle_deps, _make_missile_unit

FX = 'data/hd/vfx/particles/'
DIRT = 'character/enemy/claygolem/Spawn/vfx_claygolem_spawn_dirtspray'
CHIPS = 'character/enemy/boneprison1/boneprison_skill1_debris'
POWDER = 'character/hit_react/vfx_attacksuccess_point_dust'
SLASH = 'character/hit_react/vfx_attacksuccess_slash_dust'
# Flash at the joint, then a different silhouette in flight for each body.
# The middle column of shots is a ground wave. Keep it cheap in radial casts.
FAMILY = {
    'blood': ('character/hit_react/vfx_attacksuccess_slash_ichor',
              'bw_lance', 'bw_pool_bubble', 'bw_orb', 'weapon_onehandthrust_hd_4'),
    'iron': ('character/hit_react/vfx_attacksuccess_point_bone',
             'al_shrapnel', 'al_tremor', 'al_slag', 'weapon_twohandthrust_hd_1'),
    'storm': ('overlays/common/lightning/shockhitsm_overlay',
              'tc_voltaic', 'tc_harmonic', 'tc_lash_core', 'skeleton_cast_lightning_hd1'),
    'quicksilver': ('character/hit_react/vfx_attacksuccess_slash',
                    'mc_needle', 'mc_shatter', 'mc_needle', 'weapon_onehandswingsmall_hd_1'),
    'coven': ('overlays/common/poisonhit/fx_poison_hit',
              'tc_blight', 'tc_blight', 'tc_blight', 'skeleton_cast_poison_hd1'),
    'aether': ('overlays/common/psychic_hammer_hit/vfx_psychic_hammer_hit',
               'mc_shatter', 'mc_shatter_ring', 'mc_orb', 'skeleton_cast_cold_hd1'),
}


def event(kind, frame, **params):
    args = []
    for key, (cls, value) in params.items():
        args.append(dict(type=cls+'AnimationEventParameter', name=kind+'_Track_eventParams_'+key,
                         parameterName=key, value=value))
    return dict(type=kind, name=kind+'_Item', eventTimestamp=frame/25, duration=0.0,
                isCritical=False, eventParams=args)


def sound(frame, ident):
    return event('PlaySoundById', frame, id=('SoundId', ident),
                 useEntityHUnit=('UseEntityHUnit', True), volume=('Volume', -1))


def burst(frame, asset, bone='root', x=0, z=0):
    return event('SpawnVFX', frame, filename=('VFXSource', FX+asset+'.particles'),
                 attachToEntity=('AttachToEntity', True), boneName=('BoneName', bone),
                 orientationBoneName=('OrientationBoneName', ''),
                 translationOffset=('TranslationOffset', dict(x=x, y=0, z=z)),
                 rotationOffset=('RotationOffset', dict(x=0, y=0, z=0)),
                 hardKillOnTimeout=('HardKillVFX', False))


def cues(role, family):
    flash, *_, release = FAMILY[family]
    if role == 0:
        # Asymmetric claw plants, a shallow furrow, then the jaw clears the lip.
        return dict(emerge=[burst(2, POWDER, x=1.54, z=1.2), burst(7, SLASH, 'l0p'),
                            sound(7, 'light_walk_dirt_hd1'), burst(11, SLASH, 'r0p'),
                            burst(17, CHIPS, z=.55), burst(23, flash, 'jaw')],
                    attack1=[sound(4, 'weapon_onehandswingsmall_hd_1'), burst(7, SLASH, 'l0p')],
                    attack2=[burst(4, flash, 'l0n1'), sound(8, release), burst(8, SLASH, 'r0p')],
                    death=[burst(12, POWDER), sound(13, 'bodyfall_light_short_hd1')])
    if role == 1:
        # Fixed root offsets leave the first two impacts in the dirt as the wrists drag.
        return dict(emerge=[burst(2, POWDER, x=1.67, z=2.1),
                            burst(9, CHIPS, x=1.67, z=3.19), sound(9, 'heavy_run_dirt_hd1'),
                            burst(16, CHIPS, x=-1.67, z=3.43), sound(16, 'brute_ground_impact_hd_3'),
                            burst(26, DIRT, z=-.45), burst(33, flash, 'keystone'),
                            sound(36, 'siege_beast_stomp_hd2'), burst(37, POWDER, z=1.8)],
                    slam_a1=[sound(3, 'duriel_swing_hd1'), burst(5, SLASH, 'left_fist')],
                    slam_a2=[burst(4, flash, 'left_fist'), burst(6, flash, 'right_fist'),
                             burst(9, CHIPS, z=2.3), sound(9, 'brute_ground_impact_hd_3')],
                    death=[sound(11, 'bodyfall_heavy_hd2'), burst(11, DIRT)])
    # The wheel breaches first. There is a second, smaller displacement at leg lock.
    return dict(emerge=[burst(5, CHIPS, z=.6), sound(11, 'medium_walk_dirt_hd1'),
                        burst(15, POWDER, x=-1.2), burst(22, DIRT), burst(27, flash, 'iris'),
                        sound(32, 'bodyfall_light_medium_hd2'), burst(32, POWDER, z=1.25)],
                attack1=[burst(11, POWDER, z=1.65)],
                attack2=[burst(2, flash, 'iris'), sound(5, release), burst(6, POWDER, z=-.8)],
                death=[burst(9, CHIPS), sound(9, 'bodyfall_light_medium_hd2')])


def write(path, data, check):
    content = (json.dumps(data, ensure_ascii=False, indent=2)+'\n').encode()
    if path.exists() and path.read_bytes().replace(b'\r\n', b'\n') == content:
        return
    if check:
        raise ValueError('Stale Underwrought effects: '+str(path))
    path.write_bytes(content)


def author(key, role, family, ordinal, color, count, check):
    path = MOD_DATA/'hd/character/enemy'/key/'animation/combined.timelines'
    timeline = json.loads(path.read_bytes())
    paths = []
    for clip, events in cues(role, family).items():
        track = timeline['timelines'][clip]
        for i, item in enumerate(events):
            if not 0 <= item['eventTimestamp'] < track['duration']:
                raise ValueError((key, clip, item))
            item['name'] += f'{i:03}'
            for arg in item['eventParams']:
                arg['name'] += f'{i:03}'
                if arg['parameterName'] == 'filename' and arg['value'] not in paths:
                    paths.append(arg['value'])
        track['animationEvents'] = events
    models, textures = _harvest_particle_deps({}, paths)
    for k, files in [('particles', paths), ('textures', textures), ('models', models)]:
        timeline['dependencies'][k] = [dict(path=p) for p in files]
    write(path, timeline, check)

    # Never multiply dynamic lights by a whole fan or nova. Keep single artillery
    # bolts luminous and give them a short secondary core behind the leading edge.
    ident = 3180700000 + ordinal*10
    scale = (.54, .42 if not count else .62, .87 if count == 1 else .65)[role]
    height = (.53, .15, 1.55)[role]
    layers = [dict(id=ident+1, filename=FX+'season2/boss_'+FAMILY[family][role+1]+'.particles',
                   scale=scale, y=height, hard_kill=True)]
    light = None
    if role == 2 and count == 1:
        layers.append(dict(id=ident+2, filename=FX+'season2/boss_'+FAMILY[family][1]+'.particles',
                           scale=.37, y=height, hard_kill=True))
        light = dict(id=ident+3, color=[round((v/255)**2, 4) for v in color],
                     y=height, power=430, radius=2.6)
    shot = _make_missile_unit(key+'_m', ident, layers, light, {})
    if light:
        # The unit helper places all layers on the same axis. Offset the tail locally.
        shot['entities'][2]['components'][1]['position']['z'] = -.65
    write(MOD_DATA/'hd/missiles'/(key+'_m.json'), shot, check)
