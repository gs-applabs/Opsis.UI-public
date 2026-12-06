"""Bounded tiled CPU midpoint inference with exact convolution halo, no native-frame claim."""
import torch
from midpoint_v2 import Midpoint


def tiled(net,a,b,tile=128):
    if type(net) is not Midpoint or net.training or any(p.device.type!='cpu' or p.dtype!=torch.float32 for p in net.parameters()):raise ValueError('loaded CPU midpoint model required')
    if type(tile) is not int or not 32<=tile<=248:raise ValueError('invalid tile size')
    for q in (a,b):
        if not isinstance(q,torch.Tensor) or q.device.type!='cpu' or q.dtype!=torch.float32 or q.ndim!=4 or q.shape[:2]!=(1,3) or not 8<=q.shape[2]<=2160 or not 8<=q.shape[3]<=3840 or not torch.isfinite(q).all() or bool((q<0).any() or (q>1).any()):raise ValueError('invalid bounded CPU frame')
    if a.shape!=b.shape:raise ValueError('frame size mismatch')
    h,w=a.shape[-2:];out=torch.empty_like(a)
    # Four 3x3 convolutions require a 4-pixel halo; the gate uses radius 3.
    with torch.inference_mode():
        for y in range(0,h,tile):
            for x in range(0,w,tile):
                y1,x1=min(y+tile,h),min(x+tile,w)
                top,left=max(0,y-4),max(0,x-4)
                bottom,right=min(h,y1+4),min(w,x1+4)
                q=net(a[:,:,top:bottom,left:right],b[:,:,top:bottom,left:right])
                out[:,:,y:y1,x:x1]=q[:,:,y-top:y1-top,x-left:x1-left]
    if not torch.isfinite(out).all():raise RuntimeError('invalid midpoint output')
    return out


def image_candidate(weights,sha256,first,second,output,tile=128):
    """Export a lossless AI midpoint draft with digest-pinned input snapshots."""
    import hashlib
    import io
    import json
    from pathlib import Path
    import tempfile
    import shutil
    import numpy as np
    from PIL import Image
    from midpoint_v2 import load_model
    from safe_runner import require_new_paths,publish_outputs
    from resource_guard import available_ram
    output=Path(output);side=output.with_suffix('.json')
    if not output.name.endswith('-AI-MIDPOINT-CANDIDATE.webp'):raise ValueError('explicit candidate suffix required')
    require_new_paths((output,side))
    def read(path):
        p=Path(path)
        if p.is_symlink() or not p.is_file():raise ValueError('invalid input image')
        with p.open('rb') as f:raw=f.read(64*1024**2+1)
        if len(raw)>64*1024**2:raise ValueError('input file budget')
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ('PNG','WEBP','JPEG') or getattr(im,'n_frames',1)!=1 or not 8<=im.width<=3840 or not 8<=im.height<=2160:raise ValueError('invalid input image profile')
            w,h=im.size
            ram=available_ram()
            if ram is None or ram<512*1024**2+w*h*112:raise RuntimeError('insufficient available RAM for image candidate')
            q=torch.from_numpy(np.array(im.convert('RGB'),dtype=np.float32)).permute(2,0,1).unsqueeze(0)/255
        return q,hashlib.sha256(raw).hexdigest()
    a,ha=read(first);b,hb=read(second)
    if a.shape!=b.shape:raise ValueError('frame size mismatch')
    if not output.parent.is_dir():raise ValueError('existing output directory required')
    if shutil.disk_usage(output.parent).free<256*1024**2:raise RuntimeError('insufficient free disk space')
    q=tiled(load_model(weights,sha256),a,b,tile)
    rgb=(q[0].permute(1,2,0).numpy()*255+.5).astype(np.uint8)
    with tempfile.TemporaryDirectory(prefix='.opsis-midpoint-',dir=output.parent) as temp:
        p=Path(temp)/'candidate.webp';j=Path(temp)/'candidate.json'
        Image.fromarray(rgb).save(p,'WEBP',lossless=True)
        with Image.open(p) as im:
            if not np.array_equal(np.array(im.convert('RGB')),rgb):raise RuntimeError('lossless WebP roundtrip mismatch')
        report={'schema':1,'architecture':'symmetric-motion-gated-cnn-v2','weightsSHA256':sha256,'inputSHA256':[ha,hb],'outputSHA256':hashlib.sha256(p.read_bytes()).hexdigest(),'width':rgb.shape[1],'height':rgb.shape[0],'tile':tile,'frameProvenance':'AI-interpolated-midpoint','nativeFrame':False,'approved':False,'productionEligible':False,'installerEligible':False,'manualVisualReviewRequired':True}
        j.write_text(json.dumps(report,indent=2)+'\n');publish_outputs(((p,output),(j,side)))
    return report


if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('weights','first','second','output'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--sha256',required=True);p.add_argument('--tile',type=int,default=128);a=p.parse_args()
    torch.set_num_threads(2)
    print(json.dumps(image_candidate(a.weights,a.sha256,a.first,a.second,a.output,a.tile),indent=2))
