"""R129: bounded two-frame admission and session-local pipeline objects."""
from collections import OrderedDict
import hashlib

class VertexAdmission:
    def __init__(self, limit=512):
        if type(limit) is not int or not 1<=limit<=512:raise ValueError('invalid history limit')
        self.limit=limit
        self.history=OrderedDict()
        self.frame=0
        self.deferred=0

    def begin(self):
        self.frame+=1

    def admit(self, descriptor, arrays):
        # Only dynamic vertex payloads require a second observation.
        if not (isinstance(descriptor,tuple) and descriptor[:2]==('buffer','vertex')):
            return True
        key=(descriptor,tuple((q.dtype.str,q.shape,hashlib.sha256(memoryview(q) if q.flags.c_contiguous else q.tobytes(order='C')).digest()) for q in arrays))
        first=self.history.get(key,self.frame)
        self.history[key]=first
        self.history.move_to_end(key)
        if len(self.history)>self.limit:self.history.popitem(last=False)
        if first==self.frame:
            self.deferred+=1
            return False
        return True

    def clear(self):
        self.history.clear()

class PipelineObjects:
    """Only immutable layouts, shaders and pipelines; never bindings or targets."""
    def __init__(self, limit=24):
        if type(limit) is not int or not 1<=limit<=24:raise ValueError('invalid pipeline object limit')
        self.limit=limit
        self.objects={}
        self.hits=self.creates=self.bypasses=0

    def get(self,key,factory):
        if key in self.objects:
            self.hits+=1
            return self.objects[key]
        obj=factory()
        self.creates+=1
        if len(self.objects)<self.limit:self.objects[key]=obj
        else:self.bypasses+=1
        return obj

    def clear(self):
        self.objects.clear()

    def report(self):
        return dict(entries=len(self.objects),limit=self.limit,hits=self.hits,
                    creates=self.creates,bypasses=self.bypasses,physicalVRAMMeasured=False)
