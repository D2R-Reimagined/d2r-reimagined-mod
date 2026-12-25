"""Fractured ground materials. Each pair has a diffuse impression and an emissive inlay."""
from math import cos, sin, pi
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from build_harrowing_mtx_assets import lerp_stops


def image(a):
    return Image.fromarray(np.uint8(np.clip(a*255+.5,0,255)))


def mask(im):
    return np.asarray(im,dtype=float)/255.


def blur(a,r):
    return mask(image(a).filter(ImageFilter.GaussianBlur(r)))


def grain(rng,n,size=512):
    return mask(image(rng.random((n,n))).resize((size,size),Image.Resampling.BICUBIC))-.5


def molten():
    """A segmented, hobnailed sabaton with a sheared instep and cooled basalt crust."""
    rng = np.random.default_rng(2154)
    y,x = np.mgrid[:512,:512]
    x = x-256.
    field = 9*grain(rng,11)+3*grain(rng,56)+1.8*grain(rng,137)
    dx = x+field-14*np.cos((y-130)/52)
    dy = y+field
    toe = (np.abs(dx/113)**2.26 + np.abs((dy-182)/139)**2.34)**.45
    heel = (np.abs((dx-5)/83)**3 + np.abs((dy-393)/69)**3)**.333
    shoe = np.minimum(toe,heel)
    sole = np.clip((1-shoe)*58,0,1)
    edge = np.exp(-((shoe-.943)*34)**2)
    # Each chevron is a separate hot impression. Dark slag islands split the plates.
    bands = (dy+.38*abs(dx)+.002*dx*dx+7)%41
    channel = (np.abs(bands-20)<4.3)&(dy>86)&(dy<300)
    fastener = np.minimum.reduce([np.hypot(dx-X,dy-Y) for X,Y in
                                  [(-45,366),(48,366),(-43,423),(50,423),(0,79)]])
    seam = np.exp(-((fastener-11)/3)**2)
    detail = np.maximum.reduce([edge,seam,np.exp(-((abs(dx)-10)/3.6)**2)*(dy<263)])
    cut = np.maximum(channel,(fastener<9))
    coal = np.clip(.435+.64*grain(rng,13)+.28*grain(rng,71)+.44*grain(rng,203),0,1)
    # Hairline fissures inside the print and longer, branching cracks in the ground.
    cracks = Image.new('L',(512,512))
    pen = ImageDraw.Draw(cracks)
    def split(x,y,direction,count,width):
        for k in range(count):
            length = rng.uniform(6,16)
            a = direction+rng.normal(0,.52)
            u,v = x+length*cos(a),y+length*sin(a)
            if min(u,v,511-u,511-v)<16:
                break
            pen.line((x,y,u,v),fill=255,width=max(1,round(width*(1-.82*k/count))))
            if width>3 and k in (4,8,12):
                split(u,v,a+rng.choice([-1,1])*1.1,5,2)
            x,y = u,v
    for i in range(19):
        split(256+rng.uniform(-48,48),rng.uniform(84,424),pi*(i%2)+rng.normal(0,.5),
              rng.integers(11,21),rng.uniform(3,7))
    for i in range(190):
        u,v = rng.uniform(30,482,2)
        r = rng.uniform(.6,2.6)
        pen.ellipse((u-r,v-r,u+r,v+r),fill=int(rng.integers(86,248)))
    veins = mask(cracks)*np.clip(.82+.43*grain(rng,31)+.16*field, .33,1.)
    molten = np.maximum((.17+.65*coal+.43*detail)*(1-.86*cut)*sole,veins)
    halo = blur(molten,7)
    hot = np.clip(molten+.31*halo+.12*grain(rng,147),0,1)
    rgb = lerp_stops(hot,[(0,(.066,.019,.02)),(.35,(.25,.032,.009)),(.6,(.92,.126,.007)),
                          (.82,(1,.439,.015)),(.967,(1,.80,.17)),(1,(1,.966,.61))])
    base = image(np.dstack((rgb,np.maximum.reduce((sole*.95,veins,halo*.93)))))
    inlay = np.maximum.reduce((veins,.8*detail*sole,(molten**3)*.75))
    glow = image(np.dstack((rgb**.63,np.maximum(inlay,.88*blur(inlay,4)))))
    relief = sole*(.42+.35*coal-.21*cut+.2*detail)-.29*veins
    return base,glow,relief


