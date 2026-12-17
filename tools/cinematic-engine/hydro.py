"""Loopable prescribed boat path, approximate dispersive wake and hydrostatic pose.
Not a coupled Navier-Stokes or rigid-hull solver. World coordinates X,Y(up),Z.
"""
import numpy as np
from waves import WaveField

class BoatPath:
    def __init__(self,duration,center=(2.,2.),radius=1.,cycles=1):
        if not np.isfinite([duration,*center,radius,cycles]).all() or duration<=0 or radius<=0 or int(cycles)!=cycles or cycles<1:raise ValueError('invalid boat path')
        self.duration=duration;self.center=np.asarray(center,float);self.radius=radius;self.omega=2*np.pi*cycles/duration
    def sample(self,t):
        p=self.omega*(t%self.duration);c,s=np.cos(p),np.sin(p)
        return self.center+self.radius*np.array([c,s]),self.radius*self.omega*np.array([-s,c])

class WakeField(WaveField):
    def __init__(self,boat, strength=.10,wavelength=.65,decay=2.,**kwargs):
        super().__init__(**kwargs)
        if not np.isfinite([strength,wavelength,decay]).all() or strength<0 or min(wavelength,decay)<=0:raise ValueError('invalid wake')
        if not np.isclose(boat.duration,self.duration):raise ValueError('duration mismatch')
        self.boat=boat;self.strength=strength;self.wavelength=wavelength;self.decay=decay
    def wake(self,x,z,t):
        pos,v=self.boat.sample(t);forward=v/np.linalg.norm(v);d=np.stack(np.broadcast_arrays(np.asarray(x)-pos[0],np.asarray(z)-pos[1]),-1)
        aft=-d@forward;side=d@np.array([-forward[1],forward[0]])
        s=np.maximum(aft,0);width=.16+.34*s
        env=(1-np.exp(-s*s/.12))*np.exp(-s/self.decay)
        flank=np.exp(-((np.abs(side)-width)/(.12+.12*s))**2)
        h=self.strength*env*flank*np.sin(2*np.pi*(s+.5*np.abs(side))/self.wavelength)
        return h,np.clip(env*flank*(.5+.5*np.cos(2*np.pi*s/self.wavelength)),0,1)
    def sample(self,x,z,t):
        h,n,v=super().sample(x,z,t);e=1e-4;w,_=self.wake(x,z,t)
        dx=(self.wake(np.asarray(x)+e,z,t)[0]-self.wake(np.asarray(x)-e,z,t)[0])/(2*e)
        dz=(self.wake(x,np.asarray(z)+e,t)[0]-self.wake(x,np.asarray(z)-e,t)[0])/(2*e)
        dt=(self.wake(x,z,t+e)[0]-self.wake(x,z,t-e)[0])/(2*e)
        normal=np.stack([n[...,0]/n[...,1]-dx,np.ones_like(h),n[...,2]/n[...,1]-dz],-1);normal/=np.linalg.norm(normal,axis=-1,keepdims=True)
        return h+w,normal,v+dt
    def pose(self,t,draft=.1):
        pos,v=self.boat.sample(t);h,n,_=super().sample(*pos,t);f=np.array([v[0],0,v[1]]);f-=n*np.dot(f,n);f/=np.linalg.norm(f);right=np.cross(n,f)
        return np.array([pos[0],h-draft,pos[1]]),np.column_stack([right,n,f])

def foam_material(wave,t,material,resolution=128):
    """Dynamic water albedo/roughness texture. UVs use bottom-left origin."""
    from dataclasses import replace
    from pbr_scene import linear_to_srgb
    if not 8<=resolution<=512:raise ValueError('invalid foam resolution')
    x,z=np.meshgrid((np.arange(resolution)+.5)*wave.width/resolution,(np.arange(resolution)+.5)*wave.length/resolution)
    if hasattr(wave,'foam_at_labels'):
        foam=wave.foam_at_labels(x,z,t)
    else:
        _,foam=wave.wake(x,z,t)
    foam=np.clip(foam*1.6,0,1)[...,None]
    base=np.array(material.base_color);rgb=linear_to_srgb(base*(1-foam)+np.array([.85,.9,.92])*foam)
    mr=np.broadcast_to([1.,material.roughness,material.metallic],rgb.shape).copy();mr[:,:,1]=material.roughness*(1-foam[:,:,0])+.85*foam[:,:,0];mr[:,:,2]*=1-foam[:,:,0]
    return replace(material,base_color=(1.,1.,1.),base_texture=np.clip(rgb,0,1),mr_texture=mr,roughness=1.,metallic=1.)

def hull_transform(vertices,normals,wave,t,position,scale,draft=.1):
    """Hull authored Y-up, +Z forward; return camera-space geometry."""
    p,R=wave.pose(t,draft);axes=np.array([-1.,-1.,1.]);v=(np.asarray(vertices)@R.T+p)*axes*scale+position
    n=None if normals is None else np.asarray(normals)@R.T*axes
    return v,n

def refract_direction(incident,normal,ior=1.333):
    """Snell transmission from air into dielectric, normalized incident rays.
    Normal points toward incident medium. No total internal reflection here."""
    if not np.isfinite(ior) or ior<1:raise ValueError('IOR must be >= 1')
    i=np.asarray(incident,float);n=np.asarray(normal,float)
    i=i/np.maximum(np.linalg.norm(i,axis=-1,keepdims=True),1e-12);n=n/np.maximum(np.linalg.norm(n,axis=-1,keepdims=True),1e-12)
    eta=1/ior;c=np.clip(-np.sum(i*n,axis=-1,keepdims=True),0,1)
    return eta*i+(eta*c-np.sqrt(np.maximum(0,1-eta*eta*(1-c*c))))*n

def refract_plate(roi,mask,wave,t,ior=1.333,strength=24.):
    """Masked screen-space refraction of an already-rendered background;
    no ray/geometry intersections or transmission through multiple surfaces."""
    import cv2 as cv
    if not np.isfinite(strength) or not 0<=strength<=128:raise ValueError('invalid refraction strength')
    h,w=roi.shape[:2];y,x=np.mgrid[:h,:w].astype(np.float32)
    _,n,_=wave.sample(x/max(w-1,1)*wave.width,y/max(h-1,1)*wave.length,t)
    ray=refract_direction([0,-1,0],n,ior);dx=ray[...,0]*strength;dy=ray[...,2]*strength
    warped=cv.remap(roi,(x+dx).astype(np.float32),(y+dy).astype(np.float32),cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT_101)
    a=np.clip(mask,0,1)[...,None];return np.uint8(np.clip(roi*(1-a)+warped*a,0,255))
