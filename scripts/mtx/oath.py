"""Oathbreakers. Three broken reliquary swords in chest bind space."""
import numpy as np
from vesper import Sweep, unit
from player_motion import BLADES, blade_center

# Swatches in the material atlas. RGB, roughness, metallic.
STEEL, EDGE, BLACK, GOLD, SUN, HIDE, GLASS, SOUL, ETCH, SHARD, COPPER, SILVER = range(12)
METALS = [
    (107,113,137,95,215), (224,228,232,57,215), (49,39,45,125,184),
    (155,106,57,104,209), (227,187,114,74,213), (60,35,36,176,22),
    (86,56,131,61,62), (176,209,255,54,18), (58,53,78,103,166),
    (226,217,255,61,16), (103,62,47,124,187), (165,154,151,87,195),
]


def textures():
    rng = np.random.default_rng(428)
    alb,nrm,orm = (np.zeros((1024,1024,3),np.uint8) for _ in range(3))
    y,x = np.mgrid[0:256,0:256]
    u,v = x/255,y/255
    for i,(*color,rough,metal) in enumerate(METALS):
        grain = rng.normal(size=x.shape)
        pits = (grain>1.94)*.28
        cloud = np.sin(13*u+19*v)*np.sin(29*u-14*v)
        if i in (GLASS,SOUL,SHARD):
            veins = np.cos(18*u+8*v+cloud*1.8)**12
            h = .35*veins+.04*grain
            light = .78+.13*cloud+.36*veins+.32*v
        elif i in (STEEL,EDGE,ETCH):
            # Folded steel, fine grind marks, small nicks crossing the bevel.
            bands = np.sin(71*u+3*cloud+4*np.sin(v*25+5*u))
            scratches = np.cos(105*v-44*u)**32*(cloud>.18)
            h = .15*bands-.37*scratches+.045*grain-pits
            light = .92+.13*bands+.05*grain+.15*cloud-.34*scratches-pits
            if i==ETCH:
                mark = np.abs(np.cos(29*v)+np.abs(u-.5)*3)<.095
                h -= .35*mark
                light += .75*mark
        else:
            chisel = np.cos(24*u+3*np.sin(13*v)+cloud)**10
            h = .36*chisel+.10*grain-pits
            light = .87+.16*cloud+.11*grain+.19*chisel-pits+.12*v
        area = np.s_[i//4*256:(i//4+1)*256,i%4*256:(i%4+1)*256]
        alb[area] = np.clip(np.array(color)*light[:,:,None],0,255)
        dv,du = np.gradient(h)
        nrm[area] = np.clip(np.stack([128-109*du,128-109*dv,252-31*(du*du+dv*dv)],2),0,255)
        orm[area] = np.clip(np.stack([232+16*cloud,rough-31*h+9*grain,metal+4*grain],2),0,255)
    return dict(alb=alb,nrm=nrm,orm=orm)


class Sword(Sweep):
    def panel(self,corners,mat):
        # Separate normals at a bevel, continuous across each quad.
        if np.array_equal(corners[0],corners[-1]):
            corners = corners[:-1]
        a,b = corners[:2]
        n = unit(np.cross(b-a,corners[-1]-a))
        t = unit(b-a)
        uv = (np.array([[.06,.06],[.94,.06],[.94,.94],[.06,.94]])+[mat%4,mat//4])/4
        idx = len(self.drivers)
        count = len(corners)
        self.parts.append(np.column_stack((corners,np.tile([*n,*t,1.],(count,1)),uv[:count])))
        self.drivers.extend([self.driver]*count)
        self.faces.append(np.array([[0,1,2],[0,2,3]])[:count-2]+idx)

    def blade(self,p,side):
        # A recessed fuller, bright shoulders and a broken, luminous cross section.
        xs = np.array([-1,-.67,-.26,-.14,0,.14,.26,.67,1])
        zs = np.array([0,.061,.083,.057,.055,.057,.083,.061,0])
        fracture = np.array([-.08,.014,.153,.11,.05,-.01,.023,.084,.133])
        if side<0:
            fracture = fracture[::-1]
        mats = (EDGE,STEEL,BLACK,ETCH,ETCH,BLACK,STEEL,EDGE)
        for face in [-1,1]:
            def row(y,w,d,cut=False):
                return [p(x*w,y+(f if cut else 0),face*z*d) for x,z,f in zip(xs,zs,fracture)]
            upper = [row(.52,.242,1),row(.21,.251,1),row(.055,.213,1),
                     row(-.84,.192,.92),row(-1.13,.185,.86,True)]
            lower = [row(-1.285,.181,.86,True),row(-2.00,.158,.71),
                     row(-2.29,.124,.57),row(-2.88,.002,.016)]
            for section in (upper,lower):
                for a,b in zip(section,section[1:]):
                    for j,mat in enumerate(mats):
                        q = [a[j],a[j+1],b[j+1],b[j]]
                        self.panel(q if face<0 else q[::-1],mat)
            if face<0:
                broken = [upper[-1],lower[0]]
            else:
                for k,(a,b) in enumerate(zip(broken,[upper[-1],lower[0]])):
                    for j in range(len(xs)-1):
                        q = [a[j],a[j+1],b[j+1],b[j]]
                        # At the cutting edge the two faces share an endpoint.
                        if j==len(xs)-2:
                            q = q[2:]+q[:2]
                        self.panel(q if k==0 else q[::-1],SHARD)
            if self.lod<3:
                # Pick out the exact jagged edge on both pieces and both faces.
                for cut in (upper[-1],lower[0]):
                    for a,b in zip(cut,cut[1:]):
                        self.strand([a,a*.67+b*.33,a*.33+b*.67,b],.012,SOUL,detail=.26)

    def guard(self,p,side):
        def arc(points,r,mat,profile='wire',depth=1.,detail=.75):
            self.strand([p(*q) for q in points],r,mat,depth,profile,detail)

        def line(a,b,r,mat,profile='wire',depth=1.):
            a,b = np.array(a),np.array(b)
            arc([a,(2*a+b)/3,(a+2*b)/3,b],r,mat,profile,depth,.32)

        # Wrapped grip with turned collars and a pierced, pointed pommel.
        line((0,.52,0),(0,1.55,0),.103,HIDE)
        for y in [.71,.77,1.39,1.45]:
            line((0,y,0),(0,y+.059,0),.132,GOLD if y in (.71,1.45) else BLACK)
        if self.lod<3:
            for i in range(6):
                y = .84+.091*i
                for f in [-1,1]:
                    arc([(-.086,y,0),(-.083,y+.03,f*.127),(.082,y+.046,f*.127),(.088,y+.08,0)],
                        .019,COPPER if i%3 else GOLD,detail=.45)
        for s in [-1,1]:
            arc([(0,1.43,0),(.21*s,1.52,0),(.21*s,1.66,0),(0,1.89,0)],.043,GOLD)
            # Hooked quillons, with a narrower return and fine metal inlay.
            main = [(0,.52,0),(.36*s,.8,0),(.54*s,.71,0),(.79*s,.22,0)]
            arc(main,.117,BLACK,'horn',.84)
            arc([(.09*s,.49,0),(.49*s,.56,0),(.53*s,.62,0),(.62*s,.04,0)],
                .055,GOLD,'horn')
            arc([(.29*s,.63,0),(.49*s,.79,0),(.53*s,.9,0),(.47*s,1.025,0)],
                .061,GOLD,'horn')
            for f in [-1,1]:
                arc([(0,.58,.096*f),(.38*s,.82,.079*f),(.54*s,.74,.056*f),(.79*s,.22,0)],
                    .034,SUN,'horn')
                arc([(0,.47,.105*f),(.26*s,.56,.104*f),(.29*s,.19,.1*f),(.138*s,-.055,.07*f)],
                    .046,GOLD,'horn')
                if self.lod<3:
                    arc([(.19*s,.52,.087*f),(.52*s,.37,.041*f),(.435*s,.08,.034*f),(.32*s,.25,.04*f)],
                        .019,SUN,'horn')
                if self.lod<2 and not side:
                    arc([(.37*s,.59,.042*f),(.57*s,.31,.054*f),(.28*s,-.12,.065*f),(.39*s,-.25,.03*f)],
                        .014,GOLD,'horn')
        line((0,1.48,0),(0,1.8,0),.106,GLASS,'drop')
        line((0,.10,0),(0,.93,0),.244,BLACK,'drop',.74)
        # Chips of the broken core suspended across the fracture.
        line((-.038,-1.036,0),(.021,-1.295,0),.044,GLASS,'drop')
        line((-.018,-1.071,0),(.009,-1.247,0),.024,SHARD,'drop',2.15)
        for f in [-1,1]:
            line((0,1.53,.093*f),(0,1.736,.093*f),.03,SOUL,'drop')
            for s in [-1,1]:
                arc([(0,.87,.102*f),(.12*s,.72,.17*f),(.36*s,.55,.16*f),(0,.13,.09*f)],
                    .043,SUN)
                arc([(0,.25,.128*f),(.12*s,.02,.103*f),(.17*s,-.07,.103*f),(.084*s,-.45,.074*f)],
                    .023,GOLD,'horn')
            line((0,.23,.169*f),(0,.78,.169*f),.128,GLASS,'drop',.71)
            line((0,.3,.241*f),(0,.681,.241*f),.053,SOUL,'drop',.76)
            # Split silver lettering reflects along the recessed central groove.
            for a,b,z1,z2 in [(.19,-1.06,.069,.054),(-1.26,-2.52,.053,.025)]:
                line((0,a,f*z1),(0,b,f*z2),.018,SOUL,'horn')
            if self.lod<3:
                for i in range(4):
                    y = -.205-.197*i
                    s = 1 if i%2 else -1
                    line((-.064*s,y+.062,.086*f),(.064*s,y-.047,.086*f),.014,SUN,'horn')
            for s in [-1,1]:
                y = -1.18+.055*s*(1 if side>=0 else -1)
                line((.17*s,y,.062*f),(.236*s,y-.15,0),.026,SHARD,'drop')
                if self.lod<3:
                    line((.269*s,y+.14,.057*f),(.292*s,y+.049,.014*f),.017,SOUL,'drop')
                    arc([(.186*s,-.92,.041*f),(.292*s,-1.08,.093*f),(.2*s,-1.33,.082*f),
                         (.161*s,-1.55,.024*f)],.012,SOUL,'drop')


def geometry(lod):
    m = Sword(lod)
    # A small fixed clasp behind the floating weapons.
    for s in [-1,1]:
        m.strand([(0,.12,-.22),(.28*s,.36,-.28),(.57*s,.02,-.24),(.88*s,-.09,-.18)],
                 .068,BLACK,profile='horn')
        m.strand([(0,.16,-.28),(.31*s,.4,-.32),(.53*s,.08,-.27),(.88*s,-.09,-.18)],
                 .027,GOLD,profile='horn')
    for side,driver in zip((-1,0,1),BLADES):
        m.driver = driver
        scale = .915 if side else 1.065
        a = -.254*side
        c,s = np.cos(a),np.sin(a)
        yaw = -.215*side
        transform = scale*np.array([[c*np.cos(yaw),s,-c*np.sin(yaw)],
                                    [-s*np.cos(yaw),c,s*np.sin(yaw)],
                                    [np.sin(yaw),0,np.cos(yaw)]])
        origin = blade_center(side)

        def p(x,y,z=0):
            return np.array([x,y,z])@transform+origin

        m.blade(p,side)
        m.guard(p,side)
    return m.finish()