def starlight(rng, size, count, flares=()):
    """Two depths of unresolved stars, punctuated by a few diffraction spikes."""
    sky = np.zeros((size,size))
    for i in range(count):
        x,y = rng.uniform(0,size,2)
        sky[int(y),int(x)] += rng.uniform(.18,1.0)
    stars = .78*sky+3*blur(sky,1.05)
    for x,y,r in flares:
        v,u = np.mgrid[:size,:size]
        u,v = (u-x)/r,(v-y)/r
        d = np.hypot(u,v)
        stars += 2.4*np.exp(-d*d)+.53*np.exp(-d*.39)
        u,v = .977*u+.212*v,.977*v-.212*u
        stars += 1.12*np.exp(-np.abs(u*v)*.85-d*.156)
    return stars


def celestial(right):
    """A torn aperture into a dust lane. Only the lip catches ground lighting."""
    rng = np.random.default_rng(7301+right)
    y,x = np.mgrid[:512,:512]-256.
    phase = pi if right else 0
    def turbulence():
        return sum(w*grain(rng,n) for n,w in
                   [(7,1.),(14,.56),(30,.35),(57,.22),(122,.14),(244,.082),(512,.048)])
    cloud,fold,veil = turbulence(),turbulence(),turbulence()
    # Pull the silhouette lengthwise, with ragged, partly detached strands.
    center = x+26*np.sin(y/76+phase)+11*np.sin(y/32+phase)
    width = 144+24*np.cos(.032*y+phase)
    radius = np.hypot((center+31*fold)/width,y/214)
    lip = radius+.21*cloud+.056*veil
    aperture = np.clip((1-lip)*13+.46,0,1)
    bounds = np.clip((246-np.maximum(abs(x),abs(y)))/28,0,1)
    seam = np.exp(-((lip-.99)*55)**2)*np.clip(.5+1.45*fold,0,1)
    arc = np.exp(-((radius-1.098+.08*veil)*72)**2)*np.clip(.25+1.7*cloud,0,1)
    haze = np.exp(-((lip-.98)*8)**2)*np.clip(.42+fold,0,1)

    # A curved ridge of hot gas recedes behind a darker dust lane.
    lane = x*.78+y*.51+50*np.sin(y/88+phase)+78*veil+27*cloud
    dust = np.clip(.63+.68*fold-.24*cloud,0,1)**1.85
    gas = (.65*np.exp(-(lane/87)**2)+.94*np.exp(-abs(lane-3)/14))*dust
    gas += .4*np.exp(-abs(lane+36+14*fold)/13)*np.clip(.55+cloud,0,1)
    gas = gas/(1+.44*gas)
    gas *= 1-.83*np.exp(-abs(lane+14+16*cloud)/8)
    tint = np.clip(.54+(y/194+.19)*cos(phase)+cloud*.68,0,1)
    color = lerp_stops(tint,[(0,(.98,.21,.69)),(.31,(.55,.27,1.)),
                             (.58,(.19,.39,1.)),(1,(.18,.94,1.))])
    sky = [.009,.008,.056]+color*(gas+.17*np.maximum(.48+cloud,0)**2)[:,:,None]
    sky += np.maximum(gas-.52,0)[:,:,None]*[1.18,1.06,.79]
    flares = ([(215,265,4.4),(330,190,2.7),(318,358,1.85),(247,113,1.45)] if right else
              [(305,214,4.3),(208,157,2.35),(237,383,2.6),(173,289,1.7)])
    stars = starlight(rng,512,1850,flares)
    stars *= .48+.71*np.exp(-(lane/72)**2)+.36*cloud
    rim = (seam+.72*arc+.39*haze)
    glow = rim[:,:,None]*[.36,.68,1.]+stars[:,:,None]*[1.,.89,.76]
    glow += (.25*gas)[:,:,None]*color
    sky += glow
    alpha = np.maximum(aperture,np.clip(rim*1.46+stars*.54,0,1)*np.clip((1.38-radius)*5,0,1))*bounds
    base = image(np.dstack((sky,alpha)))
    emissive = image(np.dstack((glow,alpha*np.clip(1.68*glow.max(axis=2),0,1))))
    return base,emissive,np.clip(haze+.27*seam,0,1)


def maps(cosmic,right=False):
    """The decal shader reads tangent-space X from alpha and Y from green."""
    base,glow,relief = celestial(right) if cosmic else molten()
    ones = np.ones_like(relief)
    dy,dx = np.gradient(blur(relief,1.6))
    normal = image(np.stack((ones,.5-1.8*dy,0*ones,.5-1.8*dx),2))
    gloss = np.clip(relief,0,1)
    roughness = .76-.55*gloss if cosmic else .54-.36*gloss
    orm = image(np.stack((ones,roughness,0*ones,.15+.8*gloss),2))
    small = (256,256)
    return dict(base=base,core=glow.resize(small,Image.Resampling.LANCZOS),
                normal=normal,orm=orm.resize(small,Image.Resampling.LANCZOS))


def mono(a):
    return image(a).convert('RGBA')


