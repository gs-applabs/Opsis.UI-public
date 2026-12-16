"""Explicit native Vulkan R148 pixel/depth diagnostics. No fallback or approval."""
import argparse
import json
import numpy as np
from pbr_scene import Material, PBRScene
from environment import Environment
from vulkan_composite import render_composite


def square(z, extent):
    return [[-extent,-extent,z],[extent,-extent,z],[extent,extent,z],[-extent,extent,z]]


FACES = [[0,1,2],[0,2,3]]
BG = np.full((64,64,3), 17, np.uint8)


def holdout_scene(blend=False):
    s = PBRScene(64,64,48,shadow_size=32)
    mask = np.zeros((64,64), np.float32)
    mask[:, :32] = .5
    s.add(square(4,2), FACES, Material(unlit=True,base_color=(0,1,0)))
    s.add(square(3,1.4), FACES, Material(unlit=True,base_color=(1,0,0),
          alpha_mode='BLEND' if blend else 'OPAQUE',opacity=.5 if blend else 1.), occlusion=mask)
    return s


def check_holdout(kind,index,mode,blend):
    s=holdout_scene(blend)
    cpu,cd=s.render(BG)
    gpu,gd,report=render_composite(s,BG,kind,index,transparency=mode)
    for r in (np.s_[24:40,20:28],np.s_[24:40,36:44]):
        np.testing.assert_allclose(gpu[r],cpu[r],atol=2)
        np.testing.assert_allclose(gd[r],cd[r],atol=1e-4)
    if not report['screenSpaceHoldout'] or not report['limitEvidence']['nativePipelineAndReadbackCompleted']:
        raise RuntimeError('missing native holdout evidence')
    return {'mode':mode,'blend':blend,'interiorPixelAndDepthAgreement':True,'adapter':report['adapter']}


def check_zero_environment(kind,index):
    # Backlighting contributes no front-face direct light. An explicit HDR
    # environment of strength zero must not reintroduce the fallback ambient.
    result=[]
    for env in (None,Environment(np.ones((4,8,3),np.float32),strength=0.)):
        s=PBRScene(64,64,48,shadow_size=32,light=(0,0,1),environment=env)
        s.add(square(3,1.4),FACES,Material(base_color=(.8,.8,.8)))
        cpu,_=s.render(BG)
        gpu,_,report=render_composite(s,BG,kind,index)
        np.testing.assert_allclose(gpu[24:40,24:40],cpu[24:40,24:40],atol=2)
        result.append(float(gpu[24:40,24:40].mean()))
    if not result[0]>0 or result[1]!=0:
        raise RuntimeError('incorrect ambient environment exclusivity')
    return {'fallbackMean':result[0],'zeroHDRMean':result[1]}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--device',required=True,choices=('software','hardware'))
    parser.add_argument('--adapter-index',type=int,default=0)
    args=parser.parse_args()
    checks=[check_holdout(args.device,args.adapter_index,mode,blend)
            for mode in ('planar','per-pixel') for blend in (False,True)]
    print(json.dumps({'checks':checks,'ambient':check_zero_environment(args.device,args.adapter_index),
          'scope':'native small synthetic pixel/depth diagnostics only','physicalGPUCertified':False,'approved':False},indent=2))


if __name__=='__main__':
    main()
