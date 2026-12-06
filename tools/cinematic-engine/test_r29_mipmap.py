import unittest
import numpy as np
from pbr_scene import Material,PBRScene,mip_chain,sample_material,perspective_uv_gradients

class R29Mipmaps(unittest.TestCase):
    def tex(self):
        yy,xx=np.indices((64,64));return np.repeat(((xx+yy)%2)[...,None],3,axis=2).astype(float)
    def mat(self,mini=9987,**kw):
        return Material(base_color=(1,1,1),base_texture=self.tex(),unlit=True,samplers={'base_texture':(10497,10497,9728,mini)},**kw)
    def test_linear_light_mipmap(self):
        m=self.mat();uv=np.array([[.25,.25],[.13,.37]])
        result=sample_material(m,'base_texture',uv,(np.full_like(uv,2),np.zeros_like(uv)))
        np.testing.assert_allclose(result,.5,atol=1e-6)
    def test_all_min_filters(self):
        uv=np.array([[.001,.999]])
        for mini in (9728,9729,9984,9985,9986,9987):
            m=self.mat(mini);v=sample_material(m,'base_texture',uv,(np.array([[.5,0]]),np.array([[0,.5]])))
            self.assertTrue(np.isfinite(v).all())
            if mini>=9984:np.testing.assert_allclose(v,.5,atol=1e-6)
    def test_magnification_stays_nearest(self):
        uv=np.array([[.001,.999]]);m=self.mat()
        np.testing.assert_array_equal(sample_material(m,'base_texture',uv,(uv*0,uv*0)),[[0,0,0]])
    def test_non_power_of_two_scalar(self):
        levels=mip_chain(np.full((3,7,1),.3))
        self.assertEqual([x.shape for x in levels],[(3,7,1),(1,3,1),(1,1,1)])
        np.testing.assert_allclose(levels[-1],.3,atol=1e-6)
    def test_uv_transform_footprint(self):
        m=self.mat(texture_transforms={'base_texture':{'scale':[100,100]}})
        uv=np.array([[.001,.001]])
        np.testing.assert_allclose(sample_material(m,'base_texture',uv,(np.array([[.01,0]]),np.zeros_like(uv))),.5,atol=1e-6)
    def test_perspective_derivative(self):
        xy=np.array([[0,0],[10,0],[0,10.]])
        z=np.array([1.,2.,3.]);uvs=np.array([[0.,0.],[1,0],[0,1]])
        def interpolate(x,y):
            b=np.array([1-x/10-y/10,x/10,y/10]);w=b/z;return w@uvs/w.sum(),1/w.sum()
        v,d=interpolate(3,2);dx,dy=perspective_uv_gradients(xy,z,uvs,v[None],np.array([d]))
        e=1e-5
        np.testing.assert_allclose(dx[0],(interpolate(3+e,2)[0]-interpolate(3-e,2)[0])/(2*e),atol=1e-8)
        np.testing.assert_allclose(dy[0],(interpolate(3,2+e)[0]-interpolate(3,2-e)[0])/(2*e),atol=1e-8)
    def test_renderer_minifies_checkerboard(self):
        s=PBRScene(64,64,40);s.add([[-1,-1,3],[1,-1,3],[-1,1,3]],[[0,1,2]],self.mat(),[[0,0],[32,0],[0,32]])
        im,depth=s.render(np.zeros((64,64,3),np.uint8))
        pixels=im[np.isfinite(depth)]
        self.assertGreater(len(pixels),50);self.assertLess(np.max(np.abs(pixels.astype(float)-188)),2)
    def test_alpha_shadow_minification(self):
        alpha=self.tex()[:,:,:1];m=Material(alpha_mode='MASK',alpha_cutoff=.6,alpha_texture=alpha,samplers={'alpha_texture':(10497,10497,9729,9987)})
        s=PBRScene(64,64,40,shadow_size=32);s.add([[-1,-1,3],[1,-1,3],[-1,1,3]],[[0,1,2]],m,[[0,0],[32,0],[0,32]])
        _,depth=s.render(np.zeros((64,64,3),np.uint8));shadow,_,_=s.shadow_map()
        self.assertFalse(np.isfinite(depth).any());self.assertFalse(np.isfinite(shadow).any())
