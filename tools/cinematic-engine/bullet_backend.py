"""Optional Bullet physics via public PyBullet API, CPU DIRECT only."""
import numpy as np
from scipy.spatial.transform import Rotation, Slerp

def vec(value,n,name):
    a=np.asarray(value,dtype=float)
    if a.shape!=(n,) or not np.isfinite(a).all() or np.max(np.abs(a))>10000:
        raise ValueError("invalid "+name)
    return a.tolist()

def shape_spec(s):
    if not isinstance(s,dict) or s.get("type") not in ("box","sphere"):raise ValueError("unsupported collision shape")
    kind=s["type"]
    dims=vec(s.get("half_extents",[.5]*3),3,"half extents") if kind=="box" else [float(s.get("radius",.5))]*3
    if not all(np.isfinite(dims)) or not all(0<x<=100 for x in dims):raise ValueError("invalid collision dimensions")
    offset=vec(s.get("offset",[0,0,0]),3,"offset")
    orientation=vec(s.get("rotation",[0,0,0,1]),4,"rotation")
    if abs(np.linalg.norm(orientation)-1)>1e-5:raise ValueError("nonunit quaternion")
    return kind,dims,offset,orientation

class BulletClip:
    def __init__(self,duration,bodies,gravity=(0,-9.81,0),rate=60,pingpong=False):
        if not np.isfinite(duration) or duration<=0 or type(rate) is not int or not 5<=rate<=240 or duration*rate>18000:raise ValueError("invalid clip budget")
        if not isinstance(bodies,list) or not 1<=len(bodies)<=64:raise ValueError("invalid body count")
        gravity=vec(gravity,3,"gravity"); specs=[]
        for body in bodies:
            shapes=body["shapes"]
            if not isinstance(shapes,list) or not 1<=len(shapes)<=16:raise ValueError("invalid compound shape count")
            shapes=[shape_spec(s) for s in shapes]
            pos=vec(body.get("position",[0,2,0]),3,"position")
            q=vec(body.get("rotation",[0,0,0,1]),4,"rotation")
            if abs(np.linalg.norm(q)-1)>1e-5:raise ValueError("nonunit quaternion")
            v=vec(body.get("velocity",[0,0,0]),3,"velocity")
            w=vec(body.get("angular_velocity",[0,0,0]),3,"angular velocity")
            mass,friction,restitution=map(float,(body.get("mass",1),body.get("friction",.5),body.get("restitution",.2)))
            if not np.isfinite([mass,friction,restitution]).all() or not 0<=mass<=10000 or not 0<=friction<=2 or not 0<=restitution<=1:raise ValueError("invalid body material")
            specs.append((shapes,pos,q,v,w,mass,friction,restitution))
        try:import pybullet as b
        except ImportError as e:raise RuntimeError("Optional PyBullet backend unavailable; explicitly select legacy sphere clip or install a reviewed isolated physics environment") from e
        self.duration=float(duration);self.pingpong=bool(pingpong)
        span=duration/(2 if pingpong else 1);n=max(1,int(np.ceil(span*rate)))
        self.cache=np.empty((n+1,len(bodies),3),float);self.rotations=np.empty((n+1,len(bodies),4),float)
        cid=b.connect(b.DIRECT)
        if cid<0:raise RuntimeError("Bullet DIRECT connection failed")
        try:
            kw={"physicsClientId":cid}
            b.setGravity(*gravity,**kw);b.setTimeStep(span/n/4,**kw)
            b.setPhysicsEngineParameter(numSolverIterations=50,deterministicOverlappingPairs=1,**kw)
            floor=b.createCollisionShape(b.GEOM_PLANE,planeNormal=[0,1,0],**kw)
            floor_id=b.createMultiBody(baseMass=0,baseCollisionShapeIndex=floor,**kw)
            b.changeDynamics(floor_id,-1,lateralFriction=.8,restitution=.5,**kw)
            ids=[]
            for shapes,pos,q,v,w,mass,friction,restitution in specs:
                shape=b.createCollisionShapeArray(shapeTypes=[b.GEOM_BOX if s[0]=="box" else b.GEOM_SPHERE for s in shapes],halfExtents=[s[1] for s in shapes],radii=[s[1][0] for s in shapes],collisionFramePositions=[s[2] for s in shapes],collisionFrameOrientations=[s[3] for s in shapes],**kw)
                if shape<0:raise RuntimeError("Bullet collision shape failed")
                i=b.createMultiBody(baseMass=mass,baseCollisionShapeIndex=shape,basePosition=pos,baseOrientation=q,**kw)
                if i<0:raise RuntimeError("Bullet body failed")
                b.changeDynamics(i,-1,lateralFriction=friction,restitution=restitution,**kw)
                if mass:b.resetBaseVelocity(i,linearVelocity=v,angularVelocity=w,**kw)
                ids.append(i)
            for k in range(n+1):
                for i,body in enumerate(ids):self.cache[k,i],self.rotations[k,i]=b.getBasePositionAndOrientation(body,**kw)
                if k<n:
                    for _ in range(4):b.stepSimulation(**kw)
            if not np.isfinite(self.cache).all() or not np.isfinite(self.rotations).all():raise RuntimeError("nonfinite Bullet simulation")
        finally:b.disconnect(cid)
    def pose(self,t,index):
        if not np.isfinite(t) or type(index) is not int or not 0<=index<self.cache.shape[1]:raise ValueError("invalid sample")
        phase=1-abs(2*(t/self.duration%1)-1) if self.pingpong else np.clip(t/self.duration,0,1)
        x=phase*(len(self.cache)-1);i=min(int(x),len(self.cache)-2);a=x-i
        pos=self.cache[i,index]*(1-a)+self.cache[i+1,index]*a
        rot=Slerp([0,1],Rotation.from_quat(self.rotations[i:i+2,index]))([a]).as_matrix()[0]
        return pos,rot

def make_contact_clip(duration,params):
    from rigid import ContactClip
    params=dict(params);backend=params.pop("backend","sphere")
    if backend=="sphere":return ContactClip(duration,**params)
    if backend=="bullet":return BulletClip(duration,**params)
    raise ValueError("unknown contact backend")
