"""Bounded glTF node graph and animation-channel admission.

Keep matrix evaluation iterative; malicious or simply deep hierarchies must
not consume the Python call stack. No external resource access.
"""
import numpy as np

MAX_NODES=65536
MAX_CHANNELS=65536

def index(value,count,label):
    if type(value) is not int or not 0<=value<count:
        raise ValueError('invalid '+label+' index')
    return value

def numeric(value,size,label):
    q=np.asarray(value,dtype=float)
    if q.shape!=(size,) or not np.isfinite(q).all():
        raise ValueError('invalid '+label)
    return q

def graph_order(nodes,parents):
    n=len(nodes)
    if n>MAX_NODES:raise ValueError('node budget exceeded')
    children=[[] for _ in nodes]
    for child,parent in parents.items():
        index(child,n,'child');index(parent,n,'parent')
        children[parent].append(child)
    order=[i for i in range(n) if i not in parents]
    cursor=0
    while cursor<len(order):
        order.extend(children[order[cursor]])
        cursor+=1
    if len(order)!=n:raise ValueError('cyclic hierarchy')
    return order

def admit_nodes(doc):
    nodes=doc.get('nodes',[])
    if not isinstance(nodes,list) or len(nodes)>MAX_NODES:
        raise ValueError('invalid or oversized node graph')
    parents={}
    for i,node in enumerate(nodes):
        if not isinstance(node,dict):raise ValueError('invalid node')
        if 'matrix' in node:
            if any(k in node for k in ('translation','rotation','scale')):
                raise ValueError('matrix and TRS are mutually exclusive')
            q=numeric(node['matrix'],16,'node matrix').reshape(4,4).T
            if not np.allclose(q[3],[0,0,0,1],rtol=0,atol=1e-8):
                raise ValueError('non-affine node matrix')
        else:
            for k,size in (('translation',3),('rotation',4),('scale',3)):
                if k in node:
                    q=numeric(node[k],size,k)
                    if k=='rotation' and np.linalg.norm(q)<1e-12:
                        raise ValueError('zero quaternion')
        for key,collection in (('mesh','meshes'),('skin','skins')):
            if key in node:index(node[key],len(doc.get(collection,[])),key)
        children=node.get('children',[])
        if not isinstance(children,list) or len(children)>len(nodes):
            raise ValueError('invalid node children')
        for child in children:
            index(child,len(nodes),'child')
            if child in parents:raise ValueError('multiple parents or repeated child')
            parents[child]=i
    graph_order(nodes,parents)
    return nodes,parents

def evaluate_world(local,parents):
    q=np.asarray(local,dtype=float)
    if not len(local):return np.empty((0,4,4),dtype=float)
    if q.shape!=(len(local),4,4) or not np.isfinite(q).all():
        raise ValueError('invalid local transforms')
    world=np.empty_like(q)
    for i in graph_order(local,parents):
        world[i]=world[parents[i]]@q[i] if i in parents else q[i]
    if not np.isfinite(world).all():raise ValueError('nonfinite world transforms')
    return world

def animation_channels(doc,animation,nodes):
    animations=doc.get('animations',[])
    a=animations[index(animation,len(animations),'animation')]
    channels=a.get('channels',[]);samplers=a.get('samplers',[])
    if not isinstance(channels,list) or not isinstance(samplers,list) or len(channels)>MAX_CHANNELS or len(samplers)>MAX_CHANNELS:
        raise ValueError('animation channel budget')
    seen=set()
    for c in channels:
        target=c['target'];n=index(target.get('node'),len(nodes),'animation node')
        kind=target.get('path')
        if kind not in ('translation','rotation','scale','weights') or (n,kind) in seen:
            raise ValueError('unsupported or duplicate animation channel')
        if kind!='weights' and 'matrix' in nodes[n]:
            raise ValueError('TRS channel on matrix node')
        seen.add((n,kind))
        s=samplers[index(c.get('sampler'),len(samplers),'animation sampler')]
        method=s.get('interpolation','LINEAR')
        if method not in ('LINEAR','STEP','CUBICSPLINE'):
            raise ValueError('unsupported interpolation')
        acc=doc.get('accessors',[])
        inp=acc[index(s.get('input'),len(acc),'animation input')]
        out=acc[index(s.get('output'),len(acc),'animation output')]
        expected={'translation':'VEC3','rotation':'VEC4','scale':'VEC3','weights':'SCALAR'}[kind]
        if (inp.get('type')!='SCALAR' or inp.get('componentType')!=5126 or inp.get('normalized',False)
            or out.get('type')!=expected or out.get('componentType')!=5126 or out.get('normalized',False)):
            raise ValueError('invalid animation accessor semantics')
        yield n,kind,s,method
