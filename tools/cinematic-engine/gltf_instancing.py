"""Bounded EXT_mesh_gpu_instancing transform subset for the existing PBR path.

Each rigid mesh instance is expanded to an existing surface draw; no native
hardware instanced draw or custom instance attributes are claimed.
"""
import numpy as np
from gltf_graph import index
from gltf_motion import trs

EXTENSION='EXT_mesh_gpu_instancing'
MAX_DOCUMENT_INSTANCES=2048
MAX_DRAWS=128

def read_instances(model):
    result={};total=0
    for n,node in enumerate(model.nodes):
        extensions=node.get('extensions',{})
        if EXTENSION not in extensions:continue
        spec=extensions[EXTENSION]
        if 'mesh' not in node or 'skin' in node:
            raise ValueError('instancing requires an unskinned mesh node')
        if not isinstance(spec,dict) or set(spec)!={'attributes'}:
            raise ValueError('unsupported instancing extension fields')
        attrs=spec['attributes']
        if not isinstance(attrs,dict) or not attrs or set(attrs)-{'TRANSLATION','ROTATION','SCALE'}:
            raise ValueError('only instance TRS attributes supported')
        values={};count=None;accessors=model.doc.get('accessors',[])
        for semantic,idx in attrs.items():
            ac=accessors[index(idx,len(accessors),'instance accessor')]
            rotation=semantic=='ROTATION';size=4 if rotation else 3
            component=ac.get('componentType');normalized=ac.get('normalized',False)
            valid=(component==5126 and normalized is False) or (rotation and component in (5120,5122) and normalized is True)
            if ac.get('type')!=f'VEC{size}' or not valid:
                raise ValueError('invalid instance accessor semantics')
            nvalues=ac.get('count')
            if type(nvalues) is not int or not 1<=nvalues<=MAX_DRAWS or (count is not None and count!=nvalues):
                raise ValueError('invalid instance count')
            count=nvalues;value=model.accessor(idx).astype(float)
            if value.shape!=(count,size) or not np.isfinite(value).all():
                raise ValueError('invalid instance transform')
            if semantic=='ROTATION' and np.any(np.linalg.norm(value,axis=1)<1e-8):
                raise ValueError('zero instance quaternion')
            if semantic=='SCALE' and (np.any(np.abs(value)<1e-6) or np.any(np.abs(value)>1e4)):
                raise ValueError('singular or oversized instance scale')
            if semantic=='TRANSLATION' and np.any(np.abs(value)>1e6):
                raise ValueError('oversized instance translation')
            values[semantic]=value
        total+=count
        if total>MAX_DOCUMENT_INSTANCES:raise ValueError('document instance budget')
        t=values.get('TRANSLATION',np.zeros((count,3)))
        r=values.get('ROTATION',np.tile([0.,0.,0.,1.],(count,1)))
        s=values.get('SCALE',np.ones((count,3)))
        result[n]=tuple(trs(a,b,c) for a,b,c in zip(t,r,s))
    return result

def admit_draws(model,nodes,instances):
    draws=vertices=triangles=0
    accessors=model.doc.get('accessors',[])
    for n in nodes:
        node=model.nodes[index(n,len(model.nodes),'mesh node')]
        if 'mesh' not in node:raise ValueError('selected node has no mesh')
        multiplier=len(instances[n]) if n in instances else 1
        primitives=model.doc['meshes'][node['mesh']]['primitives']
        if not primitives:raise ValueError('empty instance mesh')
        for p in primitives:
            draws+=multiplier
            count=accessors[index(p['attributes']['POSITION'],len(accessors),'position')].get('count')
            if type(count) is not int or count<3:raise ValueError('invalid position count')
            vertices+=count*multiplier
            if 'indices' in p:
                count=accessors[index(p['indices'],len(accessors),'indices')].get('count')
            mode=p.get('mode',4)
            if type(count) is not int or count<3 or mode not in (4,5,6) or (mode==4 and count%3):
                raise ValueError('invalid instance topology')
            triangles+=(count//3 if mode==4 else count-2)*multiplier
            if draws>MAX_DRAWS or vertices>600000 or triangles>200000:
                raise ValueError('expanded instance geometry budget exceeded')
