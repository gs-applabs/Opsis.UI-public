import io,unittest,zipfile
from reviewed_esrgan_model import extract
def archive(files):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        for name,data in files:z.writestr(name,data)
    return b.getvalue()
class ESRGANSourceTests(unittest.TestCase):
    def test_extract_only_selected_model(self):
        d=archive([('package/models/realesr-animevideov3-x2.param','7767517\n1 2\nfixture'),
                   ('package/models/realesr-animevideov3-x2.bin',b'fixture'),('package/realesrgan-ncnn-vulkan',b'never extract')])
        self.assertEqual(set(extract(d)),{'realesr-animevideov3-x2.param','realesr-animevideov3-x2.bin'})
    def test_reject_incomplete_or_unsafe(self):
        for entries in [[('models/realesr-animevideov3-x2.bin',b'fixture')],[('../models/realesr-animevideov3-x2.bin',b'fixture')],[('models/realesr-animevideov3-x2.param','bad'),('models/realesr-animevideov3-x2.bin',b'fixture')]]:
            with self.assertRaises(ValueError):extract(archive(entries))
if __name__=='__main__':unittest.main()
