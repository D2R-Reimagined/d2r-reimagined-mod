"""Ashen Knight. The second hand lights the sword for the descending cleave."""


def score(burst):
    point = 'character/hit_react/vfx_attacksuccess_point'
    cut = 'character/hit_react/vfx_attacksuccess_slash'
    ash = 'character/hit_react/vfx_attacksuccess_point_dust'
    furrow = 'character/hit_react/vfx_attacksuccess_slash_dust'
    fire = 'overlays/common/fire_hit/fire_hit'

    # Local Y runs from the quillons to the blunt tip. The backhand leads
    # with the negative X bevel, the two-handed cleave with the positive.
    return dict(
        attack1=[
            burst(5, ash, 'guardfoot', y=-.30),
            burst(9, point, 'hilt', y=3.411),
            burst(10, point, 'hilt', y=3.86),
            burst(12, ash, 'swordfoot', y=-.30),
        ],
        attack2=[
            burst(7, point, 'hilt', x=-.713, y=.592, z=.064),
            burst(11, cut, 'hilt', x=-.215, y=.759),
            burst(13, cut, 'hilt', x=-.185, y=3.411),
            burst(15, furrow, 'hilt', x=-.172, y=3.712),
        ],
        cast=[
            # Draw the ember out of the visor into the free palm. Leave the
            # weapon cold so a ranged skull cannot mimic the cleave.
            burst(7, fire, 'skull', x=-.167, y=.394, z=.436),
            burst(10, ash, 'guardelbow', y=-.918),
            burst(13, fire, 'guardgrip', x=.066, y=-.343),
            burst(17, ash, 'guardgrip', x=.066, y=-.343),
        ],
        signature=[
            burst(3, ash, 'swordfoot', y=-.30),
            burst(6, fire, 'guardgrip', x=.066, y=-.343),
            burst(7, point, 'hilt', y=.427, z=.141),
            burst(8, fire, 'hilt', x=.215, y=.759),
            burst(9, fire, 'hilt', x=.200, y=2.085),
            burst(10, fire, 'hilt', x=.185, y=3.411),
            burst(11, cut, 'hilt', x=.172, y=3.712),
            burst(11, fire, 'hilt', y=3.86),
            # Pin the ash under the exported F13 low point. The blade is
            # still a unit above ground here, so it kicks up a wake only.
            burst(13, furrow, 'root', x=-1.22, z=4.09),
            burst(14, ash, 'root', x=.30, z=4.27),
        ],
    )
