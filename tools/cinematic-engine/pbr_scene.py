"""CPU opaque PBR subset: linear-light GGX, UV/normal interpolation and directional shadows.
Camera space +Z forward; +Y down. RGB linear radiance internally, BGR8 at output.
Explicit textures, not automatic glTF material extraction. No indirect GI or volumetric ray tracing.
"""
from dataclasses import dataclass,field,replace
import numpy as np
import cv2 as cv
from clearcoat import validate as validate_clearcoat,layer as clearcoat_layer
from specular_factors import dielectric_f0,payload as specular_payload,mixed_endpoints,schlick,custom as custom_specular,textured_payload


def unit(x):
    x=np.asarray(x,float); return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-12)

def directional_shadow_geometry(meshes,light,shadow_size):
    """Shared CPU/GPU directional shadow footprint; bounded per-mesh workspace.

    XY uses the original CPU footprint and texel bias. Z bounds additionally
    provide the affine depth normalization needed by the Vulkan attachment.
    """
    n=-unit(light)
    ref=np.array([0.,1.,0.]) if abs(n[1])<.95 else np.array([1.,0.,0.])
    x=unit(np.cross(ref,n));y=np.cross(n,x);basis=np.stack([x,y,n],axis=1)
    lo=np.full(3,np.inf);hi=np.full(3,-np.inf)
    for mesh in meshes:
        q=mesh[0]@basis
        lo=np.minimum(lo,q.min(0));hi=np.maximum(hi,q.max(0))
    if not np.isfinite(lo).all() or not np.isfinite(hi).all():
        raise ValueError('invalid directional shadow bounds')
    extent=hi-lo
    mid=lo+extent*.5
    span=max(float(extent[:2].max()),.01)*1.05
    zspan=max(float(extent[2]),.01)*1.10
    scale=(shadow_size-2)/span
    zlo=mid[2]-zspan/2
    if not np.isfinite([*mid,span,zspan,scale,zlo]).all() or scale<=0:
        raise ValueError('invalid directional shadow projection')
    return basis,mid,scale,span/shadow_size,zlo,zspan

def srgb_to_linear(x):
    x=np.asarray(x,float);return np.where(x<=.04045,x/12.92,((np.maximum(x,0)+.055)/1.055)**2.4)

def linear_to_srgb(x):
    x=np.maximum(np.asarray(x,float),0);return np.where(x<=.0031308,12.92*x,1.055*x**(1/2.4)-.055)

