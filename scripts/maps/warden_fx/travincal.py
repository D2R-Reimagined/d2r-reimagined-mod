"""High Inquisitor. The scale pronounces sentence before the mace falls."""


def score(burst):
    gilt = 'character/enemy/bear/vfx_bear_skill1_lightflash'
    spark = 'overlays/common/lightning/shockhitsm_overlay'
    seal = 'overlays/common/psychic_hammer_hit/vfx_psychic_hammer_hit'
    scuff = 'character/hit_react/vfx_attacksuccess_point_dust'
    slash = 'character/hit_react/vfx_attacksuccess_slash'

    # The pan joints are at the top of each suspension chain. Place
    # the discharge inside the swinging bowl, just above its gold rim.
    def pan(t, fx, side):
        return burst(t, fx, side, y=-1.05)

    return dict(
        attack1=[
            burst(3, gilt, 'westHand', y=1.34),
            burst(5, spark, 'westHand', y=2.634),
            burst(5, scuff, 'westHand', x=-.326, y=2.139, z=.564),
        ],
        attack2=[
            # Catch the light on opposing flanges through the lateral sweep.
            burst(7, scuff, 'westFoot', y=-.35),
            burst(11, gilt, 'westHand', x=-.326, y=2.139, z=-.564),
            burst(13, slash, 'westHand', y=2.634),
            burst(14, spark, 'westHand', x=.326, y=2.139, z=.564),
        ],
        cast=[
            pan(7, gilt, 'heavy'),
            burst(10, spark, 'beam', z=.066),
            pan(13, spark, 'light'),
            # The high pan drops below the other as the beam rocks back.
            pan(17, gilt, 'heavy'),
        ],
        signature=[
            pan(0, gilt, 'light'),
            pan(1, gilt, 'heavy'),
            burst(2, spark, 'yoke', y=-.461, z=.153),
            burst(3, seal, 'beam', z=.066),
            pan(3, spark, 'heavy'),
            burst(3, gilt, 'westHand', y=1.34),
            burst(5, spark, 'westHand', y=2.634),
            # Even at its lowest point the flange clears the ground by
            # one unit. Let its charge die on the edge, off the court.
            burst(8, gilt, 'westHand', x=-.326, y=2.139, z=.564),
        ],
    )
