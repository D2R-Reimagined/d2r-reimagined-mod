"""Plague Abbot. The ribs draw air into the bronze well before the cough."""


def score(burst):
    dust = 'character/hit_react/vfx_attacksuccess_point_dust'
    glint = 'character/hit_react/vfx_attacksuccess_point'
    rake = 'character/hit_react/vfx_attacksuccess_slash_ichor'
    venom = 'overlays/common/poisonhit/fx_poison_hit'

    def well(tick, effect):
        # The pivot is at the suspension hook. Follow the front aperture
        # through the censer's swing rather than flashing at his collar.
        return burst(tick, effect, 'thurible', y=-.75, z=.51)

    return dict(
        attack1=[
            burst(5, dust, 'lstrip', x=.28, y=-.93, z=-.16),
            burst(9, rake, 'ldigits', x=.135, y=-.53, z=.679),
            burst(11, dust, 'ldigits', x=-.187, y=-.455, z=.451),
        ],
        attack2=[
            burst(4, glint, 'rhand', x=.291, y=-.409, z=.594),
            burst(6, venom, 'rdigits', x=-.296, y=-.329, z=.628),
            burst(7, rake, 'rdigits', x=.026, y=-.589, z=.471),
            burst(12, dust, 'rstrip', x=-.28, y=-.93, z=-.16),
        ],
        cast=[
            burst(3, glint, 'rchain', x=-.061, y=-.902, z=.039),
            burst(5, venom, 'thurible', y=-.955, z=.567),
            well(9, venom),
            burst(11, dust, 'lchain', x=.061, y=-.902, z=.039),
        ],
        signature=[
            # Climb the broken tips of the costal doors, right side first.
            # Leave the exposed well clear between the brass glint and F23.
            burst(6, dust, 'rrib', x=.397, y=-.329, z=.781),
            burst(8, dust, 'lrib', x=-.39, y=-.344, z=.781),
            burst(12, dust, 'rrib', x=.552, y=.497, z=.87),
            burst(14, dust, 'lrib', x=-.69, y=.464, z=.87),
            well(17, glint),
            well(23, venom),
            burst(23, venom, 'jaw', y=-.291, z=.469),
            burst(26, dust, 'jaw', y=-.291, z=.469),
            burst(30, glint, 'rchain', x=-.09, y=-1.31, z=.062),
            burst(32, glint, 'lchain', x=.09, y=-1.31, z=.062),
        ],
    )
