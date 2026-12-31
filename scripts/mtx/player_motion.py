"""Extend the supplied HD player rig and clip bank only in the Fractured player variants.

The existing pose, events and weapon timeline stay intact. Each new track is
parent-local. Geometry and the choreography below are in Y-up bind space.
"""
import struct
import sys

import numpy as np
from build_harrowing_mtx_assets import WORKSPACE, VANILLA, MOD_DATA
sys.path.insert(0, str(WORKSPACE/'d2rr-models'))
from d2rr.granny import GrannyFile, check_written
from tools.cairnback.motion import Writer

PLAYER = 'hd/character/player'
WINGS = ('zz_mtx_wing_l','zz_mtx_wing_r')
WING_LIFT = .36
BLADES = ('zz_mtx_oath_l','zz_mtx_oath_c','zz_mtx_oath_r')
# The Druid has 248 base joints. Its two remaining aura tracks carry the
# formation and flex the tips through graded skin weights.
SHARDS = tuple('zz_mtx_orbit_'+str(i) for i in range(3))
TRAIL_STEPS = 4
TRAIL_ANGLE = 1.8
ORBIT = tuple(n+suffix for n in SHARDS
              for suffix in ('',*(f'_trail_{k+1}' for k in range(TRAIL_STEPS))))
MOTHS = tuple('zz_mtx_moth_'+str(i) for i in range(5))
FLIGHT = tuple(n+s for n in MOTHS for s in ('','_l','_r'))
DRIFT, FLUTTER = 'zz_mtx_drift','zz_mtx_flutter'


def shards(cls):
    return (DRIFT,) if cls=='druid' else SHARDS


def orbit_joints(cls):
    return (DRIFT,FLUTTER) if cls=='druid' else ORBIT


def swarm(cls):
    return (DRIFT,FLUTTER) if cls=='druid' else FLIGHT


def joints(cls):
    return sorted(set((*WINGS,*BLADES,*orbit_joints(cls),*swarm(cls))))


def parent(name,chest):
    if name in FLIGHT and name not in MOTHS:
        return name[:-2]
    return chest if name in WINGS+BLADES else 'root'


def quaternion(rot):
    """Row-vector rotation to xyzw using the dominant diagonal, stable through 180 degrees."""
    r = np.asarray(rot)
    tr = np.trace(r,axis1=-2,axis2=-1)
    q = np.empty((*r.shape[:-2],4,4))
    q[...,:3,:3] = r + r.swapaxes(-2,-1) + (1-tr)[...,None,None]*np.eye(3)
    q[...,3,3] = 1+tr
    q[...,3,:3] = q[...,:3,3] = np.stack(
        (r[...,1,2]-r[...,2,1],r[...,2,0]-r[...,0,2],r[...,0,1]-r[...,1,0]),axis=-1)
    flat = q.reshape(-1,4,4)
    result = flat[np.arange(len(flat)),np.argmax(flat.diagonal(axis1=1,axis2=2),axis=1)]
    result /= np.linalg.norm(result,axis=1,keepdims=True)
    return result.reshape((*r.shape[:-2],4))


def rotation(axis,angle):
    c,s = np.cos(angle),np.sin(angle)
    r = np.broadcast_to(np.eye(3),(*np.shape(angle),3,3)).copy()
    i,j = (axis+1)%3,(axis+2)%3
    r[...,i,i] = r[...,j,j] = c
    r[...,i,j],r[...,j,i] = s,-s
    return r


def transform(local):
    scale = np.linalg.norm(local[:3,:3],axis=1)
    rot = local[:3,:3]/scale[:,None]
    if not np.allclose(rot@rot.T,np.eye(3),atol=.0001):
        raise ValueError('Unsupported shear in bind pose')
    return struct.pack('<I16f',7,*local[3,:3],*quaternion(rot),*np.diag(scale).flat)


def blade_center(side):
    return np.array([1.65*side, -.18 if side else .18, -.54 if side else -.94])


