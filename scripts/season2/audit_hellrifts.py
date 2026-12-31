"""Compare all campaign populations and Hellrifts using expansion table values."""
import csv
import json
from statistics import median
import sys

import apply_underwrought as brood


def audit(output):
    project = brood.StudioProject(brood.ROOT)
    brood.campaign_config(project, check=True)
    config = json.loads((brood.ROOT/'data/global/season2/crafting_config.json').read_bytes())['fissures']
    def table(name):
        header, rows, _ = brood.read(project, name)
        return [dict(zip(header, row)) for row in rows if row[0] and row[0]!='Expansion']

    scale = {r['Level']:r for r in table('monlvl')}
    roster = table('monstats')
    monsters = {r['Id']:r for r in roster}

    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(['Difficulty','Act','Area ID','Area','Area level','Rift level','Roster',
                     'Wave size','2 offers','3 offers','Early finish','Minimum timer (s)',
                     'Earliest final wave (s)','Local slots','Rift/local HP %'] +
                    [f'{group} median {stat}' for group in ('Local','Rift')
                     for stat in ('HP midpoint','defense','attack rating','max basic hit','XP')] +
                    ['Rift lowest HP midpoint','Rift highest HP midpoint','Local copies per wave',
                     'Underwrought per wave','Pool source','Local copies','Possible guest',
                     'Local copy median HP','Local copy highest HP','Local copy max basic hit'])
    for diff,difficulty in enumerate(('Normal','Nightmare','Hell')):
        suffix=('','(N)','(H)')[diff]
        by_area={area:b for b in config['campaignBands'] if b['difficulty']==diff for area in b['areaIds']}
        for area in table('levels'):
            area_id=int(area['Id'] or 0)
            if area_id not in by_area:
                continue
            b=by_area[area_id]
            level=area['MonLvlEx'+suffix]
            tag='_'+b['roster'] if b['roster'] else ''
            rift=[monsters[brood.key(f,r)+tag] for f in brood.FAMILIES for r in range(3)]
            local=brood.local_pool(area,monsters,diff) if area_id!=120 else []
            # Entered areas with no MonLvlEx use the row level as a proxy.
            def estimates(m):
                base=scale[(level if diff else '') or m['Level'+suffix]]
                def stat(field,column):
                    return int(m[field+suffix] or 0)*int(base['L-'+column+suffix])/100
                hp=(stat('MinHP' if diff else 'minHP','HP')+stat('MaxHP' if diff else 'maxHP','HP'))/2
                return hp,stat('AC','AC'),stat('A1TH','TH'),stat('A1MaxD','DM'),stat('Exp','XP')
            def medians(pool):
                return [round(median(v),2) for v in zip(*map(estimates,pool))] if pool else ['']*5
            hp=[estimates(m)[0] for m in rift]
            regular,league=medians(local),medians(rift)
            ratio=round(100*league[0]/regular[0],1) if regular[0] else ''
            final_wave=(b['kills'][2]-1)//b['waveSize']*config['waveIntervalMs']/1000
            timer=max(config['minDurationSeconds'],b.get('minSeconds',0))
            count=1 if b['waveSize']==2 or b.get('normalAct')==3 else 2
            copies=[roster[i] for i in b['locals']]
            names=[m['Id'].removeprefix(brood.LOCAL_PREFIX) for m in copies]
            source='area' if set(names).issubset({m['Id'] for m in local}) else 'act reserve'
            guest=roster[b['guest']]['Id'].removeprefix(brood.LOCAL_PREFIX) if 'guest' in b else ''
            writer.writerow([difficulty,1+int(area['Act']),area_id,area['*StringName'],level,
                             (level if diff else '') or rift[0]['Level'+suffix],b['roster'] or 'base',
                             b['waveSize'],*b['kills'],timer,final_wave,len(local),ratio,*regular,*league,
                             round(min(hp),2),round(max(hp),2),
                             count,b['waveSize']-count,source,' '.join(names),guest,
                             medians(copies)[0],round(max(estimates(m)[0] for m in copies),2),
                             max(estimates(m)[3] for m in copies)])


if __name__=='__main__':
    if len(sys.argv)==2:
        with open(sys.argv[1],'w',encoding='utf-8',newline='') as out:
            audit(out)
    else:
        audit(sys.stdout)
