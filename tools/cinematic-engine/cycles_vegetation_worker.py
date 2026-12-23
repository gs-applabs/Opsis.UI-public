"""Blender native instance variants with bounded, root-anchored plant motion."""
import bpy,math
from nature_catalog import wind_weight,variant_names,variant_index,foliage_vertices,phase_group,phase_angle
from mathutils import Vector
from pathlib import Path

def install(scene,models,root):
    count=0;mesh_count=0;faces=0;wind_keys=[];root_vertices=0;variant_count=0;fixed_wood=0;phase_copies=0;phase_vertices=0
    for m in models:
        before=set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(Path(root)/"vegetation"/m["asset"]/"model.gltf"))
        new=set(bpy.data.objects)-before
        if m["asset"]=="scots_pine_v1":
            meshes=[o for o in new if o.type=="MESH"]
            if not meshes or any(o.type not in ("MESH","EMPTY") or (o.parent is not None and o.parent not in new) for o in new):raise RuntimeError("unexpected mature tree hierarchy")
            faces+=sum(len(o.data.polygons) for o in meshes)
            if faces>2500000:raise RuntimeError("model polygon budget")
            bpy.context.view_layer.update()
            points=[o.matrix_world@Vector(v) for o in meshes for v in o.bound_box]
            lo=Vector(tuple(min(v[i] for v in points) for i in range(3)))
            hi=Vector(tuple(max(v[i] for v in points) for i in range(3)))
            height=hi.z-lo.z
            if not math.isfinite(height) or height<.001:raise RuntimeError("invalid mature tree bounds")
            collection=bpy.data.collections.new("Source mature Scots pine")
            collection.instance_offset=((lo.x+hi.x)/2,(lo.y+hi.y)/2,lo.z)
            for o in new:
                if o.animation_data:o.animation_data_clear()
                for old in list(o.users_collection):old.objects.unlink(o)
                collection.objects.link(o)
            for x,y,z,h,angle in m["placements"]:
                inst=bpy.data.objects.new("mature Scots pine instance",None)
                inst.instance_type="COLLECTION";inst.instance_collection=collection
                inst.location=(x,y,z);inst.scale=(h/height,)*3;inst.rotation_euler.z=angle
                scene.collection.objects.link(inst);count+=1
            mesh_count+=len(meshes);variant_count+=1
            continue
        if not new or any(o.type!="MESH" or o.parent is not None for o in new):
            raise RuntimeError("unexpected source plant hierarchy")
        by_name={o.name:o for o in new}
        names=variant_names(m["asset"],list(by_name))
        faces+=sum(len(o.data.polygons) for o in new)
        if faces>2500000:raise RuntimeError("model polygon budget")
        bpy.context.view_layer.update()
        variants=[]
        for name in names:
            o=by_name[name]
            points=[o.matrix_world@Vector(v) for v in o.bound_box]
            lo=Vector(tuple(min(v[i] for v in points) for i in range(3)))
            hi=Vector(tuple(max(v[i] for v in points) for i in range(3)))
            height=hi.z-lo.z
            if not math.isfinite(height) or height<.001:raise RuntimeError("invalid vegetation bounds")
            keys=None
            if m.get("wind",0)>0:
                if o.data.users>1:o.data=o.data.copy()
                if o.data.shape_keys:raise RuntimeError("unexpected source shape keys")
                mat=o.matrix_world.copy();inv=mat.to_3x3().inverted()
                mask=None
                if m["asset"]=="pine_sapling_small":
                    mask=foliage_vertices((o.data.materials[q.material_index].name,tuple(q.vertices)) for q in o.data.polygons)
                    fixed_wood+=len(o.data.vertices)-len(mask)
                basis=o.shape_key_add(name="OPSIS rooted basis")
                key_x=o.shape_key_add(name="OPSIS wind X")
                key_y=o.shape_key_add(name="OPSIS wind Y")
                for i,vert in enumerate(basis.data):
                    z=(mat@vert.co).z
                    weight=wind_weight((z-lo.z)/height)
                    if mask is not None and i not in mask:weight=0
                    if weight==0:root_vertices+=1
                    dx=m["wind"]*height*weight
                    key_x.data[i].co=vert.co+inv@Vector((dx,0,0))
                    key_y.data[i].co=vert.co+inv@Vector((0,dx,0))
                    if weight==0 and (key_x.data[i].co!=vert.co or key_y.data[i].co!=vert.co):
                        raise RuntimeError("fixed plant vertex moved")
                for key in (key_x,key_y):key.slider_min=-1.;key.slider_max=1.
                keys=(key_x,key_y,len(wind_keys)*.73)
                wind_keys.append(keys)
            collection=bpy.data.collections.new("Source "+name)
            collection.instance_offset=((lo.x+hi.x)/2,(lo.y+hi.y)/2,lo.z)
            if o.animation_data:o.animation_data_clear()
            for old in list(o.users_collection):old.objects.unlink(o)
            collection.objects.link(o)
            groups=[collection]
            if keys is not None and m["asset"] in ("fern_02","grass_medium_01","dandelion_01"):
                for group in (1,2):
                    phase_vertices+=len(o.data.vertices)
                    if phase_vertices>650000:raise RuntimeError("wind phase memory budget")
                    duplicate=o.copy();duplicate.data=o.data.copy()
                    shape_keys=duplicate.data.shape_keys
                    if shape_keys is None or shape_keys==o.data.shape_keys:raise RuntimeError("phase keys not independent")
                    variant=bpy.data.collections.new("Source "+name+" phase "+str(group))
                    variant.instance_offset=collection.instance_offset
                    variant.objects.link(duplicate);groups.append(variant);phase_copies+=1
                    wind_keys.append((shape_keys.key_blocks["OPSIS wind X"],shape_keys.key_blocks["OPSIS wind Y"],keys[2]+phase_angle(group)))
            variants.append((groups,height))
        for ordinal,(x,y,z,h,angle) in enumerate(m["placements"]):
            groups,height=variants[variant_index(x,y,ordinal,len(variants))]
            collection=groups[phase_group(x,y)%len(groups)]
            inst=bpy.data.objects.new(m["asset"]+" instance",None)
            inst.instance_type="COLLECTION";inst.instance_collection=collection
            inst.location=(x,y,z);inst.scale=(h/height,)*3;inst.rotation_euler.z=angle
            scene.collection.objects.link(inst);count+=1
        mesh_count+=len(new);variant_count+=len(variants)
    return {"vegetationInstances":count,"vegetationSourceMeshes":mesh_count,"vegetationSourcePolygons":faces,"vegetationVariants":variant_count,"rootedWindMeshes":len(wind_keys),"fixedRootVertices":root_vertices,"fixedWoodVertices":fixed_wood,"spatialWindCopies":phase_copies,"spatialWindVertices":phase_vertices},wind_keys

def wind_frame(keys,k,n):
    angle=2*math.pi*k/n
    for x,y,phase in keys:
        x.value=.68*math.sin(2*angle+phase)+.25*math.sin(3*angle+phase*.6)
        y.value=.42*math.cos(angle+phase)+.15*math.sin(4*angle+phase)
