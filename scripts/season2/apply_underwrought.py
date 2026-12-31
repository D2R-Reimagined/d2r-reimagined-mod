"""Generate the Hellrift brood in Studio. Append-only IDs, separate from area spawns."""
import argparse
from statistics import median
import json
from pathlib import Path
import sys
from underwrought_fx import author

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts/studio'))
from studio_tables import StudioProject

ROLES=('nj','cb','cg')
BODIES=('Nailjack','Cairnback','Choirgrate')
CARRIERS=('fallen1','brute1','quillrat1')
RISES=('seq_nailjack','seq_cairn_rise','seq_choirgrate')
TEST={'fallen1':'fallen1','quillrat1':'quillrat1','brute1':'brute2','brute2':'brute2','brute4':'brute2'}
FAMILIES=('blood','iron','storm','quicksilver','coven','aether')
# Life, defense, pace, resistance, basic attack rider, projectile physics template.
TUNING={
    'blood':(109,95,100,'Fi','life','s2_bw_lance_msl'),
    'iron':(116,128,83,'Dm','','s2_al_tremor_msl'),
    'storm':(94,96,105,'Li','ltng','s2_tc_harmonic_msl'),
    'quicksilver':(82,86,135,'Co','','s2_mc_needle_msl'),
    'coven':(102,109,96,'Po','pois','s2_tc_blight_msl'),
    'aether':(89,92,108,'Ma','mag','s2_mc_shatter_msl'),
}
# Name, projectile count (zero = radial), speed, lifetime, source damage in 128ths.
# The echo is a second cast, so its per-shot damage is deliberately low.
MOVES={
 'blood':(('Vein Hook',1,18,8,108),('Red Wake',0,15,9,93),('Arterial Pin',1,20,33,113)),
 'iron':(('Chisel Fan',3,13,8,93),('Anvil Ring',0,12,13,117),('Rivet Driver',1,15,46,135)),
 'storm':(('Forked Rake',2,23,7,76),('Thunder Cross',4,24,10,80),('Split Choir',3,26,24,75)),
 'quicksilver':(('Flashcut',1,31,6,89),('Gilt Scatter',5,27,7,74),('Needle Rain',5,32,17,60)),
 'coven':(('Briar Kiss',2,15,10,75),('Thorn Circle',0,13,12,71),('Twinned Thorns',2,18,33,79)),
 'aether':(('Aftercut',1,20,8,63),('Ghost Fault',3,18,12,69),('Echo Lance',1,21,32,68)),
}
PREFIX='global/excel/'

# Keep combat pacing separate from monster levels. Some Act V areas have
# lower MonLvlEx than Act IV and several Act II tombs overlap the Catacombs.
# Wave size, cumulative thresholds, target median life relative to local slots.
PACING={
    'opening': (2, (1,3,4),   .55),
    'late':    (2, (2,4,6),   .65),
    'act2':    (3, (3,6,8),   .75),
    'act3':    (3, (4,8,10),  .85),
    'act4':    (4, (5,10,13), .95),
    'act5':    (5, (6,12,16), 1.05),
    'nm':      (5, (7,15,20), 1.15),
    'hell':    (5, (8,18,25), None),
}
# (area level floor, monster level, pacing, stock fallback). The first
# fallback supplies the ordinary loot class. Blood Moor has its own baseline.
NORMAL={
    1: ((0,1,'opening',('zombie1','fallen1','quillrat1')),
        (1,2,'opening',('skeleton1','corruptrogue1','quillrat1')),
        (4,4,'opening',('goatman1','corruptrogue1','cr_archer1')),
        (6,6,'opening',('skeleton2','fallen2','cr_archer2')),
        (7,7,'late',('skeleton3','fallen3','cr_archer3')),
        (10,10,'late',('goatman5','corruptrogue4','cr_archer4'))),
    2: ((0,13,'act2',('skeleton4','sandraider1','zombie3')),
        (16,16,'act2',('sandraider2','pantherwoman2','sandleaper2')),
        (18,18,'act2',('sandraider2','pantherwoman3','sandleaper3'))),
    3: ((0,20,'act3',('baboon3','pantherwoman4','goatman4')),
        (22,22,'act3',('baboon3','sandleaper4','goatman4')),
        (23,23,'act3',('brute5','corruptrogue5','baboon4'))),
    4: ((0,26,'act4',('megademon2','doomknight1','doomknight3')),),
    5: ((0,30,'act5',('minion1','doomknight3','megademon2')),
        (31,31,'act5',('minion1','bloodlord1','blunderbore4')),
        (33,35,'act5',('bloodlord1','minion1','succubus4')),
        (39,40,'act5',('minion7','succubus4','succubus5')),
        (41,41,'act5',('minion7','succubus4','succubus5'))),
}
ROSTERS=[f'l{level}' for group in NORMAL.values() for _,level,_,_ in group]
# Nightmare uses area level for every ordinary monster. Group by local HP
# coefficient instead of borrowing a single value from the whole act.
NM_HP=(50,70,90,110,135,165,200,240,285,340)
ROSTERS.extend(f'nm{i}' for i in NM_HP)


