"""Run with python -m unittest discover -s scripts/mtx from the mod checkout."""
import json
import struct
import unittest
import numpy as np

import build_forge as forge


class ForgeAssets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = forge.build()

    def test_overlay_rows_and_references(self):
        rows = json.loads(self.files[forge.OVERLAY_TABLE])['records']
        for key in ('overlay', '*ID'):
            vals = [r['fields'][key] for r in rows if r['fields'].get('overlay','').startswith('mtx_')]
            self.assertEqual(len(vals),len(set(vals)))
        for name in (forge.BOOTS,forge.MOTHS,forge.CELESTIAL_RIFT):
            row, = [r for r in rows if r['fields'].get('overlay')==name]
            self.assertEqual(row['fields']['Character'],'common')
            doc = json.loads(self.files[forge.OUT/(name+'.json')])
            self.assertEqual(doc['name'],name)
            fx = doc['entities'][0]['components'][1]
            self.assertEqual(fx['filename'],doc['dependencies']['particles'][0]['path'])
            self.assertEqual(fx['hardKillOnDestroy'],name==forge.MOTHS)

    def test_molten_decal(self):
        refs = list(forge.refs(self.files[forge.MOD_DATA/forge.PART/'molten.particles']))
        for name, size in [('core',256),('tread',512)]:
            rel = forge.TEX+name+'.texture'
            self.assertIn('data/'+rel, refs)
            texture = self.files[forge.MOD_DATA/rel]
            self.assertEqual(struct.unpack_from('<4I',texture),(0x2845443c,0x0102001f,size,size))
            self.assertEqual(len(texture),44+size*size*4)
            self.assertEqual(min(texture[47::4]),0)
            self.assertGreater(max(texture[47::4]),220)
        self.assertIn('data/'+forge.TEX+'heat.texture', refs)

    def test_celestial_apertures(self):
        for suffix in ('','_right'):
            particle = self.files[forge.MOD_DATA/forge.PART/('celestial_rift'+suffix+'.particles')]
            refs = set(forge.refs(particle))
            for stem, size in [('celestial_rift_sky',512),('celestial_rift_glow',256)]:
                key = stem+suffix
                rel = forge.TEX+key+'.texture'
                self.assertIn('data/'+rel,refs)
                tex = self.files[forge.MOD_DATA/rel]
                self.assertEqual(struct.unpack_from('<4I',tex),(0x2845443c,0x0102001f,size,size))
                self.assertEqual(len(tex),44+size*size*4)
                alpha = self.pixels(key)[:,:,3]
                self.assertEqual((alpha.min(),alpha.max()),(0,255))
                self.assertFalse(alpha[[0,-1],:].any() or alpha[:,[0,-1]].any())
            self.assertIn('data/'+forge.TEX+'celestial_rift_ramp.texture',refs)
            self.assertNotIn('data/'+forge.TEX+'heat.texture',refs)
        for stem in ('celestial_rift_sky','celestial_rift_glow'):
            left,right = self.pixels(stem),self.pixels(stem+'_right')
            self.assertFalse(np.array_equal(left,right))
            self.assertFalse(np.array_equal(left[:,::-1],right))
        wake = set(forge.refs(self.files[forge.MOD_DATA/forge.PART/'celestial_rift_wake.particles']))
        for key in ('starfield','nebula','ripple','rays','drop'):
            self.assertIn('data/'+forge.TEX+'celestial_rift_'+key+'.texture',wake)

    def pixels(self,key):
        data = self.files[forge.MOD_DATA/forge.TEX/(key+'.texture')]
        w,h = struct.unpack_from('<II',data,8)
        return np.frombuffer(data,dtype=np.uint8,offset=44).reshape(h,w,4)

    def test_alternating_contact_layers(self):
        rows = json.loads(self.files[forge.OVERLAY_TABLE])['records']
        ids = set()
        for name,contact in ((forge.BOOTS,'molten_ash'),(forge.CELESTIAL_RIFT,'celestial_rift_wake')):
            for side,suffix in ((-1,''),(1,'_right')):
                key = name+suffix
                row, = [r['fields'] for r in rows if r['fields'].get('overlay')==key]
                self.assertEqual(row['Character'],'common')
                doc = json.loads(self.files[forge.OUT/(key+'.json')])
                self.assertEqual(doc['name'],key)
                paths = []
                textures = set()
                for entity in doc['entities']:
                    self.assertNotIn(entity['id'],ids)
                    ids.add(entity['id'])
                    tr,fx = entity['components']
                    self.assertGreater(side*tr['position']['x'],0.)
                    self.assertAlmostEqual(sum(v*v for v in tr['orientation'].values()),1.)
                    self.assertFalse(fx['hardKillOnDestroy'])
                    paths.append(fx['filename'])
                    part = self.files[forge.MOD_DATA.parent/fx['filename']]
                    textures.update(forge.refs(part))
                self.assertEqual(len(paths),2)
                self.assertTrue(paths[-1].endswith('/'+contact+'.particles'))
                self.assertEqual(paths,[p['path'] for p in doc['dependencies']['particles']])
                self.assertEqual(textures,{p['path'] for p in doc['dependencies']['textures']})
                self.assertFalse(any('footstep' in p.lower() or 'chronicle' in p.lower() for p in textures))

    def test_mirrored_materials_and_fades(self):
        for stem in ('tread','core','molten_normal','molten_orm'):
            expected = self.pixels(stem)[:,::-1].copy()
            if stem=='molten_normal':
                expected[:,:,3] = 255-expected[:,:,3]
            np.testing.assert_array_equal(self.pixels(stem+'_right'),expected)
        for stem in ('molten','celestial_rift'):
            fade = self.pixels(stem+'_fade')[:,:,3]
            self.assertGreater(fade[0].max(),240)
            self.assertEqual(fade[-1].max(),0)
            self.assertTrue(np.all(np.diff(fade.astype(int),axis=1)>=0))
            rays = self.pixels(stem+'_rays')[:,:,0]
            self.assertEqual(len({tile.tobytes() for row in np.split(rays,2)
                                  for tile in np.split(row,2,axis=1)}),4)
        self.assertGreater(self.pixels('celestial_rift_fade')[64,:,3].mean(),
                           self.pixels('molten_fade')[64,:,3].mean())
