"""
Runs inside Blender (background), started by run_player3d_glb.ps1:
    blender --background --factory-startup --python tools/export/blender_player3d.py -- <Player3D dir>
Joins the part FBXs written by ue_export_player3d.py (each: skeletal mesh + skeleton + animation) into <dir>/player.glb:
  placement  each armature hangs under an empty "<part>_place" at the component's location: the FBX holds mesh space, and the
             importer turns the root bone into the armature object, whose transform the animation drives
  materials  slot i gets the component's material i (scene.json), named as in Unreal: components override mesh slots
  frames     the importer reads the FBX frame rate; the Unreal exporter writes one key past the end (last two keys equal),
             so the exported range ends where the animation's play length does
Checks the axis chain: the posed CharacterMesh0 bones must land where Unreal put them (scene.json "bones"),
mapped UE (x, y, z) cm -> Blender (x, -y, z) m: the Unreal FBX exporter mirrors Y, the importer scales cm to m.
"""
import json
import os
import sys

import bpy
from mathutils import Vector

D = sys.argv[sys.argv.index("--") + 1]
scene = json.load(open(os.path.join(D, "scene.json")))
bpy.ops.wm.read_factory_settings(use_empty=True)


def ue_to_blender(v):
    return Vector((v["x"], -v["y"], v["z"])) * 0.01


report = {"parts": {}}
for name, part in scene["parts"].items():
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=os.path.join(D, part["file"]))
    new = [o for o in bpy.data.objects if o not in before]
    arm = [o for o in new if o.type == "ARMATURE"]
    meshes = [o for o in new if o.type == "MESH"]
    if len(arm) != 1 or not meshes:
        raise RuntimeError("%s: expected one armature and meshes, got %s" % (name, [(o.name, o.type) for o in new]))
    arm = arm[0]
    arm.name = name
    place = bpy.data.objects.new(name + "_place", None)
    bpy.context.scene.collection.objects.link(place)
    place.location = ue_to_blender(part["location"])
    if abs(part["rotation"]["roll"]) + abs(part["rotation"]["pitch"]) + abs(part["rotation"]["yaw"]) > 0.01 or part["scale"] != {"x": 1.0, "y": 1.0, "z": 1.0}:
        raise RuntimeError("%s: component rotation/scale not handled: %s %s" % (name, part["rotation"], part["scale"]))
    arm.parent = place
    if len(meshes) != 1 or len(meshes[0].material_slots) != len(part["materials"]):
        raise RuntimeError("%s: %d meshes, slots %s vs component materials %s" % (name, len(meshes), [s.name for m in meshes for s in m.material_slots], part["materials"]))
    mesh = meshes[0]
    mesh.name = name + "_mesh"
    fbx_names = [s.material.name for s in mesh.material_slots]
    for slot, path in zip(mesh.material_slots, part["materials"]):
        ue = path.rsplit(".", 1)[-1]
        slot.material = bpy.data.materials.get(ue) or bpy.data.materials.new(ue)
        slot.material.name = ue
    act = arm.animation_data.action if arm.animation_data else None
    report["parts"][name] = {"action": act.name if act else None, "frames": list(act.frame_range) if act else None,
                             "fbx_materials": fbx_names, "materials": [s.material.name for s in mesh.material_slots]}

fps = bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
report["fps"] = fps
for o in bpy.data.objects:
    if o.type == "ARMATURE":
        o.animation_data.action.name = "Idle"   # one glTF animation for all parts
first = min(int(p["frames"][0]) for p in report["parts"].values())
bpy.context.scene.frame_start = first
bpy.context.scene.frame_end = first + int(round(scene["anim"]["length"] * fps))
report["frame_range"] = [bpy.context.scene.frame_start, bpy.context.scene.frame_end]
# axis check at the exported time
head = bpy.data.objects["CharacterMesh0"]
act = head.animation_data.action
bpy.context.scene.frame_set(int(round(act.frame_range[0] + scene["anim"]["time"] * fps)))
bpy.context.view_layer.update()
errs = []
for bone, loc in scene["bones"].items():
    if bone.startswith("VB "):   # Unreal virtual bones: not in the skeleton's bone tree, not exported
        continue
    pb = head.pose.bones.get(bone)
    pos = head.matrix_world.translation if bone == head.name or bone == "root" else (head.matrix_world @ pb.head if pb else None)
    errs.append((bone, None if pos is None else (pos - ue_to_blender(loc)).length))
missing = [b for b, e in errs if e is None]
worst = max((e, b) for b, e in errs if e is not None)
report["axis_check"] = {"bones": len(errs), "missing": missing, "worst_m": worst[0], "worst_bone": worst[1]}
if missing or worst[0] > 0.001:
    json.dump(report, open(os.path.join(D, "_glb.json"), "w"), indent=1)
    raise RuntimeError("axis check failed: %s" % report["axis_check"])

for m in bpy.data.materials:
    if m.users == 0:
        bpy.data.materials.remove(m)
bpy.ops.export_scene.gltf(filepath=os.path.join(D, "player.glb"), export_format="GLB", export_animations=True,
                          export_frame_range=True, export_materials="EXPORT", export_image_format="NONE", export_yup=True)
report["glb_bytes"] = os.path.getsize(os.path.join(D, "player.glb"))
json.dump(report, open(os.path.join(D, "_glb.json"), "w"), indent=1)
