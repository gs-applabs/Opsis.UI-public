"""Blender-only skeletal fauna instance; use existing Cycles worker."""
import bpy,math,hashlib,struct
from pathlib import Path

def install(scene,doc,root,frames):
    before=set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(Path(root)/(doc["asset"]+".glb")))
    objects=set(bpy.data.objects)-before
    rigs=[o for o in objects if o.type=="ARMATURE"]
    meshes=[o for o in objects if o.type=="MESH"]
    if len(rigs)!=1 or not meshes or any(o.type not in ("ARMATURE","MESH","EMPTY") for o in objects):raise RuntimeError("unexpected native bird hierarchy")
    rig=rigs[0]
    if not 8<=len(rig.pose.bones)<=256 or not any(any(m.type=="ARMATURE" and m.object==rig for m in o.modifiers) for o in meshes):raise RuntimeError("bird skin not bound")
    if sum(len(o.data.polygons) for o in meshes)>150000:raise RuntimeError("native bird mesh budget")
    anchor=bpy.data.objects.new("OPSIS bird flight root",None);scene.collection.objects.link(anchor)
    for o in objects:
        if o.parent is None:
            matrix=o.matrix_world.copy();o.parent=anchor;o.matrix_world=matrix
    # glTF importer makes one NLA track per named clip. Select only exact
    # Fly/Glide tracks, keeping the armature's action slot binding intact.
    selected=[]
    for o in objects:
        ad=o.animation_data
        if ad is None:continue
        matches=[]
        for track in ad.nla_tracks:
            track.mute=True;track.is_solo=False
            for strip in track.strips:
                names={track.name,strip.name,strip.action.name if strip.action else ""}
                if doc["clip"] in names:matches.append((track,strip))
        if matches:
            if len(matches)!=1:raise RuntimeError("ambiguous flight action")
            track,strip=matches[0]
            ad.action=None;track.mute=False
            span=float(strip.action_frame_end-strip.action_frame_start)
            if not math.isfinite(span) or span<1:raise RuntimeError("invalid flight action duration")
            strip.frame_start=1
            strip.repeat=max(1.,math.ceil((frames+1)/span))
            selected.append(o)
        elif ad.action is not None:ad.action=None
    if rig not in selected:raise RuntimeError("no active skeletal flight action; found tracks: "+str([t.name for t in rig.animation_data.nla_tracks] if rig.animation_data else []))
    return anchor,rig,{"faunaSpecies":doc["asset"],"faunaInstances":1,"faunaBones":len(rig.pose.bones),"faunaClip":doc["clip"],"faunaCredit":doc["credit"]}

def place(anchor,doc,t):
    from fauna_models import position
    loc,yaw=position(doc,t)
    anchor.location=loc;anchor.rotation_euler.z=yaw

def pose_hash(rig):
    bpy.context.view_layer.update()
    h=hashlib.sha256()
    for b in sorted(rig.pose.bones,key=lambda b:b.name):
        h.update(b.name.encode())
        h.update(struct.pack("<16f",*(x for row in b.matrix_basis for x in row)))
    return h.hexdigest()