@dataclass
class Material:
    base_color: tuple=(.8,.8,.8)
    metallic: float=0.
    roughness: float=.4
    emissive: tuple=(0.,0.,0.)
    base_texture: object=None # RGB sRGB in [0,1]
    mr_texture: object=None # RGB linear; G roughness, B metallic (glTF convention)
    alpha_mode: str="OPAQUE"
    opacity: float=1.
    alpha_cutoff: float=.5
    alpha_texture: object=None # linear scalar texture, stored HxWx1
    normal_texture: object=None # tangent-space RGB, linear
    normal_scale: float=1.
    occlusion_texture: object=None
    occlusion_strength: float=1.
    emissive_texture: object=None
    unlit: bool=False
    vertex_colors: object=None # optional per-primitive linear RGBA, not shared material state
    tangents: object=None # per-primitive XYZ and glTF handedness
    texture_uv_sets: dict=field(default_factory=dict)
    texture_transforms: dict=field(default_factory=dict) # glTF offset, rotation, scale
    samplers: dict=field(default_factory=dict) # per texture: (wrapS, wrapT, magFilter[, minFilter])
    ior: float=1.5 # KHR_materials_ior, 0 is legacy specular compatibility
    specular_factor: float=1.
    specular_color: tuple=(1.,1.,1.)
    specular_texture: object=None # linear alpha channel HxWx1
    specular_color_texture: object=None # sRGB RGB
    clearcoat_factor: float=0.
    clearcoat_roughness: float=0.
    clearcoat_texture: object=None # linear RGB, R
    clearcoat_roughness_texture: object=None # linear RGB, G
    clearcoat_normal_texture: object=None # independent tangent-space normal map
    clearcoat_normal_scale: float=1.
    double_sided: bool=True # Preserve legacy authored meshes; glTF explicitly defaults to False.
    @property
    def specular_payload(self):return specular_payload(self.ior,self.specular_factor,self.specular_color)
    @property
    def dielectric_f0(self):return dielectric_f0(self.ior)
    def __post_init__(self):
        if type(self.double_sided) is not bool:raise ValueError('invalid double-sided flag')
        self.specular_payload
        validate_clearcoat(self.clearcoat_factor,self.clearcoat_roughness)
        if type(self.clearcoat_normal_scale) not in (int,float) or not np.isfinite(self.clearcoat_normal_scale):raise ValueError('invalid clearcoat normal scale')
        if self.unlit and (self.clearcoat_factor or any(t is not None for t in (self.clearcoat_texture,self.clearcoat_roughness_texture,self.clearcoat_normal_texture))):raise ValueError('clearcoat incompatible with unlit')
        if type(self.unlit) is not bool:raise ValueError('invalid unlit flag')
        if self.vertex_colors is not None:
            c=np.asarray(self.vertex_colors,float)
            if c.ndim!=2 or c.shape[1]!=4 or not np.isfinite(c).all() or np.any((c<0)|(c>1)):raise ValueError('invalid vertex colors')
            self.vertex_colors=c
        if self.tangents is not None:
            t=np.asarray(self.tangents,float)
            if t.ndim!=2 or t.shape[1]!=4 or not np.isfinite(t).all() or np.any(np.linalg.norm(t[:,:3],axis=1)<1e-10) or not np.all(np.isin(t[:,3],[-1,1])):raise ValueError('invalid tangents')
            self.tangents=t
        if not isinstance(self.texture_uv_sets,dict) or any(k not in ('base_texture','mr_texture','alpha_texture','normal_texture','occlusion_texture','emissive_texture','specular_texture','specular_color_texture','clearcoat_texture','clearcoat_roughness_texture','clearcoat_normal_texture') or type(v) is not int or not 0<=v<MAX_UV_SETS for k,v in self.texture_uv_sets.items()):raise ValueError('invalid UV set mapping')
        if not isinstance(self.texture_transforms,dict):raise ValueError('invalid texture transforms')
        for name,spec in self.texture_transforms.items():
            if name not in ('base_texture','mr_texture','alpha_texture','normal_texture','occlusion_texture','emissive_texture','specular_texture','specular_color_texture','clearcoat_texture','clearcoat_roughness_texture','clearcoat_normal_texture'):raise ValueError('invalid texture transform slot')
            if not isinstance(spec,dict) or set(spec)-{'offset','rotation','scale'}:raise ValueError('invalid texture transform')
            for k,default in [('offset',[0,0]),('scale',[1,1]),('rotation',0)]:
                x=np.asarray(spec.get(k,default),float)
                if x.shape!=(() if k=='rotation' else (2,)) or not np.isfinite(x).all():raise ValueError('invalid texture transform value')
        if not isinstance(self.samplers,dict):raise ValueError('invalid samplers')
        for name,spec in self.samplers.items():
            if name not in ('base_texture','mr_texture','alpha_texture','normal_texture','occlusion_texture','emissive_texture','specular_texture','specular_color_texture','clearcoat_texture','clearcoat_roughness_texture','clearcoat_normal_texture') or len(spec) not in (3,4) or (len(spec)==4 and spec[3] not in (9728,9729,9984,9985,9986,9987)) or spec[0] not in WRAPS or spec[1] not in WRAPS or spec[2] not in (9728,9729):raise ValueError('invalid texture sampler')
        for name in ('base_color','emissive'):
            a=np.asarray(getattr(self,name),float)
            if a.shape!=(3,) or not np.isfinite(a).all() or np.any(a<0) or (name=='base_color' and np.any(a>1)):raise ValueError('invalid '+name)
        if not (0<=self.metallic<=1 and .04<=self.roughness<=1):raise ValueError('invalid metallic/roughness')
        if self.alpha_mode not in ("OPAQUE","MASK","BLEND") or not 0<=self.opacity<=1 or not 0<=self.alpha_cutoff<=1 or not 0<=self.occlusion_strength<=1 or not np.isfinite(self.normal_scale):raise ValueError("invalid material alpha or texture factors")
        if self.alpha_texture is not None and (np.ndim(self.alpha_texture)!=3 or self.alpha_texture.shape[2]!=1 or min(self.alpha_texture.shape[:2])<1 or not np.isfinite(self.alpha_texture).all() or np.any((self.alpha_texture<0)|(self.alpha_texture>1))):raise ValueError("invalid alpha texture")
        if self.specular_texture is not None:
            q=np.asarray(self.specular_texture)
            if q.ndim!=3 or q.shape[2]!=1 or min(q.shape[:2])<1 or not np.isfinite(q).all() or np.any((q<0)|(q>1)):raise ValueError('invalid specular strength texture')
            self.specular_texture=q
        for tex in (self.base_texture,self.mr_texture,self.normal_texture,self.occlusion_texture,self.emissive_texture,self.specular_color_texture,self.clearcoat_texture,self.clearcoat_roughness_texture,self.clearcoat_normal_texture):
            if tex is not None and (np.ndim(tex)!=3 or tex.shape[2]!=3 or min(tex.shape[:2])<1 or not np.isfinite(tex).all() or np.any((tex<0)|(tex>1))):raise ValueError('invalid texture')

