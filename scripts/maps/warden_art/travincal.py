"""High Inquisitor. White-blue lightning condemns, gold light pardons, in both attacks."""
from . import Art, Layer, Light

STORM = '020817 1F5FE0 9CCBFF FFFFFF'
GOLD = '140A00 B8801C FFDB7A FFFFF0'

BOLT = 'missiles/lightningbolt_big/lightning_bolt_big_cairn'
CRACKLE = 'missiles/expansion_shock_field/expansion_shockfield'
EMBLEM = 'overlays/paladin/sanctuaryback/fx_sanctuary_overlay'
BEAM = 'missiles/horadric_light_beamstreaks/fx_horadric_light'


def disc(scale):
    """The Holy Freeze floor disc, 3.6 subtiles wide each way, in storm colors. No lights."""
    return Layer('overlays/paladin/holyfreeze/fx_holyfreeze_overlay', scale=scale, colors=STORM,
                 gradients=('T_FX_lightning_gradient',), hard_kill=True)


ARTS = (
    # Sentence. A swirling blue disc under the accused, placed anew every 6 frames as they run.
    # Each outlasts the next one's arrival, so there is never a gap.
    Art('Accused', 9, (disc(1.),), legacy='shock field on ground'),
    # The square has stopped: the same disc, brighter, until the verdict.
    Art('Condemned', 30, (disc(1.15),), light=Light((.55, .72, 1.), 4500, 9), legacy='shock field on ground',
        sound='mephisto_lightning_cast'),
    # An Arcane Sanctuary rune over a glowing plate on each corner of the square.
    Art('Rune', 30, (Layer('objects/vfx_only/arcane_rune_1/vfx_arcanerune_1', scale=.8, colors=STORM,
                           gradients=('T_FX_lightning_gradient',), hard_kill=True),), legacy='bluelightmissile'),
    # One heavy sky bolt with its ground flash and scorch, and the Fist of the Heavens bell in gold.
    Art('Verdict', 40, (Layer(BOLT, scale=1.1),
                        Layer('overlays/common/handofgod/handofgodmissile', scale=2., colors=GOLD,
                              gradients=('T_FX_bluegreen_white_gradient_02',))),
        legacy='handofgod', sound='sorceress_thunder_bolt'),
    # A small golden Sanctuary emblem: stand here with a witness across from you.
    Art('Pan', 30, (Layer(EMBLEM, scale=.42, hard_kill=True),), legacy='sanctuarycenter'),
    # A shaft of pale gold while a witness waits on the other pan. Placed every 6 frames too.
    Art('Witness', 9, (Layer(BEAM, scale=2., y=3., hard_kill=True),), legacy='horadriclight'),
    # Acquitted: the Valkyrie's golden arrival flash.
    Art('Mercy', 25, (Layer('overlays/common/valkyriestart/valkriestart_overlay'),),
        legacy='healingbolt', sound='object_shrine_holy'),

    # Columns. Lightning gathers on the raised mace.
    Art('Gather', 50, (Layer(CRACKLE, scale=1.2, y=3.),), legacy='shock field in air', sound='event_thunder_1'),
    # Ground that will be struck: the blue disc first, then sparks and arcs crawling over it.
    Art('Omen', 28, (disc(1.),), legacy='shock field on ground'),
    Art('Crackle', 10, (Layer(CRACKLE, scale=2., hard_kill=True),), legacy='shock field on ground'),
    # A tall bolt from the sky. It is cut off as its row stops hurting.
    Art('Column', 10, (Layer(BOLT, scale=.95, hard_kill=True),), legacy='cairn stones bolt'),
    # The one bolt of each row that is heard. Its scorch stays a moment.
    Art('Thunder', 20, (Layer(BOLT, scale=.95),), legacy='cairn stones bolt', sound='sorceress_thunder_bolt'),
    # The way through the row that strikes next, in the gold of the pans.
    Art('Haven', 12, (Layer(EMBLEM, scale=.65, hard_kill=True),), legacy='sanctuarycenter'),
)
