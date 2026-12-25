"""Dune Serpent. A brace in the coils drives a crescent of displaced sand."""


def score(burst):
    # Hardpack sheds grit without the loose-sand effect's boot-print decal.
    grit = 'character/common/fx_hardpath_sand_footprint'
    dust = 'character/hit_react/vfx_attacksuccess_point_dust'
    rake = 'character/hit_react/vfx_attacksuccess_slash_dust'
    spray = 'character/enemy/claygolem/Spawn/vfx_claygolem_spawn_dirtspray'

    def fang(t, side, fx):
        # Upper teeth are sculpted into the skull, independent of the gape.
        return burst(t, fx, 'skull', x=.441 * side, y=-.826, z=1.03)

    return dict(
        attack1=[
            burst(3, grit, 'axis17', y=-.42),
            burst(5, dust, 'axis3', z=.64),
            fang(6, -1, dust),
            fang(6, 1, dust),
        ],
        attack2=[
            burst(3, grit, 'axis13', y=-.64),
            fang(6, -1, dust),
            fang(7, 1, rake),
            burst(8, grit, 'root', x=-2.21, z=4.53),
        ],
        cast=[
            burst(7, dust, 'hoodR', x=-1.9, y=.21, z=-1.04),
            burst(9, dust, 'hoodL', x=1.9, y=.21, z=-1.04),
            burst(11, dust, 'axis1', z=.65),
            burst(13, rake, 'jaw', y=-.09, z=1.33),
        ],
        signature=[
            burst(8, grit, 'axis20', y=-.26),
            burst(12, grit, 'axis17', y=-.42),
            burst(15, grit, 'axis13', y=-.64),
            burst(18, dust, 'hoodR', x=-1.9, y=.21, z=-1.04),
            fang(20, 1, rake),
            # Project the midpoint between exported fang tips onto the floor.
            # Root anchoring leaves each crest behind as the head moves on.
            burst(21, grit, 'root', x=-1.91, z=5.53),
            burst(23, spray, 'root', x=-.32, z=5.79),
            fang(23, -1, rake),
            burst(25, grit, 'root', x=1.28, z=5.48),
            burst(28, grit, 'root', x=3.11, z=4.44),
        ],
    )