def blade_motion(side,t,seconds,walking,attack):
    """Suspended around the guard. Every clip starts and ends at the same pose."""
    # Stagger the catches on the upstroke. Short strides only rock the blades
    # slightly, with the heaviest blade following the two flanking ones.
    wave = 2*np.pi*t*max(1,round(seconds/2.65))
    travel = np.clip(seconds/1.84,0,1)**1.55
    if walking:
        travel *= .52
    elif not attack:
        travel = max(travel,.44*min(1.,seconds/.8))
    lag = (-1.98,.25,2.27)[side+1]
    phase = wave + lag - (.28+.05*side)*(np.sin(wave+lag)-np.sin(lag))
    rise = travel*(np.sin(phase)-np.sin(lag)) + .84*np.sin(lag)
    drift = travel*(np.cos(phase)-np.cos(lag))
    trail = travel*(np.sin(phase-.77)-np.sin(lag-.77))
    # On a cast or strike, fan out, hang briefly, then settle in sequence.
    spread = 0.
    if attack:
        delayed = t + (.072*side-.045*(side==0))*np.sin(np.pi*t)
        spread = np.sin(np.pi*delayed)**2 * min(1.,seconds/.54)
    offset = np.column_stack((
        .05*drift + side*.22*spread,
        (.205 if side else .153)*rise + (.17 if side else .245)*spread,
        .083*trail - .17*spread))
    r = rotation(0,.046*trail-.056*spread) @ rotation(2,.036*drift-side*.052*spread)
    return offset,r @ rotation(1,.137*trail+.085*side*spread)


def aura_origin(anchor,dy):
    # Center both auras on the root axis, even with an asymmetric spine bind.
    return np.array([0.,(anchor[1]+dy)*.635,0.])


def shard_frame(i):
    a = i*2*np.pi/3
    return np.array([2.37,0.,0.])@rotation(1,a),rotation(1,a)


def moth_frame(i):
    a = 2*np.pi*i/5
    # Opposing flight lanes and varied altitudes keep passing wings clear.
    center = np.array([2.17+1.15*(i%2),1.79-.61*i,0.])@rotation(1,a)
    return center,rotation(0,-.84)@rotation(1,a+np.pi*(i%2))


def orbit_motion(name,t,seconds,walking,attack,origin):
    # Each section of the wake samples an earlier point on the crystal's path.
    # Its bind pose already includes the sweep around the player, so compensate
    # that angle before applying the sampled bank and radial displacement.
    i,step = divmod(ORBIT.index(name),TRAIL_STEPS+1)
    tail = step/TRAIL_STEPS
    arc = tail*TRAIL_ANGLE
    tau = 2*np.pi
    loops = max(1,round(seconds/3.5))
    continuous = not attack and seconds>=.74
    if walking:
        lag = min(.54,arc/(tau/3))
        sample = t-lag
        sector = i+np.floor(sample)
        travel = tau*t/3
    elif continuous:
        sample = t-arc/(tau*loops)
        sector = i
        travel = tau*t*loops
    else:
        # Hold the tips back on recoil and let them catch up at the clip seam.
        sample = t-.28*tail*np.sin(np.pi*t)
        sector = i
        travel = min(1.,seconds)*(.85*np.sin(np.pi*sample)**2+.43*np.sin(tau*sample))

    wave = tau*sample
    pulse = np.sin(np.pi*sample)**2
    action = pulse if attack else 0.
    breath = np.sin(wave)*min(1.,seconds)
    phase = wave+tau*sector/3
    opened = pulse*(.68+.28*np.sin(phase))*(1. if continuous or attack else .37)
    carrier = rotation(1,travel)@rotation(2,.21+.055*breath)@rotation(0,.12*np.sin(wave))
    radial = .31*opened+.24*action
    lift = .39*opened*np.cos(phase)
    slide = .14*opened*np.sin(phase)
    if step:
        # A travelling curl, strongest where the light dissipates. Keep its
        # phase continuous as the three sectors trade places on short gaits.
        rate = max(1,round(seconds*1.12))
        curl = tau*t*rate - 5.25*tail + (tau*i/3 + tau*t/3 if walking else tau*i/3)
        strength = tail**.82 * min(1.,seconds/.92)
        if not continuous and not walking:
            strength *= np.sin(np.pi*t)**2
        radial += strength*(.23*np.cos(curl)+.075*np.sin(2*curl))
        lift += strength*.36*np.sin(curl)
        slide += strength*(.19*np.sin(curl+.65)-.22*action)
        frame = rotation(1,tau*i/3-arc)
    else:
        center,frame = shard_frame(i)
        spin = frame.T@rotation(0,.54*opened*np.cos(phase))@rotation(2,.36*opened)@frame
    drift = np.column_stack((radial,lift,slide))@frame
    if not step:
        drift += center-center@spin
    shift = np.einsum('ni,nij->nj',drift,carrier)
    shift[:,1] += .14*breath+.16*action
    return origin,shift,carrier if step else spin@carrier


