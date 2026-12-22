import unittest
import numpy as np
from liquid_surface_audit import audit_mesh, sample_frames, verify_surface_audit


def cube(z=0):
    v=np.array([[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,1],[1,0,1],[1,1,1],[0,1,1]],float)
    v[:,2]+=z
    f=np.array([[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]])
    return v,f


def torus(n=64,m=32):
    u,v=np.meshgrid(np.arange(n)*2*np.pi/n,np.arange(m)*2*np.pi/m,indexing='ij')
    r=.35;R=1.2
    points=np.stack([(R+r*np.cos(v))*np.cos(u),r*np.sin(v),(R+r*np.cos(v))*np.sin(u)],axis=-1).reshape(-1,3)
    faces=[]
    for i in range(n):
        for j in range(m):
            a=i*m+j;b=((i+1)%n)*m+j;c=((i+1)%n)*m+(j+1)%m;d=i*m+(j+1)%m
            faces.extend(((a,b,c),(a,c,d)))
    return points,np.array(faces)


class LiquidSurfaceTests(unittest.TestCase):
    def test_closed_cube_and_orientation(self):
        v,f=cube();r=audit_mesh(v,f)
        self.assertTrue(r['closedOriented']);self.assertAlmostEqual(r['volume'],1,places=12)
        self.assertEqual(r['sameComponentMultiIntervalRays'],0);self.assertEqual(r['oddCrossingRays'],0)
        self.assertEqual(r['validRays']+r['ambiguousRays'],225)
        self.assertAlmostEqual(audit_mesh(v,f[:,::-1])['volume'],1,places=12)
        f[0]=f[0,::-1];r=audit_mesh(v,f);self.assertFalse(r['closedOriented']);self.assertIsNone(r['volume'])
    def test_stacked_disconnected_droplets_are_not_one_overhang(self):
        a,f=cube();b,g=cube(2)
        r=audit_mesh(np.vstack([a,b]),np.vstack([f,g+len(a)]))
        self.assertEqual(r['vertexConnectedComponents'],2);self.assertAlmostEqual(r['volume'],2,places=12)
        self.assertGreater(r['multiIntervalRays'],100);self.assertEqual(r['sameComponentMultiIntervalRays'],0)
    def test_connected_nonheightfield_geometry(self):
        v,f=torus();r=audit_mesh(v,f)
        self.assertTrue(r['closedOriented']);self.assertEqual(r['vertexConnectedComponents'],1)
        self.assertGreater(r['sameComponentMultiIntervalRays'],30)
        self.assertEqual(r['oddCrossingRays'],0)
        self.assertLess(abs(r['volume']/(2*np.pi**2*1.2*.35**2)-1),.015)
    def test_open_invalid_and_empty(self):
        v,f=cube();r=audit_mesh(v,f[:-1]);self.assertFalse(r['closedOriented']);self.assertIsNone(r['volume'])
        with self.assertRaises(ValueError):audit_mesh(v,f+8)
        self.assertTrue(audit_mesh(np.empty((0,3)),np.empty((0,3),int))['empty'])
        with self.assertRaises(ValueError):audit_mesh(v,f,rays=26)
    def test_report_coverage_and_no_false_physical_claim(self):
        v,f=cube();doc={'frames':12,'surface_audit':True}
        rows=[dict(audit_mesh(v,f),frame=i) for i in sample_frames(12)]
        e={'surfaceAudit':{'scope':'baked mesh geometry only','physicalValidation':False,'overturningCertified':False,'samples':rows}}
        verify_surface_audit(doc,e);e['surfaceAudit']['overturningCertified']=True
        with self.assertRaises(ValueError):verify_surface_audit(doc,e)
        e['surfaceAudit']['overturningCertified']=False;rows.pop()
        with self.assertRaises(ValueError):verify_surface_audit(doc,e)

if __name__=='__main__':unittest.main()
