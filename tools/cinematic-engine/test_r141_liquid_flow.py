import copy,unittest
from liquid_flow_contract import validate_box,validate_liquid_flow,verify_liquid_flow_evidence


def fixture():
    return {'kind':'liquid','frames':48,'resolution':32,'source':{'center':[0,0,1.3],'size':[.5,.5,.5]},
            'obstacle':{'center':[0,0,0],'size':[.8,.8,.2]},
            'liquid_flow':{'velocity':[0,0,-2.5],'drains':[{'center':[0,0,-1.5],'size':[2.,2.,.4]}]}}


class ContinuousFlowTests(unittest.TestCase):
    def test_valid(self):
        d=fixture();self.assertEqual(validate_liquid_flow(d),d['liquid_flow'])
        del d['liquid_flow'];self.assertIsNone(validate_liquid_flow(d));verify_liquid_flow_evidence(d,{})
    def test_wrong_kind(self):
        d=fixture();d['kind']='smoke'
        with self.assertRaises(ValueError):validate_liquid_flow(d)
    def test_velocity(self):
        for v in ([0,0,11],[0,True,0],[0,float('nan'),0],[1,2]):
            d=fixture();d['liquid_flow']['velocity']=v
            with self.assertRaises(ValueError):validate_liquid_flow(d)
    def test_drain_geometry(self):
        for box in ({'center':[0,0,1.3],'size':[.3,.3,.3]}, {'center':[0,0,0],'size':[.3,.3,.3]}, {'center':[0,0,-1.5],'size':[.11,.3,.3]}, {'center':[0,0,-3],'size':[.5,.5,.5]}):
            d=fixture();d['liquid_flow']['drains']=[box]
            with self.assertRaises(ValueError):validate_liquid_flow(d)
    def test_multiple_drains(self):
        d=fixture();d['liquid_flow']['drains']*=2
        with self.assertRaises(ValueError):validate_liquid_flow(d)
    def test_evidence(self):
        d=fixture();e={'liquidFlow':{'behavior':'INFLOW','useInitialVelocity':True,'sourceEnabled':True,'velocity':[0.,0.,-2.5],'drains':[{'behavior':'OUTFLOW','enabled':True}]}}
        verify_liquid_flow_evidence(d,e)
        for k,v in [('behavior','GEOMETRY'),('velocity',[0.,0.,0.]),('drains',[]),('sourceEnabled',False)]:
            c=copy.deepcopy(e);c['liquidFlow'][k]=v
            with self.assertRaises(ValueError):verify_liquid_flow_evidence(d,c)
        with self.assertRaises(ValueError):verify_liquid_flow_evidence(d,{})

if __name__=='__main__':unittest.main()
