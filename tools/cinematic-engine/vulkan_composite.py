"""Vulkan light-space depth pass and bounded planar alpha blending.
Explicit opt-in. HDR environment and imported tangent basis; arbitrary intersecting transparency remains unsupported.
"""
import os
import numpy as np
from pbr_scene import select_uv,transform_uv,unit,mip_chain,linear_to_srgb,camera_front_faces,directional_shadow_geometry
from vulkan_specular_payload import material_uniform,pack_uv
from vulkan_clearcoat import scalar_uniform,extend_shader
from vulkan_constant_coat import coat_factors
from vulkan_spatial_coat import COAT_SLOTS,COAT_DEFAULTS,spatial_factors,assign_uvs,spatial_uniform,extend_spatial_shader,pack_extended_uv,extend_material_uniform,extend_uv_shader
from vulkan_resource_safety import require_host_headroom,destroy_resources
from vulkan_holdout import HOLDOUT_BINDING,mask_payload,holdout_requirements,extend_holdout_shader,ambient_shader

SLOTS=("base_texture","mr_texture","normal_texture","occlusion_texture","emissive_texture","alpha_texture")
DEFAULTS=((1,1,1),(1,1,1),(.5,.5,1),(1,1,1),(1,1,1),(1,1,1))
SPECULAR_SLOTS=('specular_texture','specular_color_texture')
SPECULAR_DEFAULTS=((1,1,1),(1,1,1))
def environment_payload(env):
    """Match CPU SH and latlong roughness mip approximation, not physical prefilter."""
    from environment import Environment
    values=np.zeros((10,4),np.float32)
    if env is None:
        values[9,0]=1
        return [np.zeros((2,2,4),np.float16)],values
    if type(env) is not Environment or not 1<=len(env.mips)<=8:raise ValueError("unsupported environment")
    if not np.isfinite(env.strength) or not 0<=env.strength<=100 or not np.isfinite(env.yaw):raise ValueError("invalid environment factors")
    sh=np.asarray(env.sh)
    if sh.shape!=(9,3) or not np.isfinite(sh).all() or np.max(np.abs(sh))>1e6:raise ValueError("invalid environment SH")
    values[:9,:3]=sh
    values[0,3]=1. # Environment present, distinct from zero-strength environment.
    values[9]=[np.cos(env.yaw),np.sin(env.yaw),env.strength,len(env.mips)-1]
    result=[]
    for level in env.mips:
        q=np.asarray(level)
        if q.ndim!=3 or q.shape[2]!=3 or min(q.shape[:2])<(1 if result else 2) or q.shape[0]>128 or q.shape[1]>256 or not np.isfinite(q).all() or np.any((q<0)|(q>65000)):raise ValueError("HDR texture budget or range")
        if result and q.shape[:2]!=tuple(max(1,x//2) for x in result[-1].shape[:2]):raise ValueError("nonstandard environment mip dimensions")
        a=np.ones((*q.shape[:2],4),np.float16);a[:,:,:3]=q;result.append(a)
    return result,values

def light_projection(scene):
    if not 32<=scene.shadow_size<=2048:raise ValueError("shadow map budget")
    basis,mid,scale,texel,zlo,zspan=directional_shadow_geometry(scene.meshes,scene.light,scene.shadow_size)
    ndc_scale=2*scale/scene.shadow_size
    def project(pos):
        q=pos@basis
        return np.column_stack([(q[:,0]-mid[0])*ndc_scale,-(q[:,1]-mid[1])*ndc_scale,(q[:,2]-zlo)/zspan,np.full(len(pos),texel/zspan)])
    return project

def batches(scene,far=1000.,per_pixel=False,include_specular=False,include_maps=False,include_clearcoat=False,include_spatial_coat=False,include_holdout=False,include_extended_coat_uv=False):
    if not 32<=scene.w<=3840 or not 32<=scene.h<=2160 or not np.isfinite(far) or not scene.near<far<=10000:raise ValueError("invalid raster budget")
    if not scene.meshes or len(scene.meshes)>128 or sum(len(x[1]) for x in scene.meshes)>200000 or sum(len(x[0]) for x in scene.meshes)>600000:raise ValueError("invalid mesh budget")
    environment_payload(scene.environment)
    if include_maps and not include_specular:raise ValueError('map payload requires specular payload')
    if type(include_clearcoat) is not bool or (include_clearcoat and not include_maps):raise ValueError('clearcoat requires extended material payload')
    if type(include_spatial_coat) is not bool or (include_spatial_coat and (not include_maps or not include_clearcoat)):raise ValueError('spatial coat requires extended clearcoat payload')
    if type(include_holdout) is not bool or (include_holdout and not include_maps):raise ValueError('holdout requires extended material payload')
    if type(include_extended_coat_uv) is not bool or (include_extended_coat_uv and not include_spatial_coat):raise ValueError('extended coat UV requires spatial clearcoat')
    result=[];budget=0;project=light_projection(scene);blend_depths=[]
    for v,faces,m,uv,normals,occ in scene.meshes:
        # Reserve the actual expanded vertex/storage ABI before creating
        # texture pyramids and geometry arrays. Material uniforms: 32/48/96 B.
        count=len(faces)*3
        reserve=count*192
        if include_maps:
            reserve+=count*(48 if include_extended_coat_uv else 16)
            reserve+=96 if include_extended_coat_uv else 48 if include_spatial_coat else 32
        if budget+reserve>256*1024**2:raise ValueError("geometry payload preflight exceeded")
        coat_factor,coat_roughness=spatial_factors(m) if include_spatial_coat else coat_factors(m,include_clearcoat)
        mapped=m.specular_texture is not None or m.specular_color_texture is not None
        if mapped and not include_maps:raise ValueError('specular textures require extended Vulkan map payload')
        if m.alpha_mode not in ("OPAQUE","MASK","BLEND") or (occ is not None and not include_holdout):raise ValueError("unsupported material or holdout")
        holdout=None
        if include_holdout:
            # Account for the uploaded texture and conservative validation workspace.
            size=scene.w*scene.h if occ is not None else 1
            if budget+reserve+size*8>256*1024**2:raise ValueError("holdout workspace budget exceeded")
            holdout=mask_payload(occ,scene.w,scene.h)
            budget+=holdout.nbytes
        # Match CPU convention: transformed UVs regenerate derivative tangents.
        imported=m.normal_texture is not None and m.tangents is not None and m.texture_uv_sets.get("normal_texture",0)==0 and not m.texture_transforms.get("normal_texture")
        coat_imported=bool(include_spatial_coat and m.clearcoat_normal_texture is not None and m.tangents is not None and m.texture_uv_sets.get('clearcoat_normal_texture',0)==0 and not m.texture_transforms.get('clearcoat_normal_texture'))
        pos=v[faces].reshape(-1,3)
        blend=m.alpha_mode=="BLEND"
        if blend and not per_pixel:
            if np.ptp(pos[:,2])>1e-6 or pos[0,2]<scene.near or any(abs(pos[0,2]-z)<1e-6 for z in blend_depths):raise ValueError("BLEND requires distinct constant-depth layers")
            blend_depths.append(float(pos[0,2]))
        nn=np.repeat(unit(np.cross(v[faces[:,1]]-v[faces[:,0]],v[faces[:,2]]-v[faces[:,0]])),3,axis=0) if normals is None else unit(normals[faces].reshape(-1,3))
        color=np.broadcast_to(np.asarray(m.base_color,float),(len(pos),3)).copy()
        alpha=np.full(len(pos),m.opacity,dtype=float)
        if m.vertex_colors is not None:
            vc=m.vertex_colors[faces].reshape(-1,4);color*=vc[:,:3];alpha*=vc[:,3]
        coords=[];textures=[]
        names=SLOTS+SPECULAR_SLOTS if include_maps else SLOTS
        defaults=DEFAULTS+SPECULAR_DEFAULTS if include_maps else DEFAULTS
        if include_spatial_coat:names+=COAT_SLOTS;defaults+=COAT_DEFAULTS
        for name,default in zip(names,defaults):
            tex=getattr(m,name);srgb=name in ("base_texture","emissive_texture","specular_color_texture")
            q=transform_uv(m,name,select_uv(m,name,uv))[faces].reshape(-1,2).copy() if tex is not None else np.zeros((len(pos),2))
            q[:,1]=1-q[:,1];coords.append(q)
            tex=np.asarray(default,float).reshape(1,1,3) if tex is None else np.asarray(tex)
            if tex.ndim!=3 or tex.shape[2] not in (1,3) or min(tex.shape[:2])<1 or max(tex.shape[:2])>4096 or not np.isfinite(tex).all() or np.any((tex<0)|(tex>1)):raise ValueError("invalid texture")
            spec=m.samplers.get(name,(10497,10497,9729));ws,wt,mag=spec[:3];mini=spec[3] if len(spec)==4 else mag
            # Reserve conservative pyramid and upload workspace before allocating.
            if budget+reserve+tex.shape[0]*tex.shape[1]*32>256*1024**2:raise ValueError("texture workspace budget exceeded")
            levels=mip_chain(tex,srgb) if mini>=9984 else [tex]
            rgba=[]
            for level in levels:
                if mini>=9984 and srgb:level=linear_to_srgb(level)
                h,w=level.shape[:2];q=np.empty((h,w,4),np.uint8);q[:,:,:3]=np.clip(level*255+.5,0,255).astype(np.uint8);q[:,:,3]=255;rgba.append(q)
            budget+=sum(q.nbytes for q in rgba)
            textures.append((rgba,(ws,wt,mag,mini),"rgba8unorm-srgb" if srgb else "rgba8unorm"))
        if include_spatial_coat:
            coords,coat_slots=assign_uvs(coords[:8],[getattr(m,k) is not None for k in names[:8]],[coords[i+8] if getattr(m,k) is not None else None for i,k in enumerate(COAT_SLOTS)],extended=include_extended_coat_uv)
        z=pos[:,2];a=far/(far-scene.near)
        clip=np.column_stack([pos[:,0]*2*scene.focal/scene.w,-pos[:,1]*2*scene.focal/scene.h,a*(z-scene.near),z])
        factors=np.broadcast_to([m.metallic,m.roughness,(-1. if m.unlit else m.dielectric_f0),scene.exposure],(len(pos),4)).copy()
        # Positive exposure is an existing invariant. Its sign encodes per-triangle
        # camera visibility, preserving the vertex ABI and complete shadow geometry.
        if not m.double_sided:
            factors[~np.repeat(camera_front_faces(v,faces),3),3]*=-1
        light=np.broadcast_to([*scene.light,float(scene.tone_map)],(len(pos),4));em=np.broadcast_to(m.emissive,(len(pos),3))
        tangent=m.tangents[faces].reshape(-1,4) if imported or coat_imported else np.zeros((len(pos),4))
        extra=np.column_stack([alpha,np.full(len(pos),m.alpha_cutoff if m.alpha_mode=="MASK" else (-2 if blend else -1)),np.full(len(pos),m.normal_scale if m.normal_texture is not None else 0),np.full(len(pos),m.occlusion_strength)])
        data=np.ascontiguousarray(np.column_stack([clip,color,nn,pos,coords[0],factors,light,em,tangent,*coords[1:6],extra,project(pos)]),np.float32)
        if not np.isfinite(data).all():raise ValueError("invalid vertices")
        budget+=data.nbytes
        if budget>256*1024**2:raise ValueError("geometry budget exceeded")
        q=m.specular_payload.astype(np.float32)
        if not include_specular and (m.specular_factor!=1 or not np.array_equal(m.specular_color,[1,1,1])):raise ValueError('request specular payload explicitly')
        if include_maps:
            uv_extra=pack_extended_uv(coords) if include_extended_coat_uv else pack_uv(coords[6],coords[7]);uniform=material_uniform(m.ior,m.specular_factor,m.specular_color,mapped)
            if include_spatial_coat:
                uniform=spatial_uniform(uniform,coat_factor,coat_roughness,coat_slots,m.clearcoat_normal_scale,coat_imported,bool(imported),extended=include_extended_coat_uv)
                if include_extended_coat_uv:uniform=extend_material_uniform(uniform,[m.metallic,m.roughness,-1. if m.unlit else m.dielectric_f0,scene.exposure],[*scene.light,float(scene.tone_map)],m.emissive)
            elif include_clearcoat:uniform=scalar_uniform(uniform,coat_factor,coat_roughness)
            budget+=uv_extra.nbytes+uniform.nbytes
            if budget>256*1024**2:raise ValueError("specular geometry budget exceeded")
            batch=(data,textures,blend,float(pos[0,2]),q,uv_extra,uniform)
            result.append(batch+(holdout,) if include_holdout else batch)
        else:result.append((data,textures,blend,float(pos[0,2]),q) if include_specular else (data,textures,blend,float(pos[0,2])))
    return sorted(result,key=lambda b:(b[2],-b[3] if b[2] else 0)),budget

SHADER="""
struct Out {
 @builtin(position) clip: vec4<f32>,
 @location(0) color: vec3<f32>, @location(1) normal: vec3<f32>,
 @location(2) pos: vec3<f32>, @location(3) uv: vec2<f32>,
 @location(4) factors: vec4<f32>, @location(5) light: vec4<f32>,
 @location(6) emission: vec3<f32>, @location(7) tangent: vec4<f32>,
 @location(8) uv_mr: vec2<f32>, @location(9) uv_normal: vec2<f32>, @location(10) uv_occlusion: vec2<f32>, @location(11) uv_emissive: vec2<f32>, @location(12) uv_alpha: vec2<f32>,
 @location(13) extra: vec4<f32>,
 @location(14) shadow_pos: vec4<f32>,
 @location(15) specular_uv: vec4<f32>,
};
@group(0) @binding(0) var tex: texture_2d<f32>;
@group(0) @binding(1) var smp: sampler;
@group(0) @binding(2) var tex_mr: texture_2d<f32>;
@group(0) @binding(3) var smp_mr: sampler;
@group(0) @binding(4) var tex_normal: texture_2d<f32>;
@group(0) @binding(5) var smp_normal: sampler;
@group(0) @binding(6) var tex_occlusion: texture_2d<f32>;
@group(0) @binding(7) var smp_occlusion: sampler;
@group(0) @binding(8) var tex_emissive: texture_2d<f32>;
@group(0) @binding(9) var smp_emissive: sampler;
@group(0) @binding(10) var tex_alpha: texture_2d<f32>;
@group(0) @binding(11) var smp_alpha: sampler;
struct MaterialSpecular {raw:vec4<f32>,flags:vec4<f32>};
@group(0) @binding(12) var<uniform> material_specular: MaterialSpecular;
@group(0) @binding(13) var tex_specular: texture_2d<f32>;
@group(0) @binding(14) var smp_specular: sampler;
@group(0) @binding(15) var tex_specular_color: texture_2d<f32>;
@group(0) @binding(16) var smp_specular_color: sampler;
@group(0) @binding(17) var<storage,read> extra_uv: array<vec4<f32>>;
@group(1) @binding(0) var shadow_map: texture_depth_2d;
@vertex fn vs(@builtin(vertex_index) vi:u32,@location(0) clip: vec4<f32>,@location(1) color: vec3<f32>,@location(2) normal: vec3<f32>,@location(3) pos: vec3<f32>,@location(4) uv: vec2<f32>,@location(5) factors: vec4<f32>,@location(6) light: vec4<f32>,@location(7) emission: vec3<f32>,@location(8) tangent: vec4<f32>,@location(9) uv_mr: vec2<f32>,@location(10) uv_normal: vec2<f32>,@location(11) uv_occlusion: vec2<f32>,@location(12) uv_emissive: vec2<f32>,@location(13) uv_alpha: vec2<f32>,@location(14) extra: vec4<f32>,@location(15) shadow_pos: vec4<f32>)->Out {
 var o:Out;o.clip=clip;o.color=color;o.normal=normal;o.pos=pos;o.uv=uv;o.factors=factors;o.light=light;o.emission=emission;o.tangent=tangent;o.uv_mr=uv_mr;o.uv_normal=uv_normal;o.uv_occlusion=uv_occlusion;o.uv_emissive=uv_emissive;o.uv_alpha=uv_alpha;o.extra=extra;o.shadow_pos=shadow_pos;o.specular_uv=extra_uv[vi];return o;
}
struct Targets { @location(0) color: vec4<f32>, @location(1) depth: f32 };
fn safe_unit(v:vec3<f32>)->vec3<f32>{return v/max(length(v),0.000001);}
struct Env { coeff: array<vec4<f32>,9>, settings: vec4<f32> };
@group(2) @binding(0) var<uniform> env: Env;
@group(2) @binding(1) var env_tex: texture_2d<f32>;
@group(2) @binding(2) var env_smp: sampler;
fn rotate_env(d:vec3<f32>)->vec3<f32>{
 let c=env.settings.x;let s=env.settings.y;
 return vec3<f32>(c*d.x+s*d.z,d.y,-s*d.x+c*d.z);
}
fn diffuse_env(d:vec3<f32>)->vec3<f32>{
 let n=rotate_env(d);let x=n.x;let y=n.y;let z=n.z;
 let q=env.coeff[0].rgb*0.2820947918+env.coeff[1].rgb*(0.4886025119*x)+env.coeff[2].rgb*(0.4886025119*y)+env.coeff[3].rgb*(0.4886025119*z)+env.coeff[4].rgb*(1.0925484306*x*y)+env.coeff[5].rgb*(1.0925484306*y*z)+env.coeff[6].rgb*(0.3153915653*(3.0*z*z-1.0))+env.coeff[7].rgb*(1.0925484306*x*z)+env.coeff[8].rgb*(0.5462742153*(x*x-y*y));
 return max(q,vec3<f32>(0.0))*env.settings.z/3.14159265;
}
fn reflection_env(d:vec3<f32>,rough:f32)->vec3<f32>{
 if env.settings.z==0.0{return vec3<f32>(0.0);}
 let r=rotate_env(safe_unit(d));
 let uv=vec2<f32>(atan2(r.z,r.x)/6.2831853+0.5,acos(clamp(r.y,-1.0,1.0))/3.14159265);
 return textureSampleLevel(env_tex,env_smp,uv,rough*env.settings.w).rgb*env.settings.z;
}
fn shade(i:Out)->Targets {
 let base=i.color*textureSample(tex,smp,i.uv).rgb;
 let mr=textureSample(tex_mr,smp_mr,i.uv_mr).rgb;
 let mapped=textureSample(tex_normal,smp_normal,i.uv_normal).rgb*2.0-vec3<f32>(1.0);
 let ao=1.0-i.extra.w*(1.0-textureSample(tex_occlusion,smp_occlusion,i.uv_occlusion).r);
 let emission=i.emission*textureSample(tex_emissive,smp_emissive,i.uv_emissive).rgb;
 let opacity=i.extra.x*textureSample(tex_alpha,smp_alpha,i.uv_alpha).r;
 let sw=material_specular.raw.a*textureSample(tex_specular,smp_specular,i.specular_uv.xy).r;
 let sf0=min(material_specular.raw.rgb*textureSample(tex_specular_color,smp_specular_color,i.specular_uv.zw).rgb,vec3<f32>(1.0))*sw;
 let px=dpdx(i.pos);let py=dpdy(i.pos);let ux=dpdx(i.uv_normal);let uy=dpdy(i.uv_normal);
 let det=ux.x*uy.y-ux.y*uy.x;
 if i.factors.w<0.0 {discard;}
 if i.extra.y>=0.0 && opacity<i.extra.y {discard;}
 if i.extra.y< -1.5 && opacity<=0.0 {discard;}
 var rgb=base;
 if i.factors.z>=0.0 {
   let v=safe_unit(-i.pos);var n=safe_unit(i.normal);let sign=select(1.0,-1.0,dot(n,v)<0.0);n*=sign;
   if abs(i.tangent.w)>0.5 && i.extra.z!=0.0 {
      let t=safe_unit(i.tangent.xyz-n*dot(n,i.tangent.xyz));
      let b=safe_unit(cross(n,t))*select(-1.0,1.0,i.tangent.w>0.0)*sign;
      if length(t)>0.5 && length(b)>0.5 {n=safe_unit(t*mapped.x*i.extra.z+b*mapped.y*i.extra.z+n*mapped.z);}
   } else if abs(det)>0.00000001 && i.extra.z!=0.0 {
      let raw_t=(px*uy.y-py*ux.y)/det;
      let raw_b=(py*ux.x-px*uy.x)/det;
      let t=safe_unit(raw_t-n*dot(n,raw_t));
      var b=safe_unit(cross(n,t));if dot(b,raw_b)<0.0 {b=-b;}
      if length(t)>0.5 && length(b)>0.5 {
        n=safe_unit(t*mapped.x*i.extra.z+b*mapped.y*i.extra.z+n*mapped.z);
      }
   }
   let l=safe_unit(i.light.xyz);let h=safe_unit(v+l);
   let nl=max(dot(n,l),0.0);let nv=max(dot(n,v),0.0);let nh=max(dot(n,h),0.0);let vh=max(dot(v,h),0.0);
   let metal=i.factors.x*mr.b;let rough=clamp(i.factors.y*mr.g,0.04,1.0);let a2=pow(rough,4.0);
   let d=a2/(3.14159265*max(pow(nh*nh*(a2-1.0)+1.0,2.0),0.0000000001));
   let k=pow(rough+1.0,2.0)/8.0;
   let g=nl/max(nl*(1.0-k)+k,0.000001)*nv/max(nv*(1.0-k)+k,0.000001);
   let f0=mix(sf0,base,metal);let f90=mix(sw,1.0,metal);let f=f0+(vec3<f32>(f90)-f0)*pow(1.0-vh,5.0);
   let spec=d*g*f/max(4.0*nl*nv,0.000001);
   var diffuse=(vec3<f32>(1.0)-f)*(1.0-metal)*base/3.14159265;
   let custom_spec=material_specular.flags.x>0.5;
   if custom_spec {let fd=sf0+(vec3<f32>(sw)-sf0)*pow(1.0-vh,5.0);diffuse=(1.0-max(fd.r,max(fd.g,fd.b)))*(1.0-metal)*base/3.14159265;}
   let dims=vec2<i32>(textureDimensions(shadow_map));
   let suv=vec2<f32>(i.shadow_pos.x*0.5+0.5,0.5-i.shadow_pos.y*0.5);
   let ij=vec2<i32>(floor(suv*vec2<f32>(dims)));
   let bias=i.shadow_pos.w*(1.5+2.0*(1.0-nl));
   var visibility=0.0;
   for(var yy=-1;yy<=1;yy=yy+1){
     for(var xx=-1;xx<=1;xx=xx+1){
       let p=clamp(ij+vec2<i32>(xx,yy),vec2<i32>(0),dims-vec2<i32>(1));
       visibility+=select(0.0,1.0,i.shadow_pos.z-bias<=textureLoad(shadow_map,p,0))/9.0;
     }
   }
   let fe=f0+(max(vec3<f32>(f90*(1.0-rough)),f0)-f0)*pow(1.0-nv,5.0);
   var dw=vec3<f32>(1.0)-fe;
   if custom_spec {let fd=sf0+(max(vec3<f32>(sw*(1.0-rough)),sf0)-sf0)*pow(1.0-nv,5.0);dw=vec3<f32>(1.0-max(fd.r,max(fd.g,fd.b)));}
   let ibl=(diffuse_env(n)*base*(1.0-metal)*dw+reflection_env(2.0*nv*n-v,rough)*fe)*ao;
   rgb=((diffuse+spec)*nl*visibility*2.5+0.12*base*(1.0-0.65*metal)*ao+emission+ibl)*i.factors.w;
   if i.light.w>0.5{rgb=rgb/(vec3<f32>(1.0)+rgb);}
 }
 var o:Targets;o.color=vec4<f32>(rgb,select(1.0,opacity,i.extra.y< -1.5));o.depth=i.pos.z;return o;
}
@fragment fn fs(i:Out)->Targets {return shade(i);}
struct CollectConfig {width:u32,height:u32,capacity:u32,origin_y:u32};
struct Fragment {color:vec4<f32>,depth:vec4<f32>};
@group(3) @binding(0) var<storage,read_write> counts:array<atomic<u32>>;
@group(3) @binding(1) var<storage,read_write> fragments:array<Fragment>;
@group(3) @binding(2) var<uniform> collect:CollectConfig;
@fragment fn fs_collect(i:Out)->Targets {
 let o=shade(i);
 let xy=vec2<u32>(i.clip.xy);
 if xy.x<collect.width && xy.y>=collect.origin_y && xy.y-collect.origin_y<collect.height {
   let pixel=(xy.y-collect.origin_y)*collect.width+xy.x;
   let slot=atomicAdd(&counts[pixel],1u);
   if slot<collect.capacity {
      let idx=pixel*collect.capacity+slot;
      fragments[idx].color=o.color;
      fragments[idx].depth=vec4<f32>(o.depth,0.0,0.0,0.0);
   }
 }
 return o;
}

"""

SHADOW_SHADER="""
struct Out {
 @builtin(position) clip: vec4<f32>,
 @location(0) uv: vec2<f32>,
 @location(1) extra: vec4<f32>,
};
@group(0) @binding(10) var alpha_tex: texture_2d<f32>;
@group(0) @binding(11) var alpha_smp: sampler;
@vertex fn vs(@location(13) uv: vec2<f32>,@location(14) extra: vec4<f32>,@location(15) light_pos: vec4<f32>)->Out {
 var o:Out;o.clip=vec4<f32>(light_pos.xyz,1.0);o.uv=uv;o.extra=extra;return o;
}
@fragment fn fs(i:Out) {
 let opacity=i.extra.x*textureSample(alpha_tex,alpha_smp,i.uv).r;
 if i.extra.y>=0.0 && opacity<i.extra.y {discard;}
}
"""

def render_composite(scene,background,device_kind,adapter_index=0,far=1000.,transparency='planar',capacity=8,tile_rows=None,*,enable_scalar_clearcoat=False,enable_spatial_clearcoat=False,session=None,reuse_materials=False):
    from vulkan_reuse import VulkanSession,MaterialReuse
    if type(reuse_materials) is not bool:raise ValueError('invalid material reuse flag')
    if session is not None:
        if type(session) is not VulkanSession:raise ValueError('invalid Vulkan session')
        session.check(device_kind,adapter_index)
    if device_kind not in ("software","hardware") or type(adapter_index) is not int or adapter_index<0:raise ValueError("explicit Vulkan device selection required")
    if device_kind=="hardware" and os.environ.get("OPSIS_CPU_ONLY")=="1":raise RuntimeError("hardware forbidden in CPU-only mode")
    if background.shape!=(scene.h,scene.w,3) or background.dtype!=np.uint8:raise ValueError("expected BGR8 background")
    from fragment_composite import buffer_budget,resolve_fragments,tile_plan
    if transparency not in ('planar','per-pixel'):raise ValueError('invalid transparency mode')
    per_pixel=transparency=='per-pixel'
    if type(enable_scalar_clearcoat) is not bool:raise ValueError('invalid scalar clearcoat flag')
    if type(enable_spatial_clearcoat) is not bool:raise ValueError('invalid spatial clearcoat flag')
    if enable_spatial_clearcoat and enable_scalar_clearcoat:raise ValueError('choose one clearcoat candidate')
    host_before=require_host_headroom(scene.w,scene.h)
    enable_holdout=any(m[5] is not None for m in scene.meshes)
    batches_,budget=batches(scene,far,per_pixel,include_specular=True,include_maps=True,include_clearcoat=enable_scalar_clearcoat or enable_spatial_clearcoat,include_spatial_coat=enable_spatial_clearcoat,include_holdout=enable_holdout,include_extended_coat_uv=enable_spatial_clearcoat)
    collect_enabled=per_pixel and any(b[2] for b in batches_)
    tiles=tile_plan(scene.w,scene.h,capacity,tile_rows) if collect_enabled else []
    rows=tiles[0][1] if tiles else 0
    collect_bytes=buffer_budget(scene.w,rows,capacity) if collect_enabled else 0
    from vulkan_resource_plan import plan,check_native_limits,requested_limits
    env_levels,env_values=environment_payload(scene.environment)
    texture_max=max(max(level.shape[:2]) for b in batches_ for levels,_,_ in b[1] for level in levels)
    texture_max=max(texture_max,max(max(q.shape[:2]) for q in env_levels))
    allocation=plan(scene.w,scene.h,scene.shadow_size,int(budget),max(b[0].nbytes for b in batches_),max(b[5].nbytes for b in batches_),texture_max,env_values.nbytes+sum(q.nbytes for q in env_levels),rows,capacity)
    if enable_spatial_clearcoat:
        allocation['requirements'].update({'max-bindings-per-bind-group':24,'max-sampled-textures-per-shader-stage':13,'max-samplers-per-shader-stage':12})
    if enable_holdout:allocation['requirements']=holdout_requirements(allocation['requirements'])
    cache=session.cache if session is not None and session.cache.budget else None
    combined=allocation["accountedBytes"] if cache is None else cache.begin(allocation["accountedBytes"])
    host_after=require_host_headroom(scene.w,scene.h,combined)
    try:import wgpu
    except ImportError as e:raise RuntimeError("optional wgpu 0.19.3 not installed") from e
    if session is None:
        adapters=[a for a in wgpu.gpu.enumerate_adapters_sync() if str(a.info.get("backend_type","")).lower()=="vulkan" and str(a.info.get("adapter_type","")).lower() in (("cpu",) if device_kind=="software" else ("discretegpu","integratedgpu"))]
        if adapter_index>=len(adapters):raise RuntimeError("requested Vulkan adapter unavailable")
        adapter=adapters[adapter_index]
    else:adapter=session.adapter(wgpu,device_kind,adapter_index)
    from wgpu.backends.wgpu_native import lib_version_info
    identity = {'backend':adapter.info.get('backend_type',''), 'python_version':wgpu.__version__, 'native_version':lib_version_info}
    adapter_checks=check_native_limits(allocation['requirements'],adapter.limits,**identity)
    negotiated=requested_limits(allocation['requirements'],adapter.limits,reusable=session is not None,**identity)
    device=adapter.request_device_sync(required_limits=negotiated) if session is None else session.device(adapter,negotiated)
    resources=[];primary=None;reuse=MaterialReuse() if reuse_materials else None
    try:
        device_checks=check_native_limits(allocation['requirements'],device.limits,**identity)
        w,h=scene.w,scene.h
        pipeline_cache=session.pipelines if session is not None else None
        def cached(key,factory):
            return factory() if pipeline_cache is None else pipeline_cache.get(key,factory)
        def texture(fmt,usage,size=(w,h,1),levels=1):
            t=device.create_texture(size=size,format=fmt,usage=usage,mip_level_count=levels);resources.append(t);return t
        usage=wgpu.TextureUsage.RENDER_ATTACHMENT|wgpu.TextureUsage.COPY_SRC
        color=texture("rgba8unorm-srgb",usage|wgpu.TextureUsage.COPY_DST);zd=texture("r32float",usage);depth=texture("depth32float",wgpu.TextureUsage.RENDER_ATTACHMENT)
        layout=cached(('material-layout',enable_spatial_clearcoat,enable_holdout),lambda:device.create_bind_group_layout(entries=[{"binding":i,"visibility":wgpu.ShaderStage.FRAGMENT,("texture" if i%2==0 else "sampler"): {}} for i in range(12)]+[{"binding":12,"visibility":wgpu.ShaderStage.FRAGMENT,"buffer":{"type":"uniform"}}]+[{"binding":i,"visibility":wgpu.ShaderStage.FRAGMENT,("texture" if i%2==1 else "sampler"): {}} for i in range(13,17)]+[{"binding":17,"visibility":wgpu.ShaderStage.VERTEX,"buffer":{"type":"read-only-storage"}}]+([{"binding":i,"visibility":wgpu.ShaderStage.FRAGMENT,("texture" if i%2==0 else "sampler"): {}} for i in range(18,24)] if enable_spatial_clearcoat else [])+([{"binding":HOLDOUT_BINDING,"visibility":wgpu.ShaderStage.FRAGMENT,"texture":{"sample_type":"uint"}}] if enable_holdout else [])))
        def material_shader():
            source=extend_spatial_shader(SHADER) if enable_spatial_clearcoat else extend_shader(SHADER) if enable_scalar_clearcoat else SHADER
            source=ambient_shader(source)
            if enable_holdout:source=extend_holdout_shader(source)
            if enable_spatial_clearcoat:source=extend_uv_shader(source)
            return device.create_shader_module(code=source)
        shader=cached(('material-shader',enable_scalar_clearcoat,enable_spatial_clearcoat,enable_holdout),material_shader)
        shadow_shader=cached('shadow-shader',lambda:device.create_shader_module(code=SHADOW_SHADER))
        shadow=texture("depth32float",wgpu.TextureUsage.RENDER_ATTACHMENT|wgpu.TextureUsage.TEXTURE_BINDING,(scene.shadow_size,scene.shadow_size,1))
        shadow_layout=cached('shadow-layout',lambda:device.create_bind_group_layout(entries=[{"binding":0,"visibility":wgpu.ShaderStage.FRAGMENT,"texture":{"sample_type":"depth"}}]))
        shadow_group=device.create_bind_group(layout=shadow_layout,entries=[{"binding":0,"resource":shadow.create_view()}])
        sizes=[4,3,3,3,2,4,4,3,4,2,2,2,2,2,4,4];offsets=np.cumsum([0]+sizes[:-1])*4
        attrs=[{"format":"float32" if n==1 else f"float32x{n}","offset":int(o),"shader_location":i} for i,(n,o) in enumerate(zip(sizes,offsets))]
        def upload_environment():
            eh,ew=env_levels[0].shape[:2]
            et=texture("rgba16float",wgpu.TextureUsage.TEXTURE_BINDING|wgpu.TextureUsage.COPY_DST,(ew,eh,1),len(env_levels))
            for k,q in enumerate(env_levels):
                hh,ww=q.shape[:2]
                device.queue.write_texture({"texture":et,"mip_level":k,"origin":(0,0,0)},q,{"offset":0,"bytes_per_row":ww*8,"rows_per_image":hh},(ww,hh,1))
            return et.create_view()
        # Cache the immutable mip payload, not the per-frame yaw/strength
        # uniform. Existing session admission accounts for cached resources.
        env_view=upload_environment() if cache is None else cache.get(("environment-texture","rgba16float"),env_levels,upload_environment,resources)
        eb=device.create_buffer_with_data(data=env_values,usage=wgpu.BufferUsage.UNIFORM);resources.append(eb)
        es=device.create_sampler(address_mode_u="repeat",address_mode_v="clamp-to-edge",mag_filter="linear",min_filter="linear",mipmap_filter="linear",lod_max_clamp=float(len(env_levels)-1))
        el=cached('environment-layout',lambda:device.create_bind_group_layout(entries=[{"binding":0,"visibility":wgpu.ShaderStage.FRAGMENT,"buffer":{"type":"uniform"}},{"binding":1,"visibility":wgpu.ShaderStage.FRAGMENT,"texture":{"sample_type":"float"}},{"binding":2,"visibility":wgpu.ShaderStage.FRAGMENT,"sampler":{"type":"filtering"}}]))
        eg=device.create_bind_group(layout=el,entries=[{"binding":0,"resource":{"buffer":eb,"offset":0,"size":env_values.nbytes}},{"binding":1,"resource":env_view},{"binding":2,"resource":es}])
        buffers=[{"array_stride":sum(sizes)*4,"step_mode":"vertex","attributes":attrs}]
        primitive={"topology":"triangle-list","cull_mode":"none"}
        def pipeline(blend=False):
            targets=[{"format":"rgba8unorm-srgb"},{"format":"r32float"}]
            if blend:
                targets[0]["blend"]={"color":{"src_factor":"src-alpha","dst_factor":"one-minus-src-alpha","operation":"add"},"alpha":{"src_factor":"one","dst_factor":"one-minus-src-alpha","operation":"add"}}
                targets[1]["write_mask"]=0
            return device.create_render_pipeline(layout=device.create_pipeline_layout(bind_group_layouts=[layout,shadow_layout,el]),vertex={"module":shader,"entry_point":"vs","buffers":buffers},primitive=primitive,depth_stencil={"format":"depth32float","depth_write_enabled":not blend,"depth_compare":"less"},fragment={"module":shader,"entry_point":"fs","targets":targets})
        pipe=cached(('opaque-pipeline',enable_scalar_clearcoat,enable_spatial_clearcoat,enable_holdout),pipeline);blend_pipe=cached(('blend-pipeline',enable_scalar_clearcoat,enable_spatial_clearcoat,enable_holdout),lambda:pipeline(True)) if any(b[2] for b in batches_) and not per_pixel else None
        if collect_enabled:
            # One count and bounded float32 record array per pixel. No unbounded lists.
            counts=device.create_buffer(size=w*rows*4,usage=wgpu.BufferUsage.STORAGE|wgpu.BufferUsage.COPY_SRC|wgpu.BufferUsage.COPY_DST);resources.append(counts)
            records=device.create_buffer(size=w*rows*capacity*32,usage=wgpu.BufferUsage.STORAGE|wgpu.BufferUsage.COPY_SRC);resources.append(records)
            config=np.array([w,rows,capacity,0],np.uint32)
            cb=device.create_buffer_with_data(data=config,usage=wgpu.BufferUsage.UNIFORM|wgpu.BufferUsage.COPY_DST);resources.append(cb)
            cl=cached('collect-layout',lambda:device.create_bind_group_layout(entries=[{"binding":i,"visibility":wgpu.ShaderStage.FRAGMENT,"buffer":{"type":"storage" if i<2 else "uniform"}} for i in range(3)]))
            cg=device.create_bind_group(layout=cl,entries=[{"binding":i,"resource":{"buffer":b,"offset":0,"size":size}} for i,(b,size) in enumerate(((counts,w*rows*4),(records,w*rows*capacity*32),(cb,16)))])
            gather_pipe=cached(('gather-pipeline',enable_scalar_clearcoat,enable_spatial_clearcoat,enable_holdout),lambda:device.create_render_pipeline(layout=device.create_pipeline_layout(bind_group_layouts=[layout,shadow_layout,el,cl]),vertex={"module":shader,"entry_point":"vs","buffers":buffers},primitive=primitive,depth_stencil={"format":"depth32float","depth_write_enabled":False,"depth_compare":"always"},fragment={"module":shader,"entry_point":"fs_collect","targets":[{"format":"rgba8unorm-srgb","write_mask":0},{"format":"r32float","write_mask":0}]}))
        shadow_buffers=[{"array_stride":sum(sizes)*4,"step_mode":"vertex","attributes":[attrs[i] for i in (13,14,15)]}]
        shadow_pipe=cached(('shadow-pipeline',enable_spatial_clearcoat,enable_holdout),lambda:device.create_render_pipeline(layout=device.create_pipeline_layout(bind_group_layouts=[layout]),vertex={"module":shadow_shader,"entry_point":"vs","buffers":shadow_buffers},primitive=primitive,depth_stencil={"format":"depth32float","depth_write_enabled":True,"depth_compare":"less"},fragment={"module":shadow_shader,"entry_point":"fs","targets":[]}))
        bg=np.empty((h,w,4),np.uint8);bg[:,:,:3]=background[:,:,::-1];bg[:,:,3]=255
        device.queue.write_texture({"texture":color,"mip_level":0,"origin":(0,0,0)},bg,{"offset":0,"bytes_per_row":w*4,"rows_per_image":h},(w,h,1))
        def immutable_buffer(data,usage,role):
            def create():
                b=device.create_buffer_with_data(data=data,usage=usage);resources.append(b);return b
            return create() if cache is None else cache.get(("buffer",role,int(usage)),(data,),create,resources)
        draws=[];wrap={10497:"repeat",33071:"clamp-to-edge",33648:"mirror-repeat"}
        for batch in batches_:
            data,textures,blend,_,specular,uv_extra,uniform=batch[:7]
            buf=immutable_buffer(data,wgpu.BufferUsage.VERTEX,"vertex")
            entries=[]
            for k,(levels,(ws,wt,mag,mini),fmt) in enumerate(textures):
                def upload_view():
                    th,tw=levels[0].shape[:2]
                    t=texture(fmt,wgpu.TextureUsage.TEXTURE_BINDING|wgpu.TextureUsage.COPY_DST,(tw,th,1),len(levels))
                    for i,q in enumerate(levels):
                        hh,ww=q.shape[:2];device.queue.write_texture({"texture":t,"mip_level":i,"origin":(0,0,0)},q,{"offset":0,"bytes_per_row":ww*4,"rows_per_image":hh},(ww,hh,1))
                    return t.create_view()
                def create_view():
                    return upload_view() if cache is None else cache.get(("material-texture",fmt),levels,upload_view,resources)
                def create_sampler():
                    return device.create_sampler(address_mode_u=wrap[ws],address_mode_v=wrap[wt],mag_filter="nearest" if mag==9728 else "linear",min_filter="nearest" if mini in (9728,9984,9986) else "linear",mipmap_filter="linear" if mini in (9986,9987) else "nearest",lod_max_clamp=float(len(levels)-1))
                view=create_view() if reuse is None else reuse.texture(fmt,levels,create_view)
                smp=create_sampler() if reuse is None else reuse.sampler((ws,wt,mag,mini,len(levels)),create_sampler)
                binding=2*k if k<6 else 2*k+1 if k<8 else 2*k+2
                entries.extend([{"binding":binding,"resource":view},{"binding":binding+1,"resource":smp}])
            sb=immutable_buffer(uniform,wgpu.BufferUsage.UNIFORM,"material-uniform")
            uvb=immutable_buffer(uv_extra,wgpu.BufferUsage.STORAGE,"material-uv")
            entries.extend([{"binding":12,"resource":{"buffer":sb,"offset":0,"size":uniform.nbytes}},{"binding":17,"resource":{"buffer":uvb,"offset":0,"size":uv_extra.nbytes}}])
            if enable_holdout:
                mask=batch[7];mh,mw=mask.shape
                mt=texture("r8uint",wgpu.TextureUsage.TEXTURE_BINDING|wgpu.TextureUsage.COPY_DST,(mw,mh,1))
                device.queue.write_texture({"texture":mt,"mip_level":0,"origin":(0,0,0)},mask,{"offset":0,"bytes_per_row":mw,"rows_per_image":mh},(mw,mh,1))
                entries.append({"binding":HOLDOUT_BINDING,"resource":mt.create_view()})
            group=device.create_bind_group(layout=layout,entries=entries);draws.append((buf,group,len(data),blend))
        enc=device.create_command_encoder()
        def depth_attachment(t):return {"view":t.create_view(),"depth_clear_value":1.,"depth_load_op":"clear","depth_store_op":"store","depth_read_only":False}
        rp=enc.begin_render_pass(color_attachments=[],depth_stencil_attachment=depth_attachment(shadow))
        rp.set_pipeline(shadow_pipe)
        for buf,group,count,blend in draws:
            if not blend:rp.set_vertex_buffer(0,buf);rp.set_bind_group(0,group);rp.draw(count,1,0,0)
        rp.end()
        def attach(t,load="clear"):return {"view":t.create_view(),"resolve_target":None,"clear_value":(0,0,0,0),"load_op":load,"store_op":"store"}
        rp=enc.begin_render_pass(color_attachments=[attach(color,"load"),attach(zd)],depth_stencil_attachment=depth_attachment(depth))
        rp.set_pipeline(pipe);rp.set_bind_group(1,shadow_group);rp.set_bind_group(2,eg)
        for buf,group,count,blend in draws:
            if blend and per_pixel:continue
            rp.set_pipeline(blend_pipe if blend else pipe)
            rp.set_vertex_buffer(0,buf);rp.set_bind_group(0,group);rp.draw(count,1,0,0)
        rp.end();device.queue.submit([enc.finish()])
        def read(t,dtype,shape):
            return np.frombuffer(device.queue.read_texture({"texture":t,"origin":(0,0,0),"mip_level":0},{"offset":0,"bytes_per_row":w*4,"rows_per_image":h},(w,h,1)),dtype=dtype).reshape(shape).copy()
        rgba=read(color,np.uint8,(h,w,4));z=read(zd,np.float32,(h,w));raw_depth=z.copy();mask=z>0;out=rgba[:,:,:3][:,:,::-1].copy();z[~mask]=np.inf
        if not np.isfinite(raw_depth).all() or np.any(raw_depth<0):raise RuntimeError("invalid depth")
        if collect_enabled:
            zero_counts=np.zeros((rows,w),np.uint32)
            for origin,nrows in tiles:
                device.queue.write_buffer(counts,0,zero_counts)
                device.queue.write_buffer(cb,0,np.array([w,nrows,capacity,origin],np.uint32))
                enc=device.create_command_encoder()
                depth_load=depth_attachment(depth);depth_load["depth_load_op"]="load"
                rp=enc.begin_render_pass(color_attachments=[attach(color,"load"),attach(zd,"load")],depth_stencil_attachment=depth_load)
                rp.set_pipeline(gather_pipe);rp.set_bind_group(1,shadow_group);rp.set_bind_group(2,eg);rp.set_bind_group(3,cg)
                # Full viewport retained: derivatives and projection are identical across tiles.
                rp.set_scissor_rect(0,origin,w,nrows)
                for buf,group,count,blend in draws:
                    if blend:
                        rp.set_vertex_buffer(0,buf);rp.set_bind_group(0,group);rp.draw(count,1,0,0)
                rp.end();device.queue.submit([enc.finish()])
                count_data=np.frombuffer(device.queue.read_buffer(counts),np.uint32).reshape(rows,w)[:nrows]
                if np.any(count_data>capacity):raise RuntimeError("fragment capacity exceeded; no incomplete render returned")
                if np.any(count_data):
                    record_data=np.frombuffer(device.queue.read_buffer(records),np.float32).reshape(rows,w,capacity,8)[:nrows]
                    out[origin:origin+nrows]=resolve_fragments(out[origin:origin+nrows],z[origin:origin+nrows],count_data,record_data)
        return out,z,{"backend":"wgpu-native Vulkan shadow and planar blend subset","adapter":dict(adapter.info),"deviceKind":device_kind,"estimatedBytes":budget+w*h*12+scene.shadow_size**2*4+env_values.nbytes+sum(q.nbytes for q in env_levels)+collect_bytes,"resourcePlan":allocation,"materialReuse":None if reuse is None else reuse.report(),"persistentDevice":session is not None,"crossFrameCache":None if cache is None else cache.report(),"pipelineCache":None if pipeline_cache is None else pipeline_cache.report(),"combinedLogicalBudgetBytes":combined,"sessionDeviceRequests":None if session is None else session.device_requests,"hostRAMPreflight":{"beforeBatches":host_before,"afterBatches":host_after},"clearcoatScalarCandidateEnabled":enable_scalar_clearcoat,"clearcoatTexturesSupported":enable_spatial_clearcoat,"clearcoatSpatialCandidateEnabled":enable_spatial_clearcoat,"clearcoatUVPairLimit":11 if enable_spatial_clearcoat else 8,"constantClearcoatChannelsSupported":enable_scalar_clearcoat,"limitEvidence":{"adapter":adapter_checks,"device":device_checks,"requestedDeviceLimits":negotiated if session is None else session.requested_limits,"nativePipelineAndReadbackCompleted":True,"pythonVersion":wgpu.__version__,"nativeVersion":list(lib_version_info)},"featureParity":False,"screenSpaceHoldout":enable_holdout,"holdoutShadowScope":"camera-only, CPU-compatible","ambientEnvironmentExclusive":True,"singleSidedCameraCulling":True,"shadows":True,"shadowBackend":"Vulkan depth pass / PCF","blendScope":"bounded per-pixel GPU fragments / CPU resolve" if per_pixel else "distinct planar camera-depth layers","fragmentBufferBytes":collect_bytes,"fragmentTileRows":rows,"fragmentTileCount":len(tiles),"fragmentCapacity":capacity if collect_enabled else 0,"alphaMask":True,"importedTangents":True,"imageBasedLighting":scene.environment is not None,"environmentApproximation":"SH diffuse / latlong mip reflection","materialMaps":list(SLOTS+SPECULAR_SLOTS+(COAT_SLOTS if enable_spatial_clearcoat else ())),"physicalGPUCertified":False,"approved":False}
    except BaseException as exc:
        primary=exc
        raise
    finally:
        try:
            destroy_resources(resources,device if session is None else None,primary=primary)
        except BaseException as cleanup:
            if session is not None:session.close(primary=cleanup)
            raise
        finally:
            if session is not None and primary is not None:session.close(primary=primary)