def campaign_bands(proj):
    data=json.loads((ROOT/'data/global/season2/crafting_config.json').read_bytes())['fissures']
    mh,mrows,lookup=read(proj,'monstats')
    monsters=[r[0] for r in mrows if r[0] and r[0]!='Expansion']
    stats={k:dict(zip(mh,r)) for k,r in lookup.items()}
    h,rows,_=read(proj,'levels')
    bands={}
    for diff in range(3):
        for row in rows:
            area=int(row[h.index('Id')] or 0)
            if not 2<=area<=131 or area in data['campaignExcludedAreaIds']:
                continue
            act=int(row[h.index('Act')])+1
            if diff==0:
                # Tower entrance and Harem 1 lack a monster level of their own.
                level=0 if area==2 else int(row[h.index('MonLvlEx')] or {20:7,50:13}[area])
                # Same-level zones can have very different populations. The
                # tombs are much tougher than the Maggot Lair, for example.
                if act==2:
                    level=18 if 66<=area<=73 else 16 if 51<=area<=54 or area in (44,65,74) else 13
                elif act==3:
                    level=20 if area in (78,86,87,88,89,90,91,92,97,98,99) else 22 if area in (77,79,80,93) else 23
                elif act==5:
                    level=30 if area==110 else 35 if area in (111,112,113,117,118,120,122) else 41 if area in (126,131) else 40 if area>=125 else 31
                _,mlvl,stage,pool=next(x for x in reversed(NORMAL[act]) if x[0]<=level)
                roster=f'l{mlvl}'
            else:
                roster,stage='','hell'
                if diff==1:
                    local=local_pool(dict(zip(h,row)),stats,diff)
                    # Use an act baseline for the three empty rooms and avoid
                    # scaling to the Ancients' boss-only pool.
                    ref=median((int(m['MinHP(N)'])+int(m['MaxHP(N)']))/2 for m in local) if local and area!=120 else (90,135,165,285,165)[act-1]
                    bracket=min(NM_HP,key=lambda v:abs(v-ref))
                    roster,stage=f'nm{bracket}','nm'
                pool=()
            size,kills,_=PACING[stage]
            if roster not in bands:
                b=dict(difficulty=diff, roster=roster, waveSize=size, kills=list(kills))
                if diff==0:
                    b.update(normalAct=act,stock=[monsters.index(mid) for mid in pool])
                else:
                    # Allow a full wave interval plus emergence time after the
                    # last required wave. Maps retain the global duration roll.
                    b['minSeconds']=15 if diff==1 else 18
                b['areaIds']=[]
                bands[roster]=b
            bands[roster]['areaIds'].append(area)
    return list(bands.values())