MAX_UV_SETS=8
WRAPS=(10497,33071,33648)
def camera_front_faces(vertices,faces):
    """Camera at the origin, +Z forward. Keep winding facing the camera."""
    p=np.asarray(vertices,dtype=float)[faces]
    n=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
    return np.einsum('ij,ij->i',n,p[:,0])<0


def tex_index(i,n,mode):
    if mode==10497:return i%n
    if mode==33071:return np.clip(i,0,n-1)
    if mode==33648:
        q=i%(2*n)
        return np.where(q<n,q,2*n-1-q)
    raise ValueError('invalid wrap mode')

def tex_coord(x,mode):
    if mode==10497:return x%1
    if mode==33071:return np.clip(x,0,1)
    if mode==33648:return x%2
    raise ValueError('invalid wrap mode')

def sample(tex,uv,wrap_s=10497,wrap_t=10497,filter_mode=9729,srgb=False):
    """Base-level sampling, UV bottom-left, image top-left. Color interpolation in linear light."""
    uv=np.asarray(uv,float)
    if uv.ndim!=2 or uv.shape[1]!=2 or not np.isfinite(uv).all():raise ValueError('invalid sample UV')
    h,w=tex.shape[:2]
    u=tex_coord(uv[:,0],wrap_s)*w;v=tex_coord(1-uv[:,1],wrap_t)*h
    def read(x,y):
        q=tex[tex_index(y,h,wrap_t),tex_index(x,w,wrap_s)]
        return srgb_to_linear(q) if srgb else q
    if filter_mode==9728:return read(np.floor(u).astype(int),np.floor(v).astype(int))
    if filter_mode!=9729:raise ValueError('invalid filter')
    u-=.5;v-=.5;x=np.floor(u).astype(int);y=np.floor(v).astype(int);a=(u-x)[:,None];b=(v-y)[:,None]
    return (read(x,y)*(1-a)+read(x+1,y)*a)*(1-b)+(read(x,y+1)*(1-a)+read(x+1,y+1)*a)*b

def transform_uv(mat,name,uv):
    uv=np.asarray(uv,float);spec=mat.texture_transforms.get(name)
    if spec is None:return uv
    # KHR_texture_transform is defined in glTF top-left UV convention.
    q=uv.copy();q[:,1]=1-q[:,1];q*=np.asarray(spec.get('scale',[1,1]),float)
    a=float(spec.get('rotation',0));c,s=np.cos(a),np.sin(a)
    q=q@np.array([[c,s],[-s,c]])+np.asarray(spec.get('offset',[0,0]),float)
    q[:,1]=1-q[:,1];return q

def select_uv(mat,name,uv):
    uv=np.asarray(uv,float);i=mat.texture_uv_sets.get(name,0)*2
    if uv.ndim!=2 or uv.shape[1]<i+2:raise ValueError('missing texture UV set')
    return uv[:,i:i+2]

