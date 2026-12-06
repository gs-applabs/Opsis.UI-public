"""Validate the pinned Khronos dense AnimatedMorphCube fixture on a full checkout."""
import argparse,hashlib,json
from pathlib import Path
import cv2 as cv
import numpy as np
from gltf_pbr import GLBPBR
from pbr_scene import PBRScene,axis_material_tangents
EXPECTED='219d2ac524060e34f13d1253729f563cf76aca97'
def run(root,output):
    p=Path(root)/'fixtures/morph/AnimatedMorphCube.glb';data=p.read_bytes();sha=hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
    if sha!=EXPECTED:raise ValueError('fixture blob mismatch')
    g=GLBPBR(p);a=g.animations[0];times=g.accessor(a['samplers'][0]['input']).ravel();ts=np.linspace(times[0],times[-1],9);surfaces=[g.surface(0,float(t)) for t in ts];verts=np.concatenate([q[0] for q in surfaces]);mid=(verts.min(0)+verts.max(0))/2;scale=1.6/max(np.ptp(verts,axis=0));motion=max(float(np.max(np.abs(q[0]-surfaces[0][0]))) for q in surfaces)
    if motion<1e-6:raise ValueError('no morph displacement')
    imgs=[];axes=np.array([1.,-1.,-1.])
    for v,f,m,uv,n in surfaces:
        scene=PBRScene(320,240,180,shadow_size=128);scene.add((v-mid)*axes*scale+[0,0,3.8],f,axis_material_tangents(m,axes),uv,None if n is None else n*axes);img,depth=scene.render(np.full((240,320,3),20,np.uint8))
        if not np.isfinite(depth).any():raise ValueError('blank render')
        imgs.append(img)
    out=Path(output);out.mkdir(parents=True,exist_ok=True);cv.imwrite(str(out/'morph-contact.webp'),np.concatenate(imgs,axis=1));report={'gitBlobSHA1':sha,'clip':a.get('name'),'sampledPoses':len(ts),'maxVertexDisplacement':motion,'manualReviewRequired':True};(out/'morph-check.json').write_text(json.dumps(report,indent=2));return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',default=Path(__file__).parent);p.add_argument('--output',required=True);a=p.parse_args();print(json.dumps(run(a.root,a.output),indent=2))
