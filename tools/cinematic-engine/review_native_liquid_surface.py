"""Actual CPU Mantaflow bake and optional Cycles review, no artistic/physical certification."""
import argparse,json,hashlib
from pathlib import Path
from mantaflow_backend import bake,validate_fluid
from fluid_video import render_fluid
from liquid_surface_audit import verify_surface_audit

def run(out):
    out.mkdir(parents=True,exist_ok=False)
    # A finite water slug falls onto a raised obstacle. This is a geometry
    # diagnostic, not an experimentally calibrated wave tank or a loop.
    doc={'kind':'liquid','frames':24,'resolution':32,'source':{'center':[-.65,0,.8],'size':[1.,1.45,1.15]},
         'obstacle':{'center':[.12,0,-.8],'size':[1.4,1.6,.4]},'surface_audit':True}
    validate_fluid(doc)
    spec=out/'liquid-impact-input.json';spec.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
    result=render_fluid(spec,out/'liquid-impact.webm',width=480,height=270,samples=12,deadline=1200)
    verify_surface_audit(doc,result['simulationEvidence'])
    rows=result['simulationEvidence']['surfaceAudit']['samples']
    summary={'scope':'actual CPU baked liquid surface and Cycles video, not wave-breaking validation',
             'renderSHA256':result['sha256'],'decodedFrames':result['decodedFrames'],'changedFrames':result['changedFrames'],
             'blenderVersion':result['simulationEvidence']['blenderVersion'],'sampleCount':len(rows),
             'closedSamples':sum(r['closedOriented'] for r in rows),
             'samplesWithSameComponentMultipleIntervals':sum(r['sameComponentMultiIntervalRays']>0 for r in rows),
             'samples':rows,'physicalValidation':False,'overturningCertified':False,'approved':False,'installerEligible':False}
    (out/'native-audit.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.out)
