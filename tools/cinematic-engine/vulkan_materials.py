"""Extended Vulkan material path: independent maps, UV transforms and masked depth.
Explicit opt-in; no IBL, shadows or blended surfaces. No silent feature dropping.
"""
import os
import numpy as np
from pbr_scene import select_uv,transform_uv,unit,mip_chain,linear_to_srgb

SLOTS=("base_texture","mr_texture","normal_texture","occlusion_texture","emissive_texture","alpha_texture")
DEFAULTS=((1,1,1),(1,1,1),(.5,.5,1),(1,1,1),(1,1,1),(1,1,1))
def batches(scene,far=1000.):
    if not 32<=scene.w<=3840 or not 32<=scene.h<=2160 or not np.isfinite(far) or not scene.near<far<=10000:raise ValueError("invalid raster budget")
    if not scene.meshes or len(scene.meshes)>128 or sum(len(x[1]) for x in scene.meshes)>200000:raise ValueError("invalid mesh budget")
    if scene.environment is not None:raise ValueError("IBL unsupported")
    result=[];budget=0
    for v,faces,m,uv,normals,occ in scene.meshes:
        if m.clearcoat_factor or any(t is not None for t in (m.clearcoat_texture,m.clearcoat_roughness_texture,m.clearcoat_normal_texture)):raise ValueError('clearcoat requires CPU renderer')
        if m.specular_texture is not None or m.specular_color_texture is not None:raise ValueError('specular textures require CPU renderer')
        if m.specular_factor!=1 or not np.array_equal(m.specular_color,[1,1,1]):raise ValueError('custom specular requires vulkan_composite')
        if m.alpha_mode not in ("OPAQUE","MASK") or occ is not None:raise ValueError("unsupported material or holdout")
        # Imported tangents must not be silently discarded; this path uses derivative TBN.
        if m.normal_texture is not None and m.tangents is not None and not m.texture_transforms.get("normal_texture"):raise ValueError("imported tangent basis not supported yet")
        pos=v[faces].reshape(-1,3)
        nn=np.repeat(unit(np.cross(v[faces[:,1]]-v[faces[:,0]],v[faces[:,2]]-v[faces[:,0]])),3,axis=0) if normals is None else unit(normals[faces].reshape(-1,3))
        color=np.broadcast_to(np.asarray(m.base_color,float),(len(pos),3)).copy()
        alpha=np.full(len(pos),m.opacity,dtype=float)
        if m.vertex_colors is not None:
            vc=m.vertex_colors[faces].reshape(-1,4);color*=vc[:,:3];alpha*=vc[:,3]
        coords=[];textures=[]
        for name,default in zip(SLOTS,DEFAULTS):
            tex=getattr(m,name);srgb=name in ("base_texture","emissive_texture")
            q=transform_uv(m,name,select_uv(m,name,uv))[faces].reshape(-1,2).copy() if tex is not None else np.zeros((len(pos),2))
            q[:,1]=1-q[:,1];coords.append(q)
            tex=np.asarray(default,float).reshape(1,1,3) if tex is None else np.asarray(tex)
            if tex.ndim!=3 or tex.shape[2] not in (1,3) or min(tex.shape[:2])<1 or max(tex.shape[:2])>4096 or not np.isfinite(tex).all() or np.any((tex<0)|(tex>1)):raise ValueError("invalid texture")
            spec=m.samplers.get(name,(10497,10497,9729));ws,wt,mag=spec[:3];mini=spec[3] if len(spec)==4 else mag
            # Reserve conservative pyramid and upload workspace before allocating.
            if budget+tex.shape[0]*tex.shape[1]*32>256*1024**2:raise ValueError("texture workspace budget exceeded")
            levels=mip_chain(tex,srgb) if mini>=9984 else [tex]
            rgba=[]
            for level in levels:
                if mini>=9984 and srgb:level=linear_to_srgb(level)
                h,w=level.shape[:2];q=np.empty((h,w,4),np.uint8);q[:,:,:3]=np.clip(level*255+.5,0,255).astype(np.uint8);q[:,:,3]=255;rgba.append(q)
            budget+=sum(q.nbytes for q in rgba)
            textures.append((rgba,(ws,wt,mag,mini),"rgba8unorm-srgb" if srgb else "rgba8unorm"))
        z=pos[:,2];a=far/(far-scene.near)
        clip=np.column_stack([pos[:,0]*2*scene.focal/scene.w,-pos[:,1]*2*scene.focal/scene.h,a*(z-scene.near),z])
        factors=np.broadcast_to([m.metallic,m.roughness,(-1. if m.unlit else m.dielectric_f0),scene.exposure],(len(pos),4))
        light=np.broadcast_to(scene.light,(len(pos),3));em=np.broadcast_to(m.emissive,(len(pos),3))
        extra=np.column_stack([alpha,np.full(len(pos),m.alpha_cutoff if m.alpha_mode=="MASK" else -1),np.full(len(pos),m.normal_scale if m.normal_texture is not None else 0),np.full(len(pos),m.occlusion_strength)])
        data=np.ascontiguousarray(np.column_stack([clip,color,nn,pos,coords[0],factors,light,em,np.full(len(pos),float(scene.tone_map)),*coords[1:],extra]),np.float32)
        if not np.isfinite(data).all():raise ValueError("invalid vertices")
        budget+=data.nbytes
        if budget>256*1024**2:raise ValueError("geometry budget exceeded")
        result.append((data,textures))
    return result,budget

