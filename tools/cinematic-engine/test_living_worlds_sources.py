"""Bounded offline source/projection regression; real downloads are separate."""
import hashlib
import json
import unittest
import numpy as np
from PIL import Image
from living_worlds_sources import select_panorama,receipt,project,layer_masks,SOURCES


class LivingWorldSourceTests(unittest.TestCase):
    def setUp(self):
        self.data=b'fixture only'
        self.item={'url':'https://dl.polyhaven.org/file/example.jpg','size':len(self.data),
                   'md5':hashlib.md5(self.data,usedforsecurity=False).hexdigest()}
    def test_explicit_sources(self):
        self.assertEqual(len(SOURCES),3)
        self.assertEqual(len({x[0] for x in SOURCES.values()}),3)
    def test_map_contract(self):
        for doc in ({'tonemapped':self.item},{'message':'OK','data':{'Tonemapped':self.item}}):
            self.assertEqual(select_panorama(doc)[1],len(self.data))
        for doc in ({'hdri':{}},{'tonemapped':None},{'tonemapped':self.item,'Tonemapped':self.item}):
            with self.assertRaises(ValueError):select_panorama(doc)
    def test_digest_and_scope(self):
        raw=json.dumps({'tonemapped':self.item}).encode()
        r=receipt('rain-on-glass',raw,self.data)
        self.assertEqual(r['sha256'],hashlib.sha256(self.data).hexdigest())
        self.assertFalse(r['approved']);self.assertFalse(r['installerEligible'])
        with self.assertRaisesRegex(ValueError,'checksum'):receipt('rain-on-glass',raw,b'changed')
    def test_projection_is_bounded_and_directional(self):
        rgb=np.zeros((128,256,3),np.uint8);rgb[:,:128,0]=255;rgb[:,128:,2]=255
        p=Image.fromarray(rgb)
        a=project(p,160,90,90,0);b=project(p,160,90,-90,0)
        self.assertEqual(a.shape,(90,160,3));self.assertNotEqual(int(a[:,:,0].mean()),int(b[:,:,0].mean()))
        with self.assertRaises(ValueError):project(p,4000,90,0,0)
    def test_rain_and_snow_masks_have_independent_periods(self):
        rgb=np.zeros((90,160,3),np.uint8)
        for kind in ('rain','snow'):
            layers=layer_masks(rgb,kind)
            self.assertEqual([x[2]['phenomenon']['cycles'] for x in layers],[3,4])
            for _,m,_ in layers:self.assertEqual(m.shape,(90,160));self.assertGreater(int(m.max()),0)
    def test_grass_mask_blocks_unusable_camera(self):
        rgb=np.zeros((90,160,3),np.uint8)
        with self.assertRaises(ValueError):layer_masks(rgb,'grass')
        rgb[52:,:,1]=160
        _,mask,layer=layer_masks(rgb,'grass')[0]
        self.assertFalse(mask[:40].any());self.assertGreater(int(mask.max()),0)
        self.assertEqual(layer['second_half_scale'],.65)


if __name__=='__main__':unittest.main()
