"""Thin dielectric clearcoat, fixed IOR 1.5, layered GGX approximation."""
import numpy as np

def validate(factor,roughness):
    for x in (factor,roughness):
        if type(x) not in (int,float) or not np.isfinite(x) or not 0<=x<=1:raise ValueError("invalid clearcoat factor or roughness")

def unit(x):
    x=np.asarray(x,float)
    return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-12)

def coat_weight(normal,view,strength):
    nv=np.clip(np.sum(unit(normal)*unit(view),axis=-1),0,1)
    return np.asarray(strength)*(.04+.96*(1-nv)**5)

def layer(base,normal,view,light,strength,roughness,visibility=1.,intensity=2.5,reflection=None):
    """Layer direct and optional environment radiance over the complete base incl. emission."""
    n,v,l=unit(normal),unit(view),unit(light);h=unit(v+l)
    dot=lambda a,b:np.clip(np.sum(a*b,axis=-1),0,1)
    nl,nv,nh=dot(n,l),dot(n,v),dot(n,h)
    r=np.clip(np.asarray(roughness,float),.04,1);a2=r**4
    d=a2/(np.pi*np.maximum((nh*nh*(a2-1)+1)**2,1e-10))
    k=(r+1)**2/8
    g=nl/np.maximum(nl*(1-k)+k,1e-12)*nv/np.maximum(nv*(1-k)+k,1e-12)
    lobe=d*g/np.maximum(4*nl*nv,1e-8)*nl*visibility*intensity
    w=coat_weight(n,v,strength)[...,None]
    coat=lobe[...,None]
    if reflection is not None:coat=coat+np.asarray(reflection,float)
    return np.asarray(base,float)*(1-w)+coat*w
