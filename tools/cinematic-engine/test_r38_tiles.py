import unittest
from fragment_composite import tile_plan,buffer_budget

class R38Tiles(unittest.TestCase):
    def test_4k_default(self):
        p=tile_plan(3840,2160,8)
        self.assertGreater(len(p),1);self.assertEqual(sum(n for _,n in p),2160)
        self.assertLessEqual(buffer_budget(3840,p[0][1],8),16*1024**2)
    def test_all_capacities(self):
        for k in range(1,17):
            p=tile_plan(3840,2160,k)
            self.assertEqual(p[0][0],0);self.assertEqual(p[-1][0]+p[-1][1],2160)
            for (y,n),(yy,nn) in zip(p,p[1:]):self.assertEqual(y+n,yy)
            self.assertLessEqual(buffer_budget(3840,p[0][1],k),16*1024**2)
    def test_partial_final_band(self):
        self.assertEqual(tile_plan(64,20,8,7),[(0,7),(7,7),(14,6)])
    def test_small(self):
        self.assertEqual(tile_plan(64,64,8),[(0,64)])
    def test_invalid(self):
        for args in ((3841,2160,8),(1,2161,8),(64,64,0),(64,64,17),(64,64,8,0),(64,64,8,1.5)):
            with self.assertRaises(ValueError):tile_plan(*args)
