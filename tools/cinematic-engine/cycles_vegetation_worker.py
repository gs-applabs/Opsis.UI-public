"""Blender-only static collection instancing for verified local glTF vegetation."""
import bpy,math
from nature_catalog import wind_weight
from mathutils import Vector
from pathlib import Path

def install(scene,models,root):
    count=0;mesh_count=0;faces=0;wind_keys=[];root_vertices=0
    for m in models:
        before=set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(Path(root)/"vegetation"/m["asset"]/"model.gltf"))
        new=set(bpy.data.objects)-before
        meshes=[o for o in new if o.type=="MESH"]
        if not meshes or any(o.type not in ("EMPTY","MESH") for o in new):raise RuntimeError("invalid imported model")
        faces+=sum(len(o.data.polygons) for o in meshes)
        if faces>2500000:raise RuntimeError("model polygon budget")
        bpy.context.view_layer.update()
        points=[o.matrix_world@Vector(v) for o in meshes for v in o.bound_box]
        lo=Vector(tuple(min(v[i] for v in points) for i in range(3)))
        hi=Vector(tuple(max(v[i] for v in points) for i in range(3)))
        height=hi.z-lo.z
        if not math.isfinite(height) or height<.001:raise RuntimeError("invalid vegetation bounds")
        # Shared shape keys bend only approved herbaceous models. Keep root
        # coordinates invariant and never attach wind to a tree or the terrain.
        if m.get("wind",0)>0:
            for o in meshes:
                if o.data.users>1:o.data=o.data.copy()
                if o.data.shape_keys:raise RuntimeError("unexpected source shape keys")
                mat=o.matrix_world.copy();inv=mat.to_3x3().inverted()
                basis=o.shape_key_add(name="OPSIS rooted basis")
                key_x=o.shape_key_add(name="OPSIS wind X")
                key_y=o.shape_key_add(name="OPSIS wind Y")
                for i,vert in enumerate(basis.data):
                    z=(mat@vert.co).z
                    weight=wind_weight((z-lo.z)/height)
                    if weight==0:root_vertices+=1
                    dx=m["wind"]*height*weight
                    key_x.data[i].co=vert.co+inv@Vector((dx,0,0))
                    key_y.data[i].co=vert.co+inv@Vector((0,dx,0))
                for key in (key_x,key_y):key.slider_min=-1.;key.slider_max=1.
                wind_keys.append((key_x,key_y,len(wind_keys)*.73))
        collection=bpy.data.collections.new("Source "+m["asset"])
        collection.instance_offset=((lo.x+hi.x)/2,(lo.y+hi.y)/2,lo.z)
        for o in new:
            if o.animation_data:o.animation_data_clear()
            for c in list(o.users_collection):c.objects.unlink(o)
            collection.objects.link(o)
        for x,y,z,h,angle in m["placements"]:
            inst=bpy.data.objects.new(m["asset"]+" instance",None)
            inst.instance_type="COLLECTION";inst.instance_collection=collection
            inst.location=(x,y,z);inst.scale=(h/height,)*3;inst.rotation_euler.z=angle
            scene.collection.objects.link(inst);count+=1
        mesh_count+=len(meshes)
    return {"vegetationInstances":count,"vegetationSourceMeshes":mesh_count,"vegetationSourcePolygons":faces,"rootedWindMeshes":len(wind_keys),"fixedRootVertices":root_vertices},wind_keys

def wind_frame(keys,k,n):
    angle=2*math.pi*k/n
    for x,y,phase in keys:
        x.value=.68*math.sin(2*angle+phase)+.25*math.sin(3*angle+phase*.6)
        y.value=.42*math.cos(angle+phase)+.15*math.sin(4*angle+phase)

