"""Offline glTF 2.0 animation subset: GLB, linear/step TRS channels and linear skinning.
Supports cubic Hermite TRS and dense/sparse accessors. Rejects external resources. No network.
"""
import numpy as np
from gltf_topology import triangle_faces
from gltf_skinning import blend_skin
from gltf_container import parse_glb
from gltf_graph import admit_nodes,evaluate_world,animation_channels,index,scene_mesh_nodes
from gltf_quantization import attribute

TYPES={5120:'i1',5121:'u1',5122:'<i2',5123:'<u2',5125:'<u4',5126:'<f4'}
SIZES={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}

def quaternion(q):
    q=np.asarray(q,dtype=float);n=np.linalg.norm(q)
    if q.shape!=(4,) or not np.isfinite(q).all() or not np.isfinite(n) or n<1e-12:raise ValueError('invalid quaternion')
    return q/n

def slerp(a,b,u):
    a,b=quaternion(a),quaternion(b);d=float(a@b)
    if d<0:b=-b;d=-d
    if d>.9995:return quaternion((1-u)*a+u*b)
    th=np.arccos(np.clip(d,-1,1));return (np.sin((1-u)*th)*a+np.sin(u*th)*b)/np.sin(th)

def trs(t,r,s):
    x,y,z,w=quaternion(r);m=np.eye(4);m[:3,:3]=np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])*np.asarray(s)[None,:];m[:3,3]=t;return m