def aura_motion(name,t,seconds,walking,attack,origin):
    tau = 2*np.pi
    wave = tau*t
    pulse = np.sin(np.pi*t)**2
    action = pulse if attack else 0.
    # Short action clips open and recoil instead of forcing a whole spin.
    continuous = not attack and seconds>=.74
    travel = wave*max(1,round(seconds/3.5)) if continuous else min(1.,seconds)*(.85*pulse+.43*np.sin(wave))
    breath = np.sin(wave)*min(1.,seconds)
    if name in ORBIT:
        return orbit_motion(name,t,seconds,walking,attack,origin)
    if name in (DRIFT,FLUTTER):
        if walking:
            travel = .36*breath
        carrier = rotation(1,travel)@rotation(2,.21+.055*breath)@rotation(0,.12*np.sin(wave))
        shift = np.zeros((len(t),3))
        shift[:,1] = .14*breath+.16*action
        if name==FLUTTER:
            shift[:,1] += .31*np.sin(wave*max(1,round(seconds*4.6)))
        return origin,shift,carrier

    i,part = divmod(FLIGHT.index(name),3)
    center,frame = moth_frame(i)
    phase = tau*i/5
    direction = 1 if i%2==0 else -1
    # Decouple the faster downstroke and banking from the slow flight path.
    beat = wave*max(1,round(seconds*(4.1+.31*i)))+phase+.32*np.sin(wave)
    stroke = .25+.69*np.sin(beat-.2*np.cos(beat))
    orbit = rotation(1,direction*travel+.18*np.sin(wave+phase))
    drift = np.column_stack((.14*np.sin(wave)+.04*np.sin(wave+phase)+.26*action,
                             .27*np.sin(wave*2+phase)+.055*np.cos(beat)+.29*action,
                             .15*np.cos(wave+phase)))@rotation(1,phase)
    bank = rotation(2,.27*np.sin(wave+phase))@rotation(0,.14*np.cos(wave*2+phase))
    flap = rotation(1,(1 if part==1 else -1)*stroke) if part else np.eye(3)
    orient = frame.T@flap@frame if part else bank@orbit
    dest = np.einsum('ni,nij->nj',center+drift,orbit)
    return origin+center,dest-center,orient


def choreograph(name,t,seconds,anchor,clearance,dy,clip):
    """One periodic base cycle per short gait, slower breathing in longer idle loops."""
    tau = np.pi*2
    walking = clip.endswith(('_run','_walk','_townwalk'))
    attack = any(word in clip for word in ('attack','cast','skill','throw','block'))
    action = np.sin(np.pi*t)**2 if attack else 0
    offsets = np.zeros((len(t),3))
    if name in WINGS:
        side = WINGS.index(name)*2-1
        pivot = anchor + [side*.24,dy+WING_LIFT,-clearance]
        # One measured breath in town. Short gaits barely disturb the frame.
        # The wing starts and finishes at the same rest angle across states.
        wave = tau*t
        travel = np.clip((seconds-.38)/1.55,0.,1.)
        sweep = (.028+.092*travel) * (.72 if walking else 1.)
        stroke = wave-.32*np.sin(wave)
        yaw = .145+sweep*np.sin(stroke)+.048*action
        lift = .024+sweep*.52*np.sin(stroke+.64*np.sin(wave))+.033*action
        r = rotation(2,side*lift) @ rotation(1,side*yaw)
    elif name in BLADES:
        side = BLADES.index(name)-1
        pivot = anchor + [0,dy,-clearance] + blade_center(side)
        offsets,r = blade_motion(side,t,seconds,walking,attack)
    else:
        pivot,offsets,r = aura_motion(name,t,seconds,walking,attack,aura_origin(anchor,dy))
    delta = np.broadcast_to(np.eye(4),(len(t),4,4)).copy()
    delta[:,:3,:3] = r
    if name in MOTHS:
        delta[:,3,:3] = pivot+offsets
    elif name not in FLIGHT:
        delta[:,3,:3] = pivot - pivot@r + offsets
    return delta


