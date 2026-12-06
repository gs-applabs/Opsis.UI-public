"""Optional opaque textured GGX Vulkan subset. No shadows, IBL, alpha or normal maps."""
import os
import numpy as np
from pbr_scene import select_uv,transform_uv,unit,mip_chain,linear_to_srgb

def batches(scene,far=1000.):
    if not 32<=scene.w<=3840 or not 32<=scene.h<=2160 or not np.isfinite(far) or not scene.near<far<=10000:raise ValueError("invalid raster budget")
    if not scene.meshes or len(scene.meshes)>128 or sum(len(x[1]) for x in scene.meshes)>200000:raise ValueError("invalid mesh budget")
    if scene.environment is not None:raise ValueError("IBL unsupported")
    result=[];budget=0
    for v,faces,m,uv,normals,occ in scene.meshes:
        if m.clearcoat_factor or any(t is not None for t in (m.clearcoat_texture,m.clearcoat_roughness_texture,m.clearcoat_normal_texture)):raise ValueError('clearcoat requires CPU renderer')
        if m.specular_texture is not None or m.specular_color_texture is not None:raise ValueError('specular textures require CPU renderer')
        if m.specular_factor!=1 or not np.array_equal(m.specular_color,[1,1,1]):raise ValueError('custom specular requires vulkan_composite')
        if m.alpha_mode!="OPAQUE" or occ is not None or any(getattr(m,k) is not None for k in ("mr_texture","alpha_texture","normal_texture","occlusion_texture","emissive_texture")):raise ValueError("unsupported textured Vulkan material")
        pos=v[faces].reshape(-1,3)
        nn=np.repeat(unit(np.cross(v[faces[:,1]]-v[faces[:,0]],v[faces[:,2]]-v[faces[:,0]])),3,axis=0) if normals is None else unit(normals[faces].reshape(-1,3))
        color=np.broadcast_to(np.asarray(m.base_color,float),(len(pos),3)).copy()
        if m.vertex_colors is not None:color*=m.vertex_colors[faces].reshape(-1,4)[:,:3]
        coords=transform_uv(m,"base_texture",select_uv(m,"base_texture",uv))[faces].reshape(-1,2).copy() if m.base_texture is not None else np.zeros((len(pos),2))
        coords[:,1]=1-coords[:,1]
        z=pos[:,2];a=far/(far-scene.near)
        clip=np.column_stack([pos[:,0]*2*scene.focal/scene.w,-pos[:,1]*2*scene.focal/scene.h,a*(z-scene.near),z])
        factors=np.broadcast_to([m.metallic,m.roughness,(-1. if m.unlit else m.dielectric_f0),scene.exposure],(len(pos),4))
        light=np.broadcast_to(scene.light,(len(pos),3));em=np.broadcast_to(m.emissive,(len(pos),3))
        data=np.ascontiguousarray(np.column_stack([clip,color,nn,pos,coords,factors,light,em,np.full(len(pos),float(scene.tone_map))]),np.float32)
        if not np.isfinite(data).all():raise ValueError("invalid vertices")
        tex=np.ones((1,1,3)) if m.base_texture is None else m.base_texture
        if max(tex.shape[:2])>4096:raise ValueError("texture dimensions exceed budget")
        spec=m.samplers.get("base_texture",(10497,10497,9729));ws,wt,mag=spec[:3];mini=spec[3] if len(spec)==4 else mag
        if mini>=9984:levels=[linear_to_srgb(x) for x in mip_chain(tex,True)]
        else:levels=[tex]
        rgba=[]
        for level in levels:
            h,w=level.shape[:2];q=np.empty((h,w,4),np.uint8);q[:,:,:3]=np.clip(level*255+.5,0,255).astype(np.uint8);q[:,:,3]=255;rgba.append(q)
        budget+=data.nbytes+sum(q.nbytes for q in rgba)
        if budget>256*1024**2:raise ValueError("texture/geometry budget exceeded")
        result.append((data,rgba,(ws,wt,mag,mini)))
    return result,budget

