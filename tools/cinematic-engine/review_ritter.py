"""CPU dry-bed dam-break comparison against the exact Ritter shallow-water solution.
The periodic second interface is excluded from the observation window.
This is mathematical validation of the depth-averaged solver, not 3D overturning.
"""
import argparse,json,math,hashlib
from pathlib import Path
import numpy as np
from shoreline import advance_shoreline,wet_speeds,wet_energy

G=9.81;H=1.;T=.6;WIDTH=20.;DZ=.25;NZ=8;C=math.sqrt(G*H)


def reference(edges,t=T):
    """Analytic cell averages of depth and discharge via polynomial integrals."""
    edges=np.asarray(edges,float)
    if edges.ndim!=1 or len(edges)<2 or not np.isfinite(edges).all() or np.any(np.diff(edges)<=0) or not np.isfinite(t) or t<=0:
        raise ValueError('invalid analytic reference grid')
    lo,hi=edges[:-1],edges[1:];dx=hi-lo
    still=np.maximum(np.minimum(hi,-C*t)-lo,0)*H
    a=np.clip(lo/t,-C,2*C);b=np.clip(hi/t,-C,2*C)
    # h=(2C-xi)^2/(9g); discharge=h*2(C+xi)/3.
    fh=lambda z:-(2*C-z)**3/(27*G)
    # (2C-xi)^2(C+xi) = 4C^3-3C*xi^2+xi^3
    fm=lambda z:2*(4*C**3*z-C*z**3+z**4/4)/(27*G)
    return np.column_stack(((still+t*(fh(b)-fh(a)))/dx,t*(fm(b)-fm(a))/dx))


def solve(nx,scheme="rusanov"):
    if nx not in (64,128,256):raise ValueError('unsupported validation resolution')
    edges=np.linspace(-WIDTH/2,WIDTH/2,nx+1);x=(edges[:-1]+edges[1:])/2;dx=WIDTH/nx
    q=np.zeros((NZ,nx,3));q[...,0]=np.where(x<0,H,0);bed=np.zeros(q.shape[:2]);m0=float(q[...,0].sum()*dx*DZ)
    e0=wet_energy(q,bed,dx,DZ,G);last=e0;t=0.;steps=0;mass_error=0.;max_energy_rise=0.
    while t<T-1e-12:
        sx,sz=wet_speeds(q,G);dt=min(T-t,.19/(sx.max()/dx+sz.max()/DZ))
        q=advance_shoreline(q,bed,dx,DZ,dt,G,flux_scheme=scheme);t+=dt;steps+=1
        mass_error=max(mass_error,abs(float(q[...,0].sum()*dx*DZ)-m0))
        energy=wet_energy(q,bed,dx,DZ,G);max_energy_rise=max(max_energy_rise,energy-last);last=energy
        if steps>10000:raise RuntimeError('step budget')
    truth=reference(edges);roi=(edges[:-1]>=-5)&(edges[1:]<=5.5)
    mean=np.mean(q,axis=0);diff=np.abs(mean[:,:2]-truth)
    # Thresholded front in the isolated observation window (not exact dry support).
    threshold=.02;region=np.flatnonzero(roi&(mean[:,0]>=threshold)&(x>0))
    if not len(region) or region[-1]+1>=nx:raise RuntimeError('missing wet front')
    i=region[-1];a,b=mean[i:i+2,0]
    if not b<threshold<=a:raise RuntimeError('front threshold not bracketed')
    front=float(x[i]+dx*(a-threshold)/(a-b));exact=T*(2*C-math.sqrt(9*G*threshold))
    metrics={'scheme':scheme,'cellsX':nx,'cellsZ':NZ,'dx':dx,'steps':steps,'timeSeconds':t,'meanDepthMAE':float(diff[roi,0].mean()),'meanDischargeMAE':float(diff[roi,1].mean()),'wetFrontThresholdMeters':threshold,'measuredThresholdFrontMeters':front,'exactThresholdFrontMeters':exact,'thresholdFrontAbsoluteErrorMeters':abs(front-exact),'maxMassError':mass_error,'initialEnergy':e0,'finalEnergy':last,'maxEnergyRise':max_energy_rise,'minimumDepth':float(q[...,0].min()),'maxTransverseMomentum':float(np.abs(q[...,2]).max()),'maxRowDifference':float(np.max(np.abs(q-q[:1])))}
    return metrics,{'x':x.tolist(),'numericalDepth':mean[:,0].tolist(),'referenceDepth':truth[:,0].tolist(),'numericalDischarge':mean[:,1].tolist(),'referenceDischarge':truth[:,1].tolist(),'observationMask':roi.tolist()}


def review():
    groups={scheme:[solve(n,scheme) for n in (64,128,256)] for scheme in ('rusanov','hll')}
    rows={scheme:[m for m,_ in results] for scheme,results in groups.items()}
    for scheme,values in rows.items():
        for r in values:
            if r['minimumDepth']<0 or r['maxMassError']>1e-9 or r['maxEnergyRise']>1e-8 or r['maxTransverseMomentum']>1e-12 or r['maxRowDifference']>1e-12:
                raise RuntimeError('conservation or symmetry validation failed')
        for key in ('meanDepthMAE','meanDischargeMAE'):
            if not values[2][key]<values[1][key]<values[0][key]:raise RuntimeError('no refinement convergence: '+scheme+' '+key)
    comparisons=[]
    for baseline,candidate in zip(rows['rusanov'],rows['hll']):
        gain={k:1-candidate[k]/baseline[k] for k in ('meanDepthMAE','meanDischargeMAE','thresholdFrontAbsoluteErrorMeters')}
        if min(gain.values())<=0:raise RuntimeError('HLL quality regression')
        comparisons.append({'cellsX':baseline['cellsX'],'relativeReduction':gain})
    return {'schema':1,'scope':'dry-bed flat shallow-water analytic benchmark; periodic secondary interface excluded; no laboratory measurement or 3D overturning claim','g':G,'initialDepth':H,'timeSeconds':T,'domainWidth':WIDTH,'observationInterval':[-5,5.5],'exactDryFrontMeters':2*C*T,'commonCFLTarget':.19,'rows':rows,'profiles':{s:[p for _,p in v] for s,v in groups.items()},'comparisons':comparisons,'depthConvergence':{s:math.log(v[0]['meanDepthMAE']/v[-1]['meanDepthMAE'],4) for s,v in rows.items()},'dischargeConvergence':{s:math.log(v[0]['meanDischargeMAE']/v[-1]['meanDischargeMAE'],4) for s,v in rows.items()},'thresholdFrontRefinementMonotonic':{s:all(a['thresholdFrontAbsoluteErrorMeters']>b['thresholdFrontAbsoluteErrorMeters'] for a,b in zip(v,v[1:])) for s,v in rows.items()},'conservationAndMeanErrorConvergencePassed':True,'physicalValidation':False,'overturning':False,'approved':False,'installerEligible':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    r=review()
    with a.output.open('x',encoding='utf-8') as f:json.dump(r,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k!='profiles'},indent=2))
