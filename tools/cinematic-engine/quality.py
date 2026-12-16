"""Technical quality report. Metrics are evidence, not visual approval."""
from pathlib import Path
import json,subprocess
import numpy as np
import cv2 as cv
from engine import validate,media_probe

def cadence(timestamps,fps,frames,tolerance=.0011):
    p=np.asarray(timestamps,dtype=float)
    if len(p)!=frames or not np.isfinite(p).all():raise ValueError('missing or invalid timestamps')
    if len(p)>1 and np.any(np.diff(p)<=0):raise ValueError('duplicate/nonmonotonic timestamps')
    error=float(np.max(np.abs(p-np.arange(frames)/fps)))
    if error>tolerance:raise ValueError(f'frame cadence mismatch: {error}')
    return {'timestampCount':len(p),'maxTimestampErrorSeconds':error,'firstPts':float(p[0]),'lastPts':float(p[-1])}

def seam_metrics(first,second,penultimate,last):
    def mae(a,b):
        if a.shape!=b.shape:raise ValueError('frame size mismatch')
        return float(np.mean(np.abs(a.astype(np.float32)-b.astype(np.float32))))
    a,b,c=mae(first,second),mae(penultimate,last),mae(last,first)
    return {'startAdjacentMAE':a,'endAdjacentMAE':b,'seamMAE':c,'seamToAdjacentRatio':c/max((a+b)/2,.01),'manualVisualReviewRequired':True}

def technical_report(path,w,h,fps,duration,validated=None):
    path=Path(path); report=validate(path,w,h,fps,duration) if validated is None else dict(validated)
    meta=media_probe(['ffprobe','-v','error','-select_streams','v:0','-show_frames','-show_entries','frame=best_effort_timestamp_time','-of','json',str(path)],timeout=300)
    report['cadence']=cadence([float(f['best_effort_timestamp_time']) for f in meta['frames']],fps,fps*duration)
    cap=cv.VideoCapture(str(path));selected={};n=0;wanted={0,1,fps*duration-2,fps*duration-1}
    try:
        while True:
            ok,frame=cap.read()
            if not ok:break
            if n>=fps*duration:raise ValueError('secondary decoder produced extra frames')
            if n in wanted:selected[n]=cv.resize(frame,(480,270),interpolation=cv.INTER_AREA)
            n+=1
    finally:cap.release()
    if n!=fps*duration or set(selected)!=wanted:raise ValueError('secondary decoder frame mismatch')
    report['seam']=seam_metrics(selected[0],selected[1],selected[n-2],selected[n-1]);return report
