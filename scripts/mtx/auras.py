"""Fault Orbit and Cinder Moths. Local meshes and individual material atlases."""
from math import pi, sin, cos
import numpy as np
import player_motion as motion
from vesper import Sweep, unit

# 4-by-4 material regions. The two auras use separate texture sets.
DARK,BRASS,GOLD,RIM,CORE,FIRE,WHITE,SMOKE,FORE,HIND = range(10)


def textures(moths):
    rng = np.random.default_rng(347 if moths else 967)
    alb,nrm,orm = (np.zeros((1024,1024,3),np.uint8) for _ in range(3))
    v,u = np.mgrid[0:256,0:256]/255.
    x = np.clip((u-.05)/.9,0.,1.)
    t = np.clip((v-.05)/.9,0.,1.)
    palette = [(38,29,34),(137,75,37),(228,158,72),(246,213,145)]
    palette += ([(131,31,7),(255,99,14),(255,214,101),(68,27,21)] if moths else
                [(77,40,126),(159,114,245),(204,233,255),(47,38,81)])
    for i,color in enumerate(palette+([(0,0,0)]*2 if moths else [])):
        grain = rng.normal(size=x.shape)
        noise = np.sin(18*x+13*t)*np.cos(8*x-22*t)+.37*np.sin(47*x+7*t)
        if i in (FORE,HIND):
            # Broad flame markings bleed into charcoal, divided by branching veins.
            r = 2*x-1
            w = t+.044*np.sin(14*x)+.021*noise
            edge = np.minimum(t,1-t)*np.maximum(.001,1-r*r)**.55
            veining = 4.7*r+.55*np.sin(6*t+3*r)-.78*t
            veins = np.exp(-np.square(10*np.sin(pi*veining)))
            scales = np.cos(205*t+3*np.sin(51*x))**8
            ash = np.clip(edge*13,0,1)
            ember = (.58+.32*np.sin(5.6*w)+.22*noise+.09*scales)*ash
            ember += .27*np.exp(-((w-.8)*21)**2)+.25*np.exp(-((w-.89)*40)**2)
            eye = np.hypot((r-.1)*.84,(t-(.64 if i==FORE else .48))*3.5)
            ring = np.exp(-((eye-.32)*19)**2)
            ember = np.where(eye<.29,.05,ember)+.78*ring+.85*np.exp(-85*eye**2)
            ember *= 1-.74*veins
            ember += .05*grain + .43*(grain>2.03)
            rgb = np.stack([38+298*ember,13+163*ember**2,14+48*ember**3],2)
            h = .36*veins+.16*scales+.38*ring+.061*grain
            rough,metal = 134,25
        elif i<4:
            # Pitted and chased metal with worn raised edges.
            chased = np.cos(29*x+2*np.sin(12*t)+noise)**12
            pits = .33*(grain>1.7)
            h = .4*chased+.09*grain-pits
            light = .84+.14*noise+.22*chased+.075*grain-pits+.17*t
            rgb = light[:,:,None]*color
            rough,metal = 103,195
        else:
            # Mineral inclusions and bright seams in the broken crystal faces.
            veins = np.cos(12*x+11*t+1.75*noise)**24
            h = .32*veins+.074*grain+.27*noise
            light = .74+.24*noise+.38*t+.47*veins+.08*grain
            rgb = light[:,:,None]*color
            rough,metal = 71,40
        area = np.s_[i//4*256:(i//4+1)*256,i%4*256:(i%4+1)*256]
        alb[area] = np.clip(rgb,0,255)
        dv,du = np.gradient(h)
        nrm[area] = np.clip(np.stack([128-104*du,128-104*dv,253-32*(du*du+dv*dv)],2),0,255)
        orm[area] = np.clip(np.stack([230+18*noise,rough-27*h+7*grain,metal+3*grain],2),0,255)
    return dict(alb=alb,nrm=nrm,orm=orm)


class Aura(Sweep):
    def place(self,first,center,rot,scale=1.):
        for data in self.parts[first:]:
            data[:,:3] = scale*data[:,:3]@rot+center
            for i in (3,6):
                data[:,i:i+3] = data[:,i:i+3]@rot

    def spindle(self,a,b,width,mat,depth=1.,profile='drop',detail=.4):
        a,b = np.asarray(a),np.asarray(b)
        self.strand([a,(2*a+b)/3,(a+2*b)/3,b],width,mat,depth,profile,detail)

    def crystal(self,a,b,width,mat,seed):
        # A chipped prism with a slanted table and asymmetric terminations.
        rng = np.random.default_rng(seed)
        a,b = np.array(a),np.array(b)
        axis = unit(b-a)
        x = unit(np.cross(axis,[0,0,1]))
        y = np.cross(axis,x)
        n = (6,5,5,4,3)[self.lod]
        theta = np.arange(n)*2*pi/n+rng.uniform(-.16,.16,n)
        radius = width*rng.uniform(.64,1.06,n)
        rim = radius[:,None]*(np.cos(theta[:,None])*x+.77*np.sin(theta[:,None])*y)
        base = a+.18*(b-a)+rim
        crown = a+rng.uniform(.46,.73,(n,1))*(b-a)+.77*rim
        # Split the normals at the facet boundaries.
        for j in range(n):
            k = (j+1)%n
            for face in ((a,base[k],base[j]),(base[j],base[k],crown[k]),
                         (base[j],crown[k],crown[j]),(crown[j],crown[k],b)):
                p,q,r = face
                normal = unit(np.cross(q-p,r-p))
                tangent = unit(q-p)
                uv = (np.array([[.09,.09],[.91,.09],[.48,.91]])+[mat%4,mat//4])/4
                start = len(self.drivers)
                self.drivers.extend([self.driver]*3)
                self.parts.append(np.column_stack((face,np.tile([*normal,*tangent,1.],(3,1)),uv)))
                self.faces.append(np.arange(start,start+3)[None,:])

    def wing(self,side,hind):
        # Closed cambered membrane with a scalloped trailing edge. The UVs
        # follow the span and chord on both surfaces of each wing.
        steps = (21,17,13,10,7)[self.lod]
        sides = (16,14,12,8,6)[self.lod]
        t = np.linspace(0,1,steps+1)[:,None]
        angle = np.arange(sides)*2*pi/sides
        q = np.cos(angle)[None,:]
        x = (.021+(.355 if hind else .59)*t)
        if hind:
            spine = -.005-.125*t-.161*t*t
            half = .174*np.sin(pi*t)**.69
        else:
            spine = .018+.088*t+.286*t*t
            half = .207*np.sin(pi*t)**.59*(.63+.87*t)
        tooth = .21*np.sin((6 if hind else 8)*pi*t)**4
        y = spine+(.003+half)*(q+tooth*np.minimum(q,0)**2)
        z = .035*np.sin(pi*t)+.067*t**2-.029*q*q*t+(.008+.011*np.sin(pi*t))*np.sin(angle)
        if hind:
            z -= .035
        pos = np.stack([side*(x+.033*q*np.sin(pi*t)),y,z],2)
        # For the mirrored membrane reverse the ring, keeping both faces outward.
        if side<0:
            pos = pos[:,::-1]
            q = q[:,::-1]
        along = np.gradient(pos,axis=0)
        around = np.roll(pos,-1,axis=1)-np.roll(pos,1,axis=1)
        n = unit(np.cross(around,along))
        tx = unit(np.cross(n,along))
        tx *= np.where(tx[:,:,:1]<0,-side,side)
        uv = np.empty((*pos.shape[:2],2))
        uv[:,:,0] = ((HIND if hind else FORE)%4+.5+.45*q)/4
        uv[:,:,1] = (2.05+.90*t)/4
        self.surface(pos,n,tx,along,uv)


def moths(lod):
    m = Aura(lod)
    for i,body in enumerate(motion.MOTHS):
        first = len(m.parts)
        m.driver = body
        m.spindle((0,-.255,0),(0,.148,0),.061,DARK,detail=.86)
        m.spindle((0,-.047,.012),(0,.17,.012),.078,BRASS,detail=.79)
        m.spindle((0,-.218,.036),(0,.123,.059),.029,WHITE)
        for j in range(4 if lod<3 else 2):
            y = -.19+.045*j
            m.spindle((0,y,0),(0,y+.031,0),.044+.005*j,FIRE)
        for side in (-1,1):
            s = side
            m.spindle((.039*s,.114,.033),(.049*s,.173,.038),.024,WHITE)
            m.strand([(.018*s,.117,0),(.029*s,.233,.035),(.185*s,.27,.074),(.116*s,.351,.081)],
                     .012,GOLD,profile='horn',detail=.72)
            if lod<3:
                for j in range(3):
                    m.strand([(.016*s,.059,-.028),(.076*s,.089,-.083),
                              (.118*s,.094-j*.07,-.075),(.156*s,.044-j*.072,-.131)],
                             .008,BRASS,profile='horn',detail=.46)
            m.driver = body+('_l' if s<0 else '_r')
            m.wing(s,False)
            m.wing(s,True)
            m.strand([(.021*s,.023,0),(.159*s,.235,.015),(.46*s,.421,.042),(.611*s,.391,.057)],
                     .014,GOLD,profile='horn')
            m.strand([(.15*s,-.123,0),(.286*s,-.344,-.033),(.229*s,-.478,.045),(.376*s,-.62,.036)],
                     .036,CORE,.42,'vane',.8)
            m.strand([(.178*s,-.178,.007),(.32*s,-.34,.008),(.224*s,-.47,.056),(.376*s,-.62,.039)],
                     .009,FIRE,profile='horn')
            if lod<3:
                m.strand([(.266*s,-.26,.006),(.398*s,-.391,.003),(.39*s,-.454,.097),(.464*s,-.51,.112)],
                         .011,WHITE,profile='drop',detail=.63)
            m.driver = body
        m.place(first,*motion.moth_frame(i),(1.,.82,.93,.79,.86)[i])
    return m.finish()


def orbit(lod):
    m = Aura(lod)
    wake = []
    for i,driver in enumerate(motion.SHARDS):
        first = len(m.parts)
        m.driver = driver
        # The same three sectors can exchange positions cleanly on a short gait.
        # The local X axis points along travel, Z away from the player.
        def p(a,y=0.,r=2.37):
            return (r*sin(a),y,r*cos(a)-2.37)

        def stream(length,width,mat,phase,spread,delay):
            # A continuous tapered filament. Keep the same skin weights around
            # each cross-section so the tip can flex without flattening out.
            count = (42,33,26,19,14)[lod]
            t = np.linspace(0,1,count+1)
            angle = -.045-length*t
            drift = spread*t**.74
            y = drift*np.sin(7*t+phase)+.045*np.cos(phase)
            radius = 2.37+drift*np.cos(6*t+phase)
            line = np.stack((radius*np.sin(angle),y,radius*np.cos(angle)-2.37),1)
            along = unit(np.gradient(line,axis=0))
            u = unit(np.cross(along,[0,1,0]))
            v = np.cross(along,u)
            size = np.maximum(.0018,width*(1-t)**.9*(1+.16*np.sin(12*t+phase)))
            ring = np.stack((u,v,-u,-v),1)
            pos = line[:,None,:]+size[:,None,None]*ring
            uv = np.empty((*pos.shape[:2],2))
            uv[:,:,0] = (mat%4+np.array([.95,.5,.05,.5]))/4
            uv[:,:,1] = (mat//4+.05+.9*t[:,None])/4
            tx = np.stack((v,u,-v,u),1)
            m.surface(pos,ring,tx,along[:,None,:],uv)
            distance = length*t/motion.TRAIL_ANGLE
            wake.extend(np.repeat(np.clip(distance*delay,0,1),4))

        # Split the brass rail close to the cage, then let the pale and
        # amethyst strands take different paths through the same wake.
        stream(1.76,.034,WHITE,.42,.14,1.)
        stream(1.48,.048,CORE,2.86,.29,.79)
        stream(1.18,.024,GOLD,4.07,.18,1.17)
        stream(1.61,.019,FIRE,5.3,.34,1.21)
        if lod<3:
            stream(.81,.017,RIM,1.32,.33,.86)
            stream(1.35,.014,WHITE,3.63,.36,1.27)
        m.strand([p(.04),p(.13,-.08),p(.23,-.13),p(.31,-.15)],.044,BRASS,profile='horn')
        # A suspended, split geode, broken at an oblique fault.
        for side in (-1,1):
            s = side
            m.crystal((-.025,.017*s,0),(.045*s,.735*s,0),.214,SMOKE,64+s)
            m.crystal((-.04,.068*s,.12),(.044*s,.663*s,.026),.141,CORE,19+s)
            for f in (-1,1):
                m.crystal((.01,.064*s,f*.168),(.047*s,.57*s,f*.078),.079,FIRE,51+s*f)
                m.spindle((-.013,.065*s,f*.209),(.031*s,.454*s,f*.149),.028,WHITE,.64)
            m.strand([(-.22,.11*s,.067),(-.047,.13*s,.264),(.034,-.057*s,.217),(.192,.021*s,.046)],
                     .024,WHITE,profile='drop',detail=.64)
            for f in (-1,1):
                # Split gothic cage, open around the crystal's equator.
                m.strand([(.34*f,.011*s,0),(.27*f,.42*s,.013),(.07*f,.42*s,.12),(.04*s,.856*s,0)],
                         .055,BRASS,profile='horn')
                m.strand([(.347*f,.01*s,.047),(.27*f,.42*s,.063),(.07*f,.42*s,.145),(.04*s,.856*s,0)],
                         .023,RIM,profile='horn')
                m.strand([(.085*f,.53*s,0),(.27*f,.43*s,-.093),(.37*f,.413*s,-.02),(.46*f,.22*s,0)],
                         .027,GOLD,profile='horn',detail=.71)
                if lod<3:
                    m.strand([(.264*f,.102*s,.03),(.46*f,.23*s,.083),(.23*f,.37*s,.103),(.193*f,.22*s,.1)],
                             .014,GOLD,profile='horn',detail=.77)
            if lod<3:
                m.crystal((.119*s,.164*s,.052),(.265*s,.529*s,-.082),.078,FIRE,83+s)
                m.crystal((-.134*s,.156*s,.039),(-.25*s,.433*s,-.142),.082,CORE,93+s)
                m.strand([(.211*s,.228*s,.03),(.145*s,.164*s,.171),(-.057*s,.33*s,.193),
                          (-.143*s,.377*s,.073)],.013,WHITE,profile='drop',detail=.68)
        m.crystal((-.037,-.15,0),(.033,.127,0),.11,WHITE,167)
        wake.extend([0.]*(len(m.drivers)-len(wake)))
        # A trail of chipped stone breaking into smaller, luminous splinters.
        rng = np.random.default_rng(318)
        for j in range((24,18,12,8,6)[lod]):
            a = -.235-1.41*((j*.61803)%1)+rng.uniform(-.053,.053)
            y = rng.uniform(-.265,.264)+.065
            r = 2.39+rng.uniform(-.165,.162)
            size = rng.uniform(.043,.126)*(1-.023*j)
            mat = (CORE,BRASS,SMOKE,FIRE,WHITE)[j%5]
            skew = rng.uniform(-1.5,1.5)
            m.crystal(p(a+size*.86,y+size*skew,r),p(a-size*.94,y-size*skew,r-.019),size*.67,mat,j)
            if lod<2:
                m.spindle(p(a+.014,y+size,r+.053),p(a-.043,y-size,r+.049),size*.19,RIM if j%3 else WHITE)
            # A chip follows a single sample, staying solid while it drifts.
            lag = np.clip(-a/motion.TRAIL_ANGLE*(.72+.56*((j*.38197)%1)),0,1)
            wake.extend([lag]*(len(m.drivers)-len(wake)))
        center,frame = motion.shard_frame(i)
        m.place(first,center,motion.rotation(1,pi/2)@frame)
    return dict(m.finish(),wake=np.asarray(wake))
