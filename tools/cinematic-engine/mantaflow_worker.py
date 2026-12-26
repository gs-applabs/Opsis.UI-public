"""Run in Blender; construct bounded Mantaflow domains via the public bpy API."""
import bpy,json,sys,math
from mathutils import Vector
from pathlib import Path
args=sys.argv[sys.argv.index("--")+1:]
job,cache,evidence=args[:3]
render_args=args[3:]
doc=json.loads(Path(job).read_text(encoding="utf-8"))
# Resolve audit prerequisites before allocating or baking a fluid domain.
if doc.get("surface_audit",False):
    if doc["kind"]!="liquid":raise ValueError("surface audit is liquid-only")
    try:
        import numpy as np
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        from liquid_surface_audit import audit_mesh,sample_frames
    except ImportError as exc:
        raise RuntimeError("Liquid surface audit requires NumPy in Blender's own Python interpreter, not only the caller's Python") from exc
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.frame_start=1;scene.frame_end=doc["frames"];scene.render.fps=24
scene.render.threads_mode="FIXED";scene.render.threads=2

def box(name,center,size):
    bpy.ops.mesh.primitive_cube_add(size=1,location=center)
    obj=bpy.context.object;obj.name=name;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    return obj

def fluid(obj,kind):
    mod=obj.modifiers.new(name="OPSIS "+kind,type="FLUID");mod.fluid_type=kind
    bpy.context.view_layer.update()
    return mod

domain=box("OPSIS domain",[0,0,0],[4,4,4])
mod=fluid(domain,"DOMAIN");settings=mod.domain_settings
settings.domain_type="LIQUID" if doc["kind"]=="liquid" else "GAS"
settings.resolution_max=doc["resolution"];settings.cache_directory=cache
settings.cache_frame_start=1;settings.cache_frame_end=doc["frames"];settings.cache_type="ALL"
if doc["kind"]=="liquid":
    settings.use_mesh=True
else:
    settings.cache_data_format="OPENVDB"
source=box("OPSIS flow",doc["source"]["center"],doc["source"]["size"])
flow=fluid(source,"FLOW").flow_settings
flow.flow_type={"liquid":"LIQUID","smoke":"SMOKE","fire":"BOTH"}[doc["kind"]]
continuous=doc.get("liquid_flow")
flow.flow_behavior="GEOMETRY" if doc["kind"]=="liquid" and continuous is None else "INFLOW"
drain_objects=[];drain_settings=[]
if continuous is not None:
    flow.flow_source="MESH";flow.use_inflow=True;flow.use_initial_velocity=True
    flow.velocity_coord=continuous["velocity"];flow.velocity_normal=0.;flow.velocity_factor=0.
    for i,drain in enumerate(continuous["drains"]):
        obj=box("OPSIS outflow "+str(i),drain["center"],drain["size"])
        ds=fluid(obj,"FLOW").flow_settings;ds.flow_type="LIQUID";ds.flow_behavior="OUTFLOW"
        ds.flow_source="MESH";ds.use_inflow=True
        drain_objects.append(obj);drain_settings.append(ds)
    source.update_tag();bpy.context.view_layer.update()
if doc["kind"]!="liquid":
    flow.flow_source="MESH";flow.use_inflow=True;flow.volume_density=1.0;flow.density=1.0
    flow.surface_distance=1.5
    if doc["kind"]=="fire":flow.fuel_amount=1.0;flow.temperature=2.0
    source.update_tag();bpy.context.view_layer.update()
if doc["obstacle"] is not None:
    ob=box("OPSIS obstacle",doc["obstacle"]["center"],doc["obstacle"]["size"])
    fluid(ob,"EFFECTOR")
bpy.ops.object.select_all(action="DESELECT");domain.select_set(True);bpy.context.view_layer.objects.active=domain
scene.frame_set(1);bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(Path(cache).parent/"simulation.blend"))
result=bpy.ops.fluid.bake_all()
if "FINISHED" not in result:raise RuntimeError("Mantaflow bake did not finish")
info={"backend":"Mantaflow","blenderVersion":bpy.app.version_string,"kind":doc["kind"],"frames":doc["frames"],"resolution":doc["resolution"],"bakeFinished":True,"obstacle":doc["obstacle"] is not None}
if continuous is not None:
    info["liquidFlow"]={"behavior":flow.flow_behavior,"useInitialVelocity":bool(flow.use_initial_velocity),
                        "sourceEnabled":bool(flow.use_inflow),"velocity":list(flow.velocity_coord),
                        "drains":[{"behavior":ds.flow_behavior,"enabled":bool(ds.use_inflow)} for ds in drain_settings]}
