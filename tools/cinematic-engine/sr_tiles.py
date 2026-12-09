"""Bounded tiled 2x residual CNN inference; CPU draft, not native detail."""
import torch
from torch import nn
import torch.nn.functional as F


def tiled_sr2(net, a, tile=128):
    if type(tile) is not int or not 32 <= tile <= 256:
        raise ValueError('invalid tile size')
    if (not isinstance(a,torch.Tensor) or a.device.type!='cpu' or a.dtype!=torch.float32
        or a.ndim!=4 or tuple(a.shape[:2])!=(1,3) or not 8<=a.shape[2]<=1080
        or not 8<=a.shape[3]<=1920 or not torch.isfinite(a).all() or bool((a<0).any() or (a>1).any())):
        raise ValueError('invalid 2x CPU input')
    # Exact architecture: four padded 3x3 convolutions, three ReLUs.
    if type(net) is not nn.Sequential or len(net)!=7 or net.training:
        raise ValueError('loaded compact SR2 model required')
    for i,(ci,co) in enumerate(((3,24),(24,24),(24,24),(24,3))):
        c=net[2*i]
        if (type(c) is not nn.Conv2d or (c.in_channels,c.out_channels)!=(ci,co)
            or c.kernel_size!=(3,3) or c.padding!=(1,1) or c.stride!=(1,1)
            or c.dilation!=(1,1) or c.groups!=1 or c.padding_mode!='zeros'
            or (i<3 and type(net[2*i+1]) is not nn.ReLU)):
            raise ValueError('unsupported compact SR2 architecture')
    if any(p.device.type!='cpu' or p.dtype!=torch.float32 or not torch.isfinite(p).all() for p in net.parameters()):
        raise ValueError('invalid model parameters')
    from resource_guard import available_ram
    h,w=a.shape[-2:];ram=available_ram()
    if ram is None or ram<256*1024**2+(2*h)*(2*w)*40+(tile+8)**2*24*4*4:
        raise RuntimeError('insufficient available RAM for tiled SR2')
    with torch.inference_mode():
        # Global bicubic base preserves exact sampling coordinates across tiles.
        base=F.interpolate(a,scale_factor=2,mode='bicubic',align_corners=False).clamp(0,1)
        out=torch.empty_like(base);h,w=base.shape[-2:]
        for y in range(0,h,tile):
            for x in range(0,w,tile):
                y1,x1=min(y+tile,h),min(x+tile,w)
                top,left=max(0,y-4),max(0,x-4)
                bottom,right=min(h,y1+4),min(w,x1+4)
                q=net(base[:,:,top:bottom,left:right])
                out[:,:,y:y1,x:x1]=(base[:,:,y:y1,x:x1]+q[:,:,y-top:y1-top,x-left:x1-left]).clamp(0,1)
    if not torch.isfinite(out).all():raise RuntimeError('nonfinite SR2 output')
    return out


def image_candidate(weights,sha256,source,output,tile=128):
    import hashlib,io,json,tempfile,shutil
    from pathlib import Path
    import numpy as np
    from PIL import Image
    from compact_ai import load_candidate
    from safe_runner import require_new_paths,publish_outputs
    source,output=Path(source),Path(output);side=output.with_suffix('.json')
    if not output.name.endswith('-AI-SR2-CANDIDATE.webp') or not output.parent.is_dir():raise ValueError('candidate suffix and existing directory required')
    require_new_paths((output,side))
    if source.is_symlink() or not source.is_file():raise ValueError('invalid input')
    with source.open('rb') as f:raw=f.read(64*1024**2+1)
    if len(raw)>64*1024**2:raise ValueError('input byte budget')
    with Image.open(io.BytesIO(raw)) as im:
        if im.format not in ('PNG','WEBP','JPEG') or getattr(im,'n_frames',1)!=1 or not 8<=im.width<=1920 or not 8<=im.height<=1080:raise ValueError('invalid input profile')
        a=torch.from_numpy(np.array(im.convert('RGB'),dtype=np.float32)).permute(2,0,1).unsqueeze(0)/255
    if shutil.disk_usage(output.parent).free<256*1024**2:raise RuntimeError('insufficient staging disk')
    net=load_candidate('sr2',weights,sha256);q=tiled_sr2(net,a,tile)
    rgb=(q[0].permute(1,2,0).numpy()*255+.5).astype(np.uint8)
    with tempfile.TemporaryDirectory(prefix='.opsis-sr2-',dir=output.parent) as tmp:
        p=Path(tmp)/'draft.webp';j=Path(tmp)/'draft.json'
        Image.fromarray(rgb).save(p,'WEBP',lossless=True)
        with Image.open(p) as im:
            if not np.array_equal(np.array(im.convert('RGB')),rgb):raise RuntimeError('lossless roundtrip mismatch')
        report={'schema':1,'architecture':'compact-residual-cnn-v1','weightsSHA256':sha256,'inputSHA256':hashlib.sha256(raw).hexdigest(),'outputSHA256':hashlib.sha256(p.read_bytes()).hexdigest(),'width':rgb.shape[1],'height':rgb.shape[0],'tile':tile,'device':'cpu','frameProvenance':'AI-upscaled','nativeFrame':False,'approved':False,'productionEligible':False,'installerEligible':False,'manualVisualReviewRequired':True}
        j.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');publish_outputs(((p,output),(j,side)))
    return report

if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('weights','source','output'):p.add_argument('--'+key,required=True)
    p.add_argument('--sha256',required=True);p.add_argument('--tile',type=int,default=128);a=p.parse_args()
    torch.set_num_threads(2);print(json.dumps(image_candidate(a.weights,a.sha256,a.source,a.output,a.tile),indent=2))