class GLBMotion:
    def __init__(self,path):
        self.doc,self.bin=parse_glb(path)
        self.nodes,self.parents=admit_nodes(self.doc)
        self.animations=self.doc.get('animations',[])
    def _view_array(self,view,offset,n,k,dt,packed=False):
        views=self.doc.get('bufferViews',[]);v=views[index(view,len(views),'buffer view')]
        base=v.get('byteOffset',0);length=v['byteLength'];size=k*dt.itemsize
        stride=v.get('byteStride',size)
        if (type(base) is not int or type(length) is not int or type(offset) is not int or type(stride) is not int
            or min(base,length,offset)<0 or v.get('buffer',0)!=0 or base+length>len(self.bin)
            or stride<size or stride%dt.itemsize or (base+offset)%dt.itemsize or (packed and 'byteStride' in v)):
            raise ValueError('invalid buffer view')
        end=offset+(n-1)*stride+size if n else offset
        if end>length:raise ValueError('accessor bounds')
        return np.ndarray((n,k),dtype=dt,buffer=self.bin,offset=base+offset,strides=(stride,dt.itemsize)).copy()
    def accessor(self,index):
        accessors=self.doc.get('accessors',[])
        from gltf_graph import index as checked_index
        a=accessors[checked_index(index,len(accessors),'accessor')]
        if a.get('componentType') not in TYPES or a.get('type') not in SIZES or type(a.get('normalized',False)) is not bool:raise ValueError('invalid accessor format')
        if a.get('normalized',False) and a['componentType'] not in (5120,5121,5122,5123):raise ValueError('unsupported normalized accessor type')
        dt=np.dtype(TYPES[a['componentType']]);k=SIZES[a['type']];n=a['count']
        if type(n) is not int or n<1 or n*k*max(dt.itemsize,8 if a.get('normalized') else 1)>128*1024**2:
            raise ValueError('accessor exceeds size budget')
        if a['type']=='MAT4' and dt.itemsize!=4:raise ValueError('unsupported matrix component alignment')
        if 'bufferView' in a:q=self._view_array(a['bufferView'],a.get('byteOffset',0),n,k,dt)
        else:
            if a.get('byteOffset',0)!=0:raise ValueError('implicit accessor offset')
            q=np.zeros((n,k),dtype=dt)
        if 'sparse' in a:
            sp=a['sparse'];count=sp['count'];ids=sp['indices'];values=sp['values']
            if type(count) is not int or not 1<=count<=n or ids['componentType'] not in (5121,5123,5125):
                raise ValueError('invalid sparse count/index type')
            idx=self._view_array(ids['bufferView'],ids.get('byteOffset',0),count,1,np.dtype(TYPES[ids['componentType']]),True).ravel().astype(np.int64)
            if np.any(idx>=n) or np.any(np.diff(idx)<=0):raise ValueError('sparse indices must be strictly increasing and in bounds')
            q[idx]=self._view_array(values['bufferView'],values.get('byteOffset',0),count,k,dt,True)
        if a.get('normalized') and dt.kind in 'iu':q=np.maximum(q.astype(float)/np.iinfo(dt).max,-1)
        return q
    def pose(self,t,animation=0):
        if not np.isfinite(t):raise ValueError('invalid animation time')
        nodes=self.nodes;values=[{k:np.asarray(n.get(k,d),float) for k,d in [('translation',[0,0,0]),('rotation',[0,0,0,1]),('scale',[1,1,1])]} for n in nodes];changed=set()
        if self.animations:
            for n,kind,s,method in animation_channels(self.doc,animation,nodes):
                if kind=='weights':continue # sampled separately before skinning
                if kind not in values[n] or method not in ('LINEAR','STEP','CUBICSPLINE') or 'matrix' in nodes[n]:raise ValueError('unsupported channel')
                ts=self.accessor(s['input']).ravel();vs=self.accessor(s['output']).astype(float);
                if not len(ts) or len(vs)!=len(ts)*(3 if method=='CUBICSPLINE' else 1) or not np.isfinite(ts).all() or not np.isfinite(vs).all() or ts[0]<0 or np.any(np.diff(ts)<=0):raise ValueError('invalid keyframes')
                i=int(np.clip(np.searchsorted(ts,t,side='right')-1,0,len(ts)-1));j=min(i+1,len(ts)-1);u=0 if j==i or method=='STEP' else float(np.clip((t-ts[i])/(ts[j]-ts[i]),0,1))
                if method=='CUBICSPLINE':
                    # glTF tangents are derivatives per second, not control points.
                    dt=ts[j]-ts[i];a,b=vs[3*i+1],vs[3*j+1];m0,m1=vs[3*i+2]*dt,vs[3*j]*dt
                    q=(2*u**3-3*u*u+1)*a+(u**3-2*u*u+u)*m0+(-2*u**3+3*u*u)*b+(u**3-u*u)*m1
                    values[n][kind]=quaternion(q) if kind=='rotation' else q
                else:values[n][kind]=slerp(vs[i],vs[j],u) if kind=='rotation' else vs[i]*(1-u)+vs[j]*u
                changed.add(n)
        local=[np.asarray(n['matrix'],dtype=float).reshape(4,4).T if 'matrix' in n else trs(v['translation'],v['rotation'],v['scale']) for n,v in zip(nodes,values)]
        return evaluate_world(local,self.parents)
    def morph_weights(self,node_index,t,animation=0):
        if not np.isfinite(t):raise ValueError('invalid animation time')
        node=self.nodes[index(node_index,len(self.nodes),'node')];mesh=self.doc['meshes'][node['mesh']]
        counts={len(p.get('targets',[])) for p in mesh['primitives']}
        if len(counts)!=1:raise ValueError('inconsistent morph target count')
        n=counts.pop();w=np.asarray(node.get('weights',mesh.get('weights',[0]*n)),float)
        if w.shape!=(n,) or not np.isfinite(w).all():raise ValueError('invalid morph weights')
        if self.animations:
            for target,kind,s,method in animation_channels(self.doc,animation,self.nodes):
                if target!=node_index or kind!='weights':continue
                ts=self.accessor(s['input']).ravel();raw=self.accessor(s['output']).astype(float).ravel();mult=3 if method=='CUBICSPLINE' else 1
                if not n or method not in ('LINEAR','STEP','CUBICSPLINE') or not len(ts) or raw.size!=len(ts)*n*mult or not np.isfinite(raw).all() or not np.isfinite(ts).all() or ts[0]<0 or np.any(np.diff(ts)<=0):raise ValueError('invalid morph keyframes')
                v=raw.reshape(len(ts),mult,n);i=int(np.clip(np.searchsorted(ts,t,side='right')-1,0,len(ts)-1));j=min(i+1,len(ts)-1);dt=ts[j]-ts[i];u=0 if j==i or method=='STEP' else float(np.clip((t-ts[i])/dt,0,1))
                if method=='CUBICSPLINE':w=(2*u**3-3*u*u+1)*v[i,1]+(u**3-2*u*u+u)*dt*v[i,2]+(-2*u**3+3*u*u)*v[j,1]+(u**3-u*u)*dt*v[j,0]
                else:w=(1-u)*v[i,0]+u*v[j,0]
        return w
    def morphed_attribute(self,node_index,t,primitive_index,animation,semantic):
        node=self.nodes[index(node_index,len(self.nodes),'node')];primitives=self.doc['meshes'][node['mesh']]['primitives'];p=primitives[index(primitive_index,len(primitives),'primitive')];a=p['attributes'];attribute(self.doc,a[semantic],semantic);value=self.accessor(a[semantic]).astype(float)
        if p.get('targets'):
            w=self.morph_weights(node_index,t,animation)
            for weight,target in zip(w,p['targets']):
                if semantic in target:
                    attribute(self.doc,target[semantic],semantic,morph=True)
                    delta=self.accessor(target[semantic]).astype(float)
                    if delta.shape!=value.shape or not np.isfinite(delta).all():raise ValueError('invalid morph delta')
                    value+=weight*delta
        return value
    def skin_blend(self,node_index,attributes,world,vertex_count):
        node=self.nodes[node_index]
        skin_index=node['skin']
        skins=self.doc.get('skins',[])
        if type(skin_index) is not int or not 0<=skin_index<len(skins):raise ValueError('invalid skin index')
        skin=skins[skin_index];joints=skin['joints']
        if not isinstance(joints,list) or not joints or len(joints)>65536 or any(type(j) is not int or not 0<=j<len(world) for j in joints) or len(set(joints))!=len(joints):raise ValueError('invalid skin joints')
        if 'inverseBindMatrices' in skin:
            ix=skin['inverseBindMatrices'];ac=self.doc['accessors'][ix]
            if ac['type']!='MAT4' or ac['componentType']!=5126 or ac.get('normalized',False) or ac['count']!=len(joints):raise ValueError('invalid inverse bind matrices')
            ib=self.accessor(ix).reshape(-1,4,4).transpose(0,2,1)
        else:ib=np.repeat(np.eye(4)[None],len(joints),axis=0)
        if any(k.startswith(('JOINTS_','WEIGHTS_')) and k not in ('JOINTS_0','WEIGHTS_0','JOINTS_1','WEIGHTS_1') for k in attributes):raise ValueError('more than eight joint weights unsupported')
        js=[];ws=[]
        for i in range(2):
            jk,wk=f'JOINTS_{i}',f'WEIGHTS_{i}'
            if jk not in attributes and wk not in attributes and i==1:continue
            if jk not in attributes or wk not in attributes:raise ValueError('unpaired skin attributes')
            ji,wi=attributes[jk],attributes[wk];ja,wa=self.doc['accessors'][ji],self.doc['accessors'][wi]
            if ja['type']!='VEC4' or ja['componentType'] not in (5121,5123) or ja.get('normalized',False) or ja['count']!=vertex_count:raise ValueError('invalid JOINTS accessor')
            if wa['type']!='VEC4' or wa['componentType'] not in (5121,5123,5126) or (wa['componentType']!=5126 and wa.get('normalized') is not True) or wa['count']!=vertex_count:raise ValueError('invalid WEIGHTS accessor')
            js.append(self.accessor(ji));ws.append(self.accessor(wi))
        return blend_skin(world[joints]@ib,js,ws)

    def mesh_nodes(self,*,root=None,scene=None):
        return scene_mesh_nodes(self.doc,self.nodes,self.parents,root=root,scene=scene)

    def primitive(self,node_index,t,primitive_index=0,animation=0,*,_world=None,_instance_admitted=False):
        node=self.nodes[index(node_index,len(self.nodes),'node')]
        if 'EXT_mesh_gpu_instancing' in node.get('extensions',{}) and not _instance_admitted:
            raise ValueError('instanced mesh requires shared PBR surface expansion')
        primitives=self.doc['meshes'][node['mesh']]['primitives'];p=primitives[index(primitive_index,len(primitives),'primitive')];a=p['attributes'];pos=self.morphed_attribute(node_index,t,primitive_index,animation,'POSITION');world=self.pose(t,animation) if _world is None else _world;hom=np.column_stack([pos,np.ones(len(pos))]);
        if pos.ndim!=2 or pos.shape[1]!=3 or not np.isfinite(pos).all():raise ValueError('invalid positions')
        if 'indices' in p:
            ix=p['indices']
            if type(ix) is not int or not 0<=ix<len(self.doc['accessors']):raise ValueError('invalid index accessor')
            ac=self.doc['accessors'][ix]
            if ac['type']!='SCALAR' or ac['componentType'] not in (5121,5123,5125) or ac.get('normalized',False):raise ValueError('invalid index accessor')
            idx=self.accessor(ix).ravel()
            if np.any(idx==np.iinfo(idx.dtype).max):raise ValueError('reserved primitive restart index')
        else:idx=np.arange(len(pos))
        faces=triangle_faces(idx,len(pos),p.get('mode',4))
        if 'skin' in node:
            blend=self.skin_blend(node_index,a,world,len(pos))
            result=np.einsum('nij,nj->ni',blend,hom)
        else:
            result=hom@world[node_index].T
            # A mirrored rigid node reverses the winding of the imported surface.
            if np.linalg.det(world[node_index,:3,:3])<0:faces=faces[:,[0,2,1]]
        return result[:,:3],faces
