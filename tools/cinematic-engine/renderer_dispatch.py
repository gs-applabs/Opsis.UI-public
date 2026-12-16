"""Single explicit renderer entry point. CPU is default; no silent fallback."""
import numpy as np
def render_scene(scene,background,backend="cpu",adapter_index=0,transparency="planar",capacity=8,*,enable_scalar_clearcoat=False,enable_spatial_clearcoat=False,session=None,reuse_materials=False):
    if backend not in ("cpu","vulkan-software","vulkan-hardware"):raise ValueError("unknown renderer")
    if type(adapter_index) is not int or adapter_index<0:raise ValueError("invalid adapter index")
    if transparency not in ("planar","per-pixel"):raise ValueError("invalid transparency mode")
    if type(capacity) is not int or not 1<=capacity<=16:raise ValueError("invalid fragment capacity")
    if type(enable_scalar_clearcoat) is not bool:raise ValueError("invalid scalar clearcoat flag")
    if type(enable_spatial_clearcoat) is not bool or (enable_spatial_clearcoat and enable_scalar_clearcoat):raise ValueError("invalid spatial clearcoat selection")
    if type(reuse_materials) is not bool:raise ValueError('invalid material reuse flag')
    if backend=="cpu":
        if session is not None or reuse_materials:raise ValueError('Vulkan reuse requires explicit Vulkan renderer')
        if enable_scalar_clearcoat or enable_spatial_clearcoat:raise ValueError("clearcoat candidate is Vulkan-only")
        if transparency!="planar":raise ValueError("CPU does not select Vulkan transparency mode")
        if adapter_index:raise ValueError("CPU does not select GPU adapter")
        frame,depth=scene.render(background)
        return frame,depth,{"backend":"CPU PBR","explicitSelection":True,"physicalGPUCertified":False,"approved":False}
    from vulkan_composite import render_composite
    options={"transparency":transparency,"capacity":capacity}
    if enable_scalar_clearcoat:options["enable_scalar_clearcoat"]=True
    if enable_spatial_clearcoat:options["enable_spatial_clearcoat"]=True
    if session is not None:options['session']=session
    if reuse_materials:options['reuse_materials']=True
    frame,depth,report=render_composite(scene,background,backend.split("-")[1],adapter_index,**options)
    return frame,depth,{**report,"explicitSelection":True}
