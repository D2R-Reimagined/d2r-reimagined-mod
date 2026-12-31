"""Pyre Hierarch: the burning eye of a fallen Zakarum priest. Sickly gold and green fire
is danger. Clean pale gold crosses, still and bright, are the ground he cannot see."""
from . import Art, Layer, Light

FIRE = '0b1003 5d7212 d8b322 fff8c8'   # olive smoke, bile green, tarnished gold, white heat
GLOW = '0a1202 48680f a8a51c f6e98a'   # the same, but cooler, for warnings

EYE = 'data/hd/vfx/textures/graphic/T_FX_Eye.texture'
MASKS = 'data/hd/vfx/textures/mask/T_FX_sanctuaryMask'
SHRINE = 'data/hd/objects/env_pillars/mephisto_pillar_1/'


def cross(scale):
    """Sanctuary's flat cross of light, about 3 subtiles in radius at scale 1. It does not turn."""
    return Layer('overlays/paladin/sanctuaryback/fx_sanctuary_overlay', scale=scale, y=.2)


def eye(scale):
    """The same flat light with the cross painted over by the game's own eye texture."""
    return Layer('overlays/paladin/sanctuaryback/fx_sanctuary_overlay', scale=scale, y=.3,
                 swaps=((MASKS + '.texture', EYE), (MASKS + '_noglow.texture', EYE)))


def flames(scale):
    """Diablo's fire wall, one segment: standing ground fire without a light of its own. It would
    smoulder on for two seconds, so it is cut off with the missile: old fire looks like danger."""
    return Layer('missiles/diabwall/vfx_diabwall', scale=scale, colors=FIRE, hard_kill=True,
                 gradients=('T_FX_flame_gradient_07', 'T_FX_flame_gradient_09'))


def ray(scale, colors):
    """The needle bolt some season bosses throw: a bright head on a long glowing ribbon."""
    return Layer('season2/boss_mc_needle', scale=scale, y=3., colors=colors, gradients=('boss_mc_quicksilver_grad',))


def shrine(y):
    """The stepped stone shrine that stands around Mephisto's moat, at nearly twice its size:
    3.6 subtiles wide and 6 tall. Missiles may carry plain models, as the stock arrows do."""
    size = 1.9

    def edit(doc):
        doc['entities'].append({
            'type': 'Entity', 'name': 'entity_model', 'id': doc['entities'][0]['id'] + 80, 'components': [
                {'type': 'ModelDefinitionComponent', 'name': 'entity_model_ModelDefinition',
                 'filename': SHRINE + 'model/torso.model', 'visibleLayers': 1, 'lightMask': 19, 'shadowMask': 3,
                 'ghostShadows': False, 'floorModel': False, 'terrainBlendEnableYUpBlend': False, 'terrainBlendMode': 1},
                {'type': 'TransformDefinitionComponent', 'name': 'entity_model_TransformDefinition',
                 'position': {'x': .59 * size, 'y': y, 'z': .59 * size},  # its pivot is off center
                 'orientation': {'x': 0., 'y': 0., 'z': 0., 'w': 1.},
                 'scale': {'x': size, 'y': size, 'z': size}, 'inheritOnlyPosition': False}]})
        doc['dependencies']['models'].append({'path': SHRINE + 'model/torso.model'})
        doc['dependencies']['textures'] += [{'path': f'{SHRINE}texture/mephisto_pillar_1_{kind}.texture'}
                                            for kind in ('alb', 'nrm', 'orm')]
    return edit


# A soft beam of light down on a shrine, so it stands out from the room's own stone.
BEAM = Layer('missiles/horadric_light_beamstreaks/fx_horadric_light', scale=.8, y=1.)