class Extension(Writer):
    """Append to existing GR2 arrays without decoding or resampling any original curve."""
    def __init__(self,g):
        self.file = g
        self.v = v = g.view()
        if g.version!=7 or v.bases[0]!=0:
            raise ValueError('Expected a section-zero v7 graph')
        self.data = g.sections[0]
        self.strings,self.refs = {},{}
        self.old = np.frombuffer(g.rels[0],dtype='<u4').reshape(-1,3).copy()
        self.order = np.argsort(self.old[:,0])
        self.sources = self.old[self.order,0]
        self.curves = {}
        for off in np.unique(self.old[self.old[:,1]==6,2]):
            addr = v.bases[6]+int(off)
            if v.u32(addr)==1:
                key = v.defs(addr)[0]['name']
                if key.startswith('CurveDataHeader_'):
                    self.curves[key.removeprefix('CurveDataHeader_')] = int(off)

    def replace(self,src,dst):
        i = self.sources.searchsorted(src)
        if i==len(self.sources) or self.sources[i]!=src:
            raise ValueError('Missing relocation')
        self.old[self.order[i],1:] = 0,dst

    def extend(self,field,extra,stride):
        v = self.v
        n,start = v.u32(field),v.u64(field+4)
        size = n*stride
        if v.locate(start)[0]!=0 or start+size>len(self.data):
            raise ValueError('Unexpected array location')
        dst = self.alloc(size+extra*stride)
        self.put(dst,self.data[start:start+size])
        self.put(field,struct.pack('<I',n+extra))
        self.replace(field+4,dst)
        lo,hi = self.sources.searchsorted([start,start+size])
        self.old[self.order[lo:hi],0] += dst-start
        return dst+size

    def bones(self,sd,sk,names,chest,dy,model=False):
        v = self.v
        field = v.member(sd,sk,'Bones')
        bones,bd = v.array_objects(field)
        index = {v.cstr(v.u64(b)):i for i,b in enumerate(bones)}
        if v.dsize(bd)!=164 or set(names)&index.keys() or len(bones)+len(names)>255:
            raise ValueError('Invalid skeleton extension')
        def inverse(i):
            return np.array(struct.unpack_from('<16f',v.mem,bones[i]+80)).reshape(4,4)
        tail = self.extend(field['abs'],len(names),164)
        bind = np.linalg.inv(inverse(index[chest]))
        origin = aura_origin(bind[3,:3],dy)
        for i,name in enumerate(names):
            owner = parent(name,chest)
            if owner in MOTHS:
                # Both wing hinges inherit their body's complete flight path.
                pi = len(bones)+names.index(owner)
                if pi>=len(bones)+i:
                    raise ValueError('Moth body must precede its wings')
                inv = np.eye(4)
                inv[3,:3] = -(origin+moth_frame(MOTHS.index(owner))[0])
                local = np.eye(4)
            else:
                pi = index.get(owner,0) if model else index[owner]
                # Model-local skeletons can start at the pelvis instead of root.
                inv = inverse(index[owner]) if owner in index else np.eye(4)
                if name in MOTHS:
                    inv = np.eye(4)
                    inv[3,:3] = -(origin+moth_frame(MOTHS.index(name))[0])
                local = np.linalg.inv(inv)@inverse(pi)
            pos = tail+i*164
            self.link(pos,self.string(name))
            self.put(pos+8,struct.pack('<i',pi)+transform(local)+inv.astype('<f4').tobytes())
        return bind

    def finish(self,path):
        new = np.array([(k,*v) for k,v in self.refs.items()],dtype='<u4').reshape(-1,3)
        rels = np.vstack((self.old,new))
        rels = rels[np.argsort(rels[:,0])]
        if np.any(rels[1:,0]==rels[:-1,0]):
            raise ValueError('Duplicate relocation')
        self.file.rels[0] = bytearray(rels.tobytes())
        self.file.save(str(path))
        check_written(str(path))

    def clips(self,cls,chest,bind,clearance,dy):
        v = self.v
        animations,ad = v.array_objects(v.member(*v.root(),'Animations'))
        names = joints(cls)
        seen = set()
        cache = {}
        for a in animations:
            clip = v.cstr(v.u64(a))
            secs = struct.unpack_from('<f',v.mem,a+8)[0]
            # Additive aim/face layers must never drive a second equipment cycle.
            if secs<.08 or 'additive' in clip or '_fe_' in clip or clip.endswith('_dead'):
                continue
            groups,td = v.array_objects(v.member(ad,a,'TrackGroups'))
            root, = [x for x in groups if v.cstr(v.u64(x))=='root']
            tracks = v.member(td,root,'TransformTracks')
            count = v.u32(root+20)
            if count < 40 or root in seen:
                continue
            if v.dsize(tracks['defn'])!=60 or v.u32(root+32) or v.cstr(v.u64(v.u64(root+24)+60*(count-1)))>=names[0]:
                raise ValueError('Unexpected root track layout: '+clip)
            seen.add(root)
            first = self.extend(root+20,len(names),60)
            times = np.linspace(0,secs,max(17,round(secs*32)+1))
            for i,name in enumerate(names):
                tr = first+i*60
                self.link(tr,self.string(name))
                key = (name,secs,clip.split('_',1)[-1])
                if key in cache:
                    for off in range(12,60,8):
                        self.link(tr+off,*cache[key][off])
                    continue
                delta = choreograph(name,times/secs,secs,bind[3,:3],clearance,dy,clip)
                local = bind@delta@np.linalg.inv(bind) if parent(name,chest)==chest else delta
                q = quaternion(local[:,:3,:3])
                signs = np.where((q[1:]*q[:-1]).sum(axis=1)<0,-1,1)
                q[1:] *= np.cumprod(signs)[:,None]
                self.curve(tr+12,times,q)
                self.curve(tr+28,times,local[:,3,:3])
                self.curve(tr+44)
                cache[key] = {off:self.refs[tr+off][::-1] for off in range(12,60,8)}
        return len(seen)


