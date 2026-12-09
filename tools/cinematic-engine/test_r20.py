import tempfile,unittest,json,hashlib
from pathlib import Path
import cv2 as cv
import numpy as np
from combustion import Combustion,FireLoop,project_fire
from optics import snell,slab_mapping,refract_slab,plane_hit
from plate import PlateScene
from morph_external_check import run as morph_run

class R20Tests(unittest.TestCase):
    def test_no_ignition(self):
        f=Combustion((8,8,8));s=np.ones(f.shape,np.float32)
        f.step(s,np.zeros_like(s))
        self.assertEqual(float(f.heat.max()),0);self.assertEqual(float(f.rho.max()),0)
        self.assertGreater(f.fuel.sum(),0)
    def test_reaction(self):
        f=Combustion((8,8,8));f.fuel[:]=1;f.heat[:]=1
        b=f.react(np.zeros(f.shape),np.zeros(f.shape))
        self.assertGreater(b.sum(),0);np.testing.assert_allclose(f.fuel+b,1,atol=1e-6)
        self.assertGreater(f.heat.mean(),1);self.assertGreater(f.rho.mean(),0)
    def test_transport(self):
        f=Combustion((8,8,8));s=np.zeros(f.shape,np.float32);s[3:5,5:7,3:5]=2
        for _ in range(20):q=f.step(s)
        self.assertGreater(q[0].sum(),0);self.assertGreater(q[1].sum(),0);self.assertLess(f.u[1].mean(),0)
        self.assertTrue(np.isfinite(q).all())
    def test_fire_emission_heat_not_density(self):
        q=np.zeros((2,8,8,8));q[0]=1
        a,e=project_fire(q);self.assertGreater(a.sum(),0);self.assertEqual(e.sum(),0)
        q[1]=2;self.assertGreater(project_fire(q)[1].sum(),0)
    def test_fire_loop(self):
        a=FireLoop((8,8,8),16,2);b=FireLoop((8,8,8),16,2)
        np.testing.assert_array_equal(a.cache,b.cache)
        np.testing.assert_array_equal(a.sample(0,30),a.sample(30,30))
        self.assertFalse(np.array_equal(a.sample(0,30),a.sample(15,30)))
    def test_fire_budget(self):
        with self.assertRaises(ValueError):FireLoop((64,64,64),120)
    def test_snell(self):
        r,t=snell([.5,0,np.sqrt(.75)],[0,0,-1],1,1.5)
        self.assertFalse(t);self.assertAlmostEqual(r[0],1/3)
    def test_internal_reflection(self):
        r,t=snell([.9,0,np.sqrt(.19)],[0,0,-1],1.5,1)
        self.assertTrue(t);self.assertLess(r[2],0)
    def test_plane_hit(self):
        r,ok=plane_hit(np.zeros(3),np.array([[0,0,1.],[1,0,0.]]),np.array([0,0,2.]),np.array([0,0,1.]))
        np.testing.assert_array_equal(ok,[True,False]);np.testing.assert_array_equal(r[0],[0,0,2])
    def test_identity_glass(self):
        mx,my,_=slab_mapping(64,48,100,2,.4,5,1,[.1,0,1])
        y,x=np.mgrid[:48,:64];np.testing.assert_allclose(mx,x,atol=1e-5);np.testing.assert_allclose(my,y,atol=1e-5)
    def test_refraction_displacement(self):
        mx,my,valid=slab_mapping(64,48,100,2,.6,5,1.5,[.1,0,1])
        self.assertTrue(valid[24,32]);self.assertGreater(abs(mx[24,32]-32),.1)
    def test_mask_and_loop(self):
        a=np.random.default_rng(42).integers(0,256,(48,64,3),np.uint8);m=np.ones((48,64),np.float32)
        np.testing.assert_array_equal(refract_slab(a,m*0,0,30),a)
        np.testing.assert_array_equal(refract_slab(a,m,0,30),refract_slab(a,m,30,30))
        self.assertFalse(np.array_equal(a,refract_slab(a,m,0,30)))
    def test_integration(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);a=np.random.default_rng(7).integers(0,180,(48,64,3),np.uint8)
            cv.imwrite(str(p/'bg.png'),a);cv.imwrite(str(p/'mask.png'),np.full((48,64,3),255,np.uint8))
            def item(n):return {'path':n,'sha256':hashlib.sha256((p/n).read_bytes()).hexdigest(),'license':'synthetic','provenance':'local fixture'}
            (p/'r.json').write_text(json.dumps({'plate':item('bg.png'),'layers':[{'mode':'glass_slab','mask':item('mask.png')},{'mode':'combustion','mask':item('mask.png'),'grid_shape':[8,8,8],'simulation_frames':16}]}))
            s=PlateScene(p/'r.json',64,48,30)
            x=s.frame(0);np.testing.assert_array_equal(x,s.frame(30));self.assertFalse(np.array_equal(x,s.frame(15)))
    def test_actual_morph_regression(self):
        with tempfile.TemporaryDirectory() as t:
            r=morph_run(Path(__file__).parent,t);self.assertEqual(r['sampledPoses'],9);self.assertGreater(r['maxVertexDisplacement'],0)

    def test_slab_row_equivalence(self):
        full=slab_mapping(64,130,200,2,.4,5,1.5,[.1,0,1])
        part=slab_mapping(64,130,200,2,.4,5,1.5,[.1,0,1],64,128)
        for a,b in zip(full,part):np.testing.assert_array_equal(a[64:128],b)


