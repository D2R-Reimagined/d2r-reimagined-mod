"""Vesper Wings. Swept, closed vanes and wirework with a dedicated material atlas."""
from math import pi, sin, cos
import numpy as np

# Each swatch runs from quill to tip. RGB, roughness, metallic.
IRON, BRASS, GILT, SILVER, INDIGO, IRIS, MIST, ICE, SMOKE, VEIL, PEARL, WICK = range(12)
PALETTE = [
    ((30,25,34), (73,68,73), 133,195), ((47,32,32), (157,119,76), 111,205),
    ((104,68,44), (230,190,118), 80,215), ((66,58,72), (224,211,192), 85,208),
    ((27,19,44), (114,103,167), 95,57), ((43,25,65), (193,171,234), 78,37),
    ((60,45,87), (187,218,232), 82,31), ((86,66,120), (237,246,252), 70,23),
    ((24,21,36), (85,70,125), 133,82), ((60,39,89), (149,128,174), 97,58),
    ((131,109,165), (250,237,226), 65,48), ((162,159,218), (231,255,255), 60,12),
]


def textures():
    # Normal and roughness follow the same engraved veins as the albedo.
    rng = np.random.default_rng(732)
    shape = (1024,1024,3)
    alb,nrm,orm = (np.zeros(shape,dtype=np.uint8) for i in range(3))
    y,x = np.mgrid[0:256,0:256]
    t = np.clip((y/255-.045)/.91,0,1)
    w = np.minimum(1,abs((x/255-.5)*2.21))
    for i,(base,tip,rough,metal) in enumerate(PALETTE):
        grain = rng.normal(size=t.shape)
        clouds = np.sin(13*t+4*w)*np.sin(17*w-21*t+i)+.53*np.sin(8*w+27*t+i)
        if i<4:
            etched = np.sin(38*w+2*clouds+5*np.sin(21*t))**12
            dents = (grain>1.7)*.23
            height = .7*etched - dents + .15*grain
            light = .85 + .14*clouds + .22*etched - dents + .09*grain
        else:
            flow = 47*t-7*w**1.5+1.15*clouds + i
            barbs = np.maximum(0,np.sin(flow))**8
            threads = np.cos(59*w+2.8*clouds+i)**14
            spine = np.exp(-w*w*380)
            edge = np.exp(-((w-.95)*21)**2)
            height = .32*barbs + .5*threads + spine + edge + .055*grain
            light = .75+.15*clouds+.13*barbs+.24*threads+.51*spine+.36*edge+.04*grain
        color = np.array(base)+(np.array(tip)-base)*(.15+.85*t[:,:,None]**.84)
        area = np.s_[i//4*256:(i//4+1)*256,i%4*256:(i%4+1)*256]
        alb[area] = np.clip(color*light[:,:,None],0,255)
        dv,du = np.gradient(height)
        nrm[area] = np.clip(np.stack([128-99*du,128-92*dv,252-24*(du*du+dv*dv)],2),0,255)
        orm[area] = np.clip(np.stack([216+27*t,rough-29*height+6*grain,metal+3*grain],2),0,255)
    return dict(alb=alb,nrm=nrm,orm=orm)


def unit(x):
    return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-10)


def curve(points,t):
    a,b,c,d = points
    u = 1-t
    return u**3*a+3*u*u*t*b+3*u*t*t*c+t**3*d


