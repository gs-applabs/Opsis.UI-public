import unittest
import numpy as np
from vulkan_spatial_coat import assign_uvs, spatial_uniform, extend_spatial_shader
from vulkan_composite import SHADER, batches
from pbr_scene import Material,PBRScene

class SpatialCoatTests(unittest.TestCase):
    def test_share_and_allocate(self):
        coords=[np.zeros((3,2)) for _ in range(8)]
        q=np.array([[0,0],[1,0],[0,1]],float)
        coords[2]=q
        res,slots=assign_uvs(coords,[False,False,True,False,False,False,False,False],[q,q+1,None])
        self.assertEqual(slots,[2,0,-1])
        np.testing.assert_array_equal(res[0],q+1)
        np.testing.assert_array_equal(coords[0],0)
    def test_no_lossy_fallback(self):
        coords=[np.full((3,2),i,float) for i in range(8)]
        with self.assertRaisesRegex(ValueError,'eight distinct'):
            assign_uvs(coords,[True]*8,[np.full((3,2),9.),None,None])
    def test_uniform(self):
        base=np.array([.04,.04,.04,1,0,0,0,0],np.float32)
        q=spatial_uniform(base,.8,.6,[3,4,5],.75,True)
        np.testing.assert_allclose(q[5:],[.8,.6,1,3,4,5,.75])
        self.assertEqual(q.nbytes,48)
        self.assertEqual(spatial_uniform(base,.8,.6,[3,4,5],.75,True,True)[7],3)
        self.assertEqual(spatial_uniform(base,.8,.6,[3,4,-1],1.,False,True)[7],2)
        with self.assertRaises(ValueError):spatial_uniform(base,.8,.6,[3,4,-1],1.,True)
    def test_shader_contract(self):
        shader=extend_spatial_shader(SHADER)
        for t in ('binding(18)','binding(23)','coat_uv_slots','coat_strength','coat_mapped','scalar_clearcoat'):
            self.assertIn(t,shader)
        self.assertIn('if coat_strength>0.0',shader)
        self.assertNotIn('coat_uv_slots',SHADER)
        self.assertIn('material_specular.flags.w>=2.0 && abs(i.tangent.w)',shader)
    def test_batches_real_maps(self):
        s=PBRScene(64,64,50,shadow_size=32)
        strength=np.array([[[0.,1.,1.],[1.,1.,1.]]])
        rough=np.array([[[1.,.2,1.],[1.,.8,1.]]])
        normal=np.array([[[.5,.5,1.],[.7,.5,1.]]])
        m=Material(clearcoat_factor=.7,clearcoat_roughness=.4,clearcoat_texture=strength,
            clearcoat_roughness_texture=rough,clearcoat_normal_texture=normal,
            texture_transforms={'clearcoat_roughness_texture':{'offset':[.25,0]}})
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],m,[[0,0],[1,0],[.5,1]])
        with self.assertRaises(ValueError):batches(s,include_specular=True,include_maps=True,include_clearcoat=True)
        b,budget=batches(s,include_specular=True,include_maps=True,include_clearcoat=True,include_spatial_coat=True)
        self.assertEqual(len(b[0][1]),11)
        self.assertEqual(b[0][-1].nbytes,48)
        self.assertGreater(budget,b[0][0].nbytes)
        self.assertNotEqual(b[0][-1][8],b[0][-1][9])

if __name__=='__main__':unittest.main()
