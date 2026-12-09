"""Real optional backend tests; deliberately separate from CPU-only unittest discovery."""
import unittest,tempfile,json
from pathlib import Path
import numpy as np
from bullet_backend import BulletClip
class BulletNative(unittest.TestCase):
    def test_compound_rotation(self):
        body={"position":[0,3,0],"angular_velocity":[0,0,2],"shapes":[{"type":"box","half_extents":[.3,.15,.2]},{"type":"sphere","radius":.2,"offset":[.4,0,0]}]}
        c=BulletClip(2,[body],pingpong=True)
        p0,r0=c.pose(0,0);p1,r1=c.pose(.5,0);p2,r2=c.pose(2,0)
        np.testing.assert_allclose(p0,p2);np.testing.assert_allclose(r0,r2)
        self.assertLess(p1[1],p0[1]);self.assertGreater(np.linalg.norm(r1-r0),.1)
        np.testing.assert_allclose(r1.T@r1,np.eye(3),atol=1e-9)
    def test_floor_friction(self):
        body={"position":[0,.51,0],"velocity":[2,0,0],"friction":1,"shapes":[{"type":"box"}]}
        c=BulletClip(2,[body])
        self.assertGreater(c.cache[-1,0,1],.45)
        self.assertLess(abs(c.cache[-1,0,0]-c.cache[-20,0,0]),.2)
    def test_independent_repeat(self):
        b=[{"position":[0,1,0],"shapes":[{"type":"sphere","radius":.2}]}]
        a=BulletClip(1,b);c=BulletClip(1,b)
        np.testing.assert_allclose(a.cache,c.cache,atol=1e-9)
    def test_scene_integration(self):
        import cv2 as cv
        from test_r5 import item
        from plate import PlateScene
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);bg=p/'b.png';mesh=p/'m.obj';recipe=p/'r.json'
            cv.imwrite(str(bg),np.zeros((96,128,3),np.uint8))
            mesh.write_text('v -.3 0 0\nv .3 0 0\nv 0 .4 .1\nf 1 2 3\n')
            body={"position":[0,.4,0],"angular_velocity":[0,0,2],"shapes":[{"type":"box","half_extents":[.15,.15,.15]}]}
            recipe.write_text(json.dumps({"plate":item(bg),"contact_clips":{"c":{"backend":"bullet","bodies":[body],"pingpong":True}},"layers":[{"mode":"static_mesh","asset":item(mesh),"shared_depth":True,"pbr":{"base_color":[.8,.2,.1]},"position":[0,0,3],"focal":80,"contact_body":{"clip":"c","index":0}}]}))
            s=PlateScene(recipe,128,96,2)
            a=s.frame(0);self.assertGreater(a.sum(),0);self.assertFalse(np.array_equal(a,s.frame(.4)));np.testing.assert_array_equal(a,s.frame(2))
    def test_multibody_stack(self):
        bodies=[{"position":[0,.51+i*1.04,0],"shapes":[{"type":"box"}],"friction":.9} for i in range(5)]
        bodies.append({"position":[-2,.55,0],"velocity":[3,0,0],"shapes":[{"type":"sphere","radius":.5}],"mass":2})
        c=BulletClip(3,bodies);d=BulletClip(3,bodies)
        self.assertTrue(np.isfinite(c.cache).all());np.testing.assert_allclose(c.cache,d.cache,atol=1e-8)
        self.assertGreater(c.cache[:,:,1].min(),.25)
        self.assertGreater(np.max(np.linalg.norm(c.cache[-1]-c.cache[0],axis=1)),.5)
        for i in range(len(bodies)):
            _,R=c.pose(1.37,i);np.testing.assert_allclose(R.T@R,np.eye(3),atol=1e-9)
if __name__=="__main__":unittest.main(verbosity=2)
