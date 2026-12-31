"""Dune Serpent. Sand that moves before the Serpent does, and walls of bleached bone.

The bones are the Necromancer's Bone Wall model in its own material, about three subtiles
wide and man-high. The furrows are the Death Mauler's ridge of dirt, which already looks
like something digging. Only the spears and the last burst carry a light.
"""
from . import Art, Layer, Light, creature

SAND = '1a1108 6b4a26 c39a5e f0dcae'
BONE = '2a1d0e 8a6b42 dcc8a0 fffaea'
WARM = (1., .82, .55)

TRAIL = 'missiles/expansion_deathmaulermissile/expansion_deathmaulermissile'
FADE = 'missiles/expansion_deathmaulerfadeout/expansion_deathmauler_fadeOut'
MAUL = 'data/hd/vfx/meshes/missiles/expansion_deathmaulmissile/'
SKULL = 'data/hd/vfx/meshes/missiles/skullleft/'
WALL = 'data/hd/character/enemy/bonewall/'
LAVA = 'data/hd/env/texture/terrain/act4/lava/act4_lava_stone01_'
SANDY = 'data/hd/vfx/textures/terrain/T_FX_outdoors_sand_rocky01_'
SAND_ROCKS = tuple((LAVA + kind, SANDY + kind) for kind in ('ALB.texture', 'NRM.texture'))


def bones(clip, scale, effect=FADE, old='fade', swaps=(), y=0., x=0.):
    """A Bone Wall piece: a one-mesh ground effect with its model, rig and clip replaced.
    The effect draws at .6 of the mesh, so scale 1.6 is the size the Necromancer raises."""
    return Layer(effect, scale=scale, y=y, x=x, swaps=(
        (MAUL + 'deathmaulertrail.model', WALL + 'torso.model'),
        (MAUL + 'skeleton/expansion_deathmaulmissile.skeleton', WALL + 'skeleton/bonewall.skeleton'),
        (MAUL + f'animation/expansion_deathmaulmissile_{old}.animation', WALL + f'animation/{clip}.animation'),
        *swaps))


def carried(model, skeleton, clip, scale=1.):
    """A model that flies. The Death Mauler's effects above place their mesh once and leave it
    there. The skull trap's is built the same way, in the model's own material, but takes
    its place and heading from the missile every frame. It draws the mesh at full size."""
    return Layer('missiles/skull_left/vfx_trap_skull_left', scale=scale, swaps=(
        (SKULL + 'skullleft.model', model), (SKULL + 'skeleton/skullleft.skeleton', skeleton),
        (SKULL + 'animation/missile_skullleft_rig.animation', clip)))


def dust(scale):
    # A quick ring of sand with pebbles thrown up, 2.7 subtiles at scale 1.
    return Layer('overlays/common/dust/vfx_dust', scale=scale, colors=SAND, gradients=('T_FX_Brown_Dust_Gradient_02',))


def ring(scale):
    # One flat ripple that grows to 1.5 * scale subtiles every .75 s.
    return Layer('season2/boss_bw_thrall_ring', scale=scale, y=.2, colors=BONE, hard_kill=True,
                 gradients=('boss_bw_crimson_grad',))


# The Sand Maggot's mound pushing up, with dust and pebbles: something is right below.
MOUND = 'character/enemy/sandmaggot1/vfx_sandmaggot_skill1'
# The Death Mauler's ridge, five subtiles long, along its heading. It heaves up in .2 s.
RIDGE = Layer(TRAIL, swaps=SAND_ROCKS)
# The same ridge and the same wall (.6 * 1.5 of the mesh, as in Risen), but on the move.
DIGGING = carried(MAUL + 'deathmaulertrail.model', MAUL + 'skeleton/expansion_deathmaulmissile.skeleton',
                  MAUL + 'animation/expansion_deathmaulmissile_walk2.animation', .6)
MARCHING = carried(WALL + 'torso.model', WALL + 'skeleton/bonewall.skeleton', WALL + 'animation/neutral.animation', .9)
SPEAR = Layer('missiles/bone_spear/vfx_bone_spear', scale=1.4, y=3.5, z=-1., colors=BONE,
              gradients=('T_FX_Bluelightning_Gradient',))

