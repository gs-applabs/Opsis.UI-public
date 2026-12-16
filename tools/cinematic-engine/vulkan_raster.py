"""Optional wgpu-native Vulkan raster subset, explicit device, no silent fallback.
Supports unlit opaque PBRScene geometry and linear vertex color, camera depth.
Textures, lighting, transparency, holdouts and all other features are rejected.
"""
import os
import numpy as np

def vertices(scene,far=1000.):
    if not 32<=scene.w<=3840 or not 32<=scene.h<=2160 or not np.isfinite(far) or not scene.near<far<=10000:raise ValueError("invalid raster budget")
    if len(scene.meshes)>128 or sum(len(m[1]) for m in scene.meshes)>200000:raise ValueError("triangle budget")
    if not scene.meshes:raise ValueError("empty mesh scene")
    chunks=[]
    for v,faces,m,uv,normals,occ in scene.meshes:
        if m.clearcoat_factor or any(t is not None for t in (m.clearcoat_texture,m.clearcoat_roughness_texture,m.clearcoat_normal_texture)):raise ValueError('clearcoat requires CPU renderer')
        if m.specular_texture is not None or m.specular_color_texture is not None:raise ValueError('specular textures require CPU renderer')
        if not m.double_sided:raise ValueError("single-sided materials require composite Vulkan renderer")
        if not m.unlit or m.alpha_mode!="OPAQUE" or m.opacity!=1 or occ is not None or any(getattr(m,k) is not None for k in ("base_texture","mr_texture","alpha_texture","normal_texture","occlusion_texture","emissive_texture")):raise ValueError("unsupported Vulkan raster material; choose CPU renderer explicitly")
        pos=v[faces].reshape(-1,3)
        color=np.broadcast_to(np.asarray(m.base_color,float),(len(pos),3)).copy()
        if m.vertex_colors is not None:color*=m.vertex_colors[faces].reshape(-1,4)[:,:3]
        z=pos[:,2];a=far/(far-scene.near);b=-scene.near*a
        clip=np.column_stack([pos[:,0]*2*scene.focal/scene.w,-pos[:,1]*2*scene.focal/scene.h,a*z+b,z])
        data=np.ascontiguousarray(np.column_stack([clip,color]),dtype=np.float32)
        if not np.isfinite(data).all():raise ValueError("invalid raster vertices")
        chunks.append(data)
    return np.concatenate(chunks)

SHADER="""
struct Out {
    @builtin(position) pos: vec4<f32>,
    @location(0) color: vec3<f32>,
    @location(1) camera_z: f32,
};
@vertex fn vertex_main(@location(0) clip: vec4<f32>, @location(1) color: vec3<f32>) -> Out {
    var o: Out;
    o.pos=clip; o.color=color; o.camera_z=clip.w;
    return o;
}
struct Targets { @location(0) color: vec4<f32>, @location(1) depth: f32 };
@fragment fn fragment_main(i: Out) -> Targets {
    var o: Targets;
    o.color=vec4<f32>(i.color,1.0); o.depth=i.camera_z;
    return o;
}
"""

def render(scene,background,device_kind,adapter_index=0,far=1000.):
    if device_kind not in ("software","hardware") or type(adapter_index) is not int or adapter_index<0:raise ValueError("explicit Vulkan device selection required")
    if device_kind=="hardware" and os.environ.get("OPSIS_CPU_ONLY")=="1":raise RuntimeError("hardware forbidden in CPU-only mode")
    if background.shape!=(scene.h,scene.w,3) or background.dtype!=np.uint8:raise ValueError("expected BGR8 background")
    data=vertices(scene,far)
    try:import wgpu
    except ImportError as e:raise RuntimeError("optional wgpu 0.19.3 not installed") from e
    adapters=[]
    for adapter in wgpu.gpu.enumerate_adapters_sync():
        info=dict(adapter.info)
        if str(info.get("backend_type","")).lower()!="vulkan":continue
        kind=str(info.get("adapter_type","")).lower()
        if (device_kind=="software" and kind=="cpu") or (device_kind=="hardware" and kind in ("discretegpu","integratedgpu")):adapters.append(adapter)
    if adapter_index>=len(adapters):raise RuntimeError("requested Vulkan adapter not available; no fallback performed")
    adapter=adapters[adapter_index];device=adapter.request_device_sync()
    resources=[]
    try:
        w,h=scene.w,scene.h
        def texture(fmt,usage):
            t=device.create_texture(size=(w,h,1),format=fmt,usage=usage);resources.append(t);return t
        usage=wgpu.TextureUsage.RENDER_ATTACHMENT|wgpu.TextureUsage.COPY_SRC
        color=texture("rgba8unorm-srgb",usage);linear_depth=texture("r32float",usage);depth=texture("depth32float",wgpu.TextureUsage.RENDER_ATTACHMENT)
        buf=device.create_buffer_with_data(data=data,usage=wgpu.BufferUsage.VERTEX);resources.append(buf)
        shader=device.create_shader_module(code=SHADER)
        pipeline=device.create_render_pipeline(layout=device.create_pipeline_layout(bind_group_layouts=[]),
            vertex={"module":shader,"entry_point":"vertex_main","buffers":[{"array_stride":28,"step_mode":"vertex","attributes":[{"format":"float32x4","offset":0,"shader_location":0},{"format":"float32x3","offset":16,"shader_location":1}]}]},
            primitive={"topology":"triangle-list","cull_mode":"none"},
            depth_stencil={"format":"depth32float","depth_write_enabled":True,"depth_compare":"less"},
            fragment={"module":shader,"entry_point":"fragment_main","targets":[{"format":"rgba8unorm-srgb"},{"format":"r32float"}]})
        encoder=device.create_command_encoder()
        def attach(t):return {"view":t.create_view(),"resolve_target":None,"clear_value":(0,0,0,0),"load_op":"clear","store_op":"store"}
        rp=encoder.begin_render_pass(color_attachments=[attach(color),attach(linear_depth)],depth_stencil_attachment={"view":depth.create_view(),"depth_clear_value":1.,"depth_load_op":"clear","depth_store_op":"store","depth_read_only":False})
        rp.set_pipeline(pipeline);rp.set_vertex_buffer(0,buf);rp.draw(len(data),1,0,0);rp.end()
        device.queue.submit([encoder.finish()])
        def read(t,dtype,shape):
            raw=device.queue.read_texture({"texture":t,"origin":(0,0,0),"mip_level":0},{"offset":0,"bytes_per_row":w*4,"rows_per_image":h},(w,h,1))
            return np.frombuffer(raw,dtype=dtype).reshape(shape).copy()
        rgba=read(color,np.uint8,(h,w,4));z=read(linear_depth,np.float32,(h,w));mask=rgba[:,:,3]>0
        out=background.copy();out[mask]=rgba[mask,:3][:,::-1]
        z[~mask]=np.inf
        if not np.isfinite(z[mask]).all() or np.any(z[mask]<scene.near-1e-4):raise RuntimeError("invalid raster depth")
        report={"backend":"wgpu-native Vulkan","adapter":dict(adapter.info),"deviceKind":device_kind,"adapterIndex":adapter_index,"triangles":len(data)//3,"targetBytesEstimate":w*h*12,"vertexBytes":data.nbytes,"featureParity":False,"physicalGPUCertified":False,"approved":False}
        return out,z,report
    finally:
        for resource in reversed(resources):resource.destroy()
        device.destroy()
