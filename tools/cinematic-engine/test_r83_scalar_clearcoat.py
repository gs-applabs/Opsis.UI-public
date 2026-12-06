import unittest
import numpy as np
from clearcoat import layer,unit
from vulkan_clearcoat import scalar_uniform,CLEARCOAT_WGSL,extend_shader


class ClearcoatTests(unittest.TestCase):
    def setUp(self):
        self.base=np.array([.04,.04,.04,1.,0.,0.,0.,0.],np.float32)

    def test_default_bytes_unchanged(self):
        self.assertEqual(self.base.tobytes(),scalar_uniform(self.base,0,.8).tobytes())

    def test_uniform_lanes_and_no_mutation(self):
        q=scalar_uniform(self.base,.75,.25)
        np.testing.assert_array_equal(q[:5],self.base[:5])
        np.testing.assert_array_equal(q[5:],[.75,.25,0])
        self.assertEqual(q.nbytes,32);self.assertEqual(self.base[5],0)

    def test_invalid_factors(self):
        for f,r in ((-1,0),(0,2),(True,0),(float('nan'),0),(1,float('inf'))):
            with self.subTest(f=f,r=r),self.assertRaises(ValueError):scalar_uniform(self.base,f,r)

    def test_invalid_uniform(self):
        for q in (self.base[:4],self.base.astype(np.float64),np.ones(8,np.float32)):
            with self.assertRaises(ValueError):scalar_uniform(q,.5,.5)

    def test_shader_patch_guard(self):
        fixture=('n*=sign;\n   if abs(i.tangent.w)>0.5 {}\n'
                 '   rgb=((diffuse+spec)*nl*visibility*2.5+0.12*base*(1.0-0.65*metal)*ao+emission+ibl)*i.factors.w;')
        candidate=extend_shader(fixture)
        self.assertIn('let coat_normal=n;',candidate)
        self.assertEqual(candidate.count('fn scalar_clearcoat('),1)
        self.assertNotIn('coat_normal',fixture)
        for bad in (fixture+fixture,fixture.replace('n*=sign;','n*=1;'),candidate):
            with self.assertRaises(ValueError):extend_shader(bad)

    def test_shader_formula_reference(self):
        # Independent float32 mirror of the new WGSL formula; not shader execution.
        rng=np.random.default_rng(83)
        n=unit(rng.normal(size=(1024,3))).astype(np.float32)
        v=unit(rng.normal(size=(1024,3))).astype(np.float32)
        l=unit(rng.normal(size=(1024,3))).astype(np.float32)
        h=unit(v+l).astype(np.float32)
        base=rng.random((1024,3)).astype(np.float32)
        refl=rng.random((1024,3)).astype(np.float32)
        s=rng.random(1024).astype(np.float32);r=rng.uniform(.15,1,1024).astype(np.float32)
        vis=rng.random(1024).astype(np.float32)
        dot=lambda a,b:np.clip(np.sum(a*b,axis=-1),0,1)
        nl,nv,nh=dot(n,l),dot(n,v),dot(n,h);a2=r**4
        d=a2/(np.float32(np.pi)*np.maximum((nh*nh*(a2-1)+1)**2,1e-10))
        k=(r+1)**2/8;g=nl/np.maximum(nl*(1-k)+k,1e-12)*nv/np.maximum(nv*(1-k)+k,1e-12)
        lobe=d*g/np.maximum(4*nl*nv,1e-8)*nl*vis*2.5
        weight=(s*(.04+.96*(1-nv)**5))[:,None]
        got=base*(1-weight)+(lobe[:,None]+refl)*weight
        expected=layer(base,n,v,l,s,r,vis,reflection=refl)
        np.testing.assert_allclose(got,expected,rtol=3e-4,atol=2e-6)
        self.assertIn('reflection_env(2.0*nv*n-v,r)*ao',CLEARCOAT_WGSL)


if __name__=='__main__':unittest.main()