class R21LocalRunnerTests(unittest.TestCase):
    def _run(self, mode, git_root=None, fail_fhd=False):
        import argparse, subprocess
        from types import SimpleNamespace
        from unittest.mock import patch
        import local_certify as lc
        commands=[]
        def execute(cmd,cwd,log,timeout,cpu_only=False):
            self.assertTrue(cpu_only)
            commands.append(cmd)
            name=Path(log).stem
            output='Ran 227 tests in 1.0s\nOK' if name=='unit-tests' else '{}'
            return subprocess.CompletedProcess(cmd, int(fail_fhd and name=='fhd'), output, '')
        def git(cmd,**kwargs):
            if cmd[-1]=='--show-toplevel':
                return subprocess.CompletedProcess(cmd,0,str(git_root)+'\n','')
            return subprocess.CompletedProcess(cmd,0,'a'*40+'\n','')
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'output'
            args=argparse.Namespace(mode=mode,output=out,vendor='amd',media=None)
            with patch.object(lc,'bounded',side_effect=execute), patch.object(lc,'available_ram',return_value=8*lc.GIB), patch.object(lc.shutil,'disk_usage',return_value=SimpleNamespace(free=8*lc.GIB)), patch.object(lc.shutil,'which',return_value='available'), patch.object(lc.platform,'system',return_value='Linux'), patch.object(lc.subprocess,'run',side_effect=git):
                code=lc.run(args)
            return code, commands, json.loads((out/'summary.json').read_text(encoding='utf-8'))

    def test_full_runs_current_fixture(self):
        code,commands,report=self._run('full')
        self.assertEqual(code,0)
        full=[c for c in commands if 'smoke_r20.py' in c]
        self.assertEqual(len(full),1)
        self.assertEqual(full[0][2:8],['--width','3840','--height','2160','--duration','30'])
        self.assertTrue(report['passed'])

    def test_quick_never_runs_full(self):
        code,commands,report=self._run('quick')
        self.assertEqual(code,0)
        self.assertFalse(any('smoke_r20.py' in c for c in commands))

    def test_failed_fhd_prevents_full(self):
        code,commands,report=self._run('full',fail_fhd=True)
        self.assertEqual(code,1)
        self.assertFalse(any('smoke_r20.py' in c for c in commands))
        self.assertFalse(report['passed'])

    def test_archive_not_attributed_to_parent_git_repo(self):
        code,commands,report=self._run('quick',git_root=Path(__file__).parent.parent)
        self.assertIsNone(report['sourceRevision'])
        self.assertEqual(report['sourceProvenance'],'unverified-source-archive')

    def test_checkout_revision_reported(self):
        code,commands,report=self._run('quick',git_root=Path(__file__).resolve().parent.parent.parent)
        self.assertEqual(report['sourceRevision'],'a'*40)
        self.assertEqual(report['sourceProvenance'],'git-checkout')
