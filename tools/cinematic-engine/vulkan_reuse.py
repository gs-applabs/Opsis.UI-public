"""Explicit render-session lifetime and frame-local immutable material reuse."""
import hashlib
import os
import threading
import numpy as np


class VulkanSession:
    """One device, one thread, one explicitly scoped render sequence."""
    def __init__(self, kind, index=0, *, cache_mib=0, smart_admission=False, reuse_pipelines=False):
        if kind not in ('software','hardware') or type(index) is not int or index<0:
            raise ValueError('invalid Vulkan session selection')
        self.kind,self.index=kind,index
        self._owner=None;self._closed=False;self._adapter=None;self._device=None
        self.device_requests=0;self.requested_limits=None
        from vulkan_immutable_cache import ImmutableGPUCache
        self.cache=ImmutableGPUCache(cache_mib,smart_admission=smart_admission)
        if type(reuse_pipelines) is not bool:raise ValueError('invalid pipeline reuse flag')
        from vulkan_cache_policy import PipelineObjects
        self.pipelines=PipelineObjects() if reuse_pipelines else None

    def __enter__(self):
        if self._closed or self._owner is not None:raise RuntimeError('session not fresh')
        self._owner=threading.get_ident()
        return self

    def check(self,kind,index):
        if self._closed or self._owner!=threading.get_ident():raise RuntimeError('inactive or foreign-thread session')
        if (kind,index)!=(self.kind,self.index):raise ValueError('session adapter selection mismatch')
        if kind=='hardware' and os.environ.get('OPSIS_CPU_ONLY')=='1':raise RuntimeError('hardware forbidden in CPU-only mode')

    def adapter(self,wgpu,kind,index):
        self.check(kind,index)
        if self._adapter is None:
            kinds=('cpu',) if kind=='software' else ('discretegpu','integratedgpu')
            adapters=[a for a in wgpu.gpu.enumerate_adapters_sync() if str(a.info.get('backend_type','')).lower()=='vulkan' and str(a.info.get('adapter_type','')).lower() in kinds]
            if index>=len(adapters):raise RuntimeError('requested Vulkan adapter unavailable')
            self._adapter=adapters[index]
        return self._adapter

    def device(self,adapter,required_limits=None):
        self.check(self.kind,self.index)
        if adapter is not self._adapter or adapter is None:raise ValueError('foreign adapter')
        if required_limits is not None and (not isinstance(required_limits,dict) or
                any(not isinstance(k,str) or type(v) is not int or v<=0 for k,v in required_limits.items())):
            raise ValueError('invalid required limits')
        if self._device is None:
            self._device=(adapter.request_device_sync() if required_limits is None else
                          adapter.request_device_sync(required_limits=dict(required_limits)))
            self.requested_limits=None if required_limits is None else dict(required_limits)
            self.device_requests+=1
        # The renderer checks actual device limits on every frame. No implicit
        # destruction/replacement while immutable buffers or pipelines are live.
        return self._device

    def close(self,primary=None):
        if self._closed:return
        if self._owner!=threading.get_ident():raise RuntimeError('foreign-thread session cleanup')
        device=self._device
        self._device=self._adapter=None;self._closed=True
        cleanup_error=None
        try:
            if self.pipelines is not None:self.pipelines.clear()
            self.cache.clear(primary=primary)
        except BaseException as exc:
            cleanup_error=exc
            raise
        finally:
            if device is not None:
                try:device.destroy()
                except Exception as exc:
                    cause=primary if primary is not None else cleanup_error
                    if cause is None:raise
                    cause.add_note(f'Vulkan session cleanup failed: {exc}')

    def __exit__(self,typ,exc,tb):
        self.close(primary=exc)
        return False


class MaterialReuse:
    """Frame-local cache; levels are immutable for this call, never retained across frames."""
    def __init__(self):
        self._textures={};self._samplers={}
        self.texture_requests=0;self.texture_creates=0
        self.sampler_requests=0;self.sampler_creates=0
        self.requested_bytes=0;self.uploaded_bytes=0

    def texture(self,fmt,levels,create):
        levels=tuple(levels)
        if fmt not in ('rgba8unorm','rgba8unorm-srgb') or not levels:raise ValueError('invalid material texture')
        if any(q.dtype!=np.uint8 or q.ndim!=3 or q.shape[2]!=4 or not q.flags.c_contiguous for q in levels):raise ValueError('expected contiguous RGBA8 mip levels')
        key=(fmt,tuple((q.shape,hashlib.sha256(memoryview(q)).digest()) for q in levels))
        size=sum(q.nbytes for q in levels)
        self.texture_requests+=1;self.requested_bytes+=size
        for original,view in self._textures.get(key,()):
            if all(np.array_equal(a,b) for a,b in zip(original,levels)):
                return view
        view=create()
        self._textures.setdefault(key,[]).append((levels,view))
        self.texture_creates+=1;self.uploaded_bytes+=size
        return view

    def sampler(self,key,create):
        self.sampler_requests+=1
        if key not in self._samplers:
            self._samplers[key]=create();self.sampler_creates+=1
        return self._samplers[key]

    def report(self):
        return {'textureRequests':self.texture_requests,'textureCreates':self.texture_creates,
                'samplerRequests':self.sampler_requests,'samplerCreates':self.sampler_creates,
                'requestedMaterialBytes':self.requested_bytes,'uploadedMaterialBytes':self.uploaded_bytes,
                'avoidedMaterialUploadBytes':self.requested_bytes-self.uploaded_bytes,
                'physicalVRAMMeasured':False,'scope':'single-frame material textures and samplers'}
