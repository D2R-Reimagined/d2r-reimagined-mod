"""Worldbreaker. A splintering garnet, one honed axe edge and a planted hoof."""

POWDER = 'character/hit_react/vfx_attacksuccess_point_dust'
CUT = 'character/hit_react/vfx_attacksuccess_slash'
GRIT = 'character/hit_react/vfx_attacksuccess_slash_dust'
FRACTURE = 'character/hit_react/vfx_attacksuccess_point_bone'
WOUND = 'character/hit_react/vfx_attacksuccess_point_ichor'
CHIPS = 'character/enemy/boneprison1/boneprison_skill1_debris'
EARTH = 'character/enemy/claygolem/Spawn/vfx_claygolem_spawn_dirtspray'


def score(burst):
    # The blade shares a bone with the grip. Follow its actual cutting arc,
    # from heel to toe, in the sculpt's shaft and bevel coordinates.
    def edge(frame, fx, height, bevel):
        return burst(frame, fx, 'hewhand', x=-.48 * height - .53 * bevel,
                     y=.854 * height - .46 * bevel, z=.21 * height + .712 * bevel)

    return dict(
        attack1=[
            burst(5, POWDER, 'hewhoof'),
            edge(9, GRIT, 2.011, 1.466),
            edge(10, FRACTURE, 3.082, 1.293),
        ],
        # The hook travels across the body at chest height. Catch on the
        # forward tooth, drag grit in toward the haft, brake on the far hoof.
        attack2=[
            edge(7, GRIT, 3.082, 1.293),
            edge(8, CUT, 2.596, 1.473),
            edge(10, GRIT, .914, .924),
            burst(12, POWDER, 'tearhoof'),
        ],
        cast=[
            burst(7, WOUND, 'garnet', x=.06, y=.22, z=.39),
            burst(10, FRACTURE, 'garnet', x=-.35, y=1.51, z=-.52),
            burst(13, CUT, 'garnet', x=.56, y=2.10, z=-.67),
            burst(17, POWDER, 'tearhoof'),
        ],
        signature=[
            burst(6, WOUND, 'garnet', x=.06, y=.22, z=.39),
            burst(12, FRACTURE, 'garnet', x=.56, y=2.10, z=-.67),
            burst(16, POWDER, 'hewarm'),
            edge(20, GRIT, 2.011, 1.466),
            # The exported F23 tooth lands at (-1.69, .02, 3.93). Pin the
            # debris to that footprint so it stays down as the axe springs up.
            edge(23, FRACTURE, 3.082, 1.293),
            burst(23, CHIPS, 'root', x=-1.69, z=3.93),
            burst(23, EARTH, 'root', x=-1.85, z=3.20),
            burst(25, GRIT, 'root', x=-2.05, z=2.12),
            burst(27, POWDER, 'hewhoof'),
            burst(30, WOUND, 'garnet', x=.47, y=.36, z=-.14),
        ])
