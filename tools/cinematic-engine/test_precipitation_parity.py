"""Exact parity with the predecessor dense compositing path."""
import unittest
import cv2 as cv
import numpy as np
from natural_phenomena import NaturalPhenomenon
from pbr_scene import srgb_to_linear,linear_to_srgb
from precipitation import composite


def dense(bgr,effect,t,duration):
    p=(t%duration/duration*effect.cycles)%1
    rho,hot=effect.fields(p)
    particles=effect.particles(p)
    rho+=particles*(.28 if effect.kind=='rain' else .85)
    rho=cv.resize(rho,(effect.w,effect.h))*effect.mask*effect.opacity
    hot=cv.resize(hot,(effect.w,effect.h))*effect.mask*effect.opacity
    smoke=(.65,.73,.80) if effect.kind=='rain' else (.92,.95,1.)
    trans=np.exp(-2*rho)[...,None]
    rgb=srgb_to_linear(bgr[...,::-1].astype(np.float32)/255)
    out=rgb*trans+np.asarray(smoke)*(1-trans)+hot[...,None]*np.asarray((1.9,.46,.035))
    result=np.rint(np.clip(linear_to_srgb(out),0,1)*255).astype(np.uint8)[...,::-1]
    return np.where(effect.mask[...,None]>0,result,bgr)


class PrecipitationParityTests(unittest.TestCase):
    def test_seeded_authored_particles_match_predecessor(self):
        rng=np.random.default_rng(42)
        for h,w in ((97,151),(270,480)):
            bgr=rng.integers(0,256,(h,w,3),dtype=np.uint8)
            mask=rng.random((h,w),dtype=np.float32);mask[:h//5]=0
            for kind in ('rain','snow'):
                for opacity in (.0,.42,1.):
                    effect=NaturalPhenomenon(mask,kind,seed=4721,cycles=3,opacity=opacity,count=320,wind=.14)
                    for t in (0.,.5,7.77,29.99,30.):
                        with self.subTest(w=w,h=h,kind=kind,opacity=opacity,t=t):
                            actual=effect.apply(bgr,t,30)
                            np.testing.assert_array_equal(actual,dense(bgr,effect,t,30))
                            np.testing.assert_array_equal(actual[mask==0],bgr[mask==0])
    def test_all_channel_values_zero_density(self):
        bgr=np.tile(np.arange(256,dtype=np.uint8)[None,:,None],(2,1,3))
        for kind in ('rain','snow'):
            effect=NaturalPhenomenon(np.ones((2,256),np.float32),kind,opacity=0)
            np.testing.assert_array_equal(effect.apply(bgr,0,30),dense(bgr,effect,0,30))
            np.testing.assert_array_equal(effect.apply(bgr,0,30),bgr)
    def test_roi_noncontiguous_input_is_not_modified(self):
        rng=np.random.default_rng(9);base=rng.integers(0,256,(120,260,3),dtype=np.uint8)
        prior=base.copy();roi=base[10:110,20:220]
        for kind in ('rain','snow'):
            effect=NaturalPhenomenon(np.ones((100,200),np.float32),kind)
            np.testing.assert_array_equal(effect.apply(roi,3.8,30),dense(roi,effect,3.8,30))
        np.testing.assert_array_equal(base,prior)
    def test_invalid_kind(self):
        with self.assertRaises(ValueError):
            composite(np.zeros((2,2,3),np.uint8),np.ones((2,2),np.float32),np.zeros((2,2),np.float32),1,'fog')

if __name__=='__main__':unittest.main()
