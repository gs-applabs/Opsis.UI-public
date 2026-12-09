import math,json,tempfile
from pathlib import Path
import numpy as np
from engine import encode
from depth_scene import DepthScene
from quality import technical_report
class Fixture:
 def __init__(self): self.base=np.full((2160,3840,3),20,np.uint8)
 def frame(self,t):
  s=DepthScene(3840,2160,1200);p=np.array([[-.17,-.17,0],[.17,-.17,0],[0,.17,0]])
  s.add(p+[0,0,3],[[0,1,2]],(0,0,255));s.add(p+[.22*math.sin(math.tau*(t%1)),0,2],[[0,1,2]],(255,0,0));return s.composite(self.base)
if __name__=='__main__':
 with tempfile.TemporaryDirectory() as d:
  p=Path(d)/'fixture.webm';encode(Fixture(),p,3840,2160,60,1);report=technical_report(p,3840,2160,60,1);print(json.dumps(report));Path(__file__).with_name('4k-smoke-validation.json').write_text(json.dumps(report,indent=2))