# No summoners, corpse explosions, lightning retaliation, frenzy packs, or
# quest units. Prefer ordinary melee, with at most one ranged choice per pool.
MELEE = set("Zombie Skeleton Fallen CorruptRogue CorruptLancer Goatman Brute Baboon PantherWoman SandRaider SandLeaper Mummy Fetish BatDemon DoomKnight Minion DeathMauler".split())
RANGED = {"QuillRat","SkeletonBow","CorruptArcher","PantherJavelin"}
RESERVES = {
    1: ("zombie1","skeleton1","corruptrogue2","skeleton3","corruptrogue4"),
    2: ("skeleton4","pantherwoman1","sandleaper2","mummy3"),
    3: ("fetish3","sandleaper4","baboon4","corruptrogue5"),
    4: ("doomknight1","sandleaper5","batdemon5"),
    5: ("minion1","deathmauler1","minion2","deathmauler3","snowyeti1"),
}
GUESTS = {1:("goatman3","goatman5"),2:("goatman4",),3:("corruptrogue5",),5:("minion5","minion7")}
LOCAL_PREFIX = "s2_local_"


def populations(proj):
    mh,_,lookup=read(proj,'monstats')
    stats={k:dict(zip(mh,r)) for k,r in lookup.items()}
    h,rows,_=read(proj,'levels')
    areas={int(r[h.index('Id')]):dict(zip(h,r)) for r in rows if r[h.index('Id')].isdigit()}
    for b in campaign_bands(proj):
        diff=b['difficulty']
        for area_id in b['areaIds']:
            area=areas[area_id]
            act=int(area['Act'])+1
            level=int(area['MonLvlEx'] or {20:7,50:13}.get(area_id,1))
            if act==5 and not diff:
                level=int(b['roster'][1:])
            # Even on higher difficulties keep guests within the current act.
            source=local_pool(area,stats,diff)
            def eligible(m):
                return (m['AI'] in MELEE|RANGED and not m['Id'].startswith(('rmap_','bonefetish'))
                        and m['enabled']==m['killable']=='1' and not m['boss'] and not m['npc']
                        and (diff or act>1 or int(m['Level'])<=level+1))
            safe={m['Id']:m for m in source if eligible(m)}
            picks=[k for k,m in safe.items() if m['AI'] in MELEE][:3]
            picks.extend([k for k,m in safe.items() if m['AI'] in RANGED][:1])
            if not picks:
                picks=sorted(RESERVES[act],key=lambda k:abs(int(stats[k]['Level'])-level))
                picks=[k for k in picks if eligible(stats[k])][:2]
            if not picks:
                raise ValueError(('No safe monster pool',area_id))
            guest=next((k for k in reversed(GUESTS.get(act,())) if k not in picks
                        and (diff or int(stats[k]['Level'])<=level)),None)
            yield b,area_id,tuple(picks),guest


def mixed_bands(proj):
    # Resolve IDs from the same compiled row order as the server.
    ids={r[0]:i for i,r in enumerate(r for r in read(proj,'monstats')[1] if r[0] and r[0]!='Expansion')}
    groups={}
    for b,area,picks,guest in populations(proj):
        group=(b['roster'],picks,guest)
        if group not in groups:
            record=dict(b,areaIds=[],locals=[ids[LOCAL_PREFIX+k] for k in picks])
            if guest:
                record['guest']=ids[LOCAL_PREFIX+guest]
            groups[group]=record
        groups[group]['areaIds'].append(area)
    return list(groups.values())


def campaign_config(proj, check):
    path=ROOT/'data/global/season2/crafting_config.json'
    text=path.read_text(encoding='utf-8')
    data=json.loads(text)['fissures']
    bands=mixed_bands(proj)
    if data.get('campaignBands')==bands:
        return
    if check:
        raise ValueError('Drift in campaignBands')
    block='[\n      '+',\n      '.join(map(json.dumps,bands))+'\n    ]'
    if 'campaignBands' in data:
        start=text.index('[',text.index('"campaignBands"'))
        _,length=json.JSONDecoder().raw_decode(text[start:])
        text=text[:start]+block+text[start+length:]
    else:
        start=text.index('    "typeWeights":')
        text=text[:start]+'    "campaignBands": '+block+',\n'+text[start:]
    path.write_bytes(text.encode())


def local_pool(area,monsters,diff):
    prefix='nmon' if diff else 'mon'
    field=('minHP','MinHP(N)','MinHP(H)')[diff]
    return [monsters[name] for col,name in area.items() if col.startswith(prefix) and
            col[len(prefix):].isdigit() and name in monsters and monsters[name][field] and
            monsters[name]['Level'] and not monsters[name]['noRatio']]