SHADER="""
struct Out {
 @builtin(position) clip: vec4<f32>,
 @location(0) color: vec3<f32>, @location(1) normal: vec3<f32>,
 @location(2) pos: vec3<f32>, @location(3) uv: vec2<f32>,
 @location(4) factors: vec4<f32>, @location(5) light: vec3<f32>,
 @location(6) emission: vec3<f32>, @location(7) tone: f32,
};
@group(0) @binding(0) var tex: texture_2d<f32>;
@group(0) @binding(1) var smp: sampler;
@vertex fn vs(@location(0) clip: vec4<f32>,@location(1) color: vec3<f32>,@location(2) normal: vec3<f32>,@location(3) pos: vec3<f32>,@location(4) uv: vec2<f32>,@location(5) factors: vec4<f32>,@location(6) light: vec3<f32>,@location(7) emission: vec3<f32>,@location(8) tone: f32)->Out {
 var o:Out;o.clip=clip;o.color=color;o.normal=normal;o.pos=pos;o.uv=uv;o.factors=factors;o.light=light;o.emission=emission;o.tone=tone;return o;
}
struct Targets { @location(0) color: vec4<f32>, @location(1) depth: f32 };
fn safe_unit(v:vec3<f32>)->vec3<f32>{return v/max(length(v),0.000001);}
@fragment fn fs(i:Out)->Targets {
 let base=i.color*textureSample(tex,smp,i.uv).rgb;
 var rgb=base;
 if i.factors.z>=0.0 {
   let v=safe_unit(-i.pos);var n=safe_unit(i.normal);if dot(n,v)<0.0{n=-n;}
   let l=safe_unit(i.light);let h=safe_unit(v+l);
   let nl=max(dot(n,l),0.0);let nv=max(dot(n,v),0.0);let nh=max(dot(n,h),0.0);let vh=max(dot(v,h),0.0);
   let metal=i.factors.x;let rough=max(i.factors.y,0.04);let a2=pow(rough,4.0);
   let d=a2/(3.14159265*max(pow(nh*nh*(a2-1.0)+1.0,2.0),0.0000000001));
   let k=pow(rough+1.0,2.0)/8.0;
   let g=nl/max(nl*(1.0-k)+k,0.000001)*nv/max(nv*(1.0-k)+k,0.000001);
   let f0=mix(vec3<f32>(i.factors.z),base,metal);let f=f0+(vec3<f32>(1.0)-f0)*pow(1.0-vh,5.0);
   let spec=d*g*f/max(4.0*nl*nv,0.000001);
   let diffuse=(vec3<f32>(1.0)-f)*(1.0-metal)*base/3.14159265;
   rgb=((diffuse+spec)*nl*2.5+0.12*base*(1.0-0.65*metal)+i.emission)*i.factors.w;
   if i.tone>0.5{rgb=rgb/(vec3<f32>(1.0)+rgb);}
 }
 var o:Targets;o.color=vec4<f32>(rgb,1.0);o.depth=i.pos.z;return o;
}
"""

def render_textured(scene,background,device_kind,adapter_index=0,far=1000.):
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
        layout=device.create_bind_group_layout(entries=[{"binding":0,"visibility":wgpu.ShaderStage.FRAGMENT,"texture":{}},{"binding":1,"visibility":wgpu.ShaderStage.FRAGMENT,"sampler":{}}])
        shader=device.create_shader_module(code=SHADER)
        sizes=[4,3,3,3,2,4,3,3,1];offsets=np.cumsum([0]+sizes[:-1])*4
        attrs=[{"format":"float32" if n==1 else f"float32x{n}","offset":int(o),"shader_location":i} for i,(n,o) in enumerate(zip(sizes,offsets))]
        pipe=device.create_render_pipeline(layout=device.create_pipeline_layout(bind_group_layouts=[layout]),vertex={"module":shader,"entry_point":"vs","buffers":[{"array_stride":sum(sizes)*4,"step_mode":"vertex","attributes":attrs}]},primitive={"topology":"triangle-list","cull_mode":"none"},depth_stencil={"format":"depth32float","depth_write_enabled":True,"depth_compare":"less"},fragment={"module":shader,"entry_point":"fs","targets":[{"format":"rgba8unorm-srgb"},{"format":"r32float"}]})
        draws=[];wrap={10497:"repeat",33071:"clamp-to-edge",33648:"mirror-repeat"}
        for data,levels,(ws,wt,mag,mini) in batches_:
            buf=device.create_buffer_with_data(data=data,usage=wgpu.BufferUsage.VERTEX);resources.append(buf)
            th,tw=levels[0].shape[:2]
            t=texture("rgba8unorm-srgb",wgpu.TextureUsage.TEXTURE_BINDING|wgpu.TextureUsage.COPY_DST,(tw,th,1),len(levels))
            for i,q in enumerate(levels):
                hh,ww=q.shape[:2];device.queue.write_texture({"texture":t,"mip_level":i,"origin":(0,0,0)},q,{"offset":0,"bytes_per_row":ww*4,"rows_per_image":hh},(ww,hh,1))
            smp=device.create_sampler(address_mode_u=wrap[ws],address_mode_v=wrap[wt],mag_filter="nearest" if mag==9728 else "linear",min_filter="nearest" if mini in (9728,9984,9986) else "linear",mipmap_filter="linear" if mini in (9986,9987) else "nearest",lod_max_clamp=float(len(levels)-1))
            group=device.create_bind_group(layout=layout,entries=[{"binding":0,"resource":t.create_view()},{"binding":1,"resource":smp}]);draws.append((buf,group,len(data)))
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
        return out,z,{"backend":"wgpu-native Vulkan textured GGX subset","adapter":dict(adapter.info),"deviceKind":device_kind,"estimatedBytes":budget+w*h*12,"featureParity":False,"shadows":False,"physicalGPUCertified":False,"approved":False}
    finally:
        for x in reversed(resources):x.destroy()
        device.destroy()