def mip_chain(tex,srgb=False):
    """Area-filtered NPOT pyramid in linear light, with bounded float32 storage."""
    tex=np.asarray(tex)
    if tex.size*4>128*1024**2:raise ValueError('mipmap texture budget exceeded')
    first=np.asarray(srgb_to_linear(tex) if srgb else tex,np.float32)
    levels=[first]
    while min(first.shape[:2])>1 or max(first.shape[:2])>1:
        h,w=first.shape[:2];first=cv.resize(first,(max(1,w//2),max(1,h//2)),interpolation=cv.INTER_AREA)
        if first.ndim==2:first=first[...,None]
        levels.append(first)
    return levels

def sample_material(mat,name,uv,derivatives=None,cache=None):
    tex=getattr(mat,name);coords=transform_uv(mat,name,select_uv(mat,name,uv))
    spec=mat.samplers.get(name,(10497,10497,9729));ws,wt,mag=spec[:3];srgb=name in ('base_texture','emissive_texture','specular_color_texture')
    if derivatives is None or len(spec)==3:return sample(tex,coords,ws,wt,mag,srgb)
    dx,dy=derivatives
    dx=transform_uv(mat,name,select_uv(mat,name,np.asarray(uv)+dx))-coords
    dy=transform_uv(mat,name,select_uv(mat,name,np.asarray(uv)+dy))-coords
    wh=np.array([tex.shape[1],tex.shape[0]])
    rho=np.maximum(np.linalg.norm(dx*wh,axis=1),np.linalg.norm(dy*wh,axis=1))
    small=rho>1;out=np.empty((len(coords),tex.shape[2]),float)
    if (~small).any():out[~small]=sample(tex,coords[~small],ws,wt,mag,srgb)
    if not small.any():return out
    mini=spec[3]
    if mini in (9728,9729):
        out[small]=sample(tex,coords[small],ws,wt,mini,srgb);return out
    key=(id(tex),srgb)
    if cache is None:levels=mip_chain(tex,srgb)
    else:
        if key not in cache:
            levels=mip_chain(tex,srgb)
            if sum(v.nbytes for chain in cache.values() for v in chain)+sum(v.nbytes for v in levels)>256*1024**2:raise ValueError('mipmap scene budget exceeded')
            cache[key]=levels
        levels=cache[key]
    lod=np.clip(np.log2(rho[small]),0,len(levels)-1);q=coords[small]
    mode=9728 if mini in (9984,9986) else 9729
    lo=np.floor(lod).astype(int) if mini in (9986,9987) else np.floor(lod+.5).astype(int)
    hi=np.minimum(lo+1,len(levels)-1)
    def gather(indices):
        values=np.empty((len(q),tex.shape[2]),float)
        for k in np.unique(indices):
            sel=indices==k;values[sel]=sample(levels[k],q[sel],ws,wt,mode,False)
        return values
    v=gather(lo)
    if mini in (9986,9987):
        a=(lod-lo)[:,None];v=v*(1-a)+gather(hi)*a
    out[small]=v
    return out

def barycentric_gradients(xy):
    a,b,c=np.asarray(xy,float)
    den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
    if abs(den)<1e-12:return np.zeros(3),np.zeros(3)
    dx=np.array([b[1]-c[1],c[1]-a[1],a[1]-b[1]])/den
    dy=np.array([c[0]-b[0],a[0]-c[0],b[0]-a[0]])/den
    return dx,dy

def perspective_uv_gradients(xy,z,triangle_uv,uv,depth):
    # Analytic screen derivatives of perspective-correct interpolation N/D.
    dx,dy=barycentric_gradients(xy);invz=1/np.asarray(z)
    def derivative(g):
        d=g*invz
        return (d@triangle_uv-uv*d.sum())*depth[:,None]
    return derivative(dx),derivative(dy)

def minification_enabled(mat):
    return any(len(s)==4 for s in mat.samplers.values())

def material_alpha(mat,uv,colors=None,derivatives=None,cache=None):
    if mat.alpha_mode=='OPAQUE':return np.ones(len(uv))
    a=np.full(len(uv),mat.opacity,dtype=float)
    if mat.alpha_texture is not None:a*=sample_material(mat,'alpha_texture',uv,derivatives,cache)[:,0]
    if colors is not None:a*=np.clip(colors[:,3],0,1)
    return a

def mapped_normal(mat,normal,uv,p,triangle_uv,tangents=None,front_sign=None,derivatives=None,cache=None,slot='normal_texture',scale=None):
    if getattr(mat,slot) is None:return normal
    scale=mat.normal_scale if scale is None else scale
    # Imported tangent basis is used for untransformed normal UVs; otherwise regenerate.
    if tangents is not None and mat.texture_uv_sets.get(slot,0)==0 and not mat.texture_transforms.get(slot):
        t=unit(tangents[:,:3]-normal*np.sum(normal*tangents[:,:3],axis=1,keepdims=True))
        sign=np.where(tangents[:,3]<0,-1.,1.)
        if front_sign is not None:sign*=front_sign
        b=unit(np.cross(normal,t))*sign[:,None]
        n=sample_material(mat,slot,uv,derivatives,cache)*2-1;n[:,:2]*=scale
        return unit(t*n[:,0:1]+b*n[:,1:2]+normal*n[:,2:3])
    triangle_uv=transform_uv(mat,slot,select_uv(mat,slot,triangle_uv))
    d1,d2=p[1]-p[0],p[2]-p[0];u1,u2=triangle_uv[1]-triangle_uv[0],triangle_uv[2]-triangle_uv[0]
    det=u1[0]*u2[1]-u1[1]*u2[0]
    if abs(det)<1e-10:return normal
    tangent=(d1*u2[1]-d2*u1[1])/det
    bitangent=(d2*u1[0]-d1*u2[0])/det
    tangent=unit(tangent-normal*(normal@tangent)[:,None]);b=unit(np.cross(normal,tangent));sign=np.where(b@bitangent<0,-1.,1.)
    # Renderer UV v is flipped relative to glTF. Restore glTF +V normal-map convention.
    b*=(-sign)[:,None]
    n=sample_material(mat,slot,uv,derivatives,cache)*2-1;n[:,:2]*=scale
    return unit(tangent*n[:,0:1]+b*n[:,1:2]+normal*n[:,2:3])

def sample_specular(mat,uv,derivatives=None,cache=None):
    if mat.specular_texture is None and mat.specular_color_texture is None:return None
    strength=np.ones(len(uv)) if mat.specular_texture is None else sample_material(mat,'specular_texture',uv,derivatives,cache)[:,0]
    color=np.ones((len(uv),3)) if mat.specular_color_texture is None else sample_material(mat,'specular_color_texture',uv,derivatives,cache)
    return textured_payload(mat.ior,mat.specular_factor,mat.specular_color,strength,color)

def brdf(base,metal,rough,n,v,l,visibility=1.,intensity=2.5,ambient=.12,ior=1.5,specular_factor=1.,specular_color=(1.,1.,1.),sampled_specular=None):
    """Cook-Torrance GGX/Smith-Schlick, Schlick Fresnel, Lambert diffuse."""
    n,v,l=unit(n),unit(v),unit(l);h=unit(v+l)
    dot=lambda a,b: np.clip(np.sum(a*b,axis=-1),0,1)
    nl,nv,nh,vh=dot(n,l),dot(n,v),dot(n,h),dot(v,h)
    a2=np.maximum(rough,.04)**4
    D=a2/(np.pi*np.maximum((nh*nh*(a2-1)+1)**2,1e-10))
    k=(rough+1)**2/8
    G=nl/(nl*(1-k)+k)*nv/(nv*(1-k)+k)
    F0,F90=mixed_endpoints(base,metal,ior,specular_factor,specular_color,sampled_specular)
    F=schlick(F0,F90,vh)
    spec=D[...,None]*G[...,None]*F/np.maximum(4*nl*nv,1e-8)[...,None]
    diffuse=(1-F)*(1-metal[...,None])*base/np.pi
    if sampled_specular is not None or custom_specular(specular_factor,specular_color):
        q=specular_payload(ior,specular_factor,specular_color) if sampled_specular is None else sampled_specular
        fd=schlick(q[...,:3],q[...,3:4],vh)
        diffuse=(1-np.max(fd,axis=-1,keepdims=True))*(1-metal[...,None])*base/np.pi
    return (diffuse+spec)*(nl*visibility*intensity)[...,None]+ambient*base*(1-.65*metal[...,None])

def clip(poly,near):
    # Attribute rows contain xyz, normal, uv. Linear clipping in camera space.
    out=[]
    for a,b in zip(poly,np.roll(poly,-1,axis=0)):
        x,y=a[2]>=near,b[2]>=near
        if x:out.append(a)
        if x!=y:out.append(a+(b-a)*((near-a[2])/(b[2]-a[2])))
    return np.asarray(out)

def coverage(xy,w,h,bounds=None):
    a,b,c=xy;x0=max(0,int(np.floor(xy[:,0].min())));x1=min(w,int(np.ceil(xy[:,0].max()))+1);y0=max(0,int(np.floor(xy[:,1].min())));y1=min(h,int(np.ceil(xy[:,1].max()))+1)
    if bounds is not None:
        bx0,by0,bx1,by1=bounds;x0=max(x0,bx0);y0=max(y0,by0);x1=min(x1,bx1);y1=min(y1,by1)
    if x0>=x1 or y0>=y1:return
    den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
    if abs(den)<1e-12:return
    yy,xx=np.mgrid[y0:y1,x0:x1];xx=xx+.5;yy=yy+.5
    q=((b[1]-c[1])*(xx-c[0])+(c[0]-b[0])*(yy-c[1]))/den;r=((c[1]-a[1])*(xx-c[0])+(a[0]-c[0])*(yy-c[1]))/den;s=1-q-r
    inside=(q>=-1e-9)&(r>=-1e-9)&(s>=-1e-9)
    return (slice(y0,y1),slice(x0,x1)),np.stack([q,r,s],axis=-1),inside

def coverage_tiles(xy,w,h,tile_size=256):
    """Bound per-triangle raster temporaries without changing pixel coordinates."""
    if type(tile_size) is not int or tile_size<1 or tile_size>1024:raise ValueError('invalid tile size')
    if not np.isfinite(xy).all():raise ValueError('nonfinite projected geometry')
    x0=max(0,int(np.floor(xy[:,0].min())));x1=min(w,int(np.ceil(xy[:,0].max()))+1)
    y0=max(0,int(np.floor(xy[:,1].min())));y1=min(h,int(np.ceil(xy[:,1].max()))+1)
    for y in range(y0,y1,tile_size):
        for x in range(x0,x1,tile_size):
            c=coverage(xy,w,h,(x,y,min(x+tile_size,x1),min(y+tile_size,y1)))
            if c is not None:yield c

class PBRScene:
    def __init__(self,w,h,focal,near=.05,light=(-.5,-.7,-1.),shadow_size=512,environment=None,exposure=1.,tone_map=False,tile_size=256):
        if min(w,h,focal,near)<=0 or not 32<=shadow_size<=4096:raise ValueError('invalid camera/shadow map')
        if type(tile_size) is not int or not 1<=tile_size<=1024:raise ValueError('invalid tile size')
        self.tile_size=tile_size
        self.w,self.h,self.focal,self.near=int(w),int(h),float(focal),float(near)
        if np.asarray(light).shape!=(3,) or not np.isfinite(light).all() or np.linalg.norm(light)<1e-9:raise ValueError('invalid light')
        self.light=unit(light);self.shadow_size=int(shadow_size);self.meshes=[]
        if not np.isfinite(exposure) or exposure<=0:raise ValueError("invalid exposure")
        self.environment=environment;self.exposure=float(exposure);self.tone_map=bool(tone_map)
    def add(self,v,faces,material=None,uv=None,normals=None,occlusion=None):
        v=np.asarray(v,float);faces=np.asarray(faces)
        if faces.dtype.kind not in 'iu':raise ValueError('mesh indices must be integers')
        if faces.size and (np.any(faces<0) or np.any(faces>=len(v))):raise ValueError('invalid mesh indices')
        faces=faces.astype(np.int64,copy=False)
        if v.ndim!=2 or v.shape[1]!=3 or len(v)==0 or not np.isfinite(v).all() or faces.ndim!=2 or faces.shape[1]!=3 or not len(faces) or np.any((faces<0)|(faces>=len(v))):raise ValueError('invalid mesh')
        mat=material or Material()
        if mat.vertex_colors is not None and len(mat.vertex_colors)!=len(v):raise ValueError('vertex color count mismatch')
        if uv is None and any(t is not None for t in (mat.base_texture,mat.mr_texture,mat.alpha_texture,mat.normal_texture,mat.occlusion_texture,mat.emissive_texture,mat.specular_texture,mat.specular_color_texture,mat.clearcoat_texture,mat.clearcoat_roughness_texture,mat.clearcoat_normal_texture)):raise ValueError('textured mesh needs UV')
        uv=np.zeros((len(v),2)) if uv is None else np.asarray(uv,float)
        if uv.ndim!=2 or uv.shape[0]!=len(v) or not 2<=uv.shape[1]<=2*MAX_UV_SETS or uv.shape[1]%2 or not np.isfinite(uv).all():raise ValueError('invalid UV')
        if any(getattr(mat,k) is not None and i*2+2>uv.shape[1] for k,i in mat.texture_uv_sets.items()):raise ValueError('missing texture UV set')
        if mat.tangents is not None and (len(mat.tangents)!=len(v) or normals is None):raise ValueError('tangents require matching normals and vertices')
        if normals is not None:
            normals=np.asarray(normals,float)
            if normals.shape!=v.shape or not np.isfinite(normals).all():raise ValueError('invalid normals')
        if occlusion is not None and (occlusion.shape!=(self.h,self.w) or not np.isfinite(occlusion).all() or np.any((occlusion<0)|(occlusion>1))):raise ValueError('invalid holdout')
        self.meshes.append((v,faces,mat,uv,normals,occlusion))
    def shadow_map(self):
        basis,mid,scale,texel,_,_=directional_shadow_geometry(self.meshes,self.light,self.shadow_size)
        def project(p):
            q=p@basis;return (q[...,:2]-mid[:2])*scale+self.shadow_size/2,q[...,2]
        depth=np.full((self.shadow_size,self.shadow_size),np.inf);mip_cache={}
        for v,faces,mat,uv,*_ in self.meshes:
            if mat.alpha_mode=="BLEND":continue # no opaque shadow from translucent surfaces
            xy,z=project(v)
            for ids in faces:
                for sl,b,mask in coverage_tiles(xy[ids],self.shadow_size,self.shadow_size,self.tile_size):
                    d=b@z[ids];r=depth[sl]
                    if mat.alpha_mode=="MASK":
                        colors=None if mat.vertex_colors is None else b[mask]@mat.vertex_colors[ids]
                        derivatives=None
                        if minification_enabled(mat):
                            gx,gy=barycentric_gradients(xy[ids]);derivatives=(gx@uv[ids],gy@uv[ids])
                        mask[mask]=material_alpha(mat,b[mask]@uv[ids],colors,derivatives,mip_cache)>=mat.alpha_cutoff
                    r[mask]=np.minimum(r[mask],d[mask])
        return depth,project,texel
    def render(self,background):
        if background.shape!=(self.h,self.w,3) or background.dtype!=np.uint8:raise ValueError('expected BGR8 background')
        if not self.meshes:return background.copy(),np.full((self.h,self.w),np.inf)
        sm,project,texel=self.shadow_map();depth=np.full((self.h,self.w),np.inf);out=background.copy()
        # Opaque and cutout surfaces establish depth first. Transparent fragments
        # are then sorted per pixel far-to-near, independent of mesh order.
        fragments=[];fragment_count=0;mip_cache={}
        for v,faces,mat,uv,normals,occ in sorted(self.meshes,key=lambda m:m[2].alpha_mode=='BLEND'):
            camera_faces=faces if mat.double_sided else faces[camera_front_faces(v,faces)]
            for ids in camera_faces:
                p=v[ids];fn=unit(np.cross(p[1]-p[0],p[2]-p[0]));nn=np.tile(fn,(3,1)) if normals is None else normals[ids]
                colors=np.ones((3,4)) if mat.vertex_colors is None else mat.vertex_colors[ids]
                nu=uv.shape[1];ce=6+nu;te=ce+4
                attributes=[p,nn,uv[ids],colors]
                if mat.tangents is not None:attributes.append(mat.tangents[ids])
                poly=clip(np.column_stack(attributes),self.near)
                for i in range(1,len(poly)-1):
                    q=poly[[0,i,i+1]];z=q[:,2];xy=q[:,:2]/z[:,None]*self.focal+[self.w/2,self.h/2];
                    for sl,b,mask in coverage_tiles(xy,self.w,self.h,self.tile_size):
                        inv=b/z;d=1/np.maximum(inv.sum(-1),1e-12);dr=depth[sl];mask&=d<dr
                        if occ is not None:mask&=occ[sl]<.5
                        if not mask.any():continue
                        attr=(inv[mask]*d[mask,None])@q;pos=attr[:,:3];normal=unit(attr[:,3:6]);view=unit(-pos);front_sign=np.where((normal*view).sum(-1)<0,-1.,1.);normal*=front_sign[:,None]
                        derivatives=perspective_uv_gradients(xy,z,q[:,6:ce],attr[:,6:ce],d[mask]) if minification_enabled(mat) else None
                        opacity=material_alpha(mat,attr[:,6:ce],attr[:,ce:te],derivatives,mip_cache);keep=(opacity>=mat.alpha_cutoff) if mat.alpha_mode=='MASK' else (opacity>0)
                        if not keep.all():
                            if derivatives is not None:derivatives=tuple(g[keep] for g in derivatives)
                            mask[mask]=keep;attr=attr[keep];pos=pos[keep];normal=normal[keep];view=view[keep];opacity=opacity[keep];front_sign=front_sign[keep]
                        if not len(pos):continue
                        geometric_normal=normal.copy() if mat.clearcoat_factor else None
                        normal=mapped_normal(mat,normal,attr[:,6:ce],p,uv[ids],None if mat.tangents is None else attr[:,te:te+4],front_sign,derivatives,mip_cache)
                        rgb=np.broadcast_to(np.asarray(mat.base_color,float),(len(pos),3)).copy();metal=np.full(len(pos),mat.metallic,dtype=float);rough=np.full(len(pos),mat.roughness,dtype=float)
                        rgb*=np.clip(attr[:,ce:ce+3],0,1)
                        if mat.base_texture is not None:rgb*=sample_material(mat,'base_texture',attr[:,6:ce],derivatives,mip_cache)
                        if mat.mr_texture is not None:
                            mr=sample_material(mat,'mr_texture',attr[:,6:ce],derivatives,mip_cache);metal*=mr[:,2];rough=np.clip(rough*mr[:,1],.04,1)
                        sxy,sz=project(pos);ix=np.floor(sxy[:,0]).astype(int);iy=np.floor(sxy[:,1]).astype(int);vis=np.zeros(len(pos));bias=texel*(1.5+2*(1-np.clip(normal@self.light,0,1)))
                        for dy in (-1,0,1):
                            for dx in (-1,0,1):
                                xx=np.clip(ix+dx,0,self.shadow_size-1);yy=np.clip(iy+dy,0,self.shadow_size-1);vis+=(sz-bias<=sm[yy,xx])/9
                        ao=np.ones(len(pos)) if mat.occlusion_texture is None else 1-mat.occlusion_strength*(1-sample_material(mat,'occlusion_texture',attr[:,6:ce],derivatives,mip_cache)[:,0])
                        em=np.broadcast_to(np.asarray(mat.emissive,float),(len(pos),3)).copy()
                        if mat.emissive_texture is not None:em*=sample_material(mat,'emissive_texture',attr[:,6:ce],derivatives,mip_cache)
                        sampled_specular=sample_specular(mat,attr[:,6:ce],derivatives,mip_cache)
                        linear=brdf(rgb,metal,rough,normal,view,self.light,vis,ambient=0.,ior=mat.ior,specular_factor=mat.specular_factor,specular_color=mat.specular_color,sampled_specular=sampled_specular)+em
                        if self.environment is not None:linear+=self.environment.shade(rgb,metal,rough,normal,view,ior=mat.ior,specular_factor=mat.specular_factor,specular_color=mat.specular_color,sampled_specular=sampled_specular)*ao[:,None]
                        else:linear+=.12*rgb*(1-.65*metal[:,None])*ao[:,None]
                        if mat.clearcoat_factor:
                            uv_sample=attr[:,6:ce]
                            strength=np.full(len(pos),mat.clearcoat_factor,dtype=float)
                            coat_rough=np.full(len(pos),mat.clearcoat_roughness,dtype=float)
                            if mat.clearcoat_texture is not None:strength*=sample_material(mat,'clearcoat_texture',uv_sample,derivatives,mip_cache)[:,0]
                            if mat.clearcoat_roughness_texture is not None:coat_rough*=sample_material(mat,'clearcoat_roughness_texture',uv_sample,derivatives,mip_cache)[:,1]
                            # Separate coat normal; reuse supplied tangent only when its UV convention is known (UV0).
                            coat_tangent=None if mat.tangents is None or mat.texture_uv_sets.get('clearcoat_normal_texture',0)!=0 else attr[:,te:te+4]
                            cn=mapped_normal(mat,geometric_normal,uv_sample,p,uv[ids],coat_tangent,front_sign,derivatives,mip_cache,slot='clearcoat_normal_texture',scale=mat.clearcoat_normal_scale)
                            reflection=None
                            if self.environment is not None:
                                nv=np.clip(np.sum(cn*view,axis=1),0,1)[:,None]
                                reflection=self.environment.reflection(2*nv*cn-view,coat_rough)*ao[:,None]
                            linear=clearcoat_layer(linear,cn,view,self.light,strength,coat_rough,vis,reflection=reflection)
                        if mat.unlit:linear=rgb # no direct/indirect light, emissive or tone mapping in this mode
                        else:
                            linear*=self.exposure
                            if self.tone_map:linear=linear/(1+linear)
                        # Simple exposure clipping; no HDR output/tone-mapping claim.
                        if mat.alpha_mode=='BLEND':
                            yy,xx=np.nonzero(mask);pix=(yy+sl[0].start)*self.w+xx+sl[1].start
                            fragment_count+=len(pix)
                            if fragment_count>4_000_000:raise RuntimeError('transparent fragment budget exceeded; split scene or reduce resolution')
                            fragments.append((pix,d[mask],np.clip(linear[:,::-1],0,1),opacity))
                        else:out[sl][mask]=np.uint8(np.clip(linear_to_srgb(linear[:,::-1]),0,1)*255+.5);dr[mask]=d[mask]
        if fragments:
            pix,z,col,a=(np.concatenate([f[k] for f in fragments]) for k in range(4))
            order=np.lexsort((-z,pix));pix,z,col,a=pix[order],z[order],col[order],a[order]
            # Different triangles meeting at exactly the same projected edge may
            # produce duplicate fragments; keep one at a shared pixel and depth.
            keep=np.r_[True,(pix[1:]!=pix[:-1])|(np.abs(z[1:]-z[:-1])>1e-9)]
            pix,col,a=pix[keep],col[keep],a[keep]
            flat=out.reshape(-1,3);linear=srgb_to_linear(flat[np.unique(pix)].astype(float)/255)
            ids,first,counts=np.unique(pix,return_index=True,return_counts=True)
            for j in range(int(counts.max())):
                ok=counts>j;k=first[ok]+j;alpha=a[k,None];linear[ok]=linear[ok]*(1-alpha)+col[k]*alpha
            flat[ids]=np.uint8(np.clip(linear_to_srgb(linear),0,1)*255+.5)
        return out,depth

def rigid_transform(v,normals,spec,phase):
    """Integer periodic revolutions and sinusoidal translation; rotate normals too."""
    rev=spec.get('revolutions',1)
    if int(rev)!=rev:raise ValueError('integer revolutions required')
    axis=np.asarray(spec.get('axis',[0,1,0]),float);amp=np.asarray(spec.get('translation',[0,0,0]),float)
    if axis.shape!=(3,) or amp.shape!=(3,) or not np.isfinite(axis).all() or not np.isfinite(amp).all() or np.linalg.norm(axis)<1e-10:raise ValueError('invalid rigid motion')
    x,y,z=unit(axis);a=phase*int(rev);c=np.cos(a);s=np.sin(a);k=1-c
    R=np.array([[c+x*x*k,x*y*k-z*s,x*z*k+y*s],[y*x*k+z*s,c+y*y*k,y*z*k-x*s],[z*x*k-y*s,z*y*k+x*s,c+z*z*k]])
    return v@R.T,None if normals is None else normals@R.T,amp*np.sin(phase)

def rotate_material_tangents(mat,spec,phase):
    if mat.tangents is None:return mat
    t,_,_=rigid_transform(mat.tangents[:,:3],None,spec,phase)
    return replace(mat,tangents=np.column_stack([t,mat.tangents[:,3]]))

def axis_material_tangents(mat,axes):
    if mat.tangents is None:return mat
    axes=np.asarray(axes,float)
    if axes.shape!=(3,) or not np.all(np.isin(axes,[-1.,1.])):raise ValueError('invalid tangent axis transform')
    return replace(mat,tangents=np.column_stack([mat.tangents[:,:3]*axes,mat.tangents[:,3]*np.prod(axes)]))
