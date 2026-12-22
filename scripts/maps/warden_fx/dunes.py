"""Sun Scarab. The horn gathers sunlight and the opened wing cases split it."""


def score(burst):
    sun = 'character/enemy/bear/vfx_bear_skill1_lightflash'
    arc = 'overlays/common/lightning/shockhitsm_overlay'
    dust = 'character/hit_react/vfx_attacksuccess_point_dust'
    rake = 'character/hit_react/vfx_attacksuccess_slash_dust'

    return dict(
        attack1=[
            # Follow the inward hooks as the jaws close under the fork.
            burst(4, sun, 'skull', y=1.16, z=3.33),
            burst(7, arc, 'jawL', x=-.17, y=-.27, z=2.48),
            burst(8, arc, 'jawR', x=-.22, y=.03, z=2.73),
        ],
        attack2=[
            burst(5, arc, 'clawR0', x=.31, y=-.27, z=.73),
            # Fixed sand groove at the exported F10 claw strike.
            burst(10, rake, 'root', x=3.79, z=7.18),
            burst(11, dust, 'root', x=3.91, z=6.96),
        ],
        cast=[
            # Conduct the charge forward along the two antennae.
            burst(7, sun, 'thorax', y=2.12, z=1.06),
            burst(10, arc, 'feelL', x=-1.4, y=1.43, z=1.21),
            burst(11, arc, 'feelR', x=1.4, y=1.43, z=1.21),
            burst(13, sun, 'skull', y=1.16, z=3.33),
        ],
        signature=[
            burst(12, sun, 'skull', y=1.16, z=3.33),
            # Foreclaws land two ticks apart. Keep the grit on the ground.
            burst(17, dust, 'root', x=-4.8, z=5.8),
            burst(19, dust, 'root', x=4.81, z=7),
            # Follow the gilded ridges from hinge to outer tip. The wing
            # offsets are sampled on the sculpt at (u,v) = (.5,.78).
            burst(20, sun, 'caseL', x=-.63, y=.84, z=-2.02),
            burst(21, sun, 'caseR', x=.63, y=.84, z=-2.02),
            burst(23, arc, 'caseL', x=-.49, y=.15, z=-5.06),
            burst(23, arc, 'caseR', x=.49, y=.15, z=-5.06),
            burst(23, sun, 'thorax', y=2.32, z=.18),
            burst(30, dust, 'clawL1', y=-.37),
        ],
    )