def local_rows(proj,ms):
    h,rows,lookup=ms
    by_name={}
    stats={k:dict(zip(h,r)) for k,r in lookup.items()}
    lh,levels,_=read(proj,'levels')
    zones={int(r[lh.index('Id')]):dict(zip(lh,r)) for r in levels if r[lh.index('Id')].isdigit()}
    caps={}
    for b,area,picks,guest in populations(proj):
        diff=b['difficulty']
        if diff and area!=120:
            suffix='(N)' if diff==1 else '(H)'
            pool=local_pool(zones[area],stats,diff)
            if pool:
                hp=median((int(m['MinHP'+suffix])+int(m['MaxHP'+suffix]))/2 for m in pool)
                for k in picks+((guest,) if guest else ()):
                    caps[k,suffix]=min(caps.get((k,suffix),float('inf')),hp*(1.25 if diff==1 else 1.4))
        for k in picks+((guest,) if guest else ()):
            by_name.setdefault(k,[]).append(b)
    for k,bands in sorted(by_name.items()):
        src=dict(zip(h,lookup[k]))
        # Keep the local model, AI, sounds and drops. A crack spawns one
        # ordinary unit, never its pack, boss, on-death property or summon.
        attrs=dict(NextInClass='',MonProp='',MinGrp=1,MaxGrp=1,PartyMin='',PartyMax='',
                   minion1='',minion2='',SetBoss='',BossXfer='',Rarity=0,spawn='',placespawn='')
        if src['Skill1']=='CountessFirewall':
            attrs.update(Skill1='',Sk1mode='',Sk1lvl='')
        normal=[b for b in bands if b['difficulty']==0]
        if normal:
            b=min(normal,key=lambda x:int(x['roster'][1:]))
            level=int(b['roster'][1:])
            stage=('opening' if level<7 else 'late') if b['normalAct']==1 else 'act'+str(b['normalAct'])
            attrs['Level']=min(level,int(src['Level']))
            # Cap heavy bodies at a light Iron melee unit from this band.
            iron=dict(zip(h,lookup[key("iron",0)+"_"+b['roster']]))
            for field in ('minHP','maxHP'):
                attrs[field]=max(1,min(int(iron[field]),round(int(src[field])*min(1,PACING[stage][2]))))
            if b['normalAct']==1:
                attrs.update(DamageRegen=0,El1Pct=0,El2Pct=0,El3Pct=0)
                for attack in ('A1','A2'):
                    for field in ('MinD','MaxD','TH'):
                        col=attack+field
                        if src[col]:
                            attrs[col]=min(int(src[col]),int(iron[col]))
        # Some stock brutes have over four times their area's median HP.
        # Share one copy per species, respecting the lightest area it serves.
        for suffix in ('(N)','(H)'):
            fields=('MinHP'+suffix,'MaxHP'+suffix)
            midpoint=sum(int(src[f]) for f in fields)/2
            cap=caps.get((k,suffix),midpoint)
            if cap<midpoint:
                for field in fields:
                    attrs[field]=max(1,round(int(src[field])*cap/midpoint))
        upsert(ms,LOCAL_PREFIX+k,k,attrs)
    for i,row in enumerate(r for r in rows if r[0] and r[0]!='Expansion'):
        if row[0].startswith(LOCAL_PREFIX):
            row[h.index('*hcIdx')]=str(i)
    return by_name


# HD global transforms are one-based in states.txt (e.g. cold is slot 108).
# Keep stock transforms and skill states intact. The overlays are a second cue
# on materials which do not render body tints.
FIRST_STATE=309
FIRST_SHIFT=111
OVERLAYS=('markbear','thorns','meditation','fullsetgeneric','cleansing','sanctuary')


