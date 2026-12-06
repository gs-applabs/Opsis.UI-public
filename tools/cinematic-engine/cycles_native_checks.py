import json,tempfile,unittest
from pathlib import Path
from PIL import Image,ImageChops
from cycles_scene import render
from test_r26_cycles import fixture
class CyclesNative(unittest.TestCase):
    def test_multiple_mesh_glass_paths(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);d=fixture();a=p/"glass-scene.json";a.write_text(json.dumps(d));r=render(a,p/"glass.webp",width=96,height=64,samples=8)
            self.assertEqual(r["deviceEvidence"]["glassObjects"],2)
            d["objects"][0]["glass"]=False;d["objects"][1]["glass"]=False;b=p/"opaque-scene.json";b.write_text(json.dumps(d));q=render(b,p/"opaque.webp",width=96,height=64,samples=8)
            self.assertNotEqual(r["sha256"],q["sha256"])
            with Image.open(p/"glass.webp") as x,Image.open(p/"opaque.webp") as y:self.assertIsNotNone(ImageChops.difference(x.convert("RGB"),y.convert("RGB")).getbbox())
    def test_animated_webm(self):
        from cycles_animation import render_animation
        from test_r27_animation import animation
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);spec=p/"input.json";spec.write_text(json.dumps(animation()))
            r=render_animation(spec,p/"animated.webm",width=96,height=64,samples=4)
            self.assertEqual(r["decodedFrames"],4);self.assertEqual(r["cadence"]["timestampCount"],4)
            self.assertGreater(len(set(r["nativeFrameSHA256"])),1)
            self.assertFalse(r["approved"])
    def test_three_sequential_glass_meshes(self):
        from copy import deepcopy
        from PIL import ImageStat
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);d=fixture();base=deepcopy(d["objects"][0])
            d["camera"]={"position":[0,-7,0],"target":[0,0,0]}
            d["objects"]=[]
            for y in (-1.4,0,1.4):
                o=deepcopy(base);o["position"]=[0,y,0];o["color"]=[.95,.98,1];o["vertices"]=[[x,yy*.35,z] for x,yy,z in o["vertices"]];d["objects"].append(o)
            backdrop=deepcopy(base);backdrop.update(position=[0,2.4,0],glass=False,color=[.9,.15,.1]);d["objects"].append(backdrop)
            d["lights"]=[{"position":[2,-3,3],"power":800},{"position":[-2,2,2],"power":600}]
            def draw(spec,name):
                source=p/(name+"-scene.json");source.write_text(json.dumps(spec))
                result=render(source,p/(name+".webp"),width=96,height=96,samples=16)
                with Image.open(p/(name+".webp")) as im:return result,im.convert("RGB")
            original,img=draw(d,"three-glass")
            self.assertEqual(original["deviceEvidence"]["glassObjects"],3)
            for i in range(3):
                changed=deepcopy(d);changed["objects"][i]["glass"]=False
                result,other=draw(changed,"opaque-"+str(i))
                self.assertEqual(result["deviceEvidence"]["glassObjects"],2)
                self.assertGreater(sum(ImageStat.Stat(ImageChops.difference(img,other)).mean)/3,.05)
if __name__=="__main__":unittest.main(verbosity=2)
