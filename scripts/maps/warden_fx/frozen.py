"""Rime Matron. Draw frost out of the pinions and snap it between two nails."""


def score(burst):
    frost = 'overlays/monster/sricehit/fx_sr_icehit'
    thread = 'overlays/sorceress/chillarmor_hit/fx_ice_chillarmor_hit'
    crack = 'overlays/sorceress/frozenarmor_hit/fx_ice_frozenarmor_hit'

    # Unequal vane lengths. Use the cleaved tips of the third pair.
    def left(t):
        return burst(t, frost, 'lrib2', x=-3.062, y=1.207, z=-1.133)

    def right(t):
        return burst(t, frost, 'rrib2', x=2.955, y=1.725, z=-1.185)

    def nail(t, side, fx):
        return burst(t, fx, side + 'curl', x=.199 if side == 'l' else -.199,
                     y=-.29, z=.313)

    return dict(
        attack1=[
            # Frost gathers in the raised palm while she holds it.
            burst(8, frost, 'lpalm', x=-.021, y=-.059, z=.278),
            nail(13, 'l', thread),
            burst(14, frost, 'lthumb', x=.103, y=-.18, z=.36),
        ],
        attack2=[
            right(5),
            burst(7, thread, 'rfore', x=.224, y=-.13, z=.708),
            nail(13, 'r', crack),
            burst(15, thread, 'rthumb', x=-.103, y=-.18, z=.36),
            burst(17, frost, 'rpalm', x=.021, y=-.059, z=.278),
        ],
        cast=[
            burst(7, frost, 'veil'),
            left(12), right(13),
        ],
        # The same spread in the 16 ticks of S2. Keep the center clear for the departure.
        blink=[
            burst(5, frost, 'veil'),
            left(9), right(10),
        ],
        signature=[
            left(9), right(10),
            burst(12, thread, 'lwing', x=-.71, y=1, z=-.54),
            burst(13, thread, 'rwing', x=.71, y=1, z=-.54),
            burst(16, frost, 'lfore', x=-.224, y=-.13, z=.708),
            burst(17, frost, 'rfore', x=.224, y=-.13, z=.708),
            nail(20, 'l', thread), nail(21, 'r', thread),
            # Stay at the exported F23 midpoint as the fingers pull away.
            burst(23, 'season2/boss_tc_boreal_shatter', 'root',
                  x=-.058, y=4.193, z=2.745),
            burst(30, crack, 'wake'),
        ],
    )
