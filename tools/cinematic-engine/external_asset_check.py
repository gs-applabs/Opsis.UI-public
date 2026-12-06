"""Run actual imported-model diagnostics from a full checkout; not auto-approval."""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
import cv2 as cv
from gltf_pbr import GLBPBR
from pbr_scene import PBRScene,axis_material_tangents
from environment import Environment

def run(root,output):
    root=Path(root);spec=json.loads((root/'asset-catalog-r5.json').read_text())['assets'][0];path=root/spec['path'];data=path.read_bytes()
    blob=hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
    if blob!=spec['gitBlobSHA1']:raise ValueError('external fixture Git blob mismatch')
    g=GLBPBR(path);node=spec['node'];rows=[];output=Path(output);output.mkdir(parents=True,exist_ok=True)
    env=Environment(np.full((16,32,3),.4));w,h=640,360
    for k,a in enumerate(g.animations):
        ts=[g.accessor(s['input']).ravel() for s in a['samplers']];lo=min(t.min() for t in ts);hi=max(t.max() for t in ts);times=[lo,(lo+hi)/2,hi];surfaces=[g.surfaces(node,t,k) for t in times];allv=np.concatenate([q[0] for frame in surfaces for q in frame]);mid=(allv.max(0)+allv.min(0))/2;size=max(np.ptp(allv,axis=0));scale=1.6/max(size,1e-8);images=[];verts=[]
        # glTF +Y up, camera +Y down; rotate 180 degrees about X to preserve handedness.
        axes=np.array([1.,-1.,-1.])
        for frame in surfaces:
            scene=PBRScene(w,h,340,shadow_size=256,environment=env,tone_map=True)
            for v,faces,mat,uv,n in frame:scene.add((v-mid)*axes*scale+[0,0,3.8],faces,axis_material_tangents(mat,axes),uv,None if n is None else n*axes)
            img,depth=scene.render(np.full((h,w,3),25,np.uint8));pixels=int(np.isfinite(depth).sum())
            if pixels==0:raise ValueError('model rendered no pixels')
            images.append(img);verts.append(np.concatenate([q[0] for q in frame]))
        name=a.get('name',str(k));motion=max(float(np.max(np.abs(v-verts[0]))) for v in verts[1:]);
        if motion<1e-6:raise ValueError('no animation motion detected at sampled poses')
        cv.imwrite(str(output/f'clip-{k}.webp'),np.concatenate(images,axis=1));rows.append({'name':name,'duration':float(hi-lo),'sampledPoses':3,'maxVertexDisplacement':motion})
    report={'gitBlobSHA1':blob,'clips':rows,'manualReviewRequired':True};(output/'external-check.json').write_text(json.dumps(report,indent=2));return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(__file__).parent);p.add_argument('--output',type=Path,required=True);a=p.parse_args();print(json.dumps(run(a.root,a.output),indent=2))
