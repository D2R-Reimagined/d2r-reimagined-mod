"""Forgemaster. The pot feeds the hammer and its recoil opens the bellows."""


def score(burst):
    heat = 'overlays/common/fire_hit/fire_hit'
    dust = 'character/hit_react/vfx_attacksuccess_point_dust'
    shear = 'character/hit_react/vfx_attacksuccess_slash_dust'

    # The replaceable shoe sits at (0, -.914, 2.014) in the tilted
    # hammer frame. Follow that face through both wrist orientations.
    def shoe(t, asset):
        return burst(t, asset, 'Rhand', y=-1.799, z=1.287)

    return dict(
        attack1=[
            burst(12, dust, 'Rhoof', y=-.29),
            shoe(16, heat),
            shoe(17, dust),
        ],
        attack2=[
            burst(7, dust, 'Lhoof', y=-.29),
            burst(10, heat, 'Rhand', y=-1.007, z=1.744),
            shoe(13, shear),
            burst(17, dust, 'Rhoof', y=-.29),
        ],
        cast=[
            burst(5, heat, 'pot', y=1.5, z=-.36),
            burst(8, heat, 'Lbellows', x=-.26, y=-.23, z=1.92),
            burst(11, heat, 'Lfore', y=-.45, z=.41),
            burst(13, heat, 'Lhand', y=-.44, z=.23),
            burst(17, dust, 'jaw', z=.43),
        ],
        signature=[
            burst(1, heat, 'pot', y=1.5, z=-.36),
            burst(3, heat, 'Rbellows', x=.26, y=-.23, z=1.92),
            burst(5, heat, 'Rhand', y=-1.007, z=1.744),
            shoe(7, heat),
            # Root offsets from the exported F8 pose keep the slag and
            # broken stone on the floor as the hammer springs back up.
            burst(8, 'season2/boss_al_burst', 'root', x=-1.557, z=3.767),
            burst(8, 'character/enemy/boneprison1/boneprison_skill1_debris',
                  'root', x=-1.557, z=3.767),
            burst(9, heat, 'Rvane', x=-.64, y=.76, z=-.05),
            burst(10, heat, 'Lvane', x=.64, y=.76, z=-.05),
            burst(11, dust, 'pot', y=1.68, z=-.36),
        ],
    )
