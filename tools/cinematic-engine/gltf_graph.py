"""Bounded glTF node graph and animation-channel admission.

Keep matrix evaluation iterative; malicious or simply deep hierarchies must
not consume the Python call stack. No external resource access.
"""
import re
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

POINTER_EXTENSION='KHR_animation_pointer'
# Deliberately limited to whole-property pointers that the shared PBR and
# node evaluators can actually consume. No arbitrary JSON mutation.
MATERIAL_POINTERS={
    'pbrMetallicRoughness/baseColorFactor':('base_color','VEC4'),
    'pbrMetallicRoughness/metallicFactor':('metallic','SCALAR'),
    'pbrMetallicRoughness/roughnessFactor':('roughness','SCALAR'),
    'emissiveFactor':('emissive','VEC3'),
    'alphaCutoff':('alpha_cutoff','SCALAR'),
    'normalTexture/scale':('normal_scale','SCALAR'),
    'occlusionTexture/strength':('occlusion_strength','SCALAR'),
    'extensions/KHR_materials_ior/ior':('ior','SCALAR'),
    'extensions/KHR_materials_specular/specularFactor':('specular_factor','SCALAR'),
    'extensions/KHR_materials_specular/specularColorFactor':('specular_color','VEC3'),
    'extensions/KHR_materials_clearcoat/clearcoatFactor':('clearcoat_factor','SCALAR'),
    'extensions/KHR_materials_clearcoat/clearcoatRoughnessFactor':('clearcoat_roughness','SCALAR'),
    'extensions/KHR_materials_clearcoat/clearcoatNormalTexture/scale':('clearcoat_normal_scale','SCALAR'),
    'extensions/KHR_materials_emissive_strength/emissiveStrength':('emissive_strength','SCALAR'),
}

# Each glTF textureInfo maps to one or more already supported PBR slots.
# Base color and its alpha channel must always share the transform.
_TEXTURE_POINTER_SLOTS={
    'pbrMetallicRoughness/baseColorTexture':('base_texture','alpha_texture'),
    'pbrMetallicRoughness/metallicRoughnessTexture':('mr_texture',),
    'normalTexture':('normal_texture',),
    'occlusionTexture':('occlusion_texture',),
    'emissiveTexture':('emissive_texture',),
    'extensions/KHR_materials_specular/specularTexture':('specular_texture',),
    'extensions/KHR_materials_specular/specularColorTexture':('specular_color_texture',),
    'extensions/KHR_materials_clearcoat/clearcoatTexture':('clearcoat_texture',),
    'extensions/KHR_materials_clearcoat/clearcoatRoughnessTexture':('clearcoat_roughness_texture',),
    'extensions/KHR_materials_clearcoat/clearcoatNormalTexture':('clearcoat_normal_texture',),
}
for _path,_slots in _TEXTURE_POINTER_SLOTS.items():
    for _prop,_kind in (('offset','VEC2'),('scale','VEC2'),('rotation','SCALAR')):
        MATERIAL_POINTERS[_path+'/extensions/KHR_texture_transform/'+_prop]=(
            'uv:'+','.join(_slots)+':'+_prop,_kind)

def animation_target(doc,target,nodes):
    if not isinstance(target,dict):raise ValueError('invalid animation target')
    extensions=target.get('extensions',{})
    if not isinstance(extensions,dict):raise ValueError('invalid target extensions')
    if target.get('path')!='pointer':
        if POINTER_EXTENSION in extensions:raise ValueError('pointer extension requires pointer path')
        return 'node',index(target.get('node'),len(nodes),'animation node'),target.get('path'),False
    if 'node' in target or set(extensions)!={POINTER_EXTENSION} or POINTER_EXTENSION not in doc.get('extensionsUsed',[]):
        raise ValueError('invalid animation pointer target')
    spec=extensions[POINTER_EXTENSION]
    if not isinstance(spec,dict) or set(spec)-{'pointer','extras','extensions'} or spec.get('extensions'):
        raise ValueError('invalid animation pointer fields')
    pointer=spec.get('pointer')
    if not isinstance(pointer,str) or len(pointer)>160:raise ValueError('invalid animation pointer')
    m=re.fullmatch(r'/nodes/(0|[1-9][0-9]{0,5})/(translation|rotation|scale|weights)',pointer)
    if m:
        return 'node',index(int(m[1]),len(nodes),'animation node'),m[2],True
    m=re.fullmatch(r'/materials/(0|[1-9][0-9]{0,5})/(.+)',pointer)
    if m and m[2] in MATERIAL_POINTERS:
        mats=doc.get('materials',[])
        n=index(int(m[1]),len(mats),'animation material')
        # A default leaf may be animated, but every enclosing object must
        # exist. Walk only the explicit allowlist, never arbitrary pointers.
        parent=mats[n]
        for segment in m[2].split('/')[:-1]:
            if not isinstance(parent,dict) or not isinstance(parent.get(segment),dict):
                raise ValueError('animation pointer enclosing object is undefined')
            parent=parent[segment]
        if not isinstance(parent,dict):
            raise ValueError('invalid animation material')
        if MATERIAL_POINTERS[m[2]][0].startswith('uv:') and 'KHR_texture_transform' not in doc.get('extensionsUsed',[]):
            raise ValueError('animated texture transform extension not declared')
        return 'material',n,m[2],True
    raise ValueError('animation pointer outside supported node/material subset')

