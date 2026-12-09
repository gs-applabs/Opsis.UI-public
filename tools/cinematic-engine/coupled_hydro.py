"""Reduced two-way heave/water mode, linear periodic steady-state solution.
Not full CFD, nonlinear waves, or six-degree-of-freedom vessel dynamics.
"""
import numpy as np
from scipy.interpolate import CubicSpline
from hydro import WakeField
from waves import WaveField

class CoupledWakeField(WakeField):
    def __init__(self,boat,coupling=None,**kwargs):
        super().__init__(boat,**kwargs)
        opts={"hull_mass":10.,"water_mass":20.,"spring":90.,"damping":8.,"restoring":120.,"water_damping":12.,"radius":.7,"samples":256}
        if not isinstance(coupling,dict) or set(coupling)-set(opts):raise ValueError("invalid coupling options")
        opts.update(coupling)
        n=opts.pop("samples")
        if type(n) is not int or not 64<=n<=2048:raise ValueError("invalid coupling sample budget")
        if any(type(x) not in (int,float) or not np.isfinite(x) or not .001<=x<=10000 for x in opts.values()):raise ValueError("invalid coupling parameter")
        self.coupling=opts;self.samples=n
        mh,mw,k,c,k0,c0,r=(opts[x] for x in ("hull_mass","water_mass","spring","damping","restoring","water_damping","radius"))
        times=np.arange(n)*self.duration/n
        pos=np.asarray([boat.sample(t)[0] for t in times])
        bg=np.asarray([WaveField.sample(self,x,z,t)[0] for (x,z),t in zip(pos,times)])
        # Transform a periodic external forcing to solve the two linear equations:
        # mh*h'' = k*(w-h)+c*(w'-h'); mw*w'' = -same+k0*(b-w)+c0*(b'-w').
        # The internal pair is equal and opposite. Water displacement feeds back into the hull.
        omega=2*np.pi*np.fft.rfftfreq(n,self.duration/n);s=1j*omega
        pair=k+c*s;restore=k0+c0*s
        matrix=np.empty((len(s),2,2),complex)
        matrix[:,0,0]=mh*s*s+pair;matrix[:,0,1]=-pair
        matrix[:,1,0]=-pair;matrix[:,1,1]=mw*s*s+pair+restore
        rhs=np.zeros((len(s),2,1),complex);rhs[:,1,0]=restore*np.fft.rfft(bg)
        modes=np.linalg.solve(matrix,rhs)[:,:,0]
        state=np.fft.irfft(modes,n=n,axis=0)
        if not np.isfinite(state).all():raise ValueError("nonfinite coupled solution")
        full_t=np.r_[times,self.duration]
        self._state=CubicSpline(full_t,np.vstack([state,state[0]]),bc_type="periodic")
        self._background=CubicSpline(full_t,np.r_[bg,bg[0]],bc_type="periodic")
        self._radius=r
    def state(self,t):
        t=t%self.duration
        h,w=self._state(t);dh,dw=self._state(t,1)
        k,c=(self.coupling[x] for x in ("spring","damping"))
        force=float(k*(w-h)+c*(dw-dh))
        return {"hullHeave":float(h),"waterHeight":float(w),"hullVelocity":float(dh),"waterVelocity":float(dw),"hullForce":force,"waterReaction":-force,"backgroundHeight":float(self._background(t))}
    def sample(self,x,z,t):
        h,n,v=super().sample(x,z,t)
        pos,vel=self.boat.sample(t);q=self.state(t)
        x,z=np.broadcast_arrays(np.asarray(x,float),np.asarray(z,float))
        dx=x-pos[0];dz=z-pos[1];r2=self._radius**2
        g=np.exp(-(dx*dx+dz*dz)/(2*r2));delta=q["waterHeight"]-q["backgroundHeight"]
        height=h+delta*g
        gx=-dx/r2*g;gz=-dz/r2*g
        nx=n[...,0]/n[...,1]-delta*gx;nz=n[...,2]/n[...,1]-delta*gz
        normal=np.stack([nx,np.ones_like(height),nz],-1);normal/=np.linalg.norm(normal,axis=-1,keepdims=True)
        dv=q["waterVelocity"]-float(self._background(t%self.duration,1))
        gt=(dx*vel[0]+dz*vel[1])/r2*g
        return height,normal,v+dv*g+delta*gt
    def pose(self,t,draft=.1):
        p,R=super().pose(t,draft)
        p[1]=self.state(t)["hullHeave"]-draft
        return p,R
