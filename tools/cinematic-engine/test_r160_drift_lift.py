"""Analytic air-drift regression; not physical GPU or artwork acceptance."""
import math
import unittest
import numpy as np
from drift_path import DriftPath

class DriftLiftTests(unittest.TestCase):
    def test_constant_air_lift_and_gravity_agree_with_exact_drag(self):
        for kind in ('wind','vortex'):
            for lift,gravity in ((2,0),(2,4),(0,4),(-1,0)):
                with self.subTest(kind=kind,lift=lift,gravity=gravity):
                    path=DriftPath({'kind':kind,'position':[0,0,5],'wind':[0,0,0],
                                    'circulation':0,'lift':lift,'gravity':gravity,
                                    'drag':2,'rate':30},2)
                    target=gravity/2-lift
                    expected=target*(1-(1-math.exp(-2))/2)
                    np.testing.assert_allclose(path.pose(1)[0],[0,expected,5],atol=1e-10)
                    np.testing.assert_allclose(path.pose(2)[0],path.pose(0)[0],atol=1e-10)
                    np.testing.assert_allclose(path.pose(1.75)[0],path.pose(.25)[0],atol=1e-10)

    def test_lift_does_not_bypass_speed_budget(self):
        with self.assertRaises(ValueError):
            DriftPath({'position':[0,0,5],'lift':10,'max_speed':.1},2)

if __name__=='__main__': unittest.main()
