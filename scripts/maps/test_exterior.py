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
            if override and 'sources' in override:
                self.assertEqual(int(row['Files']),len(override['sources']),row['Name'])
                for unused in range(len(override['sources'])+1,7):
                    self.assertEqual(row[f'File{unused}'],'0',f"{row['Name']} File{unused}")
            for i in range(1,int(row['Files'])+1):
                rel=row[f'File{i}'].replace('\\','/')
                data=(gen.REPO/'data/global/tiles'/rel).read_bytes()
                if (theme,source,variant)==('travincal','654',[]):
                    (stairs,)=exterior.objects(data)[1]
                    self.assertEqual(stairs[2:],exterior.TRAVINCAL_STAIRS['door'][2:])
                elif (theme,source,variant)==('steppes','811',['exit']):
                    kept=exterior.objects(data)[1]
                    self.assertTrue(kept,rel)
                    classes={act5_objs[r[1]] for r in kept}
                    self.assertTrue(classes.issubset(set(exterior.STEPPES_EXIT_OBJECTS.values())),classes)
                    self.assertNotIn('WaypointOutsideAct4',classes)
                else:self.assertEqual(exterior.objects(data)[1],[])
                self.assertEqual(struct.unpack_from('<I',data,12)[0],4)
                if theme=='travincal' and not variant:
                    source_rel=original[table.col('File1')].replace('\\','/')
                else:
                    source_rel=exterior.override_source_rel(table,original,override,i)
                cleaned_lavans=(theme=='infernal' and source=='848' and not variant
                                and source_rel.lower()=='act4/expansion/lavans.ds1')
                role=variant[0] if variant else None
                dunes_kind=exterior.dunes_hd_kind(theme,int(source),role,source_rel)
                hd=gen.REPO/'data/hd/env/preset'/(rel[:-4].lower()+'.json')
                stock_hd=boss_rooms._stock('hd/env/preset/'+source_rel[:-4].lower()+'.json').read_bytes()
                trav_hd_plugs=exterior.TRAVINCAL_VARIANTS[i]['hd_plugs'].get(int(source),()) if (theme=='travincal' and not variant) else ()
                if theme=='travincal' and not variant and (source=='657' or trav_hd_plugs):
                    before=json.loads(stock_hd);after=json.loads(hd.read_bytes())
                    removed_ids={eid for pk in trav_hd_plugs for eid in exterior.TRAVINCAL_HD_PLUGS[pk][1]}
                    kept_before=[e for e in before['entities'] if e['id'] not in removed_ids]
                    expected_added=(4 if source=='657' else 0)+sum(
                        len(targets) for pk in trav_hd_plugs for _,_,targets in exterior.TRAVINCAL_HD_PLUGS[pk][2])
                    self.assertEqual(after['entities'][:-expected_added],kept_before,rel)
                    for k in before:
                        if k!='entities':self.assertEqual(after[k],before[k])
                    self.assertEqual(len({e['id'] for e in after['entities']}),len(after['entities']))
                    added=after['entities'][-expected_added:]
                    for e in added:
                        self.assertGreaterEqual(e['id'],0x7f000000,rel)
                        self.assertTrue(e['name'].startswith(('RMAP_closed_causeway_','RMAP_trav_plug_')),e['name'])
                        self.assertIn('PhysicsBodyDefinitionComponent',[c['type'] for c in e['components']])
                elif (theme,source,variant)==('steppes','811',['exit']):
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
                # Except for intentional marker/plug/seal edits, all terrain layers stay
                # identical. Every removed object was campaign-owned.
                stock=boss_rooms._stock('global/tiles/'+source_rel).read_bytes()
                trav_ds1_edited=(theme=='travincal' and not variant and (
                    source=='657'
                    or exterior.travincal_variant_marker(int(source),i) is not None
                    or (source=='654' and exterior.TRAVINCAL_VARIANTS[i]['close_gates'])
                    or int(source) in exterior.TRAVINCAL_VARIANTS[i]['ds1_plugs']
                    or int(source) in exterior.TRAVINCAL_VARIANTS[i]['seal_floors']
                ))
                if not variant and not trav_ds1_edited:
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

    def test_travincal_causeway_is_closed_before_stairs(self):
        for variant in range(1,exterior.TRAVINCAL_VARIANT_COUNT+1):
            data=(gen.REPO/f'data/global/tiles/Maps/Exterior/travincal_657_{variant}.ds1').read_bytes()
            width,_,layers,floor,_=exterior.layer_info(data)
            cells,types=layers[0]
            for x in (14,15,16):
                at=4*(24*width+x)
                self.assertEqual(struct.unpack_from('<I',data,cells+at)[0],0x1f00081)
                self.assertEqual(struct.unpack_from('<I',data,types+at)[0],2)
                self.assertTrue(struct.unpack_from('<I',data,floor+at)[0]&0x20000)
            if variant in (1,2,3):
                self.assertEqual(list(exterior.warp_markers(data)),[(15,27,6)])
            else:
                self.assertEqual(list(exterior.warp_markers(data)),[])
                ne=(gen.REPO/f'data/global/tiles/Maps/Exterior/travincal_655_{variant}.ds1').read_bytes()
                self.assertEqual(list(exterior.warp_markers(ne)),[(10,11,6)])
        for source in (390,391):
            closed=(gen.REPO/f'data/global/tiles/Maps/Exterior/dunes_{source}_1.ds1').read_bytes()
            self.assertEqual(list(exterior.warp_markers(closed)),[])

    def test_travincal_stairs_open_the_warden_warp(self):
        # lvlwarp 64 is NoInteract: without an OpenWarp object on TravN's
        # slot-0 tile the body had no way into the arena (2026-10-12).
        warps=gen.Table(gen.EXCEL/'lvlwarp.txt');levels=gen.Table(gen.EXCEL/'levels.txt')
        self.assertEqual(warps.find(warps.col('Id'),'64')[warps.col('NoInteract')],'1')
        presets=gen.Table(gen.EXCEL/'objpreset.txt')
        act5={r[presets.col('Index')]:r[presets.col('ObjectClass')] for r in presets.rows if r[presets.col('Act')]=='5'}
        objects=gen.Table(gen.EXCEL/'objects.txt')
        row=objects.find(objects.col('Class'),'UnfoldingStairRight')
        self.assertEqual([row[objects.col(c)] for c in ('Selectable0','OpenWarp','InitFn')],['1','1','0'])
        for variant in range(1,exterior.TRAVINCAL_VARIANT_COUNT+1):
            data=(gen.REPO/f'data/global/tiles/Maps/Exterior/travincal_654_{variant}.ds1').read_bytes()
            self.assertEqual(list(exterior.warp_markers(data)),[(15,17,0)])
            (stairs,)=exterior.objects(data)[1]
            self.assertEqual(act5[str(stairs[1])],'UnfoldingStairRight')
        for p in gen.plan():
            if p['theme']['key']!='travincal':continue
            body=levels.find(levels.col('Id'),str(p['body_id']))
            self.assertEqual((body[levels.col('Vis0')],body[levels.col('Warp0')]),(str(p['boss_id']),'64'))

    def test_synthetic_markers_never_request_missing_dt1_art(self):
        warps=gen.Table(gen.EXCEL/'lvlwarp.txt')
        hidden=warps.find(warps.col('Id'),'83')
        self.assertEqual(hidden[warps.col('LitVersion')],'0')
        paths=[gen.REPO/f'data/global/tiles/Maps/Exterior/travincal_{piece}_{variant}.ds1'
               for variant,spec in exterior.TRAVINCAL_VARIANTS.items()
               for piece,_ in [spec['marker']]]
        for path in paths:
            data=path.read_bytes();w,h,layers=exterior.wall_layers(data)
            found=0
            for cells,types in layers:
                for i in range(w*h):
                    cell=struct.unpack_from('<I',data,cells+4*i)[0]
                    kind=struct.unpack_from('<I',data,types+4*i)[0]&255
                    if cell&255 and kind in (10,11) and (cell>>20)&63 in (6,7):
                        self.assertTrue(cell&0x80000000,path.name)
                        found+=1
            self.assertEqual(found,1,path.name)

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
        self.assertEqual(slots((tiles/'highlands_51_1.ds1').read_bytes()),{5})
        self.assertEqual(slots((tiles/'highlands_51_2.ds1').read_bytes()),{6})
        self.assertFalse((tiles/'highlands_52_1_exit.ds1').exists())
        for variant,spec in exterior.TRAVINCAL_VARIANTS.items():
            entry_piece=spec['marker'][0]
            self.assertEqual(slots((tiles/f'travincal_654_{variant}.ds1').read_bytes()),{0})
            self.assertEqual(slots((tiles/f'travincal_{entry_piece}_{variant}.ds1').read_bytes()),{6})
            for source in range(653,659):
                if source not in (654,entry_piece):
                    self.assertEqual(slots((tiles/f'travincal_{source}_{variant}.ds1').read_bytes()),set())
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
        self.assertEqual(list(exterior.warp_markers((tiles/'highlands_51_1.ds1').read_bytes())),[(3,4,5)])
        self.assertEqual(list(exterior.warp_markers((tiles/'highlands_51_2.ds1').read_bytes())),[(3,4,6)])
        for bank in ('','base/'):
            levels=gen.Table(gen.EXCEL/(bank+'levels.txt'))
            body=levels.find(levels.col('Id'),'178')
            self.assertEqual([(body[levels.col(f'Vis{i}')],body[levels.col(f'Warp{i}')]) for i in range(8)],
                             [('0','-1'),('0','-1'),('0','-1'),('179','0'),('179','1'),('178','2'),('178','3'),('0','-1')])
            presets=gen.Table(gen.EXCEL/(bank+'lvlprest.txt'))
            non_exp=[r for r in presets.rows if r[0].lower()!='expansion']
            self.assertEqual([int(r[presets.col('Def')]) for r in non_exp],list(range(len(non_exp))))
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
        self.assertEqual(preset_map[(6,51)],(1255,1))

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

    def test_travincal_seeded_variants_contract(self):
        presets=gen.Table(gen.EXCEL/'lvlprest.txt')
        levels=gen.Table(gen.EXCEL/'levels.txt')
        obj_presets=gen.Table(gen.EXCEL/'objpreset.txt')
        act5={int(r[obj_presets.col('Index')]):r[obj_presets.col('ObjectClass')]
              for r in obj_presets.rows if r[obj_presets.col('Act')]=='5'}
        self.assertEqual(presets.find(presets.col('Def'),'1311')[0],'Azmodan Core of Arreat')
        trav_body=levels.find(levels.col('Id'),'180')
        for col in ('MonDen','MonDen(N)','MonDen(H)'):
            self.assertEqual(trav_body[levels.col(col)],'1170')
        header=gen.DEFAULT_PLUGIN_HEADER.read_text(encoding='utf-8')
        ext_block=header.split('ExteriorPresets[] {',1)[1].split('};',1)[0]
        ext_warps={int(m.group(1)):int(m.group(2))
                   for m in re.finditer(r'\{7, (\d+), \d+, (\d+)\}',ext_block)}
        for source in range(653,659):
            row=presets.find(presets.col('Name'),f'RMAP Exterior travincal {source}')
            self.assertEqual(row[presets.col('Files')],'4',row[0])
            for v in range(1,5):
                self.assertEqual(row[presets.col(f'File{v}')],f'Maps/Exterior/travincal_{source}_{v}.ds1')
            for v in (5,6):
                self.assertEqual(row[presets.col(f'File{v}')],'0')
            # ExteriorPresets.warps marks self-linked arrival landings only (655, 657);
            # 654 carries the boss exit warp so Scan=1 while warps=0.
            self.assertEqual(ext_warps[source],int(source in (655,657)),source)
            if source in (654,655,657):
                self.assertEqual(row[presets.col('Scan')],'1',row[0])
        tiles=gen.REPO/'data/global/tiles/Maps/Exterior'
        hd_dir=gen.REPO/'data/hd/env/preset/maps/exterior'
        for v in range(1,5):
            spec=exterior.TRAVINCAL_VARIANTS[v]
            self.assertEqual(list(exterior.warp_markers((tiles/f'travincal_653_{v}.ds1').read_bytes())),[],f'653 v{v}')
            north=(tiles/f'travincal_654_{v}.ds1').read_bytes()
            self.assertEqual(list(exterior.warp_markers(north)),[(15,17,0)],f'654 v{v}')
            (stairs,)=exterior.objects(north)[1]
            self.assertEqual(act5[stairs[1]],'UnfoldingStairRight',f'654 v{v}')
            slot6_pieces=[]
            for source in range(655,659):
                data=(tiles/f'travincal_{source}_{v}.ds1').read_bytes()
                w,h,layers,floors,fcount=exterior.layer_info(data)
                markers=list(exterior.warp_markers(data))
                slot6=[m for m in markers if m[2]==6]
                self.assertEqual(len(slot6),len(markers),f'{source} v{v}')
                if slot6:
                    self.assertEqual(len(slot6),1)
                    mx,my,_=slot6[0];at=4*(my*w+mx)
                    hidden_hits=[struct.unpack_from('<I',data,c+at)[0] for c,t in layers
                                 if struct.unpack_from('<I',data,t+at)[0]&255 in (10,11)
                                 and ((struct.unpack_from('<I',data,c+at)[0]>>20)&63)==6]
                    self.assertEqual(hidden_hits,[0x80000081|(6<<20)])
                    slot6_pieces.append(source)
            self.assertEqual(slot6_pieces,[spec['marker'][0]],f'v{v}')
            for source in range(653,659):
                hd_doc=json.loads((hd_dir/f'travincal_{source}_{v}.json').read_bytes())
                self.assertEqual(hd_doc['type'],'Preset')
                ids=[e['id'] for e in hd_doc['entities']]
                self.assertEqual(len(ids),len(set(ids)),f'{source} v{v} duplicate HD IDs')

    def test_dunes_hd_landmarks_are_distinct_grounded_and_cached(self):
        for key, rel in exterior.DUNES_HD_SOURCES.items():
            self.assertTrue((boss_rooms.STOCK_CACHE / rel).exists(), f'{key}: {rel} missing from stock cache')
        hd_dir = gen.REPO / 'data/hd/env/preset/maps/exterior'
        self.assertEqual((hd_dir / 'dunes_377_2.json').read_bytes(), (hd_dir / 'dunes_378_1.json').read_bytes())
        self.assertEqual((hd_dir / 'dunes_380_2.json').read_bytes(), (hd_dir / 'dunes_381_1.json').read_bytes())
        self.assertEqual((hd_dir / 'dunes_380_3.json').read_bytes(), (hd_dir / 'dunes_381_1.json').read_bytes())
        self.assertNotEqual((hd_dir / 'dunes_388_1_exit.json').read_bytes(), (hd_dir / 'dunes_388_1.json').read_bytes())
        for n in range(1, 5):
            arrival = json.loads((hd_dir / f'dunes_388_{n}.json').read_bytes())
            self.assertFalse(any(e['name'].startswith('RMAP_dunes_') for e in arrival['entities']))
        for filename, kind in (('dunes_378_1.json', 'cliffrp'),
                               ('dunes_381_1.json', 'clifflp'),
                               ('dunes_388_1_exit.json', 'exit')):
            scene = json.loads((hd_dir / filename).read_bytes())
            added = [e for e in scene['entities'] if e['name'].startswith('RMAP_dunes_')]
            spec = exterior.DUNES_HD_LANDMARKS[kind]
            expected = len(spec['braziers']) * 3 + len(spec['obelisks']) + len(spec['banners']) * 2
            self.assertEqual(len(added), expected, filename)

if __name__=='__main__':unittest.main()
