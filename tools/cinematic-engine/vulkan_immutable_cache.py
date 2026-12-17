"""Bounded immutable GPU resource cache, owned by a single render session."""
from collections import OrderedDict
from vulkan_resource_safety import destroy_resources

MIB=1024**2

class ImmutableGPUCache:
    def __init__(self, budget_mib=0, *, smart_admission=False):
        if type(budget_mib) is not int or not 0<=budget_mib<=64:
            raise ValueError('cache budget must be 0..64 MiB')
        self.budget=budget_mib*MIB
        if type(smart_admission) is not bool:raise ValueError('invalid admission flag')
        from vulkan_cache_policy import VertexAdmission
        self.admission=VertexAdmission() if smart_admission else None
        self.resident=0
        self.entries=OrderedDict()
        self.pressure=0
        self.evictions=0
        self.hits=self.misses=self.bypasses=self.uploaded=self.saved=self.resets=0

    def begin(self, frame_bytes, ceiling=512*MIB):
        """Clear only between completed synchronous render calls, never during a draw."""
        if type(ceiling) is not int or not 0<=ceiling<=512*MIB:
            raise ValueError('invalid cache ceiling')
        if type(frame_bytes) is not int or not 0<=frame_bytes<=ceiling:
            raise ValueError('invalid frame budget')
        if self.resident+frame_bytes>ceiling or self.pressure:
            # Evict only between completed synchronous frames. A larger
            # incoming frame should retire the oldest entries, not reset
            # all otherwise reusable resources and vertex admission history.
            over_ceiling=self.resident+frame_bytes>ceiling
            target=max(0,min(self.budget-self.pressure,ceiling-frame_bytes))
            retired=[]
            while self.entries and (self.resident>target or (self.pressure and len(self.entries)>=512)):
                _,(resource,_,size)=self.entries.popitem(last=False)
                self.resident-=size
                retired.append(resource)
                self.evictions+=1
            self.pressure=0
            if over_ceiling and not self.entries:self.resets+=1
            destroy_resources(retired,None)
        if self.admission is not None:self.admission.begin()
        return frame_bytes+self.resident

    def get(self, descriptor, arrays, factory, frame_resources):
        """Factory creates one resource, appends it to frame_resources, and returns its view/value."""
        size=sum(q.nbytes for q in arrays)
        if not self.budget or size>self.budget:
            self.bypasses+=1;self.uploaded+=size
            return factory()
        if self.admission is not None and not self.admission.admit(descriptor,arrays):
            self.bypasses+=1;self.uploaded+=size
            return factory()
        # Exact byte equality, with dtype, shape, semantic usage and format in the key.
        key=(descriptor,tuple((q.dtype.str,q.shape,q.tobytes(order='C')) for q in arrays))
        if key in self.entries:
            self.hits+=1;self.saved+=size
            self.entries.move_to_end(key)
            return self.entries[key][1]
        self.misses+=1
        if self.resident+size>self.budget or len(self.entries)>=512:
            self.pressure=max(self.pressure,size)
            self.bypasses+=1;self.uploaded+=size
            return factory()
        before=len(frame_resources)
        value=factory()
        if len(frame_resources)!=before+1:
            raise RuntimeError('invalid GPU cache factory ownership')
        resource=frame_resources[-1]
        self.entries[key]=(resource,value,size)
        frame_resources.pop()
        self.resident+=size;self.uploaded+=size
        return value

    def clear(self, primary=None):
        resources=[resource for resource,_,_ in self.entries.values()]
        self.entries.clear();self.resident=0;self.pressure=0
        if self.admission is not None:self.admission.clear()
        destroy_resources(resources,None,primary=primary)

    def report(self):
        return dict(cacheBudgetBytes=self.budget,residentLogicalBytes=self.resident,
                    cpuSnapshotPayloadBytes=self.resident,entries=len(self.entries),
                    hits=self.hits,misses=self.misses,bypasses=self.bypasses,
                    uploadedLogicalBytes=self.uploaded,avoidedLogicalUploadBytes=self.saved,
                    resets=self.resets,evictions=self.evictions,smartAdmission=self.admission is not None,
                    deferredVertexRequests=0 if self.admission is None else self.admission.deferred,
                    physicalVRAMMeasured=False)
