"""Full-period small synthetic diagnostic; not production video certification."""
import hashlib,unittest
import numpy as np
from water_spray import WaterSpray,ImpactRipples

class WaterTemporalTests(unittest.TestCase):
    def test_30_second_sequence(self):
        m=np.zeros((96,128),np.float32);m[5:90,8:120]=1
        img=np.full((96,128,3),90,np.uint8)
        s=WaterSpray(m,[.5,.75],duration=30.,profile='waterfall',count=768,metres_per_height=2.)
        r=ImpactRipples(m,[.5,.75],cycles=13)
        hashes=[];prev=None;d=[];first=None
        for i in range(1800):
            frame=s.apply(r.apply(img,i/60,30.),i/60,30.)
            np.testing.assert_array_equal(frame[m==0],img[m==0])
            hashes.append(hashlib.sha256(frame.tobytes()).hexdigest())
            if i==0:first=frame.copy()
            else:d.append(float(np.abs(frame.astype(np.int16)-prev.astype(np.int16)).mean()))
            prev=frame
        np.testing.assert_array_equal(s.apply(r.apply(img,30.,30.),30.,30.),first)
        self.assertGreater(len(set(hashes)),1700)
        self.assertFalse(any(hashes[p:]==hashes[:-p] for p in range(60,901)))
        seam=float(np.abs(prev.astype(np.int16)-first.astype(np.int16)).mean())
        self.assertLessEqual(seam,max(.15,2*float(np.percentile(d,99))))

if __name__=='__main__':unittest.main()
