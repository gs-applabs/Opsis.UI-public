import unittest
import numpy as np
from shoreline import advance_shoreline,wet_speeds
from review_ritter import reference,review,C,T,G


class HLLTests(unittest.TestCase):
    def test_exact_cell_reference(self):
        e=np.linspace(-5,5,129);q=reference(e)
        # Independent Gauss-Legendre integration on each cell with exact breaks.
        points,weights=np.polynomial.legendre.leggauss(8)
        out=[]
        for a,b in zip(e[:-1],e[1:]):
            v=np.zeros(2);cuts=[a]+[x for x in (-C*T,2*C*T) if a<x<b]+[b]
            for lo,hi in zip(cuts[:-1],cuts[1:]):
                x=(lo+hi)/2+(hi-lo)*points/2;xi=x/T
                h=np.where(xi<=-C,1.,np.where(xi<2*C,(2*C-xi)**2/(9*G),0.))
                u=np.where((xi>-C)&(xi<2*C),2*(C+xi)/3,0.)
                v+=(hi-lo)/2*np.array([weights@h,weights@(h*u)])
            out.append(v/(b-a))
        np.testing.assert_allclose(q,out,atol=2e-14)
    def test_lake_at_rest(self):
        z,x=np.mgrid[:24,:32];bed=.55*(1+np.cos(x*2*np.pi/32));q=np.zeros((24,32,3));q[...,0]=np.maximum(.7-bed,0);a=q.copy()
        for _ in range(100):q=advance_shoreline(q,bed,.1,.1,.001,flux_scheme='hll')
        np.testing.assert_allclose(q,a,atol=2e-13)
    def test_dry_and_constant(self):
        for q in (np.zeros((16,16,3)),np.tile([1.,.2,-.1],(16,16,1))):
            np.testing.assert_array_equal(q,advance_shoreline(q,np.zeros(q.shape[:2]),.1,.1,.001,flux_scheme='hll'))
    def test_default_preserved_and_strict_cfl(self):
        q=np.zeros((16,16,3));q[:,:8,0]=1;bed=np.zeros(q.shape[:2])
        np.testing.assert_array_equal(advance_shoreline(q,bed,.1,.1,.003),advance_shoreline(q,bed,.1,.1,.003,flux_scheme='rusanov'))
        with self.assertRaisesRegex(ValueError,'CFL'):advance_shoreline(q,bed,.1,.1,.004,flux_scheme='hll')
        with self.assertRaises(ValueError):advance_shoreline(q,bed,.1,.1,.001,flux_scheme='unknown')
    def test_actual_refinement_comparison(self):
        r=review();self.assertTrue(r['conservationAndMeanErrorConvergencePassed']);self.assertFalse(r['overturning'])
        for c in r['comparisons']:self.assertGreater(min(c['relativeReduction'].values()),0)
        self.assertFalse(r['thresholdFrontRefinementMonotonic']['hll'])

if __name__=='__main__':unittest.main()