ARTS = (
    # The slam.
    # A huge flat golden eye on the floor where the gaze enters the court.
    Art('WatchingEye', 72, (eye(3.2),), light=Light((1., .82, .3), 3500, 18), legacy='holybolt', sound='diablo_fire_cast'),
    # Green-gold light crawling over a disc of floor, 9 subtiles across, that builds for a second.
    Art('Kindle', 44, (Layer('overlays/paladin/convictionfront/fx_conviction_overlay', scale=2., y=.2, colors=GLOW,
                             gradients=('T_FX_GreenYellow_Gradient',)),), legacy='poisonpuff'),
    # The kindled floor goes up in tall fire.
    Art('Pyre', 20, (flames(2.6),), legacy='diabwall'),
    # A small cross under a soft beam: stand here to blind the eye.
    Art('Palm', 71, (cross(.7), Layer('missiles/horadric_light_beamstreaks/fx_horadric_light', scale=1.3)),
        light=Light((1., .95, .75), 2000, 9), legacy='holybolt'),
    # The same light while a hero keeps the palm. Placed again as long as that lasts.
    Art('Held', 14, (cross(.7), Layer('missiles/horadric_light_beamstreaks/fx_horadric_light', scale=1.6)), legacy='holybolt'),
    # A pale spark from a held palm to the priest it binds.
    Art('Thread', 9, (ray(.6, '3a3420 a89a5c f3e6b0 ffffff'),), vel=24, legacy='holybolt'),
    # A holy flash and star where the eye was.
    Art('Blinded', 26, (Layer('overlays/common/valkyriestart/valkriestart_overlay', scale=1.8),),
        legacy='holybolt', sound='paladin_holybolt_impact_1'),

    # The gaze around the room.
    # The eye under the priest's feet, some 12 subtiles long. It blinks each time it is placed again.
    Art('GreatEye', 48, (eye(3.),), light=Light((1., .8, .25), 4000, 22), legacy='holybolt'),
    # A ring of dust and rubble, then the shrine comes up out of it in three steps.
    Art('Upheaval', 40, (Layer('overlays/common/dust/vfx_dust', scale=1.3),), legacy='dust'),
    # The same for one of them, with the sound for all.
    Art('Rumble', 40, (Layer('overlays/common/dust/vfx_dust', scale=1.3),), legacy='dust', sound='diablo_boneprison_rise'),
    Art('ShrineLow', 8, (BEAM,), edit=shrine(-8.), legacy='bonespear'),
    Art('ShrineHalf', 8, (BEAM,), edit=shrine(-4.), legacy='bonespear'),
    # Long enough for the longest gaze. After a shorter one they stand a little longer.
    Art('Shrine', 230, (BEAM,), edit=shrine(0.), legacy='bonespear'),
    # The cross of light in a shrine's lane: he cannot see you here.
    Art('Shade', 230, (cross(.85),), legacy='holybolt'),
    # Gold fire splashing off the shrine that holds the gaze.
    Art('Flare', 14, (Layer('missiles/exp_arrow_explode/vfx_exp_arrow_explode', scale=1.1, y=4., colors=FIRE,
                            gradients=('T_FX_flame_gradient_03',)),), legacy='explodingarrowexp'),
    # Thin and fast, harmless: where he will look next. The cut ones end at a shrine.
    Art('Glance', 14, (ray(1., GLOW),), vel=64, legacy='holybolt'),
    Art('GlanceCut', 3, (ray(1., GLOW),), vel=64, legacy='holybolt'),
    # The burning gaze itself: three times as thick.
    Art('Glare', 14, (ray(3., FIRE),), vel=64, legacy='firebolt'),
    Art('GlareCut', 3, (ray(3., FIRE),), vel=64, legacy='firebolt'),
    # A burst of rays and a ring as the eye opens wide.
    Art('Opening', 16, (Layer('missiles/dopplezon_explode/dopplezon_explode', scale=2.2, y=2., colors=FIRE,
                              gradients=('T_FX_Shockwave_Gradient',)),), legacy='explodingarrowexp',
        sound='sorceress_meteor_impact'),
    # The floor burning where the gaze falls.
    Art('Sear', 12, (flames(1.8),), legacy='diabwall'),
)