def colors(proj,families,check):
    states=read(proj,'states')
    h,rows,lookup=states
    path=ROOT/'data/hd/global/palette/transforms.json'
    raw=path.read_bytes()
    palette=json.loads(raw)
    transforms=palette['transforms']
    for i,f in enumerate(families):
        name='s2_rift_'+f['key']
        rgb=f['palette']['primary_rgba'][:3]
        original=dict(zip(h,lookup[OVERLAYS[i]]))
        attrs={k:original[k] for k in ('overlay1','overlay2')}
        attrs.update(zip(('light-r','light-g','light-b'),rgb))
        attrs.update(colorpri=40,colorshift=FIRST_SHIFT+i,**{'*ID':FIRST_STATE+i,'*eol':0})
        row=upsert(states,name,None,attrs)
        if rows[FIRST_STATE+i] is not row:
            raise ValueError('Unexpected rift state index for '+name)
        slot=FIRST_SHIFT-1+i
        transform=transforms[slot]
        if transform['name'] not in (f'ColorTransform_{slot:03}',name):
            raise ValueError('Occupied tint slot '+str(slot))
        transform.update(name=name,colorAdjustment=dict(x=0.0,y=-0.45,z=0.0,w=0.48),
                         colorTint=dict(zip('xyzw',[round(c/255,7) for c in rgb]+[1.0])))
    for bank in ('','base/'):
        proj.write_table(PREFIX+bank+'states.txt',h,rows)
    if palette!=json.loads(raw):
        if check:
            raise ValueError('Drift in rift tints')
        nl='\r\n' if b'\r\n' in raw else '\n'
        path.write_bytes((json.dumps(palette,indent=4)+('\n' if raw.endswith(b'\n') else '')).replace('\n',nl).encode())


def campaign_rows(proj,ms,skills,missiles):
    h,rows,lookup=ms
    monsters={k:dict(zip(h,r)) for k,r in lookup.items()}
    lh,levels,_=read(proj,'levels')
    areas={int(r[lh.index('Id')]):dict(zip(lh,r)) for r in levels if r[lh.index('Id')].isdigit()}
    mh,_,scales=read(proj,'monlvl')
    hp={k:int(r[mh.index('L-HP')]) for k,r in scales.items()}
    # Poison is a rate over 32 frames. Keep the full paired attack in Normal
    # without applying the endgame poison rate to a starter character.
    for role in range(3):
        base=key('coven',role)
        cast=base+'_early_cast'
        bolt=base+'_early_m'
        changes={k:bolt for k,v in zip(skills[0],skills[2][base+'_cast']) if v==base+'_m'}
        changes.update(HitShift=2,EMin=4,EMax=8,EMinLev1=4,EMaxLev1=6)
        upsert(skills,cast,base+'_cast',changes,'*Id')
        upsert(missiles,bolt,base+'_m',dict(Skill=cast,HitShift=2),'*ID')

    normal={f'l{lvl}':(lvl,stage,pool) for group in NORMAL.values() for _,lvl,stage,pool in group}
    for band in campaign_bands(proj):
        roster=band['roster']
        diff=band['difficulty']
        if diff==2:
            continue  # Hell and maps share the original full-strength rows.
        if not diff:
            level,stage,pool=normal[roster]
            act=band['normalAct']
            progress=min(1,(level-1)/25)
            loot=monsters[pool[0]]
        else:
            stage='nm'
        fields=('MinHP(N)','MaxHP(N)') if diff else ('minHP','maxHP')
        # Nightmare monsters use the same area multiplier on both sides, so
        # compare their coefficients directly. Give each populated area one vote.
        def midpoint(m):
            return sum(int(m[k]) for k in fields)/2
        references=[]
        for area_id in band['areaIds']:
            local=local_pool(areas[area_id],monsters,diff)
            if local and area_id!=120:
                references.append(median(midpoint(m)*(1 if diff else hp[m['Level']]/hp[str(level)])
                                         for m in local))
        baseline=median(midpoint(monsters[key(f,r)]) for f in FAMILIES for r in range(3))
        factor=PACING[stage][2]*median(references)/baseline
        for family in FAMILIES:
            for role in range(3):
                base=key(family,role)
                src=monsters[base]
                attrs={field:max(1,round(int(src[field])*factor)) for field in fields}
                if not diff:
                    attrs.update(Level=level, Sk2lvl=1+round((int(src['Sk2lvl'])-1)*progress),
                                 DamageRegen=round(int(src['DamageRegen'])*progress))
                    if family=='coven':
                        attrs['Skill2']=base+'_early_cast'
                    for field in ('AC','A1TH','A2TH'):
                        attrs[field]=round(int(src[field])*(.75+.25*progress))
                    for field in ('ResDm','ResFi','ResCo','ResLi','ResPo','ResMa','El1Pct'):
                        if src[field]:
                            attrs[field]=round(int(src[field])*progress)
                    if act==1:
                        attrs.update(DamageRegen=0,Sk2lvl=1)
                        if src['El1Pct']:
                            attrs['El1Pct']=0
                    for field in ('TreasureClass','TreasureClassChamp','TreasureClassUnique'):
                        attrs[field]=loot[field]
                upsert(ms,f'{base}_{roster}',base,attrs)
    for i,row in enumerate(r for r in rows if r[0] and r[0]!='Expansion'):
        if row[0].startswith(('s2_nj_','s2_cb_','s2_cg_')):
            row[h.index('*hcIdx')]=str(i)


