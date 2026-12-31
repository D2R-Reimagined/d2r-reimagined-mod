"""Pyre Hierarch. The hands kindle the bolt. The eye commands the hands."""


def score(burst):
    spark = 'character/player/sorceress/sorcselect_finger_sparks'
    flame = 'character/enemy/hydra1/vfx_hydra1_muzzleflash'
    flash = 'character/enemy/bear/vfx_bear_skill1_lightflash'
    ash = 'character/hit_react/vfx_attacksuccess_point_dust'

    # Both seals are inset in the palm. The two censer chains differ in length.
    def seal(tick, side, effect):
        return burst(tick, effect, side + 'palm', x=.055 if side == 'r' else -.055,
                     y=.223, z=.19)

    def coal(tick, side):
        return burst(tick, spark, side + 'censer', y=-1.186 if side == 'r' else -.946)

    return dict(
        attack1=[
            burst(6, spark, 'rdigit1', x=-.065, y=.496, z=.149),
            seal(8, 'r', flame),
            seal(11, 'r', ash),
        ],
        attack2=[
            coal(5, 'l'),
            seal(7, 'l', spark),
            burst(11, spark, 'ldigit3', x=-.179, y=.347, z=.236),
            seal(13, 'l', flame),
            burst(17, ash, 'ldigit0', x=.187, y=.414, z=.13),
        ],
        cast=[
            coal(5, 'l'), coal(7, 'r'),
            seal(10, 'l', spark), seal(11, 'r', spark),
            burst(13, flame, 'yoke', y=1.56, z=.43),
        ],
        signature=[
            # Trace the separating shutter lips. The pupil stays on the
            # stationary fork and flashes through them at full aperture.
            burst(1, spark, 'upper', x=-.4, z=.446),
            burst(1, spark, 'lower', x=.4, z=.446),
            burst(3, spark, 'upper', x=.4, z=.446),
            burst(3, spark, 'lower', x=-.4, z=.446),
            burst(4, flash, 'yoke', y=1.56, z=.43),
            # Follow the staggered arm recoil into the two palm seals.
            seal(5, 'l', flame), seal(6, 'r', flame),
            coal(9, 'l'), coal(11, 'r'),
        ],
    )
