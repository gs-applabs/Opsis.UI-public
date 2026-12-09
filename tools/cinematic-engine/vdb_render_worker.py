"""Run with explicitly selected Python containing OpenVDB, NumPy and Pillow."""
import hashlib,json,sys
from pathlib import Path
import numpy as np
from PIL import Image
try:import pyopenvdb as vdb
except ImportError:import openvdb as vdb
from vdb_projection import project

def main():
    job,cache,frames,evidence,width,height=sys.argv[1:]
    doc=json.loads(Path(job).read_text(encoding="utf-8"));r=doc["resolution"];n=doc["frames"]
    if doc["kind"] not in ("fire","smoke") or not 16<=r<=64 or not 4<=n<=120:raise ValueError("invalid volume job")
    # Fixed index window for whole clip, includes bounded Mantaflow ghost cells.
    origin=(-4,-4,-4);shape=(r+8,)*3;limit=r+3
    previous_transform=None;items=[]
    for k in range(1,n+1):
        path=Path(cache,"data",f"fluid_data_{k:04d}.vdb")
        if not path.is_file() or path.is_symlink() or path.stat().st_size>64*1024**2:raise ValueError("invalid VDB frame")
        vals={};item={"frame":k,"vdbFile":path.name,"vdbSHA256":hashlib.sha256(path.read_bytes()).hexdigest(),"grids":[]}
        for name in (["density","flame"] if doc["kind"]=="fire" else ["density"]):
            grid=vdb.read(str(path),name)
            if not isinstance(grid,vdb.FloatGrid):raise ValueError("non-scalar grid")
            if grid.activeVoxelCount():
                lo,hi=grid.evalActiveVoxelBoundingBox()
                if any(x< -4 for x in lo) or any(x>limit for x in hi):raise ValueError("VDB active bounds exceed domain: "+str((lo,hi)))
            transform=np.array([grid.transform.indexToWorld(i) for i in ((0,0,0),(1,0,0),(0,1,0),(0,0,1))])
            if not np.isfinite(transform).all():raise ValueError("invalid grid transform")
            if previous_transform is None:previous_transform=transform
            elif not np.allclose(transform,previous_transform,atol=1e-6):raise ValueError("inconsistent VDB transform")
            arr=np.zeros(shape,np.float32);grid.copyToArray(arr,ijk=origin)
            if not np.isfinite(arr).all() or float(arr.min())< -1e-5:raise ValueError("invalid grid values")
            arr=np.maximum(arr,0);vals[name]=arr;item["grids"].append(name);item[name+"Max"]=float(arr.max());item[name+"Sum"]=float(arr.sum(dtype=np.float64))
        rgb=project(vals["density"],vals.get("flame"))
        im=Image.fromarray(rgb);w,h=int(width),int(height);side=min(w,h);canvas=Image.new("RGB",(w,h),tuple(rgb[0,0]))
        canvas.paste(im.resize((side,side),Image.Resampling.BILINEAR),((w-side)//2,(h-side)//2))
        canvas.save(Path(frames,f"{k-1:08d}.png"))
        items.append(item)
    if max(x["densityMax"] for x in items)<=0:raise ValueError("empty density in every frame")
    if doc["kind"]=="fire" and max(x["flameMax"] for x in items)<=0:raise ValueError("empty flame in every frame")
    Path(evidence).write_text(json.dumps({"renderEngine":"OpenVDB orthographic CPU","renderDevice":"CPU","renderedFrames":n,"fluidSamples":items,"gridTransform":previous_transform.tolist(),"indexOrigin":origin,"gridShape":shape}),encoding="utf-8")
if __name__=="__main__":main()
