"""Offline contract tests. Real provider acquisition runs in the review job."""
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image
from polyhaven_review import API, acquire, load, pick, floor_tile


class PolyHavenReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        im=Image.fromarray(np.tile(np.arange(2048,dtype=np.uint8),(2048,1))).convert('RGB')
        buf=io.BytesIO();im.save(buf,format='JPEG');self.data=buf.getvalue()
        self.item={'url':'https://dl.polyhaven.org/file/wood_floor_diff_2k.jpg',
                   'size':len(self.data),'md5':hashlib.md5(self.data,usedforsecurity=False).hexdigest()}
    def metadata(self):
        return json.dumps({'Diffuse':{'2k':{'jpg':self.item}}}).encode()
    def reader(self,url,limit):
        return self.metadata() if url==API else self.data
    def test_acquire_and_offline_load(self):
        path=self.root/'cache'
        doc=acquire(path,self.reader)
        image,receipt=load(path)
        self.assertEqual(image.size,(2048,2048));self.assertEqual(receipt,doc)
        self.assertFalse(doc['approved']);self.assertFalse(doc['installerEligible'])
        with self.assertRaises(FileExistsError):acquire(path,self.reader)
    def test_legacy_and_wrapped_map_names(self):
        for label in ('diff','Diffuse','diffuse'):
            tree={label:{'2k':{'JPG':self.item}}}
            for doc in (tree,{'message':'OK','data':tree}):
                with self.subTest(label=label,doc=doc):
                    self.assertEqual(pick(doc)[0],self.item['url'])
    def test_missing_or_ambiguous_diffuse_map(self):
        for doc in ({'Rough':{}},{'diff':{},'Diffuse':{}},{'message':'error','data':{}},{'Diffuse':{'2k':{'png':self.item}}}):
            with self.subTest(doc=doc):
                with self.assertRaises(ValueError):pick(doc)
    def test_provider_mismatch(self):
        self.item['md5']='0'*32
        with self.assertRaisesRegex(ValueError,'checksum'):acquire(self.root/'cache',self.reader)
        self.assertFalse((self.root/'cache').exists())
    def test_unsafe_url(self):
        self.item['url']='https://example.invalid/texture.jpg'
        with self.assertRaisesRegex(ValueError,'host'):pick(json.loads(self.metadata()))
    def test_changed_offline_asset(self):
        path=self.root/'cache';acquire(path,self.reader)
        (path/'wood_floor_diff_2k.jpg').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'digest'):load(path)
    def test_floor_projection_has_texture_and_correct_extent(self):
        path=self.root/'cache';acquire(path,self.reader)
        image,_=load(path);tile,top=floor_tile(image,480,270)
        self.assertEqual(tile.size,(480,270-top))
        self.assertGreater(np.asarray(tile).std(),1)


if __name__=='__main__':unittest.main()