class Sweep:
    def __init__(self,lod):
        self.lod = lod
        self.driver = None
        self.drivers = []
        self.parts = []
        self.faces = []

    def strand(self,points,width,material,depth=1.,profile='wire',detail=1.,twist=0.):
        """Ellipse swept along a cubic spine. Thin tips, smooth normals, continuous UVs."""
        blade = profile=='vane'
        count = max(3,round(detail*((15,12,9,6,5) if blade else (11,8,6,5,4))[self.lod]))
        sides = (8,8,6,6,4)[self.lod] if blade else (4,4,4,4,4)[self.lod]
        t = np.linspace(0,1,count+1)[:,None]
        center = curve(np.array(points),t)
        tangent = unit(np.gradient(center,axis=0))
        x = unit(np.cross(tangent,[0,0,1]))
        y = np.cross(tangent,x)
        a = twist*(t-.2)
        u,v = np.cos(a)*x+np.sin(a)*y,np.cos(a)*y-np.sin(a)*x
        if blade:
            size = (np.sin(pi*t)**.64*(1.58-1.24*t)) * (1+.058*np.sin(18*t+material))
            if self.lod<3:
                size *= 1-.18*np.exp(-((t-.71)*26)**2)
        elif profile=='horn':
            size = (1-t)**.87
        elif profile=='drop':
            size = np.sin(pi*t)**.73
        else:
            size = .77+.23*np.sin(pi*t)
        radius = np.maximum(.002,width*size)
        angle = np.arange(sides)*2*pi/sides
        ca,sa = np.cos(angle)[None,:,None],np.sin(angle)[None,:,None]
        ring = u[:,None,:]*ca + depth*v[:,None,:]*sa
        pos = center[:,None,:] + radius[:,None,:]*ring
        n = unit(np.cross(np.roll(pos,-1,axis=1)-np.roll(pos,1,axis=1),np.gradient(pos,axis=0)))
        tx = unit(u[:,None,:]-(u[:,None,:]*n).sum(2,keepdims=True)*n)
        pole = np.abs(ca)>.999
        tx = np.where(pole,v[:,None,:],tx)
        tx = unit(tx-(tx*n).sum(2,keepdims=True)*n)
        uv = np.empty((*pos.shape[:2],2))
        uv[:,:,0] = (material%4+.5+.448*ca[:,:,0])/4
        uv[:,:,1] = (material//4+.05+.9*t)/4
        self.surface(pos,n,tx,tangent[:,None,:],uv)

    def surface(self,pos,n,tx,along,uv):
        sides = pos.shape[1]
        hand = np.where((np.cross(n,tx)*along).sum(2,keepdims=True)<0,-1,1)
        start = len(self.drivers)
        index = np.arange(pos.shape[0]*sides).reshape(-1,sides)+start
        self.drivers.extend([self.driver]*index.size)
        self.parts.append(np.concatenate((pos,n,tx,hand,uv),2).reshape(-1,12))
        i,j = index[:-1],np.roll(index[:-1],-1,axis=1)
        self.faces.extend([np.stack([i,j,i+sides],2).reshape(-1,3),
                           np.stack([j,j+sides,i+sides],2).reshape(-1,3)])
        for end in [index[0,::-1],index[-1]]:
            self.faces.append(np.column_stack((np.full(sides-2,end[0]),end[1:-1],end[2:])))

    def finish(self):
        data = np.vstack(self.parts)
        return dict(pos=data[:,:3],nrm=data[:,3:6],tan=data[:,6:10],uv=data[:,10:12],
                    faces=np.vstack(self.faces),drivers=self.drivers)


def geometry(lod,wings):
    m = Sweep(lod)
    for side,driver in zip((-1,1),wings):
        m.driver = driver

        def p(x,y,z=0):
            return np.array([side*x,y,z-.165*x-.045*x*x+.12*y])

        def arc(coords,w,mat,**options):
            m.strand([p(*q) for q in coords],w,mat,**options)

        # A heavy arch swept over the primary vanes. Both faces get a raised metal rim.
        crest = [(.05,-.34),(.73,.16),(.79,1.52),(1.84,1.48)]
        crown = [(1.84,1.48),(3.04,1.44),(4.28,.35),(5.26,-1.82)]
        for spine in [crest,crown]:
            taper = 'horn' if spine is crown else 'wire'
            arc(spine,.125,IRON,depth=.94,profile=taper)
            for z in [-.09,.09]:
                arc([(x,y+.02,z) for x,y in spine],.033,BRASS,profile=taper)
                if lod<3:
                    arc([(x,y+.072,z*.79) for x,y in spine],.014,GILT,profile=taper)
        arc([(1.33,1.36),(1.64,1.5),(2.0,1.74),(2.66,1.74)],.091,BRASS,profile='horn')
        arc([(.1,-.53),(.32,.13),(.68,.66),(.69,1.15)],.108,BRASS,profile='horn')
        arc([(.05,-.24,.46),(.28,-.08,.19),(.37,.2),(.61,.44)],.167,IRON,profile='horn')

        # Long, torn pinions overlap at the shoulder and open to air at their ends.
        # (root, tip, half width, material)
        primaries = [
            ((.48,.17),(.58,-1.38),.12,SMOKE),
            ((.71,.52),(.81,-1.99),.18,IRIS),
            ((.9,.78),(1.12,-2.17),.205,INDIGO),
            ((1.11,1.06),(1.48,-2.61),.195,MIST),
            ((1.41,1.2),(1.83,-2.71),.218,IRIS),
            ((1.7,1.29),(2.29,-3.17),.225,INDIGO),
            ((2.02,1.31),(2.89,-3.38),.222,MIST),
            ((2.36,1.19),(3.33,-2.84),.213,IRIS),
            ((2.65,1.09),(3.94,-3.12),.183,INDIGO),
            ((2.98,.91),(4.41,-2.53),.172,MIST),
            ((3.36,.68),(4.86,-2.49),.154,IRIS),
            ((3.72,.36),(5.05,-1.89),.127,INDIGO),
            ((4.06,.0),(5.31,-1.46),.113,MIST)]
        for i,((x,y),(a,b),w,mat) in enumerate(primaries):
            z = -.096*sin(i*1.6)
            points = np.array([p(x,y,z),p(x+.95,y-.32,z-.36),
                               p(a-.75-.16*cos(i),b+.63,z+.29),p(a,b,z-.09)])
            m.strand(points,w,mat,.235,'vane',1.18,side*(.9+.4*sin(i)))
            if lod<2:
                quill = points + np.array([[0,0,0],[.04,0,-.092],[-.02,0,-.095],[0,0,0]])
                m.strand(quill,.021,PEARL if i%3 else SILVER,.88,'horn',.95)
            if lod<3:
                for k in ((1,2) if lod==0 else (1,)):
                    strand = points.copy()
                    strand[1:,0] += side*np.array([.14,.053,.092 if i<11 else -.075])*k
                    strand[2:,1] += [.43*k,.32*k]
                    strand[1:,2] -= .126*k
                    m.strand(strand,.023 if k==1 else .013,PEARL if k==1 else ICE,.78,'drop',.95)
            # Broken curls and tapering silver vapor at the tips.
            if i%2 and lod<3:
                arc([(a-.16,b+.5,z),(a+.02,b+.16,z-.18),(a-.15,b+.12,z-.33),
                     (a+.17,b-.18,z-.47)],.022,WICK,profile='horn',detail=.56)
        # Layered shorter feathers and a pierced fan of pointed windows above them.
        for face in (-1,1):
            if lod>=2 and face==1:
                continue
            for i in range(10):
                x = .67+i*.324
                h = 1.343-.247*(x-1.93)**2-max(0,1.32-x)*.67
                z = face*.21
                length = .62+.95*sin(i*.32)+.17*cos(i*2.5)
                a = x+.46+.29*sin(.24*i)
                b = h-length
                arc([(x,h,z),(x+.55,h-.02,z*1.86),(a-.39,b+.17,z*1.46),(a,b,z)],
                    .174,(INDIGO,VEIL,IRIS,SMOKE)[i%4],depth=.36,profile='vane',
                    twist=.48*side*face,detail=.81)
                if lod<2:
                    arc([(x,h,z),(x+.48,h-.19,z*1.81),(a-.27,b+.13,z*1.78),(a,b,z)],
                        .028,SILVER,profile='horn',detail=.77)
            for i in range(5):
                x = .69+.566*i
                y = 1.398-.262*(x-1.98)**2-max(0,1.34-x)*.63
                w = .25+.096*sin(i*.74)
                h = .47+.65*sin(i*.734)
                z = face*.414
                for direction in (-1,1):
                    pts = [(x,y,z*.5),(x+.24+direction*w,y-.29*h,z*1.16),
                           (x+.12+direction*w*.68,y-.57*h,z*1.21),(x+.58,y-h,z)]
                    arc(pts,.041,BRASS,detail=.53)
                    if lod==0:
                        arc([(a+direction*.025,b,c+face*.023) for a,b,c in pts],
                            .011,GILT,detail=.5)
                if i%2==0:
                    arc([(x+.11,y-.19*h,z),(x+.21,y-.34*h,z),(x+.13,y-.52*h,z),
                         (x+.32,y-.72*h,z)],.06,WICK,depth=.86,profile='drop',detail=.55)
                if lod<2:
                    arc([(x+.06,y-.28*h,z),(x+.16,y-.55*h,z*1.41),(x+.24,y-.54*h,z*1.4),
                         (x+.42,y-.38*h,z)],.026,GILT,detail=.55)
        # Whorls run out past the outer quills, leaving a thin, luminous edge.
        for i in range(4 if lod<2 else 2):
            h = 1.18-.16*i
            arc([(1.18+i*.55,h,-.13),(2.53+.59*i,1.9-.16*i,-.65),
                 (2.21+i*.69,-2.02+.31*i,-.78),(3.3+.56*i,-2.71+i*.29,-.81)],
                .042-.005*i,ICE if i%2 else PEARL,depth=.66,profile='drop',detail=1.25)
        for i in range(4):
            arc([(1.29+.53*i,(1.29,1.46,1.377,1.134)[i],.03),(1.84+.64*i,1.56,-.05),
                 (1.78+.71*i,1.66-.22*i,-.11),(2.21+.67*i,1.75-.29*i,-.23)],
                 .058,BRASS if i!=2 else SILVER,profile='horn',detail=.72)
        # Fine swept wisps continue the arch beyond the mantle.
        for i in range(5 if lod<2 else 2):
            x = 2.1+.33*i
            h = 1.44-.21*(x-1.8)**2
            arc([(x,h),(x+.63,h+.26,-.24),(4.74+.08*i,-.01-.33*i,-.25),
                 (5.26-.08*i,-1.52-.33*i,-.2)],.036-.004*i,
                (SILVER,VEIL,ICE,INDIGO,MIST)[i],profile='horn')
        # Scalloped band of small pierced silver curls bridging the stepped arch.
        if lod<3:
            for i in range(8):
                x = .73+.335*i
                h = 1.41-.268*(x-1.88)**2-max(0,1.28-x)*.7
                arc([(x,h,-.09),(x+.31,h+.23,-.25),(x+.47,h-.18,-.27),
                     (x+.22,h-.12,-.24)],.029,SILVER,detail=.65,profile='horn')
        # A suspended pointed reliquary at the root of each arch.
        arc([(0,.36,-.16),(.36,.12,-.27),(.24,-.46,-.34),
                 (0,-.8,-.28)],.04,BRASS,detail=.6)
        arc([(.11,-.01,-.21),(.45,-.58,-.45),(.78,-.54,-.45),(1.01,-.07,-.45)],
            .034,GILT,detail=.7)
    m.driver = None
    m.strand([(0,.29,-.24),(0,.06,-.31),(0,-.26,-.34),(0,-.64,-.31)],
             .146,MIST,.92,'drop',.8)
    return m.finish()

