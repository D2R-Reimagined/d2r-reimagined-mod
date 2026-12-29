import unittest
import os
import struct
import json
import re
from pathlib import Path
import generate_maps as gen
import maps_config as cfg
import exterior
import boss_rooms

class ExteriorContract(unittest.TestCase):
    def test_act5_maps_never_use_the_uninitialized_edge_tile_cache(self):
        plans=gen.plan()
        for bank in ('','base/'):
            levels=gen.Table(gen.EXCEL/(bank+'levels.txt'))
            for p in plans:
                for key in ('body_id','boss_id'):
                    row=levels.find(levels.col('Id'),str(p[key]))
                    self.assertEqual(row[levels.col('Act')],'4')
                    self.assertEqual(row[levels.col('DrawEdges')],'0',row[0])
            # Campaign outdoor levels must keep their initialized edge cache.
            for source in (7,42,83):
                row=levels.find(levels.col('Id'),str(source))
                self.assertEqual(row[levels.col('DrawEdges')],'1')

    def test_private_presets_have_matching_hd_and_no_campaign_objects(self):
        table=gen.Table(gen.EXCEL/'lvlprest.txt')
        clones=[dict(zip(table.header,r)) for r in table.rows if r[0].startswith('RMAP Exterior ')]
        self.assertGreater(len(clones),100)
        obj_presets=gen.Table(gen.EXCEL/'objpreset.txt')
        act5_objs={int(r[obj_presets.col('Index')]):r[obj_presets.col('ObjectClass')]
                   for r in obj_presets.rows if r[obj_presets.col('Act')]=='5'}
        for row in clones:
            _,_,theme,source,*variant=row['Name'].split()
            original=table.find(table.col('Def'),str(exterior.CLOSED_PRESETS.get((theme,int(source)),int(source))))
            override=None if variant else exterior.PRESET_FILE_OVERRIDES.get((theme,int(source)))
            if override and 'dt1_mask' in override:
                self.assertEqual(row['Dt1Mask'],override['dt1_mask'],row['Name'])
            if override and 'populate' in override:
                self.assertEqual(row['Populate'],override['populate'],row['Name'])
            if override and 'sources' in override:
                self.assertEqual(int(row['Files']),len(override['sources']),row['Name'])
                for unused in range(len(override['sources'])+1,7):
                    self.assertEqual(row[f'File{unused}'],'0',f"{row['Name']} File{unused}")
            for i in range(1,int(row['Files'])+1):
                rel=row[f'File{i}'].replace('\\','/')
                data=(gen.REPO/'data/global/tiles'/rel).read_bytes()
                if (theme,source,variant)==('steppes','811',['exit']):
                    kept=exterior.objects(data)[1]
                    self.assertTrue(kept,rel)
                    classes={act5_objs[r[1]] for r in kept}
                    self.assertTrue(classes.issubset(set(exterior.STEPPES_EXIT_OBJECTS.values())),classes)
                    self.assertNotIn('WaypointOutsideAct4',classes)
                else:self.assertEqual(exterior.objects(data)[1],[])
                self.assertEqual(struct.unpack_from('<I',data,12)[0],4)
                source_rel=exterior.override_source_rel(table,original,override,i)
                cleaned_lavans=(theme=='infernal' and source=='848' and not variant
                                and source_rel.lower()=='act4/expansion/lavans.ds1')
                role=variant[0] if variant else None
                dunes_kind=exterior.dunes_hd_kind(theme,int(source),role,source_rel)
                hd=gen.REPO/'data/hd/env/preset'/(rel[:-4].lower()+'.json')
                stock_hd=boss_rooms._stock('hd/env/preset/'+source_rel[:-4].lower()+'.json').read_bytes()
                if (theme,source,variant)==('steppes','811',['exit']):
                    before=json.loads(stock_hd);after=json.loads(hd.read_bytes())
                    self.assertEqual(after['entities'][:-4],before['entities'])
                    for k in before:
                        if k!='entities':self.assertEqual(after[k],before[k])
                    self.assertEqual(len({e['id'] for e in after['entities']}),len(after['entities']))
                    added=after['entities'][-4:]
                    self.assertEqual([e['name'] for e in added],[
                        'RMAP_steppes_exit_brazier_light_1',
                        'RMAP_steppes_exit_brazier_light_2',
                        'RMAP_steppes_exit_stair_beacon',
                        'RMAP_steppes_exit_stair_haze',
                    ])
                    for e in added:
                        self.assertGreaterEqual(e['id'],0x7f000000)
                        self.assertNotIn('PhysicsBodyDefinitionComponent',[c['type'] for c in e['components']])
                    for e in added[:3]:
                        self.assertIn('PointLightDefinitionComponent',[c['type'] for c in e['components']])
                        pos=next(c['position'] for c in e['components'] if c['type']=='TransformDefinitionComponent')
                        self.assertGreater(pos['y'],0.0)
                    self.assertIn('VfxDefinitionComponent',[c['type'] for c in added[3]['components']])
                elif cleaned_lavans:
                    before=json.loads(stock_hd);after=json.loads(hd.read_bytes())
                    self.assertEqual(hd.read_bytes(),exterior.clean_expansion_lavans_hd(stock_hd))
                    self.assertEqual(len(before['entities'])-len(after['entities']),len(exterior.LAVANS_EXPANSION_PROPS))
                    self.assertFalse({e['id'] for e in after['entities']} & set(exterior.LAVANS_EXPANSION_PROPS))
                    for k in before:
                        if k not in ('entities','dependencies'):self.assertEqual(after[k],before[k])
                elif dunes_kind:
                    before=json.loads(stock_hd);after=json.loads(hd.read_bytes())
                    n_before=len(before['entities'])
                    self.assertEqual(after['entities'][:n_before],before['entities'])
                    added=after['entities'][n_before:]
                    self.assertTrue(added,rel)
                    for k in before:
                        if k not in ('entities','dependencies'):
                            self.assertEqual(after[k],before[k])
                    for dep_kind,entries in before['dependencies'].items():
                        self.assertEqual(after['dependencies'][dep_kind][:len(entries)],entries)
                    self.assertEqual(len({e['id'] for e in after['entities']}),len(after['entities']))
                    dep_paths={dep_kind:{entry['path'].lower() for entry in entries}
                               for dep_kind,entries in after['dependencies'].items()}
                    valid_prefixes=('data/hd/env/model/act2/','data/hd/env/model/global/prop/act2/',
                                    'data/hd/env/model/global/prop/objects/braziers/',
                                    'data/hd/vfx/particles/objects/braziers/')
                    for e in added:
                        self.assertTrue(e['name'].startswith(f'RMAP_dunes_{dunes_kind}_'),e['name'])
                        self.assertGreaterEqual(e['id'],0x7f000000,e['name'])
                        self.assertNotIn('PhysicsBodyDefinitionComponent',[c['type'] for c in e['components']],e['name'])
                        for c in e['components']:
                            for field,dep_kind in (('filename','models'),('prefab','json')):
                                if field not in c:continue
                                path=c[field]
                                if c['type']=='VfxDefinitionComponent':dep_kind='particles'
                                elif c['type']=='SkeletonDefinitionComponent':dep_kind='skeletons'
                                self.assertIn(path.lower(),dep_paths.get(dep_kind,set()),f'{rel}: {path}')
                                self.assertTrue(path.lower().startswith(valid_prefixes),f'{rel}: {path}')
                else:self.assertEqual(hd.read_bytes(),stock_hd,rel)
                self.assertEqual(json.loads(hd.read_bytes())['type'],'Preset')
                # Every removed object was campaign-owned; terrain layers match stock
                # (except cleaned Expansion LavaNS and synthetic hidden arrival markers).
                stock=boss_rooms._stock('global/tiles/'+source_rel).read_bytes()
                if not variant:
                    if override and override.get('marker'):
                        self.assertEqual(data,exterior.sanitize(stock,marker=override['marker']),rel)
                    else:
                        expected=exterior.clean_expansion_lavans(stock) if cleaned_lavans else stock
                        end=exterior.objects(expected)[0]
                        self.assertEqual(data[:12],expected[:12],rel)
                        self.assertEqual(data[16:end],expected[16:end],rel)

    def test_every_exterior_warp_is_scanned_and_has_a_map_destination(self):
        presets=gen.Table(gen.EXCEL/'lvlprest.txt');levels=gen.Table(gen.EXCEL/'levels.txt')
        for row in presets.rows:
            if not row[0].startswith('RMAP Exterior '):continue
            theme=row[0].split()[2]
            for n in range(1,int(row[presets.col('Files')])+1):
                data=(gen.REPO/'data/global/tiles'/row[presets.col(f'File{n}')]).read_bytes()
                for _,_,slot in exterior.warp_markers(data):
                    self.assertEqual(row[presets.col('Scan')],'1',row[0])
                    for p in gen.plan():
                        if p['theme']['key']!=theme:continue
                        body=levels.find(levels.col('Id'),str(p['body_id']))
                        self.assertIn(int(body[levels.col(f'Vis{slot}')]),(p['body_id'],p['boss_id']))
                        self.assertGreaterEqual(int(body[levels.col(f'Warp{slot}')]),0)

    def test_dunes_lair_mouths_are_closed(self):
        for source in (390,391):
            closed=(gen.REPO/f'data/global/tiles/Maps/Exterior/dunes_{source}_1.ds1').read_bytes()
            self.assertEqual(list(exterior.warp_markers(closed)),[])

    def test_travincal_stairs_open_the_warden_warp(self):
        # lvlwarp 64 is NoInteract: without an OpenWarp object on the exit
        # room's slot-0 tile the body has no way into the Warden Sanctum.
        import travincal_rooms as tr
        warps=gen.Table(gen.EXCEL/'lvlwarp.txt');levels=gen.Table(gen.EXCEL/'levels.txt')
        self.assertEqual(warps.find(warps.col('Id'),'64')[warps.col('NoInteract')],'1')
        presets=gen.Table(gen.EXCEL/'objpreset.txt')
        act5={r[presets.col('Index')]:r[presets.col('ObjectClass')] for r in presets.rows if r[presets.col('Act')]=='5'}
        objects=gen.Table(gen.EXCEL/'objects.txt')
        row=objects.find(objects.col('Class'),'UnfoldingStairRight')
        self.assertEqual([row[objects.col(c)] for c in ('Selectable0','OpenWarp','InitFn')],['1','1','0'])
        for label,_ in tr.SPECIAL_DOORS:
            data=(gen.REPO/f'data/global/tiles/Maps/Travincal/trav_exit_{label}_1.ds1').read_bytes()
            self.assertEqual(list(exterior.warp_markers(data)),[(tr.EXIT_WARP_TILE[0],tr.EXIT_WARP_TILE[1],0)],label)
            objs=exterior.objects(data)[1]
            stairs=[r for r in objs if act5[str(r[1])]=='UnfoldingStairRight']
            self.assertEqual(len(stairs),1,label)
            self.assertEqual((stairs[0][2],stairs[0][3]),tr.EXIT_STAIR_SUBTILE,label)
            # Warp tile, UnfoldingStairRight object, and ExitWalk (+5,+5 subtiles)
            # must all lie strictly inside sub-room (1,1) (tiles 8..15, subtiles 40..79).
            wx,wy=tr.EXIT_WARP_TILE
            sx,sy=tr.EXIT_STAIR_SUBTILE
            self.assertEqual((wx//8,wy//8),(1,1))
            self.assertEqual((sx//40,sy//40),(1,1))
            self.assertEqual(((wx*5+5)//40,(wy*5+5)//40),(1,1))
        for p in gen.plan():
            if p['theme']['key']!='travincal':continue
            body=levels.find(levels.col('Id'),str(p['body_id']))
            self.assertEqual((body[levels.col('Vis0')],body[levels.col('Warp0')]),(str(p['boss_id']),'64'))
            self.assertEqual((body[levels.col('Vis6')],body[levels.col('Warp6')]),(str(p['body_id']),'50'))

    def test_synthetic_markers_never_request_missing_dt1_art(self):
        import travincal_rooms as tr
        warps=gen.Table(gen.EXCEL/'lvlwarp.txt')
        hidden=warps.find(warps.col('Id'),'50')
        self.assertEqual(hidden[warps.col('LitVersion')],'0')
        self.assertEqual(hidden[warps.col('NoInteract')],'1')
        dunes_warp=warps.find(warps.col('Id'),'50')
        self.assertEqual(dunes_warp[warps.col('LitVersion')],'0')
        self.assertEqual(dunes_warp[warps.col('NoInteract')],'1')
        self.assertEqual((dunes_warp[warps.col('SelectDX')],dunes_warp[warps.col('SelectDY')]),('0','0'))
        for n in range(1,5):
            path=gen.REPO/f'data/global/tiles/Maps/Exterior/dunes_388_{n}.ds1'
            data=path.read_bytes();w,h,layers=exterior.wall_layers(data)
            self.assertEqual(list(exterior.warp_markers(data)),[(4,4,0)],path.name)
            at=4*(4*w+4)
            hidden_hits=[struct.unpack_from('<I',data,c+at)[0] for c,t in layers
                         if struct.unpack_from('<I',data,t+at)[0]&255 in (10,11)
                         and ((struct.unpack_from('<I',data,c+at)[0]>>20)&63)==0]
            self.assertEqual(hidden_hits,[0x80000081],path.name)
        for label,_ in tr.SPECIAL_DOORS:
            path=gen.REPO/f'data/global/tiles/Maps/Travincal/trav_entry_{label}_1.ds1'
            data=path.read_bytes();w,h,layers=exterior.wall_layers(data)
            slot6=0;landing=0
            for cells,types in layers:
                for i in range(w*h):
                    cell=struct.unpack_from('<I',data,cells+4*i)[0]
                    kind=struct.unpack_from('<I',data,types+4*i)[0]&255
                    if cell&255 and kind in (10,11):
                        main=(cell>>20)&63
                        if main==6:
                            self.assertTrue(cell&0x80000000,path.name)
                            slot6+=1
                        elif main==exterior.RED_PORTAL_LANDING:
                            self.assertTrue(cell&0x80000000,path.name)
                            landing+=1
            self.assertEqual((slot6,landing),(1,1),path.name)

    def test_warden_exits_are_freestanding_and_match_their_lvlwarp(self):
        presets=gen.Table(gen.EXCEL/'lvlprest.txt');levels=gen.Table(gen.EXCEL/'levels.txt')
        for theme in cfg.THEMES:
            template=levels.find(levels.col('Id'),str(theme['body_template']))
            campaign=[r for r in levels.rows if r[levels.col('LevelType')]==template[levels.col('LevelType')]
                      and not r[0].startswith(cfg.ROW_TAG)]
            if theme.get('exit_preset'):
                stock=presets.find(presets.col('Def'),str(theme['exit_preset']))
                self.assertNotRegex(stock[0],r'Cliff|Border',theme['key'])
                exit=presets.find(presets.col('Name'),f"RMAP Exterior {theme['key']} {theme['exit_preset']} exit")
                (slot,warp),=theme['body_exits']
                self.assertEqual(slot,7)
                for i in range(1,int(exit[presets.col('Files')])+1):
                    source=stock[presets.col(f'File{i}')].replace(chr(92),'/')
                    data=boss_rooms._stock('global/tiles/'+source).read_bytes()
                    for _,_,s in exterior.warp_markers(data):
                        stock_warps={int(r[levels.col(f'Warp{s}')]) for r in campaign if int(r[levels.col(f'Vis{s}')] or 0)}
                        self.assertEqual(stock_warps,{warp},f"{theme['key']} {source} slot {s}")
            if theme.get('stock_exit_presets'):
                exit_warps=dict(theme['body_exits'])
                seen_slots=set()
                for source_id in theme['stock_exit_presets']:
                    stock=presets.find(presets.col('Def'),str(source_id))
                    copy=presets.find(presets.col('Name'),f"RMAP Exterior {theme['key']} {source_id}")
                    for i in range(1,int(copy[presets.col('Files')])+1):
                        source=stock[presets.col(f'File{i}')].replace(chr(92),'/')
                        data=boss_rooms._stock('global/tiles/'+source).read_bytes()
                        for _,_,s in exterior.warp_markers(data):
                            seen_slots.add(s)
                            self.assertIn(s,exit_warps,f"{theme['key']} {source} slot {s}")
                            stock_warps={int(r[levels.col(f'Warp{s}')]) for r in campaign if int(r[levels.col(f'Vis{s}')] or 0)}
                            self.assertEqual(stock_warps,{exit_warps[s]},f"{theme['key']} {source} slot {s}")
                self.assertEqual(seen_slots,set(exit_warps),theme['key'])

    def test_outdoor_arrivals_are_self_linked_and_reach_the_plugin(self):
        presets=gen.Table(gen.EXCEL/'lvlprest.txt');levels=gen.Table(gen.EXCEL/'levels.txt')
        header=gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        layouts={int(v[0]):int(v[10]) for v in re.findall(r'^ \{(\d+(?:, \d+){10})\},$',header,re.M) for v in [v.split(', ')]}
        preset_rows=[tuple(map(int,v.split(', '))) for v in re.findall(r'^ \{(\d+, \d+, \d+, \d+)\},$',header.split('ExteriorPresets[] {')[1].split('};')[0],re.M)]
        tiles=gen.REPO/'data/global/tiles'
        themed=[t for t in cfg.THEMES if t.get('entry_preset') and t.get('exterior')]
        self.assertEqual({t['key'] for t in themed},{'dunes','highlands','steppes'})
        for theme in themed:
            copy=presets.find(presets.col('Name'),f"RMAP Exterior {theme['key']} {theme['entry_preset']}")
            files=[copy[presets.col(f'File{i}')] for i in range(1,int(copy[presets.col('Files')])+1)]
            slots={s for f in files for _,_,s in exterior.warp_markers((tiles/f).read_bytes())}
            if theme.get('entry_landing_tile'):
                self.assertEqual(slots,set(),theme['key'])
                self.assertEqual(copy[presets.col('Scan')],'1',theme['key'])
                for body in levels.rows:
                    if body[0] == f"{cfg.ROW_TAG} {theme['key']}":
                        body_id=int(body[levels.col('Id')])
                        self.assertEqual(layouts[body_id],theme['entry_preset'])
                        self.assertEqual(body[levels.col('Position')],'1')
            else:
                self.assertTrue(slots,theme['key'])
                for body in levels.rows:
                    if body[0] == f"{cfg.ROW_TAG} {theme['key']}":
                        body_id=int(body[levels.col('Id')])
                        self.assertEqual(layouts[body_id],theme['entry_preset'])
                        for s in slots:
                            self.assertEqual(int(body[levels.col(f'Vis{s}')]),body_id,f"{theme['key']} slot {s}")
                            self.assertGreaterEqual(int(body[levels.col(f'Warp{s}')]),0)
        by_theme={p['theme_index']:p for p in gen.theme_plans()}
        for theme_index,source_id,replacement_id,warps_flag in preset_rows:
            plan=by_theme[theme_index]
            body=levels.find(levels.col('Id'),str(plan['body_id']))
            copy=presets.find(presets.col('Def'),str(replacement_id))
            slots={s for i in range(1,int(copy[presets.col('Files')])+1)
                   for _,_,s in exterior.warp_markers((tiles/copy[presets.col(f'File{i}')]).read_bytes())}
            has_self_warp=any(int(body[levels.col(f'Vis{s}')] or 0)==plan['body_id'] for s in slots)
            self.assertEqual(warps_flag,int(has_self_warp),f"{plan['theme']['key']} preset {source_id} (Def {replacement_id})")

    def test_entry_and_warden_markers_are_distinct(self):
        def slots(data):
            w,h,layers=exterior.wall_layers(data)
            return {struct.unpack_from('<I',data,c+4*i)[0]>>20&63
                    for c,t in layers for i in range(w*h)
                    if struct.unpack_from('<I',data,t+4*i)[0]&255 in (10,11)
                    and struct.unpack_from('<I',data,c+4*i)[0]>>20&63<8}
        tiles=gen.REPO/'data/global/tiles/Maps/Exterior'
        for key,source in [('dunes',388),('steppes',811)]:
            data=(tiles/f'{key}_{source}_1_exit.ds1').read_bytes()
            self.assertEqual(slots(data),{7})
            plain=tiles/f'{key}_{source}_1.ds1'
            if plain.exists():self.assertNotIn(7,slots(plain.read_bytes()))
        self.assertEqual(slots((tiles/'highlands_24_1.ds1').read_bytes()),{4})
        self.assertEqual(slots((tiles/'highlands_25_1.ds1').read_bytes()),{3})
        self.assertEqual(slots((tiles/'highlands_51_1.ds1').read_bytes()),set())
        self.assertEqual(slots((tiles/'highlands_51_2.ds1').read_bytes()),set())
        self.assertFalse((tiles/'highlands_52_1_exit.ds1').exists())
        self.assertEqual(list(tiles.glob('travincal_65*.ds1')),[])
        trav_tiles=gen.REPO/'data/global/tiles/Maps/Travincal'
        for label in ('w','e','s','n'):
            self.assertEqual(slots((trav_tiles/f'trav_entry_{label}_1.ds1').read_bytes()),{6})
            self.assertEqual(slots((trav_tiles/f'trav_exit_{label}_1.ds1').read_bytes()),{0})
        for variant in (1,2):
            self.assertEqual(slots((tiles/f'infernal_852_{variant}_entry.ds1').read_bytes()),{6})
            self.assertEqual(slots((tiles/f'infernal_852_{variant}_exit.ds1').read_bytes()),{7})

    def test_infernal_rift_is_a_grown_lava_maze_with_real_stairs(self):
        # Abaddon's LevelType 35 routine always builds three rooms; River of
        # Flame's LevelType 28 grows lvlmaze Rooms from the same lava tiles.
        levels=gen.Table(gen.EXCEL/'levels.txt');maze=gen.Table(gen.EXCEL/'lvlmaze.txt')
        presets=gen.Table(gen.EXCEL/'lvlprest.txt');warps=gen.Table(gen.EXCEL/'lvlwarp.txt')
        infernal=[p for p in gen.theme_plans() if p['theme']['key']=='infernal']
        self.assertEqual(len(infernal),1)
        for p in infernal:
            body=levels.find(levels.col('Id'),str(p['body_id']))
            self.assertEqual((body[levels.col('LevelType')],body[levels.col('DrlgType')]),('28','1'))
            self.assertEqual((body[levels.col('Vis6')],body[levels.col('Warp6')]),(str(p['body_id']),'70'))
            self.assertEqual((body[levels.col('Vis7')],body[levels.col('Warp7')]),(str(p['boss_id']),'70'))
            rooms=int(maze.find(maze.col('Level'),str(p['body_id']))[maze.col('Rooms(H)')])
            # The maze's bounding box may span 8x8 24x24 rooms (200x200); at
            # most 32 grown rooms always leaves space for both stairs rooms.
            self.assertEqual(rooms,22+p['theme']['body_rooms_per_tier']*cfg.BALANCED_ROOM_TIER_OFFSET)
            self.assertLessEqual(rooms,32)
        self.assertEqual(warps.find(warps.col('Id'),'70')[warps.col('Name')],'Act 4 Lava to Mesa')
        stock=presets.find(presets.col('Def'),'852')
        for role,slot in (('entry',6),('exit',7)):
            row=presets.find(presets.col('Name'),f'RMAP Exterior infernal 852 {role}')
            self.assertEqual(row[presets.col('Scan')],'1')
            # River of Flame builds this room with LevelType 28's DT1 list.
            self.assertEqual(row[presets.col('Dt1Mask')],stock[presets.col('Dt1Mask')])
            for n in (1,2):
                data=(gen.REPO/'data/global/tiles'/row[presets.col(f'File{n}')]).read_bytes()
                source=boss_rooms._stock('global/tiles/'+stock[presets.col(f'File{n}')].replace(chr(92),'/')).read_bytes()
                # River of Flame's own stairs: its authored stair art and the
                # warp tile inside it, moved from slot 0. Only that slot
                # field differs from stock; lvlwarp 70 gives the click box.
                markers=list(exterior.warp_markers(data))
                self.assertEqual([m[:2] for m in markers],[m[:2] for m in exterior.warp_markers(source)])
                self.assertEqual([m[2] for m in markers],[slot])
                # 2026-09-29 crash: with no special tile anywhere in the maze
                # the red portal found no room. Only the entry carries
                # Abaddon's hidden landing tile, where these stairs put an
                # arriving player (warp tile + lvlwarp 70 ExitWalk 5,2).
                w,_,layers=exterior.wall_layers(data)
                landings=[(i%w,i//w,struct.unpack_from('<I',data,c+4*i)[0],struct.unpack_from('<I',data,t+4*i)[0])
                          for c,t in layers for i in range(len(data[c:t])//4)
                          if struct.unpack_from('<I',data,t+4*i)[0]&255 in (10,11)
                          and struct.unpack_from('<I',data,c+4*i)[0]>>20&63==exterior.RED_PORTAL_LANDING]
                wx,wy,_=markers[0]
                self.assertEqual(landings,[(wx+1,wy,0x82100081,10)] if role=='entry' else [])
                end=exterior.objects(source)[0]
                changed=sum(data[i]!=source[i] for i in range(16,end))
                self.assertEqual(changed,1 if role=='exit' else 1+sum(b!=0 for b in (0x81,0x00,0x10,0x82,0x0a)))

    def test_native_catalog_and_original_map_ids(self):
        plans=gen.theme_plans()
        self.assertEqual(len(plans),len(cfg.THEMES))
        item_plans=gen.item_plans()
        self.assertEqual(len(item_plans),len(cfg.THEMES)*len(cfg.TIERS))
        legacy_five = [p['item_code'] for p in item_plans
                       if p['theme']['key'] in ('desert', 'kurast', 'catacombs', 'frozen', 'worldstone') and p['tier'] <= 6]
        self.assertEqual(legacy_five,
                         [f'm{key}{tier}' for key in 'dkcfw' for tier in range(1,7)])
        self.assertEqual([p['body_id'] for p in plans],list(range(166,186,2)))
        header=gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        layouts=header.split('ExteriorLayouts[] {')[1].split('};')[0]
        exterior_count=sum(1 for p in plans if p['theme'].get('exterior'))
        self.assertEqual(len(re.findall(r'\{\d',layouts)),exterior_count)
        levels=gen.Table(gen.EXCEL/'levels.txt')
        self.assertEqual([int(levels.find(levels.col('Name'),f'Act {i} - Town')[levels.col('Id')]) for i in range(1,6)], [1,40,75,103,109])
        # Reserved future theme stubs keep Azmodan/Cydaea/Season 2 pinned at 286..291.
        for stub_id in range(186, 286):
            row=levels.find(levels.col('Id'),str(stub_id))
            self.assertEqual(row[levels.col('Name')],f'RMAP reserved {stub_id - 185}')
        self.assertEqual(levels.find(levels.col('Id'),'286')[0],'Azmodan Core of Arreat')
        self.assertEqual(levels.find(levels.col('Id'),'287')[0],'Cydaea Silken Sanctum')
        maze=gen.Table(gen.EXCEL/'lvlmaze.txt')
        for p in plans:
            if not p['theme'].get('exterior'):continue
            body=levels.find(levels.col('Id'),str(p['body_id']))
            self.assertEqual(body[levels.col('Depend')],'0')
            if p['theme']['initializer']:
                self.assertFalse(any(r[maze.col('Level')]==str(p['body_id']) for r in maze.rows))
            else:
                self.assertGreaterEqual(int(maze.find(maze.col('Level'),str(p['body_id']))[maze.col('Rooms')]),22)

    def test_layout_rectangles_are_the_bodies_own_cells(self):
        # The plugin writes x,y,width,height into an unsized outdoor level. A
        # rectangle that differs from levels.txt escapes check_world_layout
        # and the reset's MapWorldRects, and overlapped stock Act 5 levels.
        header=gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        layouts=header.split('ExteriorLayouts[] {')[1].split('};')[0]
        rects={r[0]:r[1:] for r in gen.level_rects(gen.Table(gen.EXCEL/'levels.txt'),'4')}
        rows=[[int(v) for v in m.groups()] for m in re.finditer(r'\{(\d+), \d+, \d+, (\d+), (\d+), (\d+), (\d+),',layouts)]
        self.assertEqual(len(rows),sum(1 for p in gen.theme_plans() if p['theme'].get('exterior')))
        for level,width,height,x,y in rows:
            self.assertEqual((x,y,width,height),rects[str(level)],level)

    def test_infernal_corridors_keep_only_clean_files_and_cleaned_lavans(self):
        presets=gen.Table(gen.EXCEL/'lvlprest.txt')
        self.assertEqual(presets.find(presets.col('Def'),'1311')[0],'Azmodan Core of Arreat')
        self.assertEqual(presets.find(presets.col('Def'),'1312')[0],'Cydaea Silken Sanctum')
        expected_corridors = {
            839: (1296, ['Act4/Lava/LavaEW2.ds1']),
            841: (1298, ['Act4/Lava/LavaSW2.ds1']),
            842: (1299, ['Act4/Lava/LavaSE2.ds1']),
            845: (1302, ['Act4/Lava/LavaNW.ds1']),
            846: (1303, ['Act4/Lava/LavaNE.ds1']),
            848: (1305, ['Act4/Lava/LavaNS2.ds1', 'Act4/Expansion/LavaNS.ds1']),
        }
        tiles_dir=gen.REPO/'data/global/tiles'
        hd_dir=gen.REPO/'data/hd/env/preset'
        for source,(expected_def,stock_rels) in expected_corridors.items():
            row=presets.find(presets.col('Name'),f'RMAP Exterior infernal {source}')
            self.assertEqual(int(row[presets.col('Def')]),expected_def)
            self.assertEqual(row[presets.col('Dt1Mask')],'2047',row[0])
            self.assertEqual(row[presets.col('Scan')],'0',row[0])
            self.assertEqual(int(row[presets.col('Files')]),len(stock_rels),row[0])
            for unused in range(len(stock_rels)+1,7):
                self.assertEqual(row[presets.col(f'File{unused}')],'0',f'{row[0]} File{unused}')
            if len(stock_rels)==1:
                self.assertFalse((tiles_dir/f'Maps/Exterior/infernal_{source}_2.ds1').exists())
                self.assertFalse((hd_dir/f'maps/exterior/infernal_{source}_2.json').exists())
            for i,stock_rel in enumerate(stock_rels,start=1):
                rel=row[presets.col(f'File{i}')]
                self.assertEqual(rel,f'Maps/Exterior/infernal_{source}_{i}.ds1')
                data=(tiles_dir/rel).read_bytes()
                self.assertEqual(list(exterior.warp_markers(data)),[],rel)
                self.assertEqual(exterior.objects(data)[1],[],rel)
                stock=boss_rooms._stock(Path('global/tiles')/stock_rel).read_bytes()
                expected=exterior.clean_expansion_lavans(stock) if stock_rel=='Act4/Expansion/LavaNS.ds1' else stock
                end=exterior.objects(expected)[0]
                self.assertEqual(data[:12],expected[:12],rel)
                self.assertEqual(data[16:end],expected[16:end],rel)
        lavans=(tiles_dir/'Maps/Exterior/infernal_848_2.ds1').read_bytes()
        w,h,layers,floor_start,floors=exterior.layer_info(lavans)
        self.assertEqual((w,h,len(layers),floors),(25,25,2,2))
        for wi,x,y,_,_ in exterior.LAVANS_SPECIAL_WALLS:
            cells,types=layers[wi];at=4*(y*w+x)
            self.assertEqual(struct.unpack_from('<I',lavans,cells+at)[0],0)
            self.assertEqual(struct.unpack_from('<I',lavans,types+at)[0],0)
        for x,y,_ in exterior.LAVANS_INVISWAL_FLOORS:
            self.assertEqual(struct.unpack_from('<I',lavans,floor_start+4*(y*w+x))[0],exterior.LAVANS_WALKABLE_FLOOR)

    def test_highlands_cliff_caves_are_warden_exits_and_azmodan_def_stays_frozen(self):
        tiles=gen.REPO/'data/global/tiles/Maps/Exterior'
        hd_dir=gen.REPO/'data/hd/env/preset/maps/exterior'
        self.assertFalse((tiles/'highlands_52_1_exit.ds1').exists())
        self.assertFalse((hd_dir/'highlands_52_1_exit.json').exists())
        self.assertEqual(list(exterior.warp_markers((tiles/'highlands_24_1.ds1').read_bytes())),[(6,5,4),(7,5,4)])
        self.assertEqual(list(exterior.warp_markers((tiles/'highlands_25_1.ds1').read_bytes())),[(5,2,3),(5,3,3)])
        circle_ds1=boss_rooms._stock('global/tiles/Act1/Outdoors/Circle.ds1').read_bytes()
        circle_hd=boss_rooms._stock('hd/env/preset/act1/outdoors/circle.json').read_bytes()
        circle_end=exterior.objects(circle_ds1)[0]
        for idx in (1,2):
            data=(tiles/f'highlands_51_{idx}.ds1').read_bytes()
            self.assertEqual(list(exterior.warp_markers(data)),[])
            self.assertEqual((hd_dir/f'highlands_51_{idx}.json').read_bytes(),circle_hd)
            w,_,layers=exterior.wall_layers(data)
            landings=[(i%w,i//w,struct.unpack_from('<I',data,c+4*i)[0],struct.unpack_from('<I',data,t+4*i)[0])
                      for c,t in layers for i in range(len(data[c:t])//4)
                      if struct.unpack_from('<I',data,t+4*i)[0]&255 in (10,11)
                      and (struct.unpack_from('<I',data,c+4*i)[0]>>20)&63==exterior.RED_PORTAL_LANDING]
            self.assertEqual(landings,[(4,4,0x82100081,10)])
            self.assertEqual(data[:12],circle_ds1[:12])
            changed=sum(data[i]!=circle_ds1[i] for i in range(16,circle_end))
            self.assertEqual(changed,sum(b!=0 for b in (0x81,0x00,0x10,0x82,0x0a)))
        for bank in ('','base/'):
            levels=gen.Table(gen.EXCEL/(bank+'levels.txt'))
            body=levels.find(levels.col('Id'),'178')
            self.assertEqual(body[levels.col('Position')],'1')
            self.assertEqual([(body[levels.col(f'Vis{i}')],body[levels.col(f'Warp{i}')]) for i in range(8)],
                             [('0','-1'),('0','-1'),('0','-1'),('179','0'),('179','1'),('0','-1'),('0','-1'),('0','-1')])
            presets=gen.Table(gen.EXCEL/(bank+'lvlprest.txt'))
            non_exp=[r for r in presets.rows if r[0].lower()!='expansion']
            self.assertEqual([int(r[presets.col('Def')]) for r in non_exp],list(range(len(non_exp))))
            for src,def_id,mask in ((24,1231,'513'),(25,1232,'1025'),(51,1255,'278529')):
                row=presets.find(presets.col('Def'),str(def_id))
                self.assertEqual(row[presets.col('Name')],f'RMAP Exterior highlands {src}')
                self.assertEqual(row[presets.col('Scan')],'1')
                self.assertEqual(row[presets.col('Dt1Mask')],mask)
            # No warp here for WarpDist to guard, so the landing pad itself must not spawn monsters.
            self.assertEqual(presets.find(presets.col('Def'),'1255')[presets.col('Populate')],'0')
            stub=presets.find(presets.col('Def'),'1256')
            self.assertEqual(stub[presets.col('Name')],'RMAP reserved highlands exit')
            self.assertEqual((stub[presets.col('LevelId')],stub[presets.col('Files')]),('0','0'))
            pinned={1311:'Azmodan Core of Arreat',1312:'Cydaea Silken Sanctum',
                    1313:'S2Arena Sanguine Reliquary',1314:'S2Arena Sundered Foundry',
                    1315:'S2Arena Shattered Spire',1316:'S2Arena Quicksilver Mirror'}
            for def_id,name in pinned.items():
                self.assertEqual(non_exp[def_id][presets.col('Def')],str(def_id))
                self.assertEqual(non_exp[def_id][presets.col('Name')],name)
        header=gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        layout_block=header.split('ExteriorLayouts[] {')[1].split('};')[0]
        layouts={int(v[0]):[int(x) for x in v] for v in re.findall(r'^ \{(\d+(?:, \d+){10})\},$',layout_block,re.M) for v in [v.split(', ')]}
        self.assertEqual(layouts[178][8:], [0, 6, 51])
        preset_block=header.split('ExteriorPresets[] {')[1].split('};')[0]
        preset_map={(int(v[0]),int(v[1])):(int(v[2]),int(v[3]))
                    for v in re.findall(r'^ \{(\d+, \d+, \d+, \d+)\},$',preset_block,re.M) for v in [v.split(', ')]}
        self.assertEqual(preset_map[(6,24)],(1231,0))
        self.assertEqual(preset_map[(6,25)],(1232,0))
        self.assertEqual(preset_map[(6,51)],(1255,0))
        self.assertIn('{ 178, 179, 0, 3, 2, -1, 0, 83 },',header)

    def test_steppes_serpent_bounds_and_azmodan_pin(self):
        steppes_cfg=next(t for t in cfg.THEMES if t['key']=='steppes')
        self.assertEqual(steppes_cfg['body_size'],(88,64))
        for bank in ('','base/'):
            levels=gen.Table(gen.EXCEL/(bank+'levels.txt'))
            row=levels.find(levels.col('Id'),'182')
            for suffix in ('','(N)','(H)'):
                self.assertEqual((int(row[levels.col('SizeX'+suffix)]),int(row[levels.col('SizeY'+suffix)])),(88,64))
        header=gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        layouts=header.split('ExteriorLayouts[] {')[1].split('};')[0]
        self.assertRegex(layouts,r'\{182, 104, 27, 88, 64, 2160, 4300, \d+, 1292, 8, 811\},')
        self.assertIn('{2160,4300,88,64}',header)

    def test_travincal_custom_courtyard_kit_contract(self):
        import travincal_rooms as tr
        for bank in ('','base/'):
            levels=gen.Table(gen.EXCEL/(bank+'levels.txt'))
            maze=gen.Table(gen.EXCEL/(bank+'lvlmaze.txt'))
            presets=gen.Table(gen.EXCEL/(bank+'lvlprest.txt'))
            body=levels.find(levels.col('Id'),'180')
            self.assertEqual((body[levels.col('DrlgType')],body[levels.col('LevelType')]),('1','22'))
            for col in ('SizeX','SizeY','SizeX(N)','SizeY(N)','SizeX(H)','SizeY(H)'):
                self.assertEqual(body[levels.col(col)],'200',col)
            for col,want in (('Intensity','0'),('Red','0'),('Green','0'),('Blue','0'),
                             ('Layer','57'),('SoundEnv','25'),('DrawEdges','0')):
                self.assertEqual(body[levels.col(col)],want,col)
            # Critters, object groups, level group, WarpDist and LOSDraw are Travincal's, not template 101's.
            travincal=levels.find(levels.col('Id'),'83')
            for col in ('cmon1','cmon2','cpct1','cpct2','LevelGroup','WarpDist','LOSDraw',
                        *(f'{c}{i}' for c in ('ObjGrp','ObjPrb') for i in range(8))):
                self.assertEqual(body[levels.col(col)],travincal[levels.col(col)],col)
            mrow=maze.find(maze.col('Level'),'180')
            for col in ('Rooms','Rooms(N)','Rooms(H)'):
                self.assertEqual(mrow[maze.col(col)],'18',col)
            self.assertEqual((mrow[maze.col('SizeX')],mrow[maze.col('SizeY')],mrow[maze.col('Merge')]),('16','16','1000'))
            # 38 courtyard presets in 1115..1152, 12 reserved stubs in 1153..1164,
            # 6 retired exterior stubs in 1257..1262, Azmodan..S2Arenas frozen at 1311..1316.
            for offset in range(tr.PRESET_COUNT):
                row=presets.find(presets.col('Def'),str(cfg.RESERVED_PREST_FIRST+offset))
                self.assertTrue(row[0].startswith('RMAP Travincal '),row[0])
                self.assertEqual((row[presets.col('SizeX')],row[presets.col('SizeY')]),('16','16'))
                self.assertEqual((row[presets.col('KillEdge')],row[presets.col('Outdoors')]),('1','1'))
                self.assertEqual(row[presets.col('Dt1Mask')],str(tr.TRAV_COURTYARD_DT1_MASK))
            for def_id in range(cfg.RESERVED_PREST_FIRST+tr.PRESET_COUNT,cfg.RESERVED_PREST_FIRST+cfg.RESERVED_PREST_COUNT):
                row=presets.find(presets.col('Def'),str(def_id))
                self.assertTrue(row[0].startswith('RMAP reserved preset '),row[0])
            for idx,def_id in enumerate(range(1257,1263),start=1):
                row=presets.find(presets.col('Def'),str(def_id))
                self.assertEqual(row[0],f'RMAP reserved travincal {idx}')
                self.assertEqual((row[presets.col('LevelId')],row[presets.col('Files')]),('0','0'))
            self.assertEqual(presets.find(presets.col('Def'),'1311')[0],'Azmodan Core of Arreat')
            self.assertEqual(presets.find(presets.col('Def'),'1312')[0],'Cydaea Silken Sanctum')

        # Obsolete outdoor travincal_65* assets must stay deleted.
        self.assertEqual(list((gen.REPO/'data/global/tiles/Maps/Exterior').glob('travincal_65*.ds1')),[])
        self.assertEqual(list((gen.REPO/'data/hd/env/preset/maps/exterior').glob('travincal_65*.json')),[])

        # Validate all 53 generated courtyard DS1 + HD files (walkability, 0x07 LOS/missile
        # wall blocking, exact 29-subtile gateways, and grounded HD scenes).
        dt1_root=Path(os.environ.get('D2R_STOCK_DATA',cfg.STOCK_DATA))/'global/tiles'
        dt1_map={}
        for rel in ('Act3/Kurast/Floors.dt1','Act3/Travincal/Floors.dt1',
                    'Act3/Travincal/Terraces.dt1','Act3/Travincal/Walls.dt1'):
            p=dt1_root/rel
            if p.exists():
                b=p.read_bytes();n,off=struct.unpack_from('<2I',b,268)
                for i in range(n):
                    o=off+96*i;ori,main,sub=struct.unpack_from('<3I',b,o+20)
                    dt1_map.setdefault((ori,main,sub),b[o+40:o+65])

        presets=gen.Table(gen.EXCEL/'lvlprest.txt')
        tiles_dir=gen.REPO/'data/global/tiles'
        hd_dir=gen.REPO/'data/hd/env/preset'
        checked=0
        for offset in range(tr.PRESET_COUNT):
            row=presets.find(presets.col('Def'),str(cfg.RESERVED_PREST_FIRST+offset))
            role=row[0].split()[2]
            label=row[0].split()[3]
            mask=(tr.DOOR_N if 'n' in label else 0)|(tr.DOOR_S if 's' in label else 0)|(tr.DOOR_E if 'e' in label else 0)|(tr.DOOR_W if 'w' in label else 0)
            for v in range(1,int(row[presets.col('Files')])+1):
                rel=row[presets.col(f'File{v}')]
                ds1=(tiles_dir/rel).read_bytes()
                hd_doc=json.loads((hd_dir/(rel[:-4].lower()+'.json')).read_bytes())
                self.assertEqual(hd_doc['type'],'Preset',rel)
                self.assertEqual(hd_doc['biomeFilename'],tr.TRAV_COURTYARD_BIOME,rel)
                ids=[e['id'] for e in hd_doc['entities']]
                self.assertEqual(len(ids),len(set(ids)),rel)
                scale=next(c for c in hd_doc['terrain']['components'] if 'scale' in c)['scale']
                self.assertAlmostEqual(scale['x']*170.0,160.0,places=3)
                self.assertAlmostEqual(scale['z']*170.0,160.0,places=3)
                for e in hd_doc['entities']:
                    trc=next((c for c in e['components'] if 'position' in c),None)
                    if trc:
                        self.assertGreaterEqual(trc['position']['y'],-0.5,f"{rel} {e['name']}")
                        self.assertLessEqual(trc['position']['y'],7.0,f"{rel} {e['name']}")
                if dt1_map:
                    w,h,layers,floor_off,fcount=exterior.layer_info(ds1)
                    self.assertEqual((w,h),(17,17),rel)
                    G=[[0]*80 for _ in range(80)]
                    for ty in range(16):
                        for tx in range(16):
                            idx=ty*w+tx
                            f0=struct.unpack_from('<I',ds1,floor_off+4*idx)[0]
                            if not (f0&255) or ((f0>>20)&63)==30 or (f0&0x20000):
                                for s in range(25): G[ty*5+s//5][tx*5+s%5]|=1
                            else:
                                fl=dt1_map[(0,(f0>>20)&63,(f0>>8)&255)]
                                for s in range(25): G[ty*5+4-s//5][tx*5+s%5]|=fl[s]
                            for c_off,t_off in layers:
                                val=struct.unpack_from('<I',ds1,c_off+4*idx)[0]
                                ori=struct.unpack_from('<I',ds1,t_off+4*idx)[0]&255
                                if val&255 and ori not in (10,11) and not (val>>31):
                                    for tt in ((ori,4) if ori==3 else (ori,)):
                                        fl=dt1_map[(tt,(val>>20)&63,(val>>8)&255)]
                                        for s in range(25): G[ty*5+4-s//5][tx*5+s%5]|=fl[s]
                    # Verify 0x07 LOS & missile blocking on all closed edges from center (40,40).
                    for flag_bit in (0x01,0x02,0x04):
                        seen={(40,40)};q=[(40,40)]
                        while q:
                            cx,cy=q.pop()
                            for nx,ny in ((cx+1,cy),(cx-1,cy),(cx,cy+1),(cx,cy-1)):
                                if 0<=nx<80 and 0<=ny<80 and (nx,ny) not in seen and not (G[ny][nx]&flag_bit):
                                    seen.add((nx,ny));q.append((nx,ny))
                        for side,bit,pts in (('N',tr.DOOR_N,[(x,0) for x in range(80)]),
                                             ('S',tr.DOOR_S,[(x,79) for x in range(80)]),
                                             ('W',tr.DOOR_W,[(0,y) for y in range(80)]),
                                             ('E',tr.DOOR_E,[(79,y) for y in range(80)])):
                            hits=[p for p in pts if p in seen]
                            if not (mask&bit):
                                self.assertEqual(hits,[],f'{rel}: bit {flag_bit} leaked to closed {side}')
                            else:
                                coords=sorted(p[0] if side in ('N','S') else p[1] for p in hits)
                                self.assertEqual(coords,list(range(26,55)),f'{rel}: open {side} bit {flag_bit}')
                checked+=1
        self.assertEqual(checked,53)
        if not dt1_map:
            self.skipTest('wall-leak and gateway checks need the extracted Act 3 DT1s '
                          '(D2R_STOCK_DATA); every other courtyard check passed')

    def test_dunes_hd_landmarks_are_distinct_grounded_and_cached(self):
        for key, rel in exterior.DUNES_HD_SOURCES.items():
            self.assertTrue((boss_rooms.STOCK_CACHE / rel).exists(), f'{key}: {rel} missing from stock cache')
        hd_dir = gen.REPO / 'data/hd/env/preset/maps/exterior'
        self.assertEqual((hd_dir / 'dunes_377_2.json').read_bytes(), (hd_dir / 'dunes_378_1.json').read_bytes())
        self.assertEqual((hd_dir / 'dunes_380_2.json').read_bytes(), (hd_dir / 'dunes_381_1.json').read_bytes())
        self.assertEqual((hd_dir / 'dunes_380_3.json').read_bytes(), (hd_dir / 'dunes_381_1.json').read_bytes())
        self.assertNotEqual((hd_dir / 'dunes_388_1_exit.json').read_bytes(), (hd_dir / 'dunes_388_1.json').read_bytes())
        for n in range(1, 5):
            arrival_bytes = (hd_dir / f'dunes_388_{n}.json').read_bytes()
            expected_berm = (hd_dir / f'dunes_404_{2 if n % 2 else 3}.json').read_bytes()
            self.assertEqual(arrival_bytes, expected_berm, f'dunes_388_{n}.json should match plain desert berm')
            arrival = json.loads(arrival_bytes)
            self.assertFalse(any(e['name'].startswith('RMAP_dunes_') for e in arrival['entities']))
            self.assertFalse(any(e['name'] == 'entrance01' for e in arrival['entities']))
        for filename, kind in (('dunes_378_1.json', 'cliffrp'),
                               ('dunes_381_1.json', 'clifflp'),
                               ('dunes_388_1_exit.json', 'exit')):
            scene = json.loads((hd_dir / filename).read_bytes())
            added = [e for e in scene['entities'] if e['name'].startswith('RMAP_dunes_')]
            spec = exterior.DUNES_HD_LANDMARKS[kind]
            expected = len(spec['braziers']) * 3 + len(spec['obelisks']) + len(spec['banners']) * 2
            self.assertEqual(len(added), expected, filename)

    def test_dunes_compact_size_warp_dist_and_cliff_population(self):
        levels = gen.Table(gen.EXCEL / 'levels.txt')
        presets = gen.Table(gen.EXCEL / 'lvlprest.txt')
        for p in gen.plan():
            if p['theme']['key'] != 'dunes':
                continue
            body = levels.find(levels.col('Id'), str(p['body_id']))
            for col in ('SizeX', 'SizeX(N)', 'SizeX(H)'):
                self.assertEqual(body[levels.col(col)], '80', col)
            for col in ('SizeY', 'SizeY(N)', 'SizeY(H)'):
                self.assertEqual(body[levels.col(col)], '64', col)
            self.assertEqual(body[levels.col('WarpDist')], '400')
        # Interior ridge cliffs populate monsters; rim 364..375 and mounds 388 stay Populate=0.
        for src in (377, 378, 380, 381, 382):
            row = presets.find(presets.col('Name'), f'RMAP Exterior dunes {src}')
            self.assertEqual(row[presets.col('Populate')], '1', row[0])
        for src in range(364, 376):
            row = presets.find(presets.col('Name'), f'RMAP Exterior dunes {src}')
            self.assertEqual(row[presets.col('Populate')], '0', row[0])
        for name in ('RMAP Exterior dunes 388', 'RMAP Exterior dunes 388 exit'):
            row = presets.find(presets.col('Name'), name)
            self.assertEqual(row[presets.col('Populate')], '0', name)

if __name__=='__main__':unittest.main()
