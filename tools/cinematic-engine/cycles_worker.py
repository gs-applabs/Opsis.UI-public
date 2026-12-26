"""Run exclusively inside Blender; public bpy API and original scene construction."""
import bpy,json,sys,math,hashlib,struct
from mathutils import Vector
from pathlib import Path
job,png,evidence,device,width,height,samples=sys.argv[sys.argv.index("--")+1:]
doc=json.loads(Path(job).read_text(encoding="utf-8"));animation=doc.pop('animation',None)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene;scene.render.engine="CYCLES"
scene.cycles.samples=int(samples);scene.cycles.max_bounces=12;scene.cycles.transmission_bounces=8
scene.cycles.device="CPU";selected=[]
if device=="HIP":
    prefs=bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type="HIP";prefs.get_devices()
    for d in prefs.devices:
        d.use=d.type=="HIP"
        if d.use:selected.append(d.name)
    if not selected:raise RuntimeError("no compatible HIP device")
    scene.cycles.device="GPU"
elif device!="CPU":raise ValueError("unknown device")
scene.render.resolution_x=int(width);scene.render.resolution_y=int(height);scene.render.resolution_percentage=100
scene.render.threads_mode="FIXED";scene.render.threads=2
scene.render.image_settings.file_format="PNG";scene.render.filepath=png
scene.world=bpy.data.worlds.new("OPSIS world");scene.world.use_nodes=True
scene.world.node_tree.nodes["Background"].inputs["Color"].default_value=(.2,.2,.2,1);scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value=.4
if "environment" in doc:
    e=doc["environment"]
    bg=scene.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value=(*e["color"],1)
    bg.inputs["Strength"].default_value=e["strength"]
    if e.get("skyGradient"):
        nodes=scene.world.node_tree.nodes;links=scene.world.node_tree.links
        direction=nodes.new("ShaderNodeTexCoord");separate=nodes.new("ShaderNodeSeparateXYZ")
        ramp=nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position=0
        ramp.color_ramp.elements[0].color=(.76,.66,.48,1)
        ramp.color_ramp.elements[1].position=.72
        ramp.color_ramp.elements[1].color=(*e["color"],1)
        links.new(direction.outputs["Normal"],separate.inputs[0])
        links.new(separate.outputs["Z"],ramp.inputs[0])
        links.new(ramp.outputs["Color"],bg.inputs["Color"])
    sun=bpy.data.lights.new("Directional daylight","SUN")
    sun.energy=e["sunEnergy"];sun.color=e["sunColor"];sun.angle=math.radians(1.2)
    sunobj=bpy.data.objects.new("Directional daylight",sun);scene.collection.objects.link(sunobj)
    sunobj.rotation_euler=(-Vector(e["sunDirection"])).to_track_quat("-Z","Y").to_euler()
    scene.cycles.use_denoising=True