ARTS = (
    # --- Sweep ---
    # The sand jumps where the wall is about to come up.
    Art('Stir', 24, (dust(.8),), legacy='dust'),
    Art('Upheave', 40, (dust(1.2),), legacy='dust', sound='diablo_boneprison_rise'),
    # The wall stands at the edge of the room, with the gap in it plain to see.
    Art('Risen', 28, (bones('neutral', 1.5), dust(.6)), legacy='bonespearexplode'),
    # Something digs ahead of every other piece, fifteen subtiles in front of the wall.
    Art('Furrow', 58, (DIGGING,), vel=16, legacy='dust'),
    # The wall itself. The pieces at the lips of the gap push a bone spear before them.
    Art('Tusks', 68, (MARCHING,), vel=16, legacy='bonespear'),
    Art('Spear', 68, (MARCHING, SPEAR), vel=16, legacy='bonespear'),
    # A burst with the spears' voice, once per wall.
    Art('Loose', 30, (dust(1.2),), legacy='bonespearexplode', sound='necromancer_bonespear_1'),
    # It falls to pieces at the far side.
    Art('Crumble', 16, (bones('death', 1.5, TRAIL, 'walk2', SAND_ROCKS),), legacy='bonespearexplode'),
    # Stand here: a pale ring two subtiles wide around a swelling mound.
    Art('Fang', 26, (ring(1.35), Layer(MOUND, scale=.4)), legacy='dust'),
    # The fang snaps from its ring to the next one, inside the gap.
    Art('Lunge', 7, (SPEAR,), vel=16, legacy='bonespear', sound='necromancer_teeth_1'),
    Art('Hook', 24, (ring(1.35), Layer(MOUND, scale=.4)), legacy='dust'),
    # The fang breaks: bone splinters, dust and a flash.
    Art('Shed', 25, (Layer('missiles/teethexplode/vfx_teeth_explode', y=1.5),
                     Layer('character/enemy/boneprison1/boneprison_death'), dust(1.)),
        light=Light(WARM, 2500., 8.), legacy='bonespearexplode', sound='necromancer_bonewall_death'),

    # --- Eruption ---
    # The sand swallows the Serpent.
    Art('Burrow', 34, (Layer(MOUND, scale=1.4),
                       Layer('character/enemy/siegebeast1/vfx_siegebeast_dust', scale=.7, colors=SAND,
                             gradients=('T_FX_Brown_Dust_Gradient',))), legacy='dust', sound='sandmaggot_burrow'),
    # A cloud that keeps the body half hidden as it follows its own trail.
    Art('Veil', 20, (dust(1.),), legacy='dust'),
    # One stretch of the trail. The crawl only turns it along the way the Serpent digs.
    Art('Trail', 36, (RIDGE, dust(.5)), vel=1, legacy='dust'),
    # The trail has caught its prey and circles below.
    Art('Churn', 14, (Layer(MOUND, scale=.6),), legacy='dust'),
    # Locked: the ground swells and a ripple as wide as the blast runs out from it.
    Art('Swell', 34, (Layer(MOUND, scale=1.1), ring(3.)), legacy='dust', sound='sandmaggot_neutral_1'),
    Art('SwellWide', 40, (Layer(MOUND, scale=1.6), ring(4.3)), legacy='dust', sound='sandmaggot_neutral_1'),
    # The tips of the bones pierce the sand around the rim: the wall piece, sunk to its points.
    Art('Tips', 28, (bones('neutral', 1.2, y=-3.4),), legacy='dust'),
    # The blast: a wide ring of sand with rocks on arcs, and dirt spraying from the middle.
    Art('Burst', 30, (Layer('character/enemy/siegebeast1/vfx_siegebeast_dust', scale=1.1, colors=SAND,
                            gradients=('T_FX_Brown_Dust_Gradient',)),
                      Layer('character/enemy/claygolem/spawn/vfx_claygolem_spawn_dirtspray', scale=1.6)),
        light=Light(WARM, 3500., 12.), legacy='dust', sound='sandmaggot_emerge'),
    # Bone stands wherever the blast hurts, then falls apart (Crumble).
    Art('Ribs', 16, (bones('neutral', 1.7),), legacy='bonespearexplode'),
    # The last and widest one brings up the Serpent's own shape, twice its size, in sand.
    Art('Serpent', 14, (creature('warden_desert', 'attack1', SAND, scale=2.4),), legacy='dust'),
)