def rig_vessel(model,mesh,names,chest,path,extent,dy):
    ext = Extension(model.gf)
    # The writer quantizes against the donor's scale. Enlarge only the new
    # cosmetic slot before encoding so raised finials fit the signed vertices.
    if extent >= mesh.vertex_scale:
        section,offset = mesh.layout['ext']['VertexScale']['loc']
        if section!=0 or sum(m.layout['ext']['VertexScale']['loc']==(section,offset)
                             for m in model.meshes)!=1:
            raise ValueError('Expected a dedicated cosmetic vertex scale')
        ext.put(offset,struct.pack('<f',np.ceil(extent*4+.01)/4))
    sd,sk = model.models[mesh.models[0]]['skeleton_ref']
    ext.bones(sd,sk,names,chest,dy,True)
    v = ext.v
    bb = v.member(mesh.layout['mesh_def_abs'],mesh.layout['mesh_abs'],'BoneBindings')
    entries,bd = v.array_objects(bb)
    free = [b for b,n in zip(entries,mesh.bone_names) if n!=chest]
    if len(free)<len(names):
        raise ValueError('Too few binding slots')
    for b,name in zip(free,names):
        ext.replace(v.member(bd,b,'BoneName')['abs'],ext.string(name))
    ext.finish(path)


def build_bank(cls,rig):
    chest,clearance,dy = rig
    original = VANILLA/PLAYER/cls
    folder = MOD_DATA/PLAYER/'mtx'/cls
    (folder/'skeleton').mkdir(parents=True,exist_ok=True)
    (folder/'animation').mkdir(exist_ok=True)
    ext = Extension(GrannyFile(str(original/f'skeleton/{cls}.skeleton')))
    sks,sd = ext.v.array_objects(ext.v.member(*ext.v.root(),'Skeletons'))
    bind = ext.bones(sd,sks[0],joints(cls),chest,dy)
    ext.finish(folder/f'skeleton/{cls}.skeleton')
    ext = Extension(GrannyFile(str(original/'animation/combined.animations')))
    count = ext.clips(cls,chest,bind,clearance,dy)
    ext.finish(folder/'animation/combined.animations')
    print(cls,count,'animated clips',flush=True)
    source = MOD_DATA/PLAYER/cls
    sm = f'{cls}_state_machine.json'
    prefix = f'data/{PLAYER}/{cls}/animation/'
    (folder/sm).write_bytes((source/sm).read_bytes().replace(prefix.encode(),prefix.replace('/'+cls+'/', '/mtx/'+cls+'/').encode()))
    (folder/'animation/combined.timelines').write_bytes((source/'animation/combined.timelines').read_bytes())
