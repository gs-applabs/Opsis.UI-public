import unittest
from io import BytesIO
from PIL import Image
import numpy as np
from gltf_webp import embedded_texture_source,decode_embedded_webp

class WebpTexture(unittest.TestCase):
    def setUp(self):
        self.doc={'images':[{'bufferView':0,'mimeType':'image/png'},{'bufferView':1,'mimeType':'image/webp'}]}
    def test_select_extension_over_fallback(self):
        self.assertEqual(embedded_texture_source(self.doc,{'source':0,'extensions':{'EXT_texture_webp':{'source':1}}}),(1,True))
    def test_legacy(self):
        self.assertEqual(embedded_texture_source(self.doc,{'source':0}),(0,False))
    def test_missing_and_invalid(self):
        for index in (-1,True,2,0,None):
            with self.assertRaises(ValueError):embedded_texture_source(self.doc,{'extensions':{'EXT_texture_webp':{'source':index}}})
    def test_external_rejected(self):
        self.doc['images'][1]['uri']='external.webp'
        with self.assertRaises(ValueError):embedded_texture_source(self.doc,{'extensions':{'EXT_texture_webp':{'source':1}}})
    def test_rgba_lossless(self):
        a=np.zeros((4,5,4),np.uint8);a[:]=[123,45,67,211];f=BytesIO();Image.fromarray(a).save(f,format='WEBP',lossless=True)
        np.testing.assert_array_equal(decode_embedded_webp(f.getvalue()),a[:,:,[2,1,0,3]])
    def test_bad_container(self):
        with self.assertRaises(ValueError):decode_embedded_webp(b'RIFF'+b'\x00'*4+b'WEBP')
    def test_animation_rejected(self):
        f=BytesIO();Image.new('RGB',(4,4),'red').save(f,format='WEBP',save_all=True,append_images=[Image.new('RGB',(4,4),'blue')],duration=100)
        with self.assertRaises(ValueError):decode_embedded_webp(f.getvalue())
if __name__=='__main__':unittest.main()
