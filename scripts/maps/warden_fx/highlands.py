"""Fallen Huntress. The bowstring acts as the fuse for the wire shot."""


def score(burst):
    grit = 'character/hit_react/vfx_attacksuccess_point_dust'
    glint = 'character/hit_react/vfx_attacksuccess_point'
    snap = 'character/hit_react/vfx_attacksuccess_slash'
    flame = 'overlays/common/fire_hit/fire_hit'

    def loose(t, effect):
        # The arrow joint is at the serving. Its iron broadhead flares
        # 2.62 units along the local (1, 0, 1) diagonal on every draw.
        return burst(t, effect, 'arrow', x=1.853, z=1.853)

    return dict(
        attack1=[
            burst(3, grit, 'draw'),
            loose(5, flame),
        ],
        attack2=[
            burst(6, grit, 'leftboot', y=-.28),
            burst(8, glint, 'lefttip'),
            burst(12, flame, 'bow'),
            loose(13, snap),
        ],
        cast=[
            burst(4, grit, 'quiver'),
            burst(7, glint, 'righttip'),
            burst(11, glint, 'nock'),
            loose(13, flame),
            burst(17, grit, 'mantle'),
        ],
        signature=[
            # Both hooks light separately. At full draw the two halves
            # converge on the nock, then ignite the shaft toward its tip.
            burst(12, glint, 'lefttip'),
            burst(14, glint, 'righttip'),
            # Midpoints between the serving and the flexed limb tips
            # in the nock's local frame at the F17 lock.
            burst(17, glint, 'nock', x=-.164, y=-1.005, z=1.176),
            burst(17, glint, 'nock', x=1.176, y=.815, z=-.164),
            burst(19, flame, 'nock'),
            burst(21, glint, 'arrow', x=.93, z=.93),
            loose(23, flame),
            burst(23, snap, 'bow'),
            burst(30, grit, 'draw'),
        ],
    )
