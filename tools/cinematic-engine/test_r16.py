import tempfile,unittest,shutil
from pathlib import Path
from unittest.mock import patch
import numpy as np
from pbr_scene import coverage,coverage_tiles,PBRScene,Material
import resource_guard as rg
import offline_ai as ai

class R16Tests(unittest.TestCase):
    def test_tile_coverage(self):
        xy=np.array([[-12.,8.],[95.,-3.],[20.,88.]])
        sl,b,m=coverage(xy,96,80)
        got=np.zeros((80,96),bool);want=got.copy();want[sl]=m
        for sl,t,mask in coverage_tiles(xy,96,80,13):
            self.assertLessEqual(max(mask.shape),13)
            got[sl]=mask
        np.testing.assert_array_equal(got,want)
    def test_tiled_render_equivalence(self):
        v=np.array([[-2,-1,2],[2,-1,2],[0,2,2]],float)
        bg=np.full((96,128,3),20,np.uint8)
        out=[]
        for tile in (16,256):
            s=PBRScene(128,96,80,shadow_size=64,tile_size=tile)
            s.add(v,[[0,1,2]],Material(base_color=(.4,.6,.8)))
            s.add(v+[0,0,-.3],[[0,1,2]],Material(alpha_mode='BLEND',opacity=.5,base_color=(.8,.2,.1)))
            out.append(s.render(bg))
        np.testing.assert_array_equal(out[0][0],out[1][0])
        np.testing.assert_allclose(out[0][1],out[1][1])
    def test_bad_tile(self):
        with self.assertRaises(ValueError):PBRScene(64,64,80,tile_size=0)
    def test_full_frame_tile_bound(self):
        xy=np.array([[-100.,-100.],[8000.,0.],[0.,8000.]])
        count=0
        for sl,b,mask in coverage_tiles(xy,3840,2160,256):
            self.assertLessEqual(mask.size,256**2);count+=mask.sum()
        self.assertEqual(count,3840*2160)
    def test_headroom(self):
        r=rg.require_ai_headroom({'freeVRAMBytes':8*rg.GIB},rg.GIB,256,256,9,ram=8*rg.GIB)
        self.assertFalse(r['peakMemoryGuaranteed'])
    def test_low_ram(self):
        with self.assertRaisesRegex(RuntimeError,'RAM'):rg.require_ai_headroom({'freeVRAMBytes':8*rg.GIB},rg.GIB,256,256,9,ram=rg.GIB)
    def test_low_vram(self):
        with self.assertRaisesRegex(RuntimeError,'VRAM'):rg.require_ai_headroom({'freeVRAMBytes':rg.GIB},rg.GIB,256,256,9,ram=8*rg.GIB)
    def test_unknown_vram(self):
        with self.assertRaisesRegex(RuntimeError,'VRAM'):rg.require_ai_headroom({},rg.GIB,256,256,9,ram=8*rg.GIB)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg absent')
    def test_draft_does_not_replace_report(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'draft.webm';p.with_suffix('.json').write_text('original')
            with self.assertRaises(FileExistsError):ai.encode_draft([Image.new('RGB',(64,64))],p,64,64,24)
            self.assertEqual(p.with_suffix('.json').read_text(),'original')
            self.assertFalse(p.exists())
