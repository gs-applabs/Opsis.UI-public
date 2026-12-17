"""Embedded opaque glTF 2.0 materials and skinned normals. Unsupported semantics fail closed."""
import numpy as np
from dataclasses import replace
SUPPORTED_EXTENSIONS={'KHR_materials_unlit','KHR_materials_emissive_strength','KHR_texture_transform','KHR_materials_ior','KHR_materials_specular','KHR_materials_clearcoat'}
SUPPORTED_EXTENSIONS.update({'EXT_texture_webp','KHR_materials_variants','KHR_mesh_quantization','EXT_mesh_gpu_instancing','KHR_animation_pointer'})
from gltf_quantization import attribute
from gltf_topology import MaterialVariants
from gltf_webp import embedded_texture_source, MAX_BYTES
from gltf_image import decode_texture
from gltf_motion import GLBMotion
from gltf_graph import admit_animation_pointers,material_animation_channels,MATERIAL_POINTERS
from pbr_scene import Material,unit,WRAPS,MAX_UV_SETS

class GLBPBR(GLBMotion):
    def __init__(self,path,material_variant=None):
        super().__init__(path)
        if set(self.doc.get('extensionsRequired',[]))-SUPPORTED_EXTENSIONS:raise ValueError('required glTF extensions unsupported')
        admit_animation_pointers(self.doc,self.nodes)
        self._materials={};self._images={}
        self._animated_frame=None;self._animated_values={}
        self._variants=MaterialVariants(self.doc,material_variant)
        from gltf_instancing import read_instances
        self._instances=read_instances(self)
    def sampler(self,info):
        textures=self.doc.get('textures',[]);ix=info.get('index')
        if type(ix) is not int or not 0<=ix<len(textures):raise ValueError('invalid texture index')
        t=textures[ix];samplers=self.doc.get('samplers',[])
        if 'sampler' in t and (type(t['sampler']) is not int or not 0<=t['sampler']<len(samplers)):raise ValueError('invalid sampler index')
        s=samplers[t['sampler']] if 'sampler' in t else {}
        wrap=(s.get('wrapS',10497),s.get('wrapT',10497));mag=s.get('magFilter',9729);mini=s.get('minFilter',9729)
        if any(x not in WRAPS for x in wrap) or mag not in (9728,9729) or mini not in (9728,9729,9984,9985,9986,9987):raise ValueError('invalid glTF sampler')
        return (*wrap,mag,mini)
    def uv_set(self,info):
        i=info.get('extensions',{}).get('KHR_texture_transform',{}).get('texCoord',info.get('texCoord',0))
        if type(i) is not int or not 0<=i<MAX_UV_SETS:raise ValueError('unsupported TEXCOORD index (0..7 supported)')
        return i
    def transform(self,info):
        ext=info.get('extensions',{})
        if set(ext)-{'KHR_texture_transform'}:raise ValueError('unsupported texture extension')
        tr=ext.get('KHR_texture_transform',{})
        self.uv_set(info)
        if set(tr)-{'texCoord','offset','rotation','scale'}:raise ValueError('unsupported texture transform field')
        return {k:v for k,v in tr.items() if k!='texCoord'}
    def texture(self,info,alpha=False):
        self.transform(info)
        t=self.doc['textures'][info['index']];i,webp=embedded_texture_source(self.doc,t);self.sampler(info)
        if i not in self._images:
            im=self.doc['images'][i]
            if 'bufferView' not in im or 'uri' in im:raise ValueError('only embedded images supported')
            views=self.doc.get('bufferViews',[]);ix=im['bufferView']
            if type(ix) is not int or not 0<=ix<len(views):raise ValueError('invalid image buffer view')
            v=views[ix];off=v.get('byteOffset',0);length=v.get('byteLength')
            if type(off) is not int or type(length) is not int or off<0 or not 0<length<=MAX_BYTES or off+length>len(self.bin) or v.get('buffer',0)!=0 or 'byteStride' in v:raise ValueError('image bounds or buffer layout')
            self._images[i]=decode_texture(self.bin[off:off+length],im.get('mimeType'),webp,sum(q.nbytes for q in self._images.values()))
        return self._images[i][:,:,3:4] if alpha else self._images[i][:,:,:3]
    def material(self,index):
        if index not in self._materials:
            m={} if index is None else self.doc['materials'][index];p=m.get('pbrMetallicRoughness',{})
            ext=m.get('extensions',{})
            if set(ext)-{'KHR_materials_unlit','KHR_materials_emissive_strength','KHR_materials_ior','KHR_materials_specular','KHR_materials_clearcoat'}:raise ValueError('unsupported material extension')
            ie=ext.get('KHR_materials_ior',{})
            if not isinstance(ie,dict) or set(ie)-{'ior','extras','extensions'} or ie.get('extensions'):raise ValueError('unsupported IOR extension fields')
            if 'KHR_materials_ior' in ext and 'KHR_materials_unlit' in ext:raise ValueError('IOR incompatible with unlit')
            ior=ie.get('ior',1.5)
            se=ext.get('KHR_materials_specular',{})
            if not isinstance(se,dict) or set(se)-{'specularFactor','specularColorFactor','specularTexture','specularColorTexture','extras','extensions'} or se.get('extensions'):raise ValueError('unsupported specular extension fields')
            for k in ('specularTexture','specularColorTexture'):
                if k in se:
                    info=se[k]
                    if not isinstance(info,dict) or type(info.get('index')) is not int or not 0<=info['index']<len(self.doc.get('textures',[])):raise ValueError('invalid specular texture index')
            if 'KHR_materials_specular' in ext and 'KHR_materials_unlit' in ext:raise ValueError('specular incompatible with unlit')
            sf=se.get('specularFactor',1.);sc=se.get('specularColorFactor',[1.,1.,1.])
            strength=float(ext.get('KHR_materials_emissive_strength',{}).get('emissiveStrength',1))
            if not np.isfinite(strength) or strength<0:raise ValueError('invalid emissive strength')
            col=p.get('baseColorFactor',[1,1,1,1]);rough=float(p.get('roughnessFactor',1))
            double_sided=m.get('doubleSided',False)
            if type(double_sided) is not bool:raise ValueError('invalid glTF doubleSided')
            if len(col)!=4 or not 0<=rough<=1:raise ValueError('invalid color or roughness')
            base=p.get('baseColorTexture');mr=p.get('metallicRoughnessTexture');normal=m.get('normalTexture');ao=m.get('occlusionTexture');em=m.get('emissiveTexture')
            st=se.get('specularTexture');sct=se.get('specularColorTexture')
            cc=ext.get('KHR_materials_clearcoat',{})
            if not isinstance(cc,dict) or set(cc)-{'clearcoatFactor','clearcoatRoughnessFactor','clearcoatTexture','clearcoatRoughnessTexture','clearcoatNormalTexture','extras','extensions'} or cc.get('extensions'):raise ValueError('unsupported clearcoat extension fields')
            if 'KHR_materials_clearcoat' in ext and 'KHR_materials_unlit' in ext:raise ValueError('clearcoat incompatible with unlit')
            for k in ('clearcoatTexture','clearcoatRoughnessTexture','clearcoatNormalTexture'):
                if k in cc:
                    info=cc[k]
                    if not isinstance(info,dict) or type(info.get('index')) is not int or not 0<=info['index']<len(self.doc.get('textures',[])):raise ValueError('invalid clearcoat texture index')
            ct=cc.get('clearcoatTexture');crt=cc.get('clearcoatRoughnessTexture');cnt=cc.get('clearcoatNormalTexture')
            samplers={name:self.sampler(info) for name,info in [('base_texture',base),('alpha_texture',base),('mr_texture',mr),('normal_texture',normal),('occlusion_texture',ao),('emissive_texture',em),('specular_texture',st),('specular_color_texture',sct),('clearcoat_texture',ct),('clearcoat_roughness_texture',crt),('clearcoat_normal_texture',cnt)] if info is not None}
            transforms={name:self.transform(info) for name,info in [('base_texture',base),('alpha_texture',base),('mr_texture',mr),('normal_texture',normal),('occlusion_texture',ao),('emissive_texture',em),('specular_texture',st),('specular_color_texture',sct),('clearcoat_texture',ct),('clearcoat_roughness_texture',crt),('clearcoat_normal_texture',cnt)] if info is not None}
            uv_sets={name:self.uv_set(info) for name,info in [('base_texture',base),('alpha_texture',base),('mr_texture',mr),('normal_texture',normal),('occlusion_texture',ao),('emissive_texture',em),('specular_texture',st),('specular_color_texture',sct),('clearcoat_texture',ct),('clearcoat_roughness_texture',crt),('clearcoat_normal_texture',cnt)] if info is not None}
            self._materials[index]=Material(double_sided=double_sided,clearcoat_factor=cc.get('clearcoatFactor',0.),clearcoat_roughness=cc.get('clearcoatRoughnessFactor',0.),clearcoat_texture=self.texture(ct) if ct is not None else None,clearcoat_roughness_texture=self.texture(crt) if crt is not None else None,clearcoat_normal_texture=self.texture(cnt) if cnt is not None else None,clearcoat_normal_scale=cnt.get('scale',1.) if cnt is not None else 1.,ior=ior,specular_factor=sf,specular_color=sc,specular_texture=self.texture(st,alpha=True) if st is not None else None,specular_color_texture=self.texture(sct) if sct is not None else None,texture_uv_sets=uv_sets,unlit='KHR_materials_unlit' in ext,texture_transforms=transforms,samplers=samplers,base_color=tuple(col[:3]),metallic=p.get('metallicFactor',1),roughness=max(.04,rough),emissive=tuple(np.asarray(m.get('emissiveFactor',[0,0,0]),float)*strength),base_texture=self.texture(base) if base else None,mr_texture=self.texture(mr) if mr else None,alpha_mode=m.get('alphaMode','OPAQUE'),opacity=col[3],alpha_cutoff=m.get('alphaCutoff',.5),alpha_texture=self.texture(base,alpha=True) if base else None,normal_texture=self.texture(normal) if normal else None,normal_scale=normal.get('scale',1) if normal else 1,occlusion_texture=self.texture(ao) if ao else None,occlusion_strength=ao.get('strength',1) if ao else 1,emissive_texture=self.texture(em) if em else None)
        return self._materials[index]
    def _sample_material_frame(self,t,animation):
        if not np.isfinite(t):raise ValueError('invalid animation time')
        key=(float(t),animation)
        if key==self._animated_frame:return self._animated_values
        result={}
        if self.animations and 'KHR_animation_pointer' in self.doc.get('extensionsUsed',[]):
            for n,path,s,method in material_animation_channels(self.doc,animation,self.nodes):
                ts=self.accessor(s['input']).ravel();vs=self.accessor(s['output']).astype(float)
                mult=3 if method=='CUBICSPLINE' else 1
                if not len(ts) or len(vs)!=len(ts)*mult or not np.isfinite(ts).all() or not np.isfinite(vs).all() or ts[0]<0 or np.any(np.diff(ts)<=0):
                    raise ValueError('invalid material keyframes')
                i=int(np.clip(np.searchsorted(ts,t,side='right')-1,0,len(ts)-1));j=min(i+1,len(ts)-1)
                dt=float(ts[j]-ts[i]);u=0. if j==i or method=='STEP' else float(np.clip((t-ts[i])/dt,0,1))
                if method=='CUBICSPLINE':
                    a,b=vs[3*i+1],vs[3*j+1];m0,m1=vs[3*i+2]*dt,vs[3*j]*dt
                    q=(2*u**3-3*u*u+1)*a+(u**3-2*u*u+u)*m0+(-2*u**3+3*u*u)*b+(u**3-u*u)*m1
                else:q=(1-u)*vs[i]+u*vs[j]
                field,_=MATERIAL_POINTERS[path]
                if not np.isfinite(q).all():
                    raise ValueError('nonfinite animated material factor')
                # Keep sampled values inside the existing renderer's numeric
                # domain. Explicit conservative bounds for shader scalars.
                if field.startswith('uv:'):
                    valid=np.all(np.abs(q)<=65504)
                elif field in ('normal_scale','clearcoat_normal_scale'):
                    valid=np.all(np.abs(q)<=64)
                elif field=='ior':
                    valid=np.all((q==0)|((q>=1)&(q<=64)))
                elif field in ('specular_color','emissive_strength'):
                    valid=np.all((q>=0)&(q<=65504))
                else:valid=np.all((q>=0)&(q<=1))
                if not valid:raise ValueError('animated material factor outside supported range')
                changes=result.setdefault(n,{})
                if field.startswith('uv:'):
                    _,slots,prop=field.split(':')
                    value=float(q[0]) if prop=='rotation' else tuple(float(x) for x in q)
                    overrides=changes.setdefault('_uv_overrides',{})
                    for slot in slots.split(','):
                        overrides.setdefault(slot,{})[prop]=value
                elif field=='base_color':
                    changes.update(base_color=tuple(float(x) for x in q[:3]),opacity=float(q[3]))
                elif field in ('emissive','specular_color'):changes[field]=tuple(float(x) for x in q)
                elif field=='roughness':changes[field]=max(.04,float(q[0]))
                else:changes[field]=float(q[0])
            # Emissive factor and strength are independent glTF properties.
            # Resolve together after sampling, irrespective of channel order.
            for n,changes in result.items():
                if 'emissive' not in changes and 'emissive_strength' not in changes:continue
                raw=self.doc['materials'][n]
                factor=np.asarray(changes.get('emissive',raw.get('emissiveFactor',[0,0,0])),float)
                strength=changes.pop('emissive_strength',None)
                if strength is None:
                    strength=float(raw.get('extensions',{}).get('KHR_materials_emissive_strength',{}).get('emissiveStrength',1))
                if factor.shape!=(3,) or not np.isfinite(factor).all() or np.any((factor<0)|(factor>1)) or not np.isfinite(strength) or strength<0:
                    raise ValueError('invalid animated emissive inputs')
                combined=factor*strength
                if not np.isfinite(combined).all() or np.any(combined>65504):
                    raise ValueError('animated emissive exceeds renderer range')
                changes['emissive']=tuple(float(x) for x in combined)
        self._animated_frame=key;self._animated_values=result
        return result

    def animated_material(self,index,t,animation):
        mat=self.material(index)
        changes=self._sample_material_frame(t,animation).get(index)
        # Shared static material and texture caches are never mutated by a frame.
        if not changes:return mat
        changes=dict(changes)
        overrides=changes.pop('_uv_overrides',None)
        if overrides:
            transforms={slot:dict(spec) for slot,spec in mat.texture_transforms.items()}
            for slot,props in overrides.items():
                if getattr(mat,slot) is None:
                    raise ValueError('animated transform has no admitted texture')
                transforms.setdefault(slot,{}).update(props)
            changes['texture_transforms']=transforms
        return replace(mat,**changes)

    def surface(self,node_index,t,primitive_index=0,animation=0,*,_world=None,_instance=None):
        world=self.pose(t,animation) if _world is None else _world
        if node_index in self._instances:
            if _instance is None:raise ValueError('instanced node requires surfaces or scene_surfaces')
            world=world.copy();world[node_index]=world[node_index]@self._instances[node_index][_instance]
        v,faces=self.primitive(node_index,t,primitive_index,animation,_world=world,_instance_admitted=_instance is not None)
        node=self.nodes[node_index];p=self.doc['meshes'][node['mesh']]['primitives'][primitive_index];a=p['attributes']
        mat=self.animated_material(self._variants.material_for(p),t,animation)
        if 'COLOR_0' in a:
            ac=self.doc['accessors'][a['COLOR_0']]
            if ac['type'] not in ('VEC3','VEC4') or ac['componentType'] not in (5121,5123,5126) or (ac['componentType']!=5126 and ac.get('normalized') is not True):raise ValueError('invalid COLOR_0 accessor')
            c=self.accessor(a['COLOR_0']).astype(float)
            if c.shape[1]==3:c=np.column_stack([c,np.ones(len(c))])
            if len(c)!=len(v):raise ValueError('COLOR_0 count mismatch')
            mat=replace(mat,vertex_colors=c)
        sets={}
        for i in range(MAX_UV_SETS):
            key=f'TEXCOORD_{i}'
            if key not in a:continue
            u=self.morphed_attribute(node_index,t,primitive_index,animation,key)
            if u.shape!=(len(v),2) or not np.isfinite(u).all():raise ValueError('invalid UV shape')
            u[:,1]=1-u[:,1];sets[i]=u
        if any(i not in sets for name,i in mat.texture_uv_sets.items() if getattr(mat,name) is not None):raise ValueError('missing required UV set')
        uv=np.column_stack([sets.get(i,np.zeros((len(v),2))) for i in range(max(sets)+1)]) if sets else None
        normals=None
        if 'NORMAL' in a:
            n=self.morphed_attribute(node_index,t,primitive_index,animation,'NORMAL')
            if 'skin' in node:
                # The identical eight-weight blend drives positions, normals and tangents.
                blend=self.skin_blend(node_index,a,world,len(v))[:,:3,:3]
                normals=unit(np.einsum('nji,nj->ni',np.linalg.pinv(blend),n))
            else:
                blend=world[node_index,:3,:3];normals=unit(n@np.linalg.pinv(blend))
        if 'TANGENT' in a:
            attribute(self.doc,a['TANGENT'],'TANGENT')
            if normals is None:raise ValueError('tangent requires normals')
            tangent=self.accessor(a['TANGENT']).astype(float)
            if tangent.shape!=(len(v),4) or not np.isfinite(tangent).all() or not np.all(np.isin(tangent[:,3],[-1,1])):raise ValueError('invalid tangent data')
            xyz=tangent[:,:3].copy()
            if p.get('targets'):
                for weight,target in zip(self.morph_weights(node_index,t,animation),p['targets']):
                    if 'TANGENT' in target:
                        attribute(self.doc,target['TANGENT'],'TANGENT',morph=True)
                        delta=self.accessor(target['TANGENT']).astype(float)
                        if delta.shape!=xyz.shape or not np.isfinite(delta).all():raise ValueError('invalid tangent morph delta')
                        xyz+=weight*delta
            if blend.ndim==3:xyz=np.einsum('nij,nj->ni',blend,xyz)
            else:xyz=xyz@blend.T
            xyz=xyz-normals*np.sum(xyz*normals,axis=1,keepdims=True)
            # A morph can collapse a tangent (or its normal). Fall back to the existing
            # generated triangle basis for this primitive instead of inventing a direction.
            if np.any(np.linalg.norm(xyz,axis=1)<1e-10) or np.any(np.linalg.norm(normals,axis=1)<1e-10):
                return v,faces,mat,uv,normals
            xyz=unit(xyz)
            det=np.linalg.det(blend)
            if np.any(np.abs(det)<1e-12):raise ValueError('singular tangent transform')
            mat=replace(mat,tangents=np.column_stack([xyz,tangent[:,3]*np.sign(det)]))
        return v,faces,mat,uv,normals
    def mesh_nodes(self,*,root=None,scene=None):
        nodes=super().mesh_nodes(root=root,scene=scene)
        from gltf_instancing import admit_draws
        admit_draws(self,nodes,self._instances)
        return nodes

    def surfaces(self,node_index,t,animation=0):
        return list(self.scene_surfaces((node_index,),t,animation))

    def scene_surfaces(self,mesh_nodes,t,animation=0):
        from gltf_instancing import admit_draws
        mesh_nodes=tuple(mesh_nodes)
        admit_draws(self,mesh_nodes,self._instances)
        world=self.pose(t,animation)
        for n in mesh_nodes:
            indices=range(len(self._instances[n])) if n in self._instances else (None,)
            for instance in indices:
                for i in range(len(self.doc['meshes'][self.nodes[n]['mesh']]['primitives'])):
                    yield self.surface(n,t,i,animation,_world=world,_instance=instance)