def astral_wake(rng,u,v,haze):
    """Tiled dust for scrolling particle UVs, with a separate expanding shock front."""
    # An integer number of cycles keeps the animated field continuous across repeats.
    mist = np.zeros_like(u)
    for octave in range(6):
        n = 2**octave
        for _ in range(6):
            a,b = rng.integers(-n,n+1,2)
            mist += .088*np.sin(2*pi*(a*u+b*v)+rng.uniform(0,2*pi))/n**.52
    dust = np.clip(.5+mist,0,1)
    specks = starlight(rng,256,440)
    stars = np.clip(.18*dust+specks*(.72+1.25*dust),0,1)

    # A broken spiral sweeps out and disintegrates into points of light.
    x,y = u-.5,v-.5
    r = np.hypot(x,y)
    angle = np.arctan2(y,x)
    sweep = (2*angle+16*r+.84*mist+.26*haze)%(2*pi)
    wake = np.exp(-((sweep-pi)*3.3)**2)*np.clip(.53+mist+haze,0,1)
    wake += .44*np.exp(-((sweep-2.49)*6.8)**2)+1.25*specks
    wake *= np.clip((.475-r)*14,0,1)*np.clip((r-.16)*8,0,1)
    glint = np.exp(-r*14)+.96*np.exp(-abs(x*y)*390-r*9)
    trail = np.exp(-((x+.09*np.sin(6*v)+.019*haze)*21)**2)
    trail *= np.sin(pi*v)**2*(.38+.77*dust)
    return dict(nebula=mono(dust),starfield=mono(stars),ripple=mono(wake),
                drop=mono(glint),streak=mono(trail))


def animation(cosmic):
    """Native particle lookups. Alpha cursor crosses the dissolve map vertically."""
    rng = np.random.default_rng(681 if cosmic else 429)
    v,u = np.mgrid[0:128,0:128]/127
    life = v**(1.64 if cosmic else .78)
    alpha = np.clip((u-life)*(1.22 if cosmic else 1.48),0,1)
    if cosmic:
        alpha *= .96+.04*np.cos(v*4*pi)
    out = {'fade':image(np.repeat(alpha[:,:,None],4,axis=2))}
    palette = ([(0,(.009,.005,.043)),(.24,(.112,.041,.27)),(.44,(.52,.13,.59)),
                (.62,(.26,.27,.88)),(.78,(.12,.71,.94)),(.94,(.76,.93,1.)),(1,(1.,.92,.79))] if cosmic else
               [(0,(.023,.003,.001)),(.25,(.32,.012,.001)),(.48,(.94,.066,.003)),
                (.72,(1.,.32,.008)),(.91,(1.,.74,.147)),(1,(1.,.963,.64))])
    out['ramp'] = image(lerp_stops(np.tile(np.linspace(0,1,512),(16,1)),palette)).convert('RGBA')
    # Each ray is a separate frame of the original two-by-two beam atlas.
    rays = np.zeros((512,512))
    v,u = np.mgrid[:256,:256]/255
    for i in range(4):
        stem = u-.5+.13*(v-.5)*(-1)**i
        envelope = np.maximum(0,np.sin(pi*v))**1.6
        if cosmic:
            ray = np.zeros_like(stem)
            for _ in range(6):
                a,b = rng.uniform(.14,.86),rng.uniform(.25,.75)
                dx,dy = u-a+.19*(v-b),v-b
                ray += np.exp(-(dx/.012)**2-(dy/.022)**2)
                ray += .52*np.exp(-(dx/.006)**2-((dy-.072)/.124)**2)
                ray += .47*np.exp(-(dx/.052)**2-(dy/.006)**2)
        else:
            ray = np.zeros_like(stem)
            for _ in range(11):
                tail = rng.uniform(.028,.185)
                a,b = rng.uniform(.26,.74),rng.uniform(.19,.81)
                ray += np.exp(-((u-a+.32*(v-b))/rng.uniform(.008,.024))**2-((v-b)/tail)**2)
        rays[i//2*256:(i//2+1)*256,i%2*256:(i%2+1)*256] = envelope*ray
    out['rays'] = mono(rays)
    haze = grain(rng,47,256)
    if cosmic:
        out.update(astral_wake(rng,u,v,haze))
    else:
        streak = (u-.5+.045*np.sin(10*v+haze*2))*6.2
        out['streak'] = mono(np.exp(-streak**2)*np.sin(pi*v)**1.4*(.83+.67*haze))
        ash = [(0,(.023,.012,.016)),(.55,(.24,.112,.062)),(.89,(.52,.214,.075)),(1,(.92,.43,.06))]
        out['ash'] = image(lerp_stops(np.tile(np.linspace(0,1,256),(16,1)),ash)).convert('RGBA')
    return out