if doc.get("surface_audit",False):
    samples=[]
    for k in sample_frames(doc["frames"]):
        scene.frame_set(k);bpy.context.view_layer.update()
        evaluated=domain.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh=evaluated.to_mesh()
        try:
            mesh.calc_loop_triangles()
            if len(mesh.vertices)>150000 or len(mesh.loop_triangles)>300000:raise ValueError("surface audit mesh budget")
            vertices=np.array([tuple(evaluated.matrix_world @ v.co) for v in mesh.vertices],dtype=np.float64).reshape(-1,3)
            faces=np.array([tuple(t.vertices) for t in mesh.loop_triangles],dtype=np.int64).reshape(-1,3)
            samples.append(dict(audit_mesh(vertices,faces),frame=k))
        finally:evaluated.to_mesh_clear()
    info["surfaceAudit"]={"scope":"baked mesh geometry only","volumeDefinition":"sum of absolute signed component volumes; cavities/overlaps not physical water volume","rayDirection":"world Z","samples":samples,"physicalValidation":False,"overturningCertified":False}
if render_args:
    frames,width,height,samples=render_args
    scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=int(samples);scene.cycles.seed=0
    scene.cycles.max_bounces=8;scene.cycles.transmission_bounces=6;scene.cycles.volume_bounces=2
    scene.render.resolution_x=int(width);scene.render.resolution_y=int(height);scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG";scene.render.film_transparent=False
    scene.world=bpy.data.worlds.new("OPSIS fluid world");scene.world.use_nodes=True
    bg=scene.world.node_tree.nodes["Background"];bg.inputs["Color"].default_value=(.06,.08,.12,1);bg.inputs["Strength"].default_value=.5
    source.hide_render=True
    for obj in drain_objects:obj.hide_render=True
    if doc["kind"]=="liquid":
        material=bpy.data.materials.new("OPSIS water");material.use_nodes=True
        nodes=material.node_tree.nodes;nodes.clear();glass=nodes.new("ShaderNodeBsdfGlass");out=nodes.new("ShaderNodeOutputMaterial")
        glass.inputs["Color"].default_value=(.35,.72,.92,1);glass.inputs["IOR"].default_value=1.333;glass.inputs["Roughness"].default_value=.12
        material.node_tree.links.new(glass.outputs[0],out.inputs["Surface"])
        domain.data.materials.clear();domain.data.materials.append(material)
        for poly in domain.data.polygons:poly.use_smooth=True
    else:
        material=bpy.data.materials.new("OPSIS gas");material.use_nodes=True
        nodes=material.node_tree.nodes;nodes.clear();volume=nodes.new("ShaderNodeVolumePrincipled");out=nodes.new("ShaderNodeOutputMaterial")
        volume.inputs["Density"].default_value=2.5
        density=nodes.new("ShaderNodeVolumeInfo");density_gain=nodes.new("ShaderNodeMath");density_gain.operation="MULTIPLY";density_gain.inputs[1].default_value=3
        material.node_tree.links.new(density.outputs["Density"],density_gain.inputs[0]);material.node_tree.links.new(density_gain.outputs[0],volume.inputs["Density"])
        volume.inputs["Color"].default_value=(.65,.68,.72,1)
        if "Density Attribute" in volume.inputs:volume.inputs["Density Attribute"].default_value="density"
        if doc["kind"]=="fire":
            flame=nodes.new("ShaderNodeVolumeInfo")
            gain=nodes.new("ShaderNodeMath");gain.operation="MULTIPLY";gain.inputs[1].default_value=6
            material.node_tree.links.new(flame.outputs["Flame"],gain.inputs[0]);material.node_tree.links.new(gain.outputs[0],volume.inputs["Emission Strength"])
            volume.inputs["Emission Color"].default_value=(1,.18,.025,1)
        material.node_tree.links.new(volume.outputs[0],out.inputs["Volume"])
        domain.data.materials.clear();domain.data.materials.append(material)
        # Render the baked grid explicitly rather than relying on the fluid modifier
        # to expose volume data to Cycles in a headless dependency graph.
        domain.hide_render=True
        volume_object=None
    camera=bpy.data.cameras.new("camera");cam=bpy.data.objects.new("camera",camera);scene.collection.objects.link(cam);cam.location=(6,-8,4)
    cam.rotation_euler=(Vector((0,0,-.25))-cam.location).to_track_quat("-Z","Y").to_euler();camera.lens=48;scene.camera=cam
    for i,(pos,power) in enumerate([((3,-4,5),1100),((-3,2,3),900)]):
        light=bpy.data.lights.new("fluid-light-"+str(i),"AREA");light.energy=power;light.shape="DISK";light.size=4
        obj=bpy.data.objects.new(light.name,light);scene.collection.objects.link(obj);obj.location=pos;obj.rotation_euler=(-obj.location).to_track_quat("-Z","Y").to_euler()
    # Read baked domain on each frame; never load a user-provided blend or cache.
    samples_info=[]
    for k in range(1,doc["frames"]+1):
        scene.frame_set(k);bpy.context.view_layer.update()
        item={"frame":k}
        evaluated=domain.evaluated_get(bpy.context.evaluated_depsgraph_get())
        if doc["kind"]=="liquid":
            mesh=evaluated.to_mesh()
            try:item["meshVertices"]=len(mesh.vertices);item["meshPolygons"]=len(mesh.polygons)
            finally:evaluated.to_mesh_clear()
        else:
            paths=sorted(Path(cache,"data").glob(f"*{k:04d}.vdb"))
            if not paths:raise RuntimeError("no baked OpenVDB frame "+str(k))
            # Prefer the combined data file; require density rather than selecting a
            # velocity-only file or claiming a missing volume rendered.
            if volume_object is not None:
                old=volume_object.data;bpy.data.objects.remove(volume_object,do_unlink=True);bpy.data.volumes.remove(old)
            vdb=None
            for path in paths:
                candidate=bpy.data.volumes.new("OPSIS baked frame "+str(k));candidate.filepath=str(path)
                candidate.grids.load()
                grids=[grid.name for grid in candidate.grids]
                if "density" in grids:
                    vdb=candidate;break
                bpy.data.volumes.remove(candidate)
            if vdb is None:raise RuntimeError("no density grid in frame "+str(k)+": "+str(paths))
            if doc["kind"]=="fire" and "flame" not in grids:raise RuntimeError("missing flame grid")
            volume_object=bpy.data.objects.new("OPSIS volume "+str(k),vdb);scene.collection.objects.link(volume_object)
            vdb.materials.append(material)
            bpy.context.view_layer.update()
            bounds=list(volume_object.bound_box)
            if k==1:
                lo=[min(pt[i] for pt in bounds) for i in range(3)];hi=[max(pt[i] for pt in bounds) for i in range(3)]
                span=[hi[i]-lo[i] for i in range(3)]
                if any(x<=0 for x in span):raise RuntimeError("invalid VDB domain bounds")
                # Map the full baked grid's bounds to the 4-unit centered domain.
                scale=[4/x for x in span];offset=[-(lo[i]+hi[i])*.5*scale[i] for i in range(3)]
            volume_object.scale=scale;volume_object.location=offset
            import hashlib
            item["vdbSHA256"]=hashlib.sha256(path.read_bytes()).hexdigest();item["vdbBytes"]=path.stat().st_size
            item["vdbFile"]=path.name;item["grids"]=grids;item["volumeBounds"]=[list(pt) for pt in bounds]
            item["volumeScale"]=scale;item["volumeOffset"]=offset
            bpy.context.view_layer.update()
        samples_info.append(item)
        scene.render.filepath=str(Path(frames)/f"{k-1:08d}.png")
        bpy.ops.render.render(write_still=True)
    info.update({"renderedFrames":doc["frames"],"renderEngine":"CYCLES","renderDevice":"CPU","fluidSamples":samples_info})
Path(evidence).write_text(json.dumps(info),encoding="utf-8")
