"""Fallen Huntress. Ember orange over dark crimson for what hurts, pale gold for the way out."""
from . import Art, Layer, Light

EMBER = '200407 921226 ED4A1D FFD68C'
GOLD = '2A1604 9A6414 F2C25A FFF6D8'
GLOW = (1., .42, .12)


def transform(entity):
    return next(c for c in entity['components'] if c['type'] == 'TransformDefinitionComponent')


def fly(height):
    """Set the arrow's height and keep its flame at the shaft at any size. Never blend it in
    from the caster's bow: a row starts at a wall."""
    def edit(unit):
        for e in unit['entities']:
            e['components'] = [c for c in e['components'] if c['type'] != 'TrackReleasePointDefinitionComponent']
            if e['name'] in ('entity_model', 'entity_vfx1'):
                place = transform(e)
                place['position'].update(y=height, z=place['position']['z'] * place['scale']['z'])
    return edit


def plant(unit):
    """Turn the arrow nose down, 72 degrees, so it stands in the floor. The fire stays at its foot."""
    model = next(e for e in unit['entities'] if e['name'] == 'entity_model')
    model['components'] = [c for c in model['components'] if c['type'] != 'TrackReleasePointDefinitionComponent']
    transform(model).update(position={'x': 0., 'y': 1.7, 'z': 0.}, orientation={'x': .5878, 'y': 0., 'z': 0., 'w': .809})


def flames(scale, **more):
    """Low rolling ground fire, 1.5 subtiles each way at scale 1. It carries no light."""
    return Layer('season2/boss_al_slag', scale=scale, colors=EMBER, gradients=(
        't_fx_redgold_gradient', 't_fx_orangeyellow_gradient', 't_fx_burntorange_gradient'), **more)


def pop(scale, y=2.):
    """The Exploding Arrow fireball: instant, gone in half a second, 3 subtiles each way."""
    return Layer('missiles/exp_arrow_explode/vfx_exp_arrow_explode', scale=scale, y=y, colors=EMBER,
                 gradients=('T_FX_flame_gradient_03',))


STAKE = dict(base='fire_arrow', strip=('entity_vfx1',), base_scale=2.2, edit=plant, legacy='stuckarrow')

ARTS = (
    # Snare. A spinning ember emblem under the hunted hero, lit from above. It is placed
    # again under them as they run, and lies still once the shot is set.
    Art('Hunted', 8, (Layer('overlays/paladin/redemptionback/fx_redemption_overlay', scale=1.6, colors=EMBER,
                            gradients=('T_FX_RedOrange_Gradient2',), hard_kill=True),),
        light=Light(GLOW, 7000, 9), legacy='firewall'),
    # The shot is set: two thin fire rings close in on the spot.
    Art('Locked', 35, (Layer('missiles/meteor_target_indicator/vfx_meteor_target_indicator', scale=2.7, colors=EMBER,
                             gradients=('T_FX_flame_gradient_04', 'T_FX_flame_gradient_09')),),
        legacy='firewall', sound='weapon_bow_draw_1'),
    # The knot: a net on the floor over a slow golden swirl, as wide as the ground that breaks it.
    Art('Knot', 66, (Layer('missiles/spider_goo_disappear/vfx_spider_goo_lay_decal', scale=1.6, y=.1),
                     Layer('season2/boss_tc_solar_target', scale=1.3, colors=GOLD, gradients=('boss_tc_boreal_grad',))),
        light=Light((1., .8, .4), 5000, 10), legacy='spidergoolay', sound='object_trap_trigger'),
    # The tripwire: burning arrows planted across the room. Low fire at first,
    # gone at once where it will not burn ...
    Art('Wire', 40, (flames(.55, hard_kill=True),), **STAKE),
    # ... higher once the shot is set ...
    Art('Fuse', 24, (flames(.85),), **STAKE),
    # ... and in the last second a closed wall of it, one fire every five subtiles.
    Art('Flare', 24, (flames(1.6),), **STAKE),
    # The whole wire goes up, and is out again within a second: the ground is safe then.
    Art('Blaze', 18, (pop(.95), flames(1.6, hard_kill=True)), legacy='explodingarrowexp'),
    Art('Crack', 25, (pop(.95),), legacy='explodingarrowexp', sound='object_trap_release'),
    # Where her shot cuts the wire: a quiet holy circle. Cross here.
    Art('Gap', 88, (Layer('overlays/paladin/sanctuaryback/fx_sanctuary_overlay', scale=.9, hard_kill=True),),
        legacy='sanctuarycenter'),
    # Her shot lands.
    Art('Strike', 15, (pop(1.2), flames(1.2, hard_kill=True)), light=Light(GLOW, 9000, 12), legacy='explodingarrowexp',
        sound='impact_fire_1'),
    # The knot breaks: a golden ring bursts out of it.
    Art('Snap', 20, (Layer('missiles/dopplezon_explode/dopplezon_explode', scale=1.6, y=1., colors=GOLD,
                           gradients=('T_FX_Shockwave_Gradient',)),), legacy='sanctuarycenter',
        sound='object_trap_release'),

    # Volley. The side it comes from glows while her unseen archers draw.
    Art('Muster', 44, (Layer('objects/vfx_only/hell_smoke/vfx_hell_smoke', scale=2.5),),
        light=Light(GLOW, 12000, 22), legacy='firewall', sound='weapon_bow_draw_1'),
    # Fires where the next row will start, at both ends of each closed stretch. The gaps stay dark.
    Art('Nock', 22, (flames(1.2, hard_kill=True),), legacy='firewall'),
    # A row: stock fire arrows, twice the size, skimming the floor. The flame ends with the arrow,
    # so a row that has passed leaves clear ground behind. The stock tail brings its own light.
    Art('Arrow', 51, vel=24, base='fire_arrow', base_scale=2., edit=fly(2.5), legacy='firearrow'),
    # The row is loosed, and at the far side it breaks.
    Art('Loose', 15, (pop(.6),), legacy='explodingarrowexp', sound='amazon_multi_arrow_1'),
    Art('Break', 15, (pop(.8),), legacy='explodingarrowexp'),
) + tuple(
    # Her marked shot, three times the size of an arrow. It passes through its target,
    # so there is one for each length of flight.
    Art(f'Shot{i}', 3 * i, base='fire_arrow', base_scale=3., edit=fly(5.), vel=48, legacy='firearrow',
        sound='amazon_firearrow_1') for i in range(1, 9))