SHADER="""
struct Out {
 @builtin(position) clip: vec4<f32>,
 @location(0) color: vec3<f32>, @location(1) normal: vec3<f32>,
 @location(2) pos: vec3<f32>, @location(3) uv: vec2<f32>,
 @location(4) factors: vec4<f32>, @location(5) light: vec3<f32>,
 @location(6) emission: vec3<f32>, @location(7) tone: f32,
 @location(8) uv_mr: vec2<f32>, @location(9) uv_normal: vec2<f32>, @location(10) uv_occlusion: vec2<f32>, @location(11) uv_emissive: vec2<f32>, @location(12) uv_alpha: vec2<f32>,
 @location(13) extra: vec4<f32>,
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
@vertex fn vs(@location(0) clip: vec4<f32>,@location(1) color: vec3<f32>,@location(2) normal: vec3<f32>,@location(3) pos: vec3<f32>,@location(4) uv: vec2<f32>,@location(5) factors: vec4<f32>,@location(6) light: vec3<f32>,@location(7) emission: vec3<f32>,@location(8) tone: f32,@location(9) uv_mr: vec2<f32>,@location(10) uv_normal: vec2<f32>,@location(11) uv_occlusion: vec2<f32>,@location(12) uv_emissive: vec2<f32>,@location(13) uv_alpha: vec2<f32>,@location(14) extra: vec4<f32>)->Out {
 var o:Out;o.clip=clip;o.color=color;o.normal=normal;o.pos=pos;o.uv=uv;o.factors=factors;o.light=light;o.emission=emission;o.tone=tone;o.uv_mr=uv_mr;o.uv_normal=uv_normal;o.uv_occlusion=uv_occlusion;o.uv_emissive=uv_emissive;o.uv_alpha=uv_alpha;o.extra=extra;return o;
}
struct Targets { @location(0) color: vec4<f32>, @location(1) depth: f32 };
fn safe_unit(v:vec3<f32>)->vec3<f32>{return v/max(length(v),0.000001);}
@fragment fn fs(i:Out)->Targets {
 let base=i.color*textureSample(tex,smp,i.uv).rgb;
 let mr=textureSample(tex_mr,smp_mr,i.uv_mr).rgb;
 let mapped=textureSample(tex_normal,smp_normal,i.uv_normal).rgb*2.0-vec3<f32>(1.0);
 let ao=1.0-i.extra.w*(1.0-textureSample(tex_occlusion,smp_occlusion,i.uv_occlusion).r);
 let emission=i.emission*textureSample(tex_emissive,smp_emissive,i.uv_emissive).rgb;
 let opacity=i.extra.x*textureSample(tex_alpha,smp_alpha,i.uv_alpha).r;
 let px=dpdx(i.pos);let py=dpdy(i.pos);let ux=dpdx(i.uv_normal);let uy=dpdy(i.uv_normal);
 let det=ux.x*uy.y-ux.y*uy.x;
 if i.extra.y>=0.0 && opacity<i.extra.y {discard;}
 var rgb=base;
 if i.factors.z>=0.0 {
   let v=safe_unit(-i.pos);var n=safe_unit(i.normal);if dot(n,v)<0.0{n=-n;}
   if abs(det)>0.00000001 && i.extra.z!=0.0 {
      let raw_t=(px*uy.y-py*ux.y)/det;
      let raw_b=(py*ux.x-px*uy.x)/det;
      let t=safe_unit(raw_t-n*dot(n,raw_t));
      var b=safe_unit(cross(n,t));if dot(b,raw_b)<0.0 {b=-b;}
      if length(t)>0.5 && length(b)>0.5 {
        n=safe_unit(t*mapped.x*i.extra.z+b*mapped.y*i.extra.z+n*mapped.z);
      }
   }
   let l=safe_unit(i.light);let h=safe_unit(v+l);
   let nl=max(dot(n,l),0.0);let nv=max(dot(n,v),0.0);let nh=max(dot(n,h),0.0);let vh=max(dot(v,h),0.0);
   let metal=i.factors.x*mr.b;let rough=clamp(i.factors.y*mr.g,0.04,1.0);let a2=pow(rough,4.0);
   let d=a2/(3.14159265*max(pow(nh*nh*(a2-1.0)+1.0,2.0),0.0000000001));
   let k=pow(rough+1.0,2.0)/8.0;
   let g=nl/max(nl*(1.0-k)+k,0.000001)*nv/max(nv*(1.0-k)+k,0.000001);
   let f0=mix(vec3<f32>(i.factors.z),base,metal);let f=f0+(vec3<f32>(1.0)-f0)*pow(1.0-vh,5.0);
   let spec=d*g*f/max(4.0*nl*nv,0.000001);
   let diffuse=(vec3<f32>(1.0)-f)*(1.0-metal)*base/3.14159265;
   rgb=((diffuse+spec)*nl*2.5+0.12*base*(1.0-0.65*metal)*ao+emission)*i.factors.w;
   if i.tone>0.5{rgb=rgb/(vec3<f32>(1.0)+rgb);}
 }
 var o:Targets;o.color=vec4<f32>(rgb,1.0);o.depth=i.pos.z;return o;
}
"""

