"""Blender-only static collection instancing for verified local glTF vegetation."""
import bpy,math
from mathutils import Vector
from pathlib import Path

def install(scene,models,root):
    count=0;mesh_count=0;faces=0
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
    return {"vegetationInstances":count,"vegetationSourceMeshes":mesh_count,"vegetationSourcePolygons":faces}
