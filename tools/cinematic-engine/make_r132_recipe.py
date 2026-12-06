"""Recreate the reviewed R132 masks/recipe from the exact packaged photograph."""
from pathlib import Path
import argparse, hashlib, json, shutil
import cv2 as cv
import numpy as np

SOURCE_SHA='19d5cb3d5cfadffcf2e3493db0d9356a693b45f9e2ff3788f9dfc529cd8e8dd4'
SOURCE_URL='https://pixabay.com/photos/jetty-beach-sunset-sea-ocean-sky-1373173/'
REGIONS=[('clouds',[(80,30),(800,30),(930,125),(870,235),(440,305),(80,240)],[.045,.004],[.025,-.002],1),('water',[(1300,664),(1840,624),(1880,770),(1840,1000),(1300,1000),(1170,870)],[.008,.012],[.025,.018],3)]

def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def make(photo,output):
    photo,output=Path(photo),Path(output)
    if digest(photo)!=SOURCE_SHA:raise ValueError('exact reviewed TeX Live photograph required; other images require new masks')
    base=cv.imread(str(photo));
    if base is None or base.shape!=(1080,1920,3):raise ValueError('expected reviewed FHD plate')
    output.mkdir(parents=True,exist_ok=False)
    try:
        plate=output/'sea.jpg';shutil.copyfile(photo,plate)
        recipe={'plate':{'path':plate.name,'sha256':digest(plate),'provenance':'Cleverpix / Pixabay 1373173; packaged TeX Live copy; '+SOURCE_URL,'license':'Review only: historical package CC0 statement uses former filename; rights admission pending'},'renderer_backend':'cpu','layers':[],'approved':False,'installerEligible':False}
        for name,points,top,bottom,cycles in REGIONS:
            mask=np.zeros(base.shape[:2],np.uint8);cv.fillPoly(mask,[np.array(points,np.int32)],255);mask=cv.GaussianBlur(mask,(0,0),18)
            path=output/(name+'.png')
            if not cv.imwrite(str(path),mask):raise RuntimeError('mask write failed')
            recipe['layers'].append({'mode':'motion_fields','mask':{'path':path.name,'sha256':digest(path),'provenance':'Original OPSIS R132 hand-authored polygon and feathering','license':'OPSIS project source terms'},'flow_top':top,'flow_bottom':bottom,'cycles':cycles})
        path=output/'sea-clouds-review.json';path.write_text(json.dumps(recipe,indent=2)+'\n',encoding='utf-8');return path
    except BaseException:
        shutil.rmtree(output);raise

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--photo',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();print(make(a.photo,a.output))