def render_materials(scene,background,device_kind,adapter_index=0,far=1000.):
    if device_kind not in ("software","hardware") or type(adapter_index) is not int or adapter_index<0:raise ValueError("explicit Vulkan device selection required")
    if device_kind=="hardware" and os.environ.get("OPSIS_CPU_ONLY")=="1":raise RuntimeError("hardware forbidden in CPU-only mode")
    if background.shape!=(scene.h,scene.w,3) or background.dtype!=np.uint8:raise ValueError("expected BGR8 background")
    batches_,budget=batches(scene,far)
    try:import wgpu
    except ImportError as e:raise RuntimeError("optional wgpu 0.19.3 not installed") from e
    adapters=[a for a in wgpu.gpu.enumerate_adapters_sync() if str(a.info.get("backend_type","")).lower()=="vulkan" and str(a.info.get("adapter_type","")).lower() in (("cpu",) if device_kind=="software" else ("discretegpu","integratedgpu"))]
    if adapter_index>=len(adapters):raise RuntimeError("requested Vulkan adapter unavailable")
    adapter=adapters[adapter_index];device=adapter.request_device_sync();resources=[]
    try:
        w,h=scene.w,scene.h
        def texture(fmt,usage,size=(w,h,1),levels=1):
            t=device.create_texture(size=size,format=fmt,usage=usage,mip_level_count=levels);resources.append(t);return t
        usage=wgpu.TextureUsage.RENDER_ATTACHMENT|wgpu.TextureUsage.COPY_SRC
        color=texture("rgba8unorm-srgb",usage);zd=texture("r32float",usage);depth=texture("depth32float",wgpu.TextureUsage.RENDER_ATTACHMENT)
        layout=device.create_bind_group_layout(entries=[{"binding":i,"visibility":wgpu.ShaderStage.FRAGMENT,("texture" if i%2==0 else "sampler"): {}} for i in range(12)])
        shader=device.create_shader_module(code=SHADER)
        sizes=[4,3,3,3,2,4,3,3,1,2,2,2,2,2,4];offsets=np.cumsum([0]+sizes[:-1])*4
        attrs=[{"format":"float32" if n==1 else f"float32x{n}","offset":int(o),"shader_location":i} for i,(n,o) in enumerate(zip(sizes,offsets))]
        pipe=device.create_render_pipeline(layout=device.create_pipeline_layout(bind_group_layouts=[layout]),vertex={"module":shader,"entry_point":"vs","buffers":[{"array_stride":sum(sizes)*4,"step_mode":"vertex","attributes":attrs}]},primitive={"topology":"triangle-list","cull_mode":"none"},depth_stencil={"format":"depth32float","depth_write_enabled":True,"depth_compare":"less"},fragment={"module":shader,"entry_point":"fs","targets":[{"format":"rgba8unorm-srgb"},{"format":"r32float"}]})
        draws=[];wrap={10497:"repeat",33071:"clamp-to-edge",33648:"mirror-repeat"}
        for data,textures in batches_:
            buf=device.create_buffer_with_data(data=data,usage=wgpu.BufferUsage.VERTEX);resources.append(buf)
            entries=[]
            for k,(levels,(ws,wt,mag,mini),fmt) in enumerate(textures):
                th,tw=levels[0].shape[:2]
                t=texture(fmt,wgpu.TextureUsage.TEXTURE_BINDING|wgpu.TextureUsage.COPY_DST,(tw,th,1),len(levels))
                for i,q in enumerate(levels):
                    hh,ww=q.shape[:2];device.queue.write_texture({"texture":t,"mip_level":i,"origin":(0,0,0)},q,{"offset":0,"bytes_per_row":ww*4,"rows_per_image":hh},(ww,hh,1))
                smp=device.create_sampler(address_mode_u=wrap[ws],address_mode_v=wrap[wt],mag_filter="nearest" if mag==9728 else "linear",min_filter="nearest" if mini in (9728,9984,9986) else "linear",mipmap_filter="linear" if mini in (9986,9987) else "nearest",lod_max_clamp=float(len(levels)-1))
                entries.extend([{"binding":2*k,"resource":t.create_view()},{"binding":2*k+1,"resource":smp}])
            group=device.create_bind_group(layout=layout,entries=entries);draws.append((buf,group,len(data)))
        enc=device.create_command_encoder()
        def attach(t):return {"view":t.create_view(),"resolve_target":None,"clear_value":(0,0,0,0),"load_op":"clear","store_op":"store"}
        rp=enc.begin_render_pass(color_attachments=[attach(color),attach(zd)],depth_stencil_attachment={"view":depth.create_view(),"depth_clear_value":1.,"depth_load_op":"clear","depth_store_op":"store","depth_read_only":False})
        rp.set_pipeline(pipe)
        for buf,group,count in draws:
            rp.set_vertex_buffer(0,buf);rp.set_bind_group(0,group);rp.draw(count,1,0,0)
        rp.end();device.queue.submit([enc.finish()])
        def read(t,dtype,shape):
            return np.frombuffer(device.queue.read_texture({"texture":t,"origin":(0,0,0),"mip_level":0},{"offset":0,"bytes_per_row":w*4,"rows_per_image":h},(w,h,1)),dtype=dtype).reshape(shape).copy()
        rgba=read(color,np.uint8,(h,w,4));z=read(zd,np.float32,(h,w));mask=rgba[:,:,3]>0;out=background.copy();out[mask]=rgba[mask,:3][:,::-1];z[~mask]=np.inf
        if not np.isfinite(z[mask]).all():raise RuntimeError("invalid depth")
        return out,z,{"backend":"wgpu-native Vulkan extended material subset","adapter":dict(adapter.info),"deviceKind":device_kind,"estimatedBytes":budget+w*h*12,"featureParity":False,"shadows":False,"alphaMask":True,"materialMaps":list(SLOTS),"physicalGPUCertified":False,"approved":False}
    finally:
        for x in reversed(resources):x.destroy()
        device.destroy()
