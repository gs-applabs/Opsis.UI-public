"""Author-mask diagnostics, not automated aesthetic approval or object recognition."""
import numpy as np
import cv2 as cv

def residual_report(frame,clean,old_mask,new_mask,threshold=12):
    """Inspect old footprint only where the new object is absent. Caller supplies a trusted clean plate."""
    if frame.shape!=clean.shape or frame.ndim!=3 or old_mask.shape!=frame.shape[:2] or new_mask.shape!=old_mask.shape:raise ValueError('shape mismatch')
    area=(old_mask>.5)&(new_mask<.05)
    delta=np.max(np.abs(frame.astype(np.float32)-clean.astype(np.float32)),axis=2)
    return {'inspectedPixels':int(area.sum()),'residualPixels':int(np.count_nonzero(area&(delta>threshold))),'residualFraction':float(np.mean(delta[area]>threshold)) if area.any() else None,'manualVisualReviewRequired':True}

def alpha_holes(alpha,expected_core,threshold=.08):
    """Detect gaps inside a declared solid core, not intentional hologram translucency."""
    if alpha.shape!=expected_core.shape:raise ValueError('shape mismatch')
    core=expected_core>.5; holes=core&(alpha<threshold);count=int(holes.sum());n=int(core.sum());num,labels,stats,cent=cv.connectedComponentsWithStats(holes.astype(np.uint8),8)
    return {'corePixels':n,'holePixels':count,'holeFraction':count/n if n else None,'largestHole':int(stats[1:,cv.CC_STAT_AREA].max()) if num>1 else 0,'manualVisualReviewRequired':True}