def key(family,role):
    return 's2_'+ROLES[role]+'_'+family


def variant(family,role):
    return key(family,role)+'_cast'


def projectile(family,role):
    return key(family,role)+'_m'


def read(proj,stem):
    h,rows=proj.read_table(PREFIX+stem+'.txt')
    return h,rows,{r[0]:r for r in rows if r and r[0]}


def upsert(table,name,prototype,attrs,idfield=None):
    h,rows,lookup=table
    if name in lookup:
        dest=lookup[name]
    else:
        dest=['']*len(h)
        rows.append(dest)
        lookup[name]=dest
    if idfield:
        pos=h.index(idfield)
        attrs[idfield]=dest[pos] or str(1+max(int(r[pos]) for r in rows if r[pos].isdigit()))
    dest[:]=lookup[prototype][:] if prototype else ['']*len(h)
    dest[0]=name
    for k,v in attrs.items():
        dest[h.index(k)]=str(v)
    return dest


def tables(proj):
    tabs={n:read(proj,n) for n in ['monstats','monstats2','skills','missiles']}
    ms,body,skills,missiles=tabs.values()
    families=json.loads((Path(__file__).parent/'season2_visuals.json').read_bytes())['fissure_families']
    assert tuple(f['key'] for f in families)==FAMILIES
    # Remove only the local test bindings that belonged to this experiment.
    for name in TEST:
        row=ms[2][name]
        if row[ms[0].index('Skill1')]=='s2_cairn_rise':
            for k in ('Skill1','Sk1mode','Sk1lvl'):
                row[ms[0].index(k)]=''
    # Each species has its own contact sounds. Avoid five superimposed emergence calls.
    skills[2]['s2_cairn_rise'][skills[0].index('stsound')]=''
    baseline=dict(zip(ms[0],ms[2]['doomknight1']))
    for i,f in enumerate(families):
        family=f['key']
        hp,ac,pace,res,rider,template=TUNING[family]
        rgb=dict(zip(('Red','Green','Blue'),f['palette']['primary_rgba'][:3]))
        for j in range(3):
            mid,skill,missile=key(family,j),variant(family,j),projectile(family,j)
            _,count,speed,life,damage=MOVES[family][j]
            # Independent attack, with no inherited boss synergies, state effects or child missiles.
            attack=dict(anim='A2',monanim='A2',seqtrans='A2',range='none',attackrank=0,
                        reqlevel=1,interrupt=1,InGame=1,HitShift=8,SrcDam=damage,
                        **{'*eol':0})
            if count==1:
                attack.update(srvmissile=missile,cltmissile=missile)
            else:
                attack.update(srvmissilea=missile,srvmissileb=missile,cltmissilea=missile,cltmissileb=missile)
                if count:
                    attack.update(srvdofunc=8,cltstfunc=19,cltdofunc=17,calc1=count,calc2=0,calc3=0)
                else:
                    attack.update(srvdofunc=22,srvmissilec=missile,cltdofunc=25,calc1=0,cltcalc1=0)
            element=('','', 'ltng','','pois','mag')[i]
            if element:
                attack.update(EType=element,EMin=1,EMax=3,EMinLev1=1,EMaxLev1=2)
                if element=='pois':
                    attack.update(ELen=32,EMin=6,EMax=10,EMaxLev1=1)
            upsert(skills,skill,None,attack,'*Id')
            bolt=dict(rgb,Skill=skill,Vel=speed,MaxVel=speed,Range=life,Light=2 if count==1 else 0,
                      CollideType=3,CollideKill=1 if count and family!='iron' else '',
                      LastCollide=1,NextHit=1,NextDelay=5,ClientSend=1,HitShift=8,Size=1,
                      Accel='',SrcDamage='',CltHitSubMissile1='',TravelSound='',HitSound='',
                      MinDamage='',MaxDamage='',EType='',EMin='',EMax='',ExplosionMissile='',
                      ResultFlags=4,GetHit=1)
            if family=='blood':
                # The lance trail needs a child missile. These shots use a single sprite.
                bolt.update(pCltDoFunc=1,pCltHitFunc='',CltParam1='',**{'*client param1 desc':''})
            upsert(missiles,missile,template,bolt,'*ID')
            base=CARRIERS[j]
            attrs=dict(BaseId=mid,NextInClass='',NameStr=mid,MonStatsEx=mid,TransLvl=0,
                       AI='QuillRat' if j==2 else 'Brute',MonProp='',minion1='',SetBoss='',BossXfer='',
                       PartyMin='',PartyMax='',MinGrp=1,MaxGrp=1,Rarity=0,zoo='',switchai='',
                       Velocity=round((7,4,4)[j]*pace/100),Run=round((8,4,4)[j]*pace/100),
                       Skill1='s2_cairn_rise',Sk1mode=RISES[j],Sk1lvl=1,
                       Skill2=skill,Sk2mode='A2',Sk2lvl=(3,5,4)[j],
                       El1Mode=('A2' if j==2 else 'A1') if rider else '',El1Type=rider,
                       DamageRegen=4 if family=='blood' else 1,Crit=3)
            for d,suffix in enumerate(('','(N)','(H)')):
                attrs['Level'+suffix]=(24,55,83)[d]
                attrs['aidel'+suffix]=(9,14,12)[j]
                if j==0:
                    for k,v in enumerate(('',0,88,25),1):
                        attrs['aip'+str(k)+suffix]=v
                for k in ('minHP','maxHP'):
                    field=(k[0].upper()+k[1:] if suffix else k)+suffix
                    attrs[field]=round(int(baseline[field])*hp*(.72,1.49,.87)[j]/100)
                attrs['AC'+suffix]=round(int(baseline['AC'+suffix])*ac*(.89,1.1,.94)[j]/100)
                attrs['Exp'+suffix]=round(int(baseline['Exp'+suffix])*(.69,1.16,.85)[j])
                for k in ('Dm','Fi','Li','Co','Po','Ma'):
                    attrs['Res'+k+suffix]=(0,9,21)[d]+(27 if res==k else 0)
                for mode in ('A1','A2'):
                    for field in ('MinD','MaxD','TH'):
                        factor=1 if field=='TH' else (.67,1.01,.61)[j]*(.85 if rider else 1)
                        attrs[mode+field+suffix]=round(int(baseline['A1'+field+suffix])*factor)
                for k,v in [('Pct',100),('MinD',9+d*3),('MaxD',16+d*5),('Dur',32 if rider=='pois' else '')]:
                    attrs['El1'+k+suffix]=v if rider else ''
                for k,v in baseline.items():
                    if k.startswith('TreasureClass'):
                        attrs[k]=v
            upsert(ms,mid,base,attrs)
            upsert(body,mid,base,dict(revive='',mSQ=1,Light=3,
                   **dict(zip(('light-r','light-g','light-b'),f['palette']['primary_rgba'][:3]))))
    campaign_rows(proj,ms,skills,missiles)
    locals_by_name=local_rows(proj,ms)
    for stem,(h,rows,_) in tabs.items():
        proj.write_table(PREFIX+stem+'.txt',h,rows)
        if stem in ('monstats','skills','missiles'):
            proj.write_table(PREFIX+'base/'+stem+'.txt',h,rows)

    return locals_by_name


