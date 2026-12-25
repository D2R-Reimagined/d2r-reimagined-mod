"""Generate the Hellrift brood in Studio. Append-only IDs, separate from area spawns."""
import argparse
import csv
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
            row=upsert(ms,mid,base,attrs)
            row[ms[0].index('*hcIdx')]=str(sum(bool(r[0]) and r[0]!='Expansion' for r in ms[1][:ms[1].index(row)]))
            upsert(body,mid,base,dict(revive='',mSQ=1,Light=3,
                   **dict(zip(('light-r','light-g','light-b'),f['palette']['primary_rgba'][:3]))))
    for stem,(h,rows,_) in tabs.items():
        proj.write_table(PREFIX+stem+'.txt',h,rows)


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


def hd(check):
    for kind,path in [('monsters','character/monsters.json'),('missiles','missiles/missiles.json')]:
        dest=ROOT/'data/hd'/path
        old=dest.read_bytes()
        mapping=json.loads(old.decode('utf-8-sig'))
        if kind=='monsters':
            for name,original in TEST.items():
                if mapping[name] not in (original,'cairnback','nailjack','choirgrate'):
                    raise ValueError(name)
            mapping.update(TEST)
        for family in FAMILIES:
            for j in range(3):
                if kind=='monsters':
                    name=key(family,j)
                    mapping[name]=name
                    folder=dest.parent/'enemy'/name
                    for file in [folder.with_suffix('.json'),*(folder/f'torso_lod{i}.model' for i in range(4))]:
                        if not file.is_file():
                            raise FileNotFoundError(file)
                else:
                    mapping[projectile(family,j)]=projectile(family,j)
        if mapping!=json.loads(old.decode('utf-8-sig')):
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
    tables(project)
    strings(project)
    families=json.loads((Path(__file__).parent/'season2_visuals.json').read_bytes())['fissure_families']
    for i,f in enumerate(families):
        family=f['key']
        for j in range(3):
            author(key(family,j),j,family,i*3+j,f['palette']['primary_rgba'][:3],MOVES[family][j][1],args.check)
    hd(args.check)
    if args.check:
        if changed:=project.check():
            raise ValueError(changed)
    else:
        print(project.flush())
    print('18 Hellrift variants checked')
