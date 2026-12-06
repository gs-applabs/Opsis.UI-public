"""Independent exact planar dam-break reference for the 2-D solver."""
import unittest
import numpy as np
from bore2d import Bore2D

class AnalyticBore(unittest.TestCase):
    def test_exact_planar_shock_and_depth(self):
        left,right,g=1.,.25,9.81
        lo,hi=right,left
        for _ in range(70):
            h=(lo+hi)/2
            if 2*(np.sqrt(g*h)-np.sqrt(g*left))+(h-right)*np.sqrt(.5*g*(1/h+1/right))>0:hi=h
            else:lo=h
        h=(lo+hi)/2;u=2*(np.sqrt(g*left)-np.sqrt(g*h));shock=h*u/(h-right)
        s=Bore2D(width=20,length=4,duration=.8,cells_x=256,cells_z=16,frames=8,initial='planar',playback='forward')
        q=s.cache[-1,0];x=(np.arange(256)+.5)*s.dx
        point=10+.8*(u-np.sqrt(g*h)+shock)/2;i=np.argmin(abs(x-point))
        front=x[(x>10)&(x<16)&(q[:,0]>(h+.25)/2)].max()
        self.assertAlmostEqual(q[i,0],h,delta=.01)
        self.assertAlmostEqual(q[i,1]/q[i,0],u,delta=.04)
        self.assertAlmostEqual(front,10+.8*shock,delta=.12)
        self.assertLess(s.conservation_error,1e-9)

if __name__=='__main__':unittest.main()