def _animation_records(doc,animation,nodes):
    animations=doc.get('animations',[])
    a=animations[index(animation,len(animations),'animation')]
    channels=a.get('channels',[]);samplers=a.get('samplers',[])
    if not isinstance(channels,list) or not isinstance(samplers,list) or len(channels)>MAX_CHANNELS or len(samplers)>MAX_CHANNELS:
        raise ValueError('animation channel budget')
    seen=set()
    for c in channels:
        domain,n,kind,pointer=animation_target(doc,c['target'],nodes)
        if domain=='node':
            if kind not in ('translation','rotation','scale','weights'):
                raise ValueError('unsupported animation channel')
            if kind!='weights' and 'matrix' in nodes[n]:
                raise ValueError('TRS channel on matrix node')
        key=(domain,n,kind)
        if key in seen:raise ValueError('duplicate animation channel')
        seen.add(key)
        s=samplers[index(c.get('sampler'),len(samplers),'animation sampler')]
        method=s.get('interpolation','LINEAR')
        if method not in ('LINEAR','STEP','CUBICSPLINE'):
            raise ValueError('unsupported interpolation')
        acc=doc.get('accessors',[])
        inp=acc[index(s.get('input'),len(acc),'animation input')]
        out=acc[index(s.get('output'),len(acc),'animation output')]
        expected=({'translation':'VEC3','rotation':'VEC4','scale':'VEC3','weights':'SCALAR'}[kind]
                  if domain=='node' else MATERIAL_POINTERS[kind][1])
        # Pointer targets admitted here have floating-point object-model types.
        # Their output accessors may use signed/unsigned byte or short values;
        # the accessor decoder converts normalized integers before interpolation.
        # Keep core non-pointer channel admission unchanged.
        component=out.get('componentType');normalized=out.get('normalized',False)
        output_ok=(type(normalized) is bool and
                   ((component==5126 and not normalized) or
                    (pointer and component in (5120,5121,5122,5123))))
        if (inp.get('type')!='SCALAR' or inp.get('componentType')!=5126 or inp.get('normalized',False)
            or out.get('type')!=expected or not output_ok):
            raise ValueError('invalid animation accessor semantics')
        yield domain,n,kind,s,method

def animation_channels(doc,animation,nodes):
    for domain,n,kind,s,method in _animation_records(doc,animation,nodes):
        if domain=='node':yield n,kind,s,method

def material_animation_channels(doc,animation,nodes):
    for domain,n,kind,s,method in _animation_records(doc,animation,nodes):
        if domain=='material':yield n,kind,s,method

def admit_animation_pointers(doc,nodes):
    if POINTER_EXTENSION not in doc.get('extensionsUsed',[]) and POINTER_EXTENSION not in doc.get('extensionsRequired',[]):
        return
    animations=doc.get('animations',[])
    if not isinstance(animations,list) or len(animations)>1024:
        raise ValueError('animation budget exceeded')
    total=0
    for i,a in enumerate(animations):
        total+=len(a.get('channels',[]))
        if total>MAX_CHANNELS:raise ValueError('document animation channel budget exceeded')
        for _ in _animation_records(doc,i,nodes):pass

def scene_mesh_nodes(doc,nodes,parents,*,root=None,scene=None):
    """Select one subtree or one explicit glTF scene, with no duplicate draws."""
    if (root is None)==(scene is None):
        raise ValueError('select exactly one root or scene')
    if root is not None:
        roots=[index(root,len(nodes),'root')]
    else:
        scenes=doc.get('scenes',[])
        roots=scenes[index(scene,len(scenes),'scene')].get('nodes',[])
        if not isinstance(roots,list) or not roots:
            raise ValueError('empty scene root list')
        for r in roots:
            index(r,len(nodes),'scene root')
            if r in parents:raise ValueError('scene root is a child')
    todo=list(reversed(roots));seen=set();selected=[];primitive_count=0;triangle_count=0;vertex_count=0
    meshes=doc.get('meshes',[]);acc=doc.get('accessors',[])
    while todo:
        n=index(todo.pop(),len(nodes),'scene node')
        if n in seen:raise ValueError('duplicate scene node')
        seen.add(n)
        node=nodes[n]
        if 'mesh' in node:
            mesh=meshes[index(node['mesh'],len(meshes),'mesh')]
            primitives=mesh.get('primitives',[])
            if not isinstance(primitives,list) or not primitives:raise ValueError('empty mesh')
            primitive_count+=len(primitives)
            if primitive_count>128:raise ValueError('scene primitive budget exceeded')
            for p in primitives:
                ac=acc[index(p['attributes']['POSITION'],len(acc),'position')]
                count=ac.get('count')
                if type(count) is not int or count<3:raise ValueError('invalid position count')
                vertex_count+=count
                if 'indices' in p:
                    count=acc[index(p['indices'],len(acc),'index accessor')].get('count')
                    if type(count) is not int or count<3:raise ValueError('invalid index count')
                mode=p.get('mode',4)
                if type(mode) is not int or mode not in (4,5,6):raise ValueError('unsupported scene topology')
                if mode==4 and count%3:raise ValueError('incomplete triangle')
                triangle_count+=count//3 if mode==4 else count-2
                if vertex_count>600000 or triangle_count>200000:
                    raise ValueError('scene geometry budget exceeded')
            selected.append(n)
        todo.extend(reversed(node.get('children',[])))
    if not selected:raise ValueError('scene contains no mesh')
    return tuple(selected)
