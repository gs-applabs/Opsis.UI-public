"""Reusable photographic-plate renderer. Explicit, author-supplied masks; no blind image edits."""
from pathlib import Path
from contextlib import contextmanager
import json, hashlib, math, stat
from io import BytesIO
from PIL import Image
import cv2 as cv
import numpy as np
from engine import TAU,phase,sprite,perspective,masked_flow,ease

class PlateScene:
    def __init__(self,recipe,w=1920,h=1080,d=30):
        path=Path(recipe);self.root=path.parent;self.spec=json.loads(path.read_text());self.w,self.h,self.d=w,h,d
        self.base=self.read(self.spec['plate'],False);self.layers=[];self.wake_layers={};self.contact_clips={}
        self.renderer_backend=self.spec.get("renderer_backend","cpu")
        self.renderer_adapter_index=self.spec.get("renderer_adapter_index",0)
        if self.renderer_backend not in ("cpu","vulkan-software","vulkan-hardware") or type(self.renderer_adapter_index) is not int or self.renderer_adapter_index<0 or (self.renderer_backend=="cpu" and self.renderer_adapter_index):raise ValueError("invalid renderer selection")
        self.renderer_transparency=self.spec.get("renderer_transparency","planar")
        self.renderer_fragment_capacity=self.spec.get("renderer_fragment_capacity",8)
        if self.renderer_transparency not in ("planar","per-pixel") or type(self.renderer_fragment_capacity) is not int or not 1<=self.renderer_fragment_capacity<=16 or (self.renderer_backend=="cpu" and self.renderer_transparency!="planar"):raise ValueError("invalid renderer transparency selection")
        self.renderer_spatial_clearcoat=self.spec.get('renderer_spatial_clearcoat',False)
        if type(self.renderer_spatial_clearcoat) is not bool or (self.renderer_spatial_clearcoat and self.renderer_backend=='cpu'):raise ValueError('spatial clearcoat requires explicit Vulkan renderer')
        self.renderer_persistent_device=self.spec.get('renderer_persistent_device',False)
        self.renderer_reuse_materials=self.spec.get('renderer_reuse_materials',False)
        if any(type(x) is not bool for x in (self.renderer_persistent_device,self.renderer_reuse_materials)) or (self.renderer_backend=='cpu' and (self.renderer_persistent_device or self.renderer_reuse_materials)):
            raise ValueError('Vulkan reuse requires explicit Vulkan renderer and boolean options')
        self.renderer_persistent_cache_mib=self.spec.get('renderer_persistent_cache_mib',0)
        if type(self.renderer_persistent_cache_mib) is not int or not 0<=self.renderer_persistent_cache_mib<=64 or (self.renderer_persistent_cache_mib and not self.renderer_persistent_device):
            raise ValueError('persistent cache requires persistent Vulkan device; budget 0..64 MiB')
        self.renderer_smart_admission=self.spec.get('renderer_smart_admission',False)
        self.renderer_reuse_pipelines=self.spec.get('renderer_reuse_pipelines',False)
        if any(type(x) is not bool for x in (self.renderer_smart_admission,self.renderer_reuse_pipelines)) or (self.renderer_smart_admission and not self.renderer_persistent_cache_mib) or (self.renderer_reuse_pipelines and not self.renderer_persistent_device):
            raise ValueError('smart admission requires cache and pipeline reuse requires persistent device')
        self._render_session=None
        self.last_renderer_reports=[]
        self.environment=None
        if "environment" in self.spec:
            from environment import Environment
            e=self.spec["environment"];self.environment=Environment.load(self.checked(e["asset"]),strength=e.get("strength",1),yaw=e.get("yaw",0))
        if self.spec.get("contact_clips"):
            from bullet_backend import make_contact_clip
            for name,params in self.spec["contact_clips"].items():self.contact_clips[name]=make_contact_clip(d,params)
        self.actor_groups={};actor_members=set();drift_count=0;named_water_meshes={};self.vehicle_rigs={};vehicle_parts={};wind_vertices=0
        if 'actor_groups' in self.spec:
            from actor_group import ActorGroup
            groups=self.spec['actor_groups']
            if not isinstance(groups,dict) or len(groups)>4:raise ValueError('actor group budget')
            for name,settings in groups.items():
                if not isinstance(name,str) or not name:raise ValueError('invalid actor group name')
                self.actor_groups[name]=ActorGroup(settings,d)
        if 'vehicle_rigs' in self.spec:
            from vehicle_rig import VehicleRig
            rigs=self.spec['vehicle_rigs']
            if not isinstance(rigs,dict) or len(rigs)>4:raise ValueError('vehicle rig budget')
            for name,settings in rigs.items():
                if not isinstance(name,str) or not name:raise ValueError('invalid rig name')
                self.vehicle_rigs[name]=VehicleRig(settings,d)
        motion_claimed=None;motion_area=0;motion_count=0;non_motion_seen=False
        water_flows={};spatial_sprays={};water_area=0;water_impact_count=0;phenomena_area=0;phenomena_count=0;phenomena_sources={}
        for layer in self.spec.get('layers',[]):
            mode=layer['mode'];obj=dict(layer)
            if mode!='motion_fields':non_motion_seen=True
            if mode=='motion_fields':
                if non_motion_seen or motion_count>=4:raise ValueError('at most four motion fields, before other layers')
                from motion_layer import MotionLayer
                m=cv.cvtColor(self.read(layer['mask'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                if motion_claimed is None:motion_claimed=np.zeros((h,w),bool)
                active=m>0
                if np.any(motion_claimed & active):raise ValueError('motion field masks overlap')
                obj['effect']=MotionLayer(self.base,m,flow_top=layer['flow_top'],flow_bottom=layer.get('flow_bottom'),cycles=layer.get('cycles',1),second_half_scale=layer.get('second_half_scale',1.0))
                l,t,r,b=obj['effect'].roi;motion_area+=(r-l)*(b-t)
                if motion_area>2*w*h:raise ValueError('motion field workspace exceeds two frame areas')
                motion_claimed|=active;motion_count+=1
            elif mode=='rain_glass':
                from rain_glass import RainGlass
                mask=cv.cvtColor(self.read(layer['mask'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                if 'occlusion' in layer:mask*=1-cv.cvtColor(self.read(layer['occlusion'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                x,y,bw,bh=cv.boundingRect(np.uint8(mask>0))
                phenomena_area+=bw*bh;phenomena_count+=1
                if min(bw,bh)<2 or phenomena_area>2*w*h or phenomena_count>8:raise ValueError('phenomena workspace budget')
                obj['roi']=(x,y,bw,bh)
                obj['effect']=RainGlass(mask[y:y+bh,x:x+bw],**layer.get('droplets',{}))
            elif mode=='natural_phenomenon':
                from natural_phenomena import NaturalPhenomenon
                mask=cv.cvtColor(self.read(layer['mask'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                if 'occlusion' in layer:mask*=1-cv.cvtColor(self.read(layer['occlusion'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                x,y,bw,bh=cv.boundingRect(np.uint8(mask>0))
                phenomena_area+=bw*bh;phenomena_count+=1
                if min(bw,bh)<2 or phenomena_area>2*w*h or phenomena_count>8:raise ValueError('phenomena workspace budget')
                obj['roi']=(x,y,bw,bh)
                obj['effect']=NaturalPhenomenon(mask[y:y+bh,x:x+bw],layer['kind'],**layer.get('phenomenon',{}))
                if 'id' in layer:
                    ident=layer['id']
                    if not isinstance(ident,str) or not ident or ident in phenomena_sources:raise ValueError('invalid phenomenon id')
                    phenomena_sources[ident]=obj['effect']
            elif mode=='water_flow':
                from water_flow import WaterFlow
                mask=cv.cvtColor(self.read(layer['mask'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                if 'occlusion' in layer:mask*=1-cv.cvtColor(self.read(layer['occlusion'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                x,y,bw,bh=cv.boundingRect(np.uint8(mask>0))
                if min(bw,bh)<2:raise ValueError('empty or degenerate water flow mask')
                water_area+=bw*bh
                if water_area>2*w*h:raise ValueError('water flow workspace exceeds two frame areas')
                # Paths are normalized within the water mask bounding box, not the entire frame.
                impact=None
                if 'impact_mask' in layer:
                    raw=cv.cvtColor(self.read(layer['impact_mask'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                    if np.any(raw>mask+1e-6):raise ValueError('impact mask outside visible water')
                    impact=raw[y:y+bh,x:x+bw]
                obj['roi']=(x,y,bw,bh)
                obj['effect']=WaterFlow(mask[y:y+bh,x:x+bw],layer['flow_path'],layer.get('profile','river'),layer.get('cycles'),layer.get('opacity',.8),impact)
                if 'id' in layer:
                    ident=layer['id']
                    if not isinstance(ident,str) or not ident or ident in water_flows:raise ValueError('invalid or duplicate water flow id')
                    water_flows[ident]=obj
                if 'wheel_revolutions' in layer:
                    from water_flow import wheel_motion
                    if obj['effect'].profile!='millrace' or 'id' not in layer:raise ValueError('wheel drive needs named millrace')
                    wheel_motion(layer['wheel_revolutions'],[0,0,1])
                if 'wheel_physics' in layer:
                    from waterwheel_dynamics import WheelDrive
                    if obj['effect'].profile!='millrace' or 'id' not in layer or 'wheel_revolutions' not in layer:raise ValueError('wheel physics requires named millrace and whole revolutions')
                    obj['effect'].wheel_drive=WheelDrive(layer['wheel_physics'],layer['wheel_revolutions'],d,obj['effect'].cycles)
            elif mode in ('water_optics','water_obstacles'):
                from water_optics import WaterOptics
                from water_obstacles import ObstacleWake
                ident=layer.get('water_source')
                if not isinstance(ident,str) or ident not in water_flows:raise ValueError('water optics/wake requires preceding named flow')
                drive=water_flows[ident];x,y,bw,bh=drive['roi']
                mask=cv.cvtColor(self.read(layer['mask'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                if 'occlusion' in layer:mask*=1-cv.cvtColor(self.read(layer['occlusion'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                outside=mask.copy();outside[y:y+bh,x:x+bw]=0
                if np.any(outside>0):raise ValueError('optical/wake mask outside named water ROI')
                water_area+=bw*bh
                if water_area>2*w*h:raise ValueError('water optical/wake workspace exceeds scene budget')
                obj['roi']=drive['roi']
                if mode=='water_optics':
                    bottom=self.read(layer['bottom_plate'],False)[y:y+bh,x:x+bw]
                    reflection=self.read(layer['reflection_plate'],False)[y:y+bh,x:x+bw]
                    obj['effect']=WaterOptics(drive['effect'],mask[y:y+bh,x:x+bw],bottom,reflection,**layer.get('optics',{}))
                else:
                    obj['effect']=ObstacleWake(drive['effect'],mask[y:y+bh,x:x+bw],layer['obstacles'],cycles=layer.get('cycles'),opacity=layer.get('opacity',.65))
            elif mode in ('water_spray','water_spray_3d','water_impact_ripples'):
                from water_spray import WaterSpray,ImpactRipples
                ident=layer.get('water_source')
                if not isinstance(ident,str) or ident not in water_flows:raise ValueError('water impact requires preceding named flow')
                drive=water_flows[ident]['effect']
                mask=cv.cvtColor(self.read(layer['mask'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                if 'occlusion' in layer:mask*=1-cv.cvtColor(self.read(layer['occlusion'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                x,y,bw,bh=cv.boundingRect(np.uint8(mask>0))
                if min(bw,bh)<2:raise ValueError('empty or degenerate impact mask')
                water_area+=bw*bh;water_impact_count+=1
                if water_area>2*w*h or water_impact_count>8:raise ValueError('water impact workspace exceeds scene budget')
                obj['roi']=(x,y,bw,bh);visible=mask[y:y+bh,x:x+bw]
                if mode in ('water_spray','water_spray_3d'):
                    opts=dict(profile=drive.profile,duration=d,count=layer.get('count',384),metres_per_height=layer.get('metres_per_height',2.),seed=layer.get('seed',1),opacity=layer.get('opacity',.75),mist=layer.get('mist',.18))
                    if mode=='water_spray_3d':
                        from spatial_water_spray import SpatialWaterSpray
                        obj['effect']=SpatialWaterSpray(visible,layer['origin'],spatial=layer.get('spatial',{}),**opts)
                        if 'id' in layer:
                            ident=layer['id']
                            if not isinstance(ident,str) or not ident or ident in spatial_sprays:raise ValueError('invalid or duplicate spatial spray id')
                            spatial_sprays[ident]=obj
                    else:
                        obj['effect']=WaterSpray(visible,layer['origin'],**opts)
                else:
                    obj['effect']=ImpactRipples(visible,layer['origin'],cycles=layer.get('cycles',drive.cycles),aspect=layer.get('aspect',.35),opacity=layer.get('opacity',.35))
            elif mode=='water_spray_impacts':
                from spatial_impact_ripples import SpatialImpactRipples
                ident=layer.get('spray_source')
                if not isinstance(ident,str) or ident not in spatial_sprays:raise ValueError('impacts require preceding named 3D spray')
                spray=spatial_sprays[ident]
                mask=cv.cvtColor(self.read(layer['mask'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                if 'occlusion' in layer:mask*=1-cv.cvtColor(self.read(layer['occlusion'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
                x,y,bw,bh=cv.boundingRect(np.uint8(mask>0))
                if min(bw,bh)<2:raise ValueError('empty or degenerate impact mask')
                water_area+=bw*bh;water_impact_count+=1
                if water_area>2*w*h or water_impact_count>8:raise ValueError('water impact workspace exceeds scene budget')
                obj['roi']=(x,y,bw,bh)
                sx,sy,_,_=spray['roi']
                obj['effect']=SpatialImpactRipples(spray['effect'],mask[y:y+bh,x:x+bw],offset=(sx-x,sy-y),speed=layer.get('speed',.6),lifetime=layer.get('lifetime',.85),opacity=layer.get('opacity',.5),wavelength=layer.get('wavelength',.08))
            elif mode in ('water','heat','cloud','smoke','fire','water_surface','fluid_smoke','volume_smoke','volume_fire','water_refraction','combustion','glass_slab'):
                m=self.read(layer['mask'],False);m=cv.cvtColor(m,cv.COLOR_BGR2GRAY).astype(np.float32)/255
                x,y,bw,bh=cv.boundingRect(np.uint8(m>.001));assert bw>0 and bh>0
                obj['roi']=(x,y,bw,bh);obj['m']=m[y:y+bh,x:x+bw];obj['yy'],obj['xx']=np.mgrid[:bh,:bw].astype(np.float32)
                if mode in ('volume_smoke','volume_fire'):
                    from volume import VolumeLoop
                    obj['effect']=VolumeLoop(tuple(layer.get('grid_shape',[16,24,24])),int(layer.get('simulation_frames',48)),int(layer.get('seed',1)))
                elif mode=='combustion':
                    optics=layer.get('fire_optics','legacy')
                    if optics not in ('legacy','exact'):raise ValueError('unknown fire optics model')
                    model=layer.get('reaction_model','authored' if 'style' in layer else 'legacy')
                    if 'style' in layer and (model!='authored' or 'combustion' in layer):
                        raise ValueError('choose authored fire style or explicit combustion settings')
                    if model=='legacy':
                        from combustion import FireLoop
                        obj['effect']=FireLoop(tuple(layer.get('grid_shape',[16,24,24])),int(layer.get('simulation_frames',48)),int(layer.get('seed',1)))
                    elif model=='reactive':
                        from reactive_fire import ReactiveFireLoop
                        obj['effect']=ReactiveFireLoop(tuple(layer.get('grid_shape',[12,16,16])),int(layer.get('simulation_frames',48)),int(layer.get('seed',1)))
                    elif model=='authored':
                        from reactive_fire import AuthoredReactiveFireLoop
                        if 'style' in layer:
                            from combustion_presets import combustion_preset
                            settings=combustion_preset(layer['style'])
                        else:settings=layer['combustion']
                        obj['effect']=AuthoredReactiveFireLoop(tuple(layer.get('grid_shape',[12,16,16])),layer.get('simulation_frames',48),layer.get('seed',1),settings=settings)
                    else:raise ValueError('unknown combustion reaction model')
                elif mode=='water_refraction':
                    from waves import WaveField
                    params=dict(layer.get('waves',{}));params['duration']=d;obj['wave']=WaveField(**params)
                elif mode=='fluid_smoke':
                    from fluid import SmokeLoop
                    obj['effect']=SmokeLoop(int(layer.get('grid_width',96)),int(layer.get('grid_height',64)),int(layer.get('simulation_frames',96)),int(layer.get('seed',1)))
                elif mode in ('smoke','fire','water_surface'):
                    from atmosphere import Atmosphere
                    obj['effect']=Atmosphere(bw,bh,mode,layer.get('seed',1),layer.get('cycles',2),layer.get('opacity',.65))
            elif mode=='wave_mesh':
                from waves import WaveField
                from pbr_scene import Material
                if not layer.get('shared_depth') or not isinstance(layer.get('pbr'),dict):raise ValueError('wave_mesh requires shared_depth and PBR material')
                params=dict(layer.get('waves',{}));params['duration']=d
                model=params.pop('model','dispersive')
                if model not in ('dispersive','gerstner','bore','bore2d','hull_bore2d'):raise ValueError('unknown wave model')
                if model=='gerstner':
                    if any(key in layer for key in ('wake','id','water_field_id')):
                        raise ValueError('Gerstner is a parametric mesh, not an Eulerian hull/wake field')
                    if type(layer.get('foam',False)) is not bool:
                        raise ValueError('invalid Gerstner foam option')
                    from waves import GerstnerField
                    obj['wave']=GerstnerField(**params)
                elif model=='hull_bore2d':
                    if 'wake' in layer:raise ValueError('hull_bore2d uses integrated hull options, not prescribed wake')
                    from hull_bore2d import HullBore2D
                    obj['wave']=HullBore2D(**params)
                elif model=='bore2d':
                    if 'wake' in layer or 'id' in layer:raise ValueError('bore2d model does not support coupled hull')
                    from bore2d import Bore2D
                    obj['wave']=Bore2D(**params)
                elif model=='bore':
                    if 'wake' in layer or 'id' in layer:raise ValueError('bore model does not support coupled hull')
                    from shallow_bore import BoreField
                    obj['wave']=BoreField(**params)
                elif 'wake' in layer:
                    from hydro import BoatPath,WakeField
                    wake=dict(layer['wake']);boat=BoatPath(d,**wake.pop('boat'));coupling=wake.pop('coupling',None)
                    if coupling is None:obj['wave']=WakeField(boat,**wake,**params)
                    else:
                        from coupled_hydro import CoupledWakeField
                        obj['wave']=CoupledWakeField(boat,coupling=coupling,**wake,**params)
                else:obj['wave']=WaveField(**params)
                obj['nx']=int(layer.get('nx',32));obj['nz']=int(layer.get('nz',24))
                obj['position']=np.asarray(layer.get('position',[0,0,4]),float);obj['scale']=float(layer.get('scale',1))
                obj['material']=Material(**layer['pbr'])
                if model=='gerstner' and layer.get('foam',False):
                    mat=obj['material']
                    if any(getattr(mat,k) is not None for k in ('base_texture','mr_texture','normal_texture','alpha_texture','occlusion_texture','emissive_texture','specular_texture','specular_color_texture','clearcoat_texture','clearcoat_roughness_texture','clearcoat_normal_texture','tangents','vertex_colors')) or mat.texture_transforms or mat.texture_uv_sets or mat.samplers:
                        raise ValueError('Gerstner foam requires procedural untextured base material')
                if 'id' in layer:
                    if layer['id'] in self.wake_layers or ('wake' not in layer and model!='hull_bore2d'):raise ValueError('wave ID must be unique and have hull/wake support')
                    self.wake_layers[layer['id']]=obj
                if 'water_field_id' in layer:
                    ident=layer['water_field_id']
                    if not isinstance(ident,str) or not ident or ident in named_water_meshes or not hasattr(obj['wave'],'flow_velocity'):
                        raise ValueError('water field id requires unique nonlinear 2D water mesh')
                    named_water_meshes[ident]=obj
                if 'occlusion' in layer:obj['occlusion']=cv.cvtColor(self.read(layer['occlusion'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
            elif mode=='static_mesh':
                from engine import load_mesh
                obj['geometry']=load_mesh(self.checked(layer['asset']))
                if layer.get('pbr'):
                    import trimesh
                    from pbr_scene import Material
                    sc=trimesh.load(self.checked(layer['asset']),force='scene')
                    mesh=sc.to_geometry() if hasattr(sc,'to_geometry') else sc.dump(concatenate=True)
                    obj['geometry']=(np.asarray(mesh.vertices),np.asarray(mesh.faces))
                    obj['uv']=getattr(mesh.visual,'uv',None);obj['normals']=np.asarray(mesh.vertex_normals)
                    mat=dict(layer['pbr'])
                    for key in ('base_texture','mr_texture','normal_texture','occlusion_texture','emissive_texture','clearcoat_texture','clearcoat_roughness_texture','clearcoat_normal_texture'):
                        if key in mat:
                            tex=self.decode_image(mat[key],False)
                            if tex is None:raise ValueError('cannot decode PBR texture')
                            mat[key]=tex[:,:,::-1].astype(float)/255
                    obj['material']=Material(**mat)
                    if not layer.get('shared_depth'):raise ValueError('PBR requires shared_depth')
                obj['position']=np.asarray(layer.get('position',[0,0,4]),float)
                obj['scale']=float(layer.get('scale',1))
                if 'occlusion' in layer:obj['occlusion']=cv.cvtColor(self.read(layer['occlusion'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
            elif mode=='animated_glb':
                from gltf_motion import GLBMotion
                if layer.get('pbr'):
                    if not layer.get('shared_depth') or layer['pbr'] is not True:raise ValueError('animated PBR requires pbr:true and shared_depth:true')
                    from gltf_pbr import GLBPBR
                    obj['model']=GLBPBR(self.checked(layer['asset']),material_variant=layer.get('material_variant'))
                else:
                    if 'material_variant' in layer:raise ValueError('material_variant requires animated PBR')
                    obj['model']=GLBMotion(self.checked(layer['asset']))
                subtree=layer.get('subtree',False)
                if type(subtree) is not bool:raise ValueError('invalid subtree flag')
                if 'scene' in layer or subtree:
                    if not layer.get('pbr') or not layer.get('shared_depth'):raise ValueError('scene/subtree requires shared PBR depth')
                    if 'scene' in layer:
                        if 'node' in layer or subtree:raise ValueError('choose scene or node subtree')
                        obj['mesh_nodes']=obj['model'].mesh_nodes(scene=layer['scene'])
                    else:obj['mesh_nodes']=obj['model'].mesh_nodes(root=layer['node'])
                else:
                    from gltf_graph import index
                    obj['node']=index(layer['node'],len(obj['model'].nodes),'node')
                obj['clip_seconds']=float(layer['clip_seconds'])
                if not np.isfinite(obj['clip_seconds']) or obj['clip_seconds']<=0:raise ValueError('positive finite clip_seconds required')
                obj['position']=np.asarray(layer.get('position',[0,0,4]),float)
                obj['scale']=float(layer.get('scale',1))
                obj['animation']=int(layer.get('animation',0))
                obj['cycles']=int(layer.get('cycles',1))
                if 'occlusion' in layer:obj['occlusion']=cv.cvtColor(self.read(layer['occlusion'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
            elif mode=='sprite':
                a=self.decode_image(layer['asset'],True)
                if a is None or a.ndim!=3 or a.shape[2]!=4:raise ValueError('sprite requires BGRA')
                obj['image']=a
                if 'occlusion' in layer:obj['occlusion']=cv.cvtColor(self.read(layer['occlusion'],False),cv.COLOR_BGR2GRAY).astype(np.float32)/255
            elif mode in ('rain','snow','sparks','petals'):
                rng=np.random.default_rng(layer.get('seed',20));n=int(layer.get('count',400));obj['xy']=rng.uniform(0,1,(n,2));obj['speed']=rng.integers(1,4,n);obj['phase']=rng.uniform(0,TAU,n)
            else:raise ValueError(f'Unsupported layer: {mode}')
            if 'vehicle_part' in layer:
                binding=layer['vehicle_part']
                if not isinstance(binding,dict) or set(binding)!={'rig','part'} or not isinstance(binding['rig'],str) or not isinstance(binding['part'],str) or binding['rig'] not in self.vehicle_rigs:
                    raise ValueError('invalid vehicle part binding')
                if mode not in ('static_mesh','animated_glb') or not layer.get('pbr') or not layer.get('shared_depth') or np.any(obj['position']!=0) or any(k in layer for k in ('actor_group','actor_path','drift_path','rigid_motion','contact_body','hull_of','waterwheel_of')):
                    raise ValueError('vehicle part requires exclusive shared PBR mesh at zero additive position')
                rig=binding['rig'];part=binding['part'];key=(rig,part)
                if key in vehicle_parts:raise ValueError('duplicate vehicle part')
                camera=(float(layer.get('focal',w*.45)),float(layer.get('near',.05)))
                for (other,oldpart),(idx,oldcamera) in vehicle_parts.items():
                    if other==rig and (camera!=oldcamera or any(not l.get('pbr') or not l.get('shared_depth') or l['mode'] not in ('static_mesh','animated_glb','wave_mesh') for l in self.layers[idx:])):
                        raise ValueError('vehicle parts require same shared depth camera group')
                vehicle_parts[key]=(len(self.layers),camera)
                obj['actor']=self.vehicle_rigs[rig].part(part)
            if 'drift_path' in layer:
                from drift_path import DriftPath
                if mode not in ('static_mesh','animated_glb','sprite') or any(k in layer for k in ('actor_group','actor_path','rigid_motion','contact_body','hull_of','waterwheel_of')):
                    raise ValueError('drift requires exclusive actor binding')
                if mode!='sprite' and (not layer.get('pbr') or not layer.get('shared_depth') or np.any(obj['position']!=0)):
                    raise ValueError('drift mesh requires shared PBR depth and zero additive position')
                drift_count+=1
                if drift_count>32:raise ValueError('drift actor budget')
                water=None
                if 'drift_water' in layer:
                    ident=layer['drift_water']
                    if not isinstance(ident,str) or ident not in named_water_meshes:raise ValueError('drift requires preceding named nonlinear water mesh')
                    source=named_water_meshes[ident]
                    if float(layer.get('focal',w*.45))!=float(source.get('focal',w*.45)) or float(layer.get('near',.05))!=float(source.get('near',.05)):
                        raise ValueError('drift water camera mismatch')
                    water=(source['wave'],source['position'],source['scale'])
                obj['actor']=DriftPath(layer['drift_path'],d,water=water,near=float(layer.get('near',.05)))
            elif 'drift_water' in layer:raise ValueError('drift water requires drift path')
            if 'actor_group' in layer:
                binding=layer['actor_group']
                if not isinstance(binding,dict) or set(binding)!={'group','index'} or not isinstance(binding['group'],str) or binding['group'] not in self.actor_groups:
                    raise ValueError('invalid actor group binding')
                if mode not in ('static_mesh','animated_glb','sprite') or any(k in layer for k in ('actor_path','rigid_motion','contact_body','hull_of','waterwheel_of')):
                    raise ValueError('actor group requires exclusive actor binding')
                if mode!='sprite' and (not layer.get('pbr') or not layer.get('shared_depth') or np.any(obj['position']!=0)):
                    raise ValueError('group mesh requires shared PBR depth and zero additive position')
                member=self.actor_groups[binding['group']].member(binding['index'])
                key=(binding['group'],binding['index'])
                if key in actor_members:raise ValueError('duplicate group member binding')
                actor_members.add(key);obj['actor']=member
            if 'actor_path' in layer:
                from actor_path import ActorPath
                if mode not in ('static_mesh','animated_glb','sprite') or any(k in layer for k in ('rigid_motion','contact_body','hull_of','waterwheel_of')):
                    raise ValueError('actor path requires exclusive mesh, GLB or sprite binding')
                if mode!='sprite' and (not layer.get('pbr') or not layer.get('shared_depth')):
                    raise ValueError('mesh actor path requires shared PBR depth')
                obj['actor']=ActorPath(layer['actor_path'],d)
                if mode=='sprite' and obj['actor'].wheel_radius is not None:raise ValueError('wheel rotation requires mesh')
            if 'waterwheel_of' in layer:
                from water_flow import wheel_motion
                ident=layer['waterwheel_of']
                if mode!='static_mesh' or not layer.get('pbr') or not layer.get('shared_depth') or any(k in layer for k in ('rigid_motion','contact_body','hull_of')) or not isinstance(ident,str) or ident not in water_flows:
                    raise ValueError('wheel requires preceding named millrace and exclusive static PBR binding')
                drive=water_flows[ident]
                if drive['effect'].profile!='millrace' or 'wheel_revolutions' not in drive:raise ValueError('missing millrace wheel drive')
                obj['rigid_motion']=wheel_motion(drive['wheel_revolutions'],layer.get('wheel_axis',[0,0,1]))
                obj['wheel_drive']=drive['effect'].wheel_drive
            if 'hull_of' in layer:
                if mode!='static_mesh' or not layer.get('pbr') or layer['hull_of'] not in self.wake_layers or 'contact_body' in layer or 'rigid_motion' in layer:raise ValueError('hull requires preceding named wake and exclusive static PBR binding')
                water=self.wake_layers[layer['hull_of']]
                if float(layer.get('focal',w*.45))!=float(water.get('focal',w*.45)) or float(layer.get('near',.05))!=float(water.get('near',.05)):raise ValueError('hull camera mismatch')
                if not any(x is water for x in self.layers):raise ValueError('missing wave layer')
                idx=next(i for i,x in enumerate(self.layers) if x is water)
                if any(not x.get('shared_depth') or not x.get('pbr') or x['mode'] not in ('static_mesh','animated_glb','wave_mesh') for x in self.layers[idx:]):raise ValueError('hull requires same shared depth group')
                obj['water']=water
            if 'contact_body' in layer:
                if mode!='static_mesh' or not layer.get('pbr') or 'rigid_motion' in layer:raise ValueError('contact requires exclusive static PBR binding')
                binding=layer['contact_body'];clip=self.contact_clips[binding['clip']];idx=int(binding['index'])
                if not 0<=idx<clip.cache.shape[1]:raise ValueError('invalid contact body index')
                obj['contact']=(clip,idx)
            if 'wind_deform' in layer:
                from wind_deform import WindDeform
                if mode!='static_mesh' or not layer.get('pbr') or not layer.get('shared_depth') or any(k in layer for k in ('actor_path','actor_group','drift_path','vehicle_part','hull_of','contact_body','waterwheel_of','rigid_motion')):
                    raise ValueError('wind deformation requires anchored static PBR mesh')
                wind_vertices+=len(obj['geometry'][0])
                if wind_vertices>400000:raise ValueError('wind scene vertex budget')
                obj['wind_effect']=WindDeform(obj['geometry'][0],layer['wind_deform'],d)
            if 'locomotion' in layer:
                from locomotion_clock import LocomotionClock
                if mode!='animated_glb' or 'actor' not in obj or not layer.get('pbr') or not layer.get('shared_depth'):
                    raise ValueError('locomotion requires existing shared PBR GLB actor')
                obj['locomotion_clock']=LocomotionClock(obj['actor'],obj['model'],obj['animation'],layer['locomotion'],d)
            self.layers.append(obj)
        self.light_track=None
        if 'light_track' in self.spec:
            from scene_light_track import SceneLightTrack
            self.light_track=SceneLightTrack(self.spec['light_track'],phenomena_sources,d,self.spec.get('exposure',1))
    def checked(self,item):
        if not isinstance(item,dict) or not item.get('sha256') or not item.get('path'):raise ValueError('asset path and SHA256 required')
        path=(self.root/item['path']).resolve()
        if not path.is_relative_to(self.root.resolve()):raise ValueError('asset path escapes recipe directory')
        with path.open('rb') as f:
            import os
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or not 0<st.st_size<=256*1024**2:raise ValueError('invalid asset size')
            digest=hashlib.sha256();remaining=st.st_size
            while remaining:
                chunk=f.read(min(1024**2,remaining))
                if not chunk:raise ValueError('asset truncated')
                digest.update(chunk);remaining-=len(chunk)
            if f.read(1) or digest.hexdigest()!=item['sha256']:raise ValueError(f'Asset hash mismatch: {path.name}')
        if not item.get('provenance') or not item.get('license'):raise ValueError('asset provenance and license required')
        return path
    def decode_image(self,item,alpha):
        path=self.checked(item)
        # Recheck the exact bytes that will be decoded, not only an earlier path.
        with path.open('rb') as f:raw=f.read(64*1024**2+1)
        if not raw or len(raw)>64*1024**2 or hashlib.sha256(raw).hexdigest()!=item['sha256']:
            raise ValueError('image byte budget or identity mismatch')
        with Image.open(BytesIO(raw)) as im:
            w,h=im.size
            if (im.format not in ('PNG','JPEG','WEBP') or getattr(im,'is_animated',False)
                or min(w,h)<1 or max(w,h)>8192 or w*h>33554432):
                raise ValueError('unsupported image header or pixel budget')
        # Ignore EXIF auto-rotation to preserve authored mask alignment.
        flags=cv.IMREAD_UNCHANGED if alpha else cv.IMREAD_COLOR|cv.IMREAD_IGNORE_ORIENTATION
        a=cv.imdecode(np.frombuffer(raw,np.uint8),flags)
        if a is None or a.dtype!=np.uint8 or a.shape[:2]!=(h,w):
            raise ValueError('cannot decode bounded 8-bit image')
        return a
    def read(self,item,alpha):
        return cv.resize(self.decode_image(item,alpha),(self.w,self.h),interpolation=cv.INTER_LINEAR)
    @contextmanager
    def render_session(self):
        if not self.renderer_persistent_device:
            yield self
            return
        if self._render_session is not None:raise RuntimeError('nested render session')
        from vulkan_reuse import VulkanSession
        with VulkanSession(self.renderer_backend.split('-')[1],self.renderer_adapter_index,cache_mib=self.renderer_persistent_cache_mib,smart_admission=self.renderer_smart_admission,reuse_pipelines=self.renderer_reuse_pipelines) as session:
            self._render_session=session
            try:yield self
            finally:self._render_session=None
    def _render_pbr(self,group,background):
        from renderer_dispatch import render_scene
        options={}
        if self._render_session is not None:options['session']=self._render_session
        if self.renderer_reuse_materials:options['reuse_materials']=True
        if self.renderer_spatial_clearcoat:options['enable_spatial_clearcoat']=True
        frame,depth,report=render_scene(group,background,self.renderer_backend,self.renderer_adapter_index,transparency=self.renderer_transparency,capacity=self.renderer_fragment_capacity,**options)
        self.last_renderer_reports.append(report)
        return frame
    def frame(self,t):
        if self.renderer_persistent_device and self._render_session is None:raise RuntimeError('persistent Vulkan recipe requires render_session scope')
        self.last_renderer_reports=[]
        p=phase(t,self.d);f=self.base.copy();w,h=self.w,self.h
        light,exposure=((-0.5,-0.7,-1.),self.spec.get('exposure',1)) if self.light_track is None else self.light_track.sample(t)
        # Consecutive opted-in opaque meshes share depth. Legacy layers retain ordering.
        group=None;group_pbr=False
        for l in self.layers:
            mode=l['mode']
            shared=mode in ('animated_glb','static_mesh','wave_mesh') and l.get('shared_depth',False)
            is_pbr=bool(l.get('pbr'))
            if group is not None and (not shared or is_pbr!=group_pbr):
                if shared:raise ValueError('cannot mix PBR and legacy shared depth in one group')
                f=self._render_pbr(group,f) if group_pbr else group.composite(f);group=None
            if shared:
                from depth_scene import DepthScene
                focal=float(l.get('focal',w*.45));near=float(l.get('near',.05))
                if group is None:
                    group_pbr=is_pbr
                    if is_pbr:
                        from pbr_scene import PBRScene
                        group=PBRScene(w,h,focal,near,light=light,environment=self.environment,exposure=exposure,tone_map=self.spec.get("tone_map",False))
                    else:group=DepthScene(w,h,focal,near)
                elif group.focal!=focal or group.near!=near:raise ValueError('shared depth requires identical camera settings')
                if mode=='animated_glb':
                    clip=l['locomotion_clock'].sample(t) if 'locomotion_clock' in l else (p/TAU*l['cycles']%1)*l['clip_seconds']
                    if group_pbr:
                        if l['scale']<=0:raise ValueError('PBR scale must be positive')
                        surfaces=l['model'].scene_surfaces(l['mesh_nodes'],clip,l['animation']) if 'mesh_nodes' in l else l['model'].surfaces(l['node'],clip,l['animation'])
                        for v,faces,mat,uv,normals in surfaces:
                            if 'actor' in l:
                                from actor_path import transform_actor
                                v,normals,mat,offset=transform_actor(l['actor'],t,v*l['scale'],normals,mat)
                                group.add(v+l['position']+offset,faces,mat,uv,normals,l.get('occlusion'));continue
                            if 'rigid_motion' in l:
                                from pbr_scene import rigid_transform,rotate_material_tangents
                                v,normals,offset=rigid_transform(v,normals,l['rigid_motion'],p)
                                mat=rotate_material_tangents(mat,l['rigid_motion'],p)
                            else:offset=0
                            group.add(v*l['scale']+l['position']+offset,faces,mat,uv,normals,l.get('occlusion'))
                        continue
                    v,faces=l['model'].primitive(l['node'],clip,animation=l['animation'])
                elif mode=='wave_mesh':
                    v,faces,normals=l['wave'].mesh(t,l['nx'],l['nz'])
                    # Y-up world to camera (+Y down), rotate about Z to preserve winding.
                    axes=np.array([-1.,-1.,1.]);v*=axes;normals*=axes
                    if l['scale']<=0:raise ValueError('PBR scale must be positive')
                    mat=l['material'];uv=None
                    if l.get('foam',False):
                        from hydro import foam_material
                        if 'wake' not in l and l.get('waves',{}).get('model') not in ('bore','bore2d','hull_bore2d','gerstner'):raise ValueError('foam requires wake, bore or Gerstner model')
                        mat=foam_material(l['wave'],t,mat)
                        if l.get('waves',{}).get('model')=='gerstner':
                            # Track the undisplaced surface labels, not the
                            # displaced world positions: foam follows crests.
                            u,z=np.meshgrid(np.linspace(0,1,l['nx']),np.linspace(0,1,l['nz']))
                            uv=np.column_stack([u.ravel(),1-z.ravel()])
                        else:uv=np.column_stack([-v[:,0]/l['wave'].width,1-v[:,2]/l['wave'].length])
                    group.add(v*l['scale']+l['position'],faces,mat,uv,normals,l.get('occlusion'));continue
                else:v,faces=l['geometry']
                normals=l.get('normals')
                if 'wind_effect' in l:
                    if l['scale']<=0:raise ValueError('PBR scale must be positive')
                    v,normals,mat=l['wind_effect'].apply(t,v,normals,l['material'])
                    group.add(v*l['scale']+l['position'],faces,mat,l.get('uv'),normals,l.get('occlusion'));continue
                if 'water' in l:
                    from hydro import hull_transform
                    water=l['water'];v,normals=hull_transform(v*l['scale'],normals,water['wave'],t,water['position'],water['scale'],float(l.get('draft',.1)))
                    group.add(v,faces,l['material'],l.get('uv'),normals,l.get('occlusion'));continue
                if 'contact' in l:
                    clip,idx=l['contact'];axes=np.array([-1.,-1.,1.])
                    mat=l['material']
                    if hasattr(clip,'pose'):
                        pos,R=clip.pose(t,idx);camera_R=axes[:,None]*R*axes[None,:]
                        v=v@camera_R.T
                        if normals is not None:normals=normals@camera_R.T
                        if mat.tangents is not None:
                            from dataclasses import replace
                            tangent=mat.tangents.copy();tangent[:,:3]=tangent[:,:3]@camera_R.T;mat=replace(mat,tangents=tangent)
                        offset=pos*axes
                    else:offset=clip.sample(t)[idx]*axes
                    group.add(v*l['scale']+l['position']+offset,faces,mat,l.get('uv'),normals,l.get('occlusion'));continue
                if 'actor' in l:
                    from actor_path import transform_actor
                    if l['scale']<=0:raise ValueError('PBR scale must be positive')
                    v,normals,mat,offset=transform_actor(l['actor'],t,v*l['scale'],normals,l['material'])
                    group.add(v+l['position']+offset,faces,mat,l.get('uv'),normals,l.get('occlusion'));continue
                if group_pbr and 'rigid_motion' in l:
                    from pbr_scene import rigid_transform
                    drive=l.get('wheel_drive');rigid_phase=p if drive is None else drive.rotation_phase(t)
                    v,normals,offset=rigid_transform(v,normals,l['rigid_motion'],rigid_phase)
                else:offset=0
                v=v*l['scale']+l['position']+offset
                if group_pbr:
                    if l['scale']<=0:raise ValueError('PBR scale must be positive')
                    mat=l['material']
                    if 'waterwheel_of' in l:
                        from pbr_scene import rotate_material_tangents
                        mat=rotate_material_tangents(mat,l['rigid_motion'],rigid_phase)
                    group.add(v,faces,mat,l.get('uv'),normals,l.get('occlusion'))
                else:group.add(v,faces,tuple(l.get('color',[115,160,200])),l.get('occlusion'))
                continue
            if mode=='static_mesh':raise ValueError('static_mesh requires shared_depth=true')
            if mode=='motion_fields':
                l['effect'].apply(f,t,self.d)
            elif mode in ('rain_glass','natural_phenomenon','water_flow','water_spray','water_spray_3d','water_spray_impacts','water_impact_ripples','water_optics','water_obstacles'):
                x,y,bw,bh=l['roi'];roi=f[y:y+bh,x:x+bw];roi[:]=l['effect'].apply(roi,t,self.d)
            elif mode in ('volume_smoke','volume_fire') and (l.get('self_shadow',False) or mode=='volume_fire'):
                from volume import lit_projection
                x,y,bw,bh=l['roi'];roi=f[y:y+bh,x:x+bw];a,shade,glow=lit_projection(l['effect'].sample(t,self.d),float(l.get('extinction',4)),float(l.get('shadow',2)),float(l.get('emission',2 if mode=='volume_fire' else 0)))
                gain=l['m']*float(l.get('opacity',.65));a=cv.resize(a,(bw,bh))*gain;shade=cv.resize(shade,(bw,bh))*gain;glow=cv.resize(glow,(bw,bh))*gain
                color=np.asarray(l.get('color',[80,130,220] if mode=='volume_fire' else [160,160,160]),float);roi[:]=np.uint8(np.clip(roi*(1-a[:,:,None])+shade[:,:,None]*color+glow[:,:,None]*np.array([25,100,255]),0,255))
            elif mode=='volume_smoke':
                from volume import opacity
                x,y,bw,bh=l['roi'];roi=f[y:y+bh,x:x+bw];density=cv.resize(opacity(l['effect'].sample(t,self.d),float(l.get('extinction',4))),(bw,bh));a=np.clip(density*l['m']*float(l.get('opacity',.65)),0,1)[:,:,None];color=np.asarray(l.get('color',[160,160,160]),float);roi[:]=np.uint8(np.clip(roi*(1-a)+color*a,0,255))
            elif mode=='combustion':
                from combustion import project_fire
                from pbr_scene import srgb_to_linear,linear_to_srgb
                x,y,bw,bh=l['roi'];roi=f[y:y+bh,x:x+bw]
                projector=project_fire
                if l.get('fire_optics','legacy')=='exact':
                    from fire_optics import project_fire_exact
                    projector=project_fire_exact
                alpha,em=projector(l['effect'].sample(t,self.d),float(l.get('extinction',4)))
                gain=np.clip(l['m']*float(l.get('opacity',.8)),0,1)
                alpha=cv.resize(alpha,(bw,bh))*gain;em=cv.resize(em,(bw,bh))*gain[...,None]
                linear=srgb_to_linear(roi.astype(float)/255)*(1-alpha[...,None])+em[...,::-1]
                roi[:]=np.uint8(np.clip(linear_to_srgb(linear),0,1)*255+.5)
            elif mode=='glass_slab':
                from optics import refract_slab
                x,y,bw,bh=l['roi'];roi=f[y:y+bh,x:x+bw]
                roi[:]=refract_slab(roi,l['m'],t,self.d,**l.get('optics',{}))
            elif mode=='water_refraction':
                from hydro import refract_plate
                x,y,bw,bh=l['roi'];roi=f[y:y+bh,x:x+bw];roi[:]=refract_plate(roi,l['m'],l['wave'],t,float(l.get('ior',1.333)),float(l.get('strength',24)))
            elif mode=='fluid_smoke':
                x,y,bw,bh=l['roi'];roi=f[y:y+bh,x:x+bw];density=cv.resize(l['effect'].sample(t,self.d),(bw,bh));a=np.clip(density*l['m']*float(l.get('opacity',.65)),0,1)[:,:,None];color=np.asarray(l.get('color',[160,160,160]),float);roi[:]=np.uint8(np.clip(roi*(1-a)+color*a,0,255))
            elif mode in ('smoke','fire','water_surface'):
                x,y,bw,bh=l['roi'];roi=f[y:y+bh,x:x+bw];roi[:]=l['effect'].apply(roi,l['m'],t,self.d)
            elif mode in ('water','heat','cloud'):
                x,y,bw,bh=l['roi'];roi=f[y:y+bh,x:x+bw];xx,yy=l['xx'],l['yy'];amp=float(l.get('amplitude',4));freq=int(l.get('cycles',3));a=amp*np.sin(yy*.08+xx*.009+freq*p);b=amp*.40*np.sin(xx*.023-yy*.035+freq*p)
                if mode=='heat':a*=.6;b*=.35
                if mode=='cloud':a=amp*np.sin(freq*p+yy*.008);b=amp*.3*np.cos(freq*p+xx*.005)
                roi[:]=masked_flow(roi,l['m'],(xx+a).astype(np.float32),(yy+b).astype(np.float32))
            elif mode=='animated_glb':
                from engine import render_mesh,alpha_over
                clip=(p/TAU*l['cycles']%1)*l['clip_seconds'];v,faces=l['model'].primitive(l['node'],clip,animation=l['animation']);v=v*l['scale']+l['position'];rgba,z=render_mesh(v,faces,w,h,float(l.get('focal',w*.45)),tuple(l.get('color',[115,160,200])))
                a=rgba[:,:,3].astype(np.float32)/255
                if 'occlusion' in l:a*=1-l['occlusion']
                f=alpha_over(f,rgba[:,:,:3],a)
            elif mode=='sprite':
                # Explicit periodic x,y,z path. Cycles must be integers for exact loop.
                a=np.asarray(l.get('center_xyz',[0,0,4]),float);b=np.asarray(l.get('motion_xyz',[1,.3,.5]),float);k=int(l.get('cycles',1));a=a+b*np.array([math.sin(k*p),math.sin(k*p+.8),math.cos(k*p)])
                if 'actor' in l:a,_=l['actor'].pose(t)
                center,scale=perspective(a,float(l.get('focal',w*.45)),(w*.5,h*.5));scale*=float(l.get('asset_scale',.01));opacity=float(l.get('opacity',1));before=f.copy() if 'occlusion' in l else None
                sprite(f,l['image'],center,scale,float(l.get('angle_amplitude',0))*math.sin(k*p),opacity,bool(l.get('emissive',False)))
                if before is not None:
                    from engine import alpha_over
                    f=alpha_over(f,before,l['occlusion'])
            else:
                xy=l['xy'];speed=l['speed'];phi=l['phase'];drift=float(l.get('drift',.2));k=p/TAU
                px=((xy[:,0]+drift*np.sin(p+phi))%1*w).astype(int); direction=-1 if mode=='sparks' else 1
                py=((xy[:,1]+direction*speed*k)%1*h).astype(int);overlay=np.zeros_like(f);intensity=int(l.get('intensity',45))
                for x,y,z,a in zip(px,py,speed,phi):
                    if mode=='rain':cv.line(overlay,(x,y),(x-2*z,y+7*z),(intensity,intensity,intensity),1,cv.LINE_AA)
                    elif mode=='snow':cv.circle(overlay,(x,y),int(z),(intensity,intensity,intensity),-1,cv.LINE_AA)
                    elif mode=='sparks':cv.circle(overlay,(x,y),int(z),(10,intensity//2,intensity),-1,cv.LINE_AA)
                    else:cv.ellipse(overlay,(x,y),(int(z+1),int(z)),float((p+a)*180/math.pi),0,360,(intensity//2,intensity//3,intensity),-1,cv.LINE_AA)
                cv.add(f,overlay,dst=f)
        if group is not None:f=self._render_pbr(group,f) if group_pbr else group.composite(f)
        return f