def point(obj,target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()
camera=bpy.data.cameras.new("camera");cam=bpy.data.objects.new("camera",camera);scene.collection.objects.link(cam);cam.location=doc["camera"]["position"];point(cam,doc["camera"]["target"]);camera.lens=45;scene.camera=cam
mesh_objects=[]
for i,o in enumerate(doc["objects"]):
    mesh=bpy.data.meshes.new("mesh-"+str(i));mesh.from_pydata(o["vertices"],[],o["faces"]);mesh.update()
    if o.get("smooth"):
        for face in mesh.polygons:face.use_smooth=True
    obj=bpy.data.objects.new("object-"+str(i),mesh);scene.collection.objects.link(obj);obj.location=o["position"];mesh_objects.append(obj)
    mat=bpy.data.materials.new("mat-"+str(i));mat.use_nodes=True;nodes=mat.node_tree.nodes;nodes.clear()
    out=nodes.new("ShaderNodeOutputMaterial");links=mat.node_tree.links
    if "pbr" in o:
        pbr=o["pbr"]
        uv=mesh.uv_layers.new(name="Scanned material UV")
        for polygon in mesh.polygons:
            for index in polygon.loop_indices:
                uv.data[index].uv=pbr["uv"][mesh.loops[index].vertex_index]
        bsdf=nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value=(*o["color"],1)
        bsdf.inputs["Roughness"].default_value=pbr["roughness"]
        bsdf.inputs["IOR"].default_value=o["ior"]
        coordinates=nodes.new("ShaderNodeTexCoord")
        for slot,item in pbr["textures"].items():
            image=bpy.data.images.load(str(Path(job).parent/item["path"]),check_existing=False)
            image.colorspace_settings.name="sRGB" if slot=="base_color" else "Non-Color"
            tex=nodes.new("ShaderNodeTexImage");tex.image=image
            links.new(coordinates.outputs["UV"],tex.inputs["Vector"])
            if slot=="base_color":
                if "tint" in pbr:
                    multiply=nodes.new("ShaderNodeMixRGB");multiply.blend_type="MULTIPLY";multiply.inputs[0].default_value=1
                    multiply.inputs[2].default_value=(*pbr["tint"],1)
                    links.new(tex.outputs["Color"],multiply.inputs[1]);links.new(multiply.outputs[0],bsdf.inputs["Base Color"])
                else:links.new(tex.outputs["Color"],bsdf.inputs["Base Color"])
            elif slot=="roughness":links.new(tex.outputs["Color"],bsdf.inputs["Roughness"])
            else:
                normal=nodes.new("ShaderNodeNormalMap");normal.space="TANGENT"
                links.new(tex.outputs["Color"],normal.inputs["Color"])
                links.new(normal.outputs["Normal"],bsdf.inputs["Normal"])
    elif "emission" in o:
        bsdf=nodes.new("ShaderNodeEmission")
        bsdf.inputs["Color"].default_value=(*o["color"],1)
        bsdf.inputs["Strength"].default_value=o["emission"]
    else:
        bsdf=nodes.new("ShaderNodeBsdfGlass" if o["glass"] else "ShaderNodeBsdfDiffuse")
        bsdf.inputs["Color"].default_value=(*o["color"],1)
        if o["glass"]:bsdf.inputs["IOR"].default_value=o["ior"];bsdf.inputs["Roughness"].default_value=.025
    links.new(bsdf.outputs[0],out.inputs["Surface"]);obj.data.materials.append(mat)
for i,l in enumerate(doc["lights"]):
    light=bpy.data.lights.new("light-"+str(i),"POINT");light.energy=l["power"];light.shadow_soft_size=.5
    obj=bpy.data.objects.new("light-"+str(i),light);scene.collection.objects.link(obj);obj.location=l["position"]
vegetation_evidence={};wind_keys=[]
if "vegetation" in doc:
    sys.path.insert(0,str(Path(__file__).parent))
    from cycles_vegetation_worker import install,wind_frame
    vegetation_evidence,wind_keys=install(scene,doc["vegetation"],Path(job).parent)
bird=None;bird_poses=set()
if "fauna" in doc:
    sys.path.insert(0,str(Path(__file__).parent))
    from cycles_fauna_worker import install as install_bird,place as place_bird,pose_hash
    if animation:scene.render.fps=animation["fps"]
    bird,rig,bird_info=install_bird(scene,doc["fauna"],Path(job).parent,animation["frames"] if animation else 1)
    vegetation_evidence.update(bird_info)
    scene.frame_set(1);place_bird(bird,doc["fauna"],0.)
if animation is None:
    bpy.ops.render.render(write_still=True)
    rendered=1
else:
    rendered=animation["frames"]
    moving={t["object"] for t in animation["tracks"]}
    static_meshes=[o for i,o in enumerate(mesh_objects) if i not in moving]
    static_instances=sorted((o for o in scene.objects if o.instance_type=="COLLECTION"),key=lambda o:o.name)
    def static_signature():
        bpy.context.view_layer.update()
        h=hashlib.sha256()
        for obj in [cam,*static_meshes,*static_instances]:
            h.update(obj.name.encode())
            h.update(struct.pack("<16f",*(x for row in obj.matrix_world for x in row)))
            if obj.type=="MESH":
                for vert in obj.data.vertices:h.update(struct.pack("<3f",*vert.co))
        return h.hexdigest()
    static_before=static_signature()
    scene.render.fps=animation["fps"]
    scene.cycles.seed=0
    base=[o.location.copy() for o in mesh_objects]
    wave_base={t["object"]:[v.co.copy() for v in mesh_objects[t["object"]].data.vertices] for t in animation["tracks"] if "surfaceWave" in t}
    for k in range(rendered):
        scene.frame_set(k+1)
        if wind_keys:wind_frame(wind_keys,k,rendered)
        if bird is not None:
            place_bird(bird,doc["fauna"],k/rendered)
            bird_poses.add(pose_hash(rig))
        for track in animation["tracks"]:
            i=track["object"];angle=2*math.pi*track["cycles"]*k/rendered
            mesh_objects[i].location=base[i]+Vector(track["translation"])*math.sin(angle)
            mesh_objects[i].rotation_euler=tuple(x*angle for x in track["rotationAxes"])
            if "orbit" in track:
                q=track["orbit"];theta=angle+q["phase"];rx,ry,rz=q["radius"]
                mesh_objects[i].location=base[i]+Vector((rx*math.cos(theta),ry*math.sin(theta),rz*math.sin(2*theta+.6)))
            if "surfaceWave" in track:
                w=track["surfaceWave"];direction=Vector(w["direction"]).normalized()
                mesh=mesh_objects[i].data
                weights=w.get("weights")
                for j,(v,co) in enumerate(zip(mesh.vertices,wave_base[i])):
                    phase=2*math.pi*(co.x*direction.x+co.y*direction.y)/w["wavelength"]
                    v.co=co
                    v.co.z=co.z+(weights[j] if weights is not None else 1.)*w["amplitude"]*(.68*math.sin(phase-angle)+.32*math.sin(1.7*phase+2*angle))
                for face in mesh.polygons:face.use_smooth=True
                mesh.update()
        if static_signature()!=static_before:raise RuntimeError("static geometry or camera changed during animation")
        scene.render.filepath=str(Path(png)/f"{k:08d}.png")
        bpy.ops.render.render(write_still=True)
if bird is not None and animation is not None:
    vegetation_evidence["faunaDistinctPoses"]=len(bird_poses)
    if len(bird_poses)<2:raise RuntimeError("skeletal pose did not animate")
if animation is not None:
    vegetation_evidence.update({"staticIntegrityVerified":True,"staticSignature":static_before,"staticMeshes":len(static_meshes),"staticInstances":len(static_instances)})
Path(evidence).write_text(json.dumps({"engine":"CYCLES","device":device,"selectedHIPDevices":selected,"blenderVersion":bpy.app.version_string,"objects":len(doc["objects"]),"glassObjects":sum(o["glass"] for o in doc["objects"]),"scannedPBRObjects":sum("pbr" in o for o in doc["objects"]),"emissiveObjects":sum("emission" in o for o in doc["objects"]),"transmissionBounces":scene.cycles.transmission_bounces,"renderedFrames":rendered,**vegetation_evidence}),encoding="utf-8")