def strings(proj):
    for kind,start in [('monsters',56111),('skills',56129)]:
        target='local/lng/strings/'+kind+'.json'
        entries=proj.read_strings(target)
        locales=json.loads(proj.catalog_file(target).read_bytes())['schema']['locales']
        for i,family in enumerate(FAMILIES):
            for j,name in enumerate(BODIES):
                mon=kind=='monsters'
                k=key(family,j) if mon else variant(family,j)
                label=family.title()+' '+name if mon else MOVES[family][j][0]
                entry=dict(id=start+i*3+j,Key=k,**dict.fromkeys(locales,label))
                matches=[r for r in entries if r['Key']==k or r['id']==entry['id']]
                if not matches:
                    entries.append(entry)
                elif len(matches)!=1 or (matches[0]['id'],matches[0]['Key'])!=(entry['id'],k):
                    raise ValueError(k)
                elif matches[0]['enUS']!=label:
                    old=matches[0]['enUS']
                    matches[0].update({lang:label for lang in locales if matches[0][lang]==old})
        proj.write_strings(target,entries)


def hd(check,locals_by_name):
    for kind,path in [('monsters','character/monsters.json'),('missiles','missiles/missiles.json')]:
        dest=ROOT/'data/hd'/path
        old=dest.read_bytes()
        mapping=json.loads(old.decode('utf-8-sig'))
        if kind=='monsters':
            for name,original in TEST.items():
                if mapping[name] not in (original,'cairnback','nailjack','choirgrate'):
                    raise ValueError(name)
            mapping.update(TEST)
            # Keep the generated map bindings at the tail for generate_maps.
            local={LOCAL_PREFIX+s:mapping[s] for s in sorted(locals_by_name)}
            ordered={}
            for k,v in mapping.items():
                if k=='s2_nj_blood':
                    ordered.update(local)
                if not k.startswith(LOCAL_PREFIX):
                    ordered[k]=v
            mapping=ordered
        for family in FAMILIES:
            for j in range(3):
                if kind=='monsters':
                    name=key(family,j)
                    mapping[name]=name
                    for roster in ROSTERS:
                        mapping[f'{name}_{roster}']=name
                    folder=dest.parent/'enemy'/name
                    for file in [folder.with_suffix('.json'),*(folder/f'torso_lod{i}.model' for i in range(4))]:
                        if not file.is_file():
                            raise FileNotFoundError(file)
                else:
                    mapping[projectile(family,j)]=projectile(family,j)
                    if family=='coven':
                        mapping[key(family,j)+'_early_m']=projectile(family,j)
        if list(mapping.items())!=list(json.loads(old.decode('utf-8-sig')).items()):
            if check:
                raise ValueError('Drift in '+path)
            nl='\r\n' if b'\r\n' in old else '\n'
            codec='utf-8-sig' if old.startswith(b'\xef\xbb\xbf') else 'utf-8'
            dest.write_bytes((json.dumps(mapping,ensure_ascii=False,indent=4).replace('\n',nl)+nl).encode(codec))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check',action='store_true')
    args=p.parse_args()
    project=StudioProject(ROOT)
    locals_by_name=tables(project)
    campaign_config(project,args.check)
    strings(project)
    families=json.loads((Path(__file__).parent/'season2_visuals.json').read_bytes())['fissure_families']
    for i,f in enumerate(families):
        family=f['key']
        for j in range(3):
            author(key(family,j),j,family,i*3+j,f['palette']['primary_rgba'][:3],MOVES[family][j][1],args.check)
    colors(project,families,args.check)
    hd(args.check,locals_by_name)
    if args.check:
        if changed:=project.check():
            raise ValueError(changed)
    else:
        print(project.flush())
    print(f'{18*(1+len(ROSTERS))} Underwrought and {len(locals_by_name)} local monster rows checked')
