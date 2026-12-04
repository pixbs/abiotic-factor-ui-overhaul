"""
Runs INSIDE the Abiotic Factor Mod Editor (headless), started by run_ue_export_player3d.ps1. Read-only: nothing is saved.
Exports what a web viewer needs to redraw the inventory character pane (W_Inventory_3DCharacter) in 3D:

  <part>.fbx       ABF_P3D_ANIM exported with the part's skeletal mesh as preview mesh: mesh + skeleton + animation
  (textures: scene.json lists them; the pictures come from tools/extract_textures.py)
  materials/*.t3d  the parts' materials (graph) and their parents, for which texture feeds which input
  scene.json       parts, materials and their parameters, the pane camera and light (CharacterPane_RenderTarget,
                   CharacterPane_SpotLight), every light of the player, bone world locations at ABF_P3D_TIME
                   (to check the axis conversion of the FBX/glTF chain), and "rig": the attach chain and relative
                   transform of the pane's SpringArm, camera and light, with the arm's settings (the game turns the arm)
"""
import json
import os
import traceback

import unreal

OUT = os.environ["ABF_P3D_OUT"]
ANIM = os.environ.get("ABF_P3D_ANIM", "/Game/Animations/Characters/Scientist/ThirdPerson/Retargeted/Anim_Player_Idlert")
TIME = float(os.environ.get("ABF_P3D_TIME", "0"))
PARTS = ("CharacterMesh0", "TorsoMesh", "PantsMesh", "HairMesh", "HeadAccessoryMesh", "BeardMesh",
         "Armor_Torso", "Armor_Arms", "Armor_Legs", "Armor_Helmet", "Armor_Suit")
LIGHT = ("intensity", "intensity_units", "light_color", "inner_cone_angle", "outer_cone_angle", "attenuation_radius",
         "use_inverse_squared_falloff", "light_falloff_exponent", "source_radius", "soft_source_radius", "source_length",
         "use_temperature", "temperature", "cast_shadows", "indirect_lighting_intensity", "specular_scale")
CAPTURE = ("fov_angle", "capture_source", "projection_type", "ortho_width", "show_flag_settings")
RIG = ("SpringArm", "CharacterPane_RenderTarget", "CharacterPane_SpotLight")
ARM = ("target_arm_length", "socket_offset", "target_offset", "do_collision_test", "use_pawn_control_rotation",
       "inherit_pitch", "inherit_yaw", "inherit_roll", "enable_camera_lag", "enable_camera_rotation_lag",
       "camera_lag_speed", "camera_rotation_lag_speed", "absolute_rotation", "absolute_location")
MEL = unreal.MaterialEditingLibrary
result = {"log": [], "parts": {}, "materials": {}, "textures": {}, "lights": {}}
log = result["log"].append


def plain(v):
    """Editor value -> JSON value."""
    if isinstance(v, (bool, int, float, str)) or v is None:
        return v
    if isinstance(v, unreal.EnumBase):
        return str(v.name)
    if isinstance(v, (unreal.Vector, unreal.Rotator, unreal.LinearColor, unreal.Color)):
        return {k: getattr(v, k) for k in ("x", "y", "z", "roll", "pitch", "yaw", "r", "g", "b", "a") if hasattr(v, k)}
    if isinstance(v, unreal.Object):
        return v.get_path_name()
    if isinstance(v, (list, tuple, unreal.Array)):
        return [plain(x) for x in v]
    return str(v)


def frame(comp):
    """World location, forward and up of a scene component (UE world: cm, X forward, Y right, Z up)."""
    return {"location": plain(comp.get_world_location()), "forward": plain(comp.get_forward_vector()),
            "up": plain(comp.get_up_vector()), "rotation": plain(comp.get_world_rotation()),
            "scale": plain(comp.get_world_scale())}


def export(obj, filename, exporter, options=None):
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    t = unreal.AssetExportTask()
    for k, v in (("object", obj), ("filename", filename), ("automated", True), ("prompt", False),
                 ("replace_identical", True), ("exporter", exporter)):
        t.set_editor_property(k, v)
    if options:
        t.set_editor_property("options", options)
    ok = unreal.Exporter.run_asset_export_task(t)
    errors = list(t.get_editor_property("errors"))
    if not ok or errors or not os.path.exists(filename):
        raise RuntimeError("export failed: %s %s %s" % (obj.get_path_name(), ok, errors))


def add_texture(tex):
    """Cooked textures carry no source data to export: the pictures come from tools/extract_textures.py."""
    path = tex.get_path_name()
    if path not in result["textures"]:
        result["textures"][path] = {"class": tex.get_class().get_name(), "filter": plain(tex.get_editor_property("filter")),
                                    "lod_group": plain(tex.get_editor_property("lod_group")),
                                    "mip_gen_settings": plain(tex.get_editor_property("mip_gen_settings")),
                                    "srgb": tex.get_editor_property("srgb"),
                                    "compression": plain(tex.get_editor_property("compression_settings")),
                                    **({"address_x": plain(tex.get_editor_property("address_x")),
                                        "address_y": plain(tex.get_editor_property("address_y"))} if isinstance(tex, unreal.Texture2D) else {})}
    return path


def add_material(mat):
    """Material or instance: parameters as the instance chain resolves them, used textures, T3D of the whole chain."""
    path = mat.get_path_name()
    if path in result["materials"]:
        return path
    info = result["materials"][path] = {"class": mat.get_class().get_name()}
    export(mat, os.path.join(OUT, "materials", mat.get_name() + ".t3d"), unreal.ObjectExporterT3D())
    if isinstance(mat, unreal.MaterialInstance):
        info["parent"] = add_material(mat.get_editor_property("parent"))
        info["scalars"] = {str(n): MEL.get_material_instance_scalar_parameter_value(mat, n) for n in MEL.get_scalar_parameter_names(mat)}
        info["vectors"] = {str(n): plain(MEL.get_material_instance_vector_parameter_value(mat, n)) for n in MEL.get_vector_parameter_names(mat)}
        info["switches"] = {str(n): MEL.get_material_instance_static_switch_parameter_value(mat, n) for n in MEL.get_static_switch_parameter_names(mat)}
        tex = {}
        for n in MEL.get_texture_parameter_names(mat):
            t = MEL.get_material_instance_texture_parameter_value(mat, n)
            tex[str(n)] = add_texture(t) if t else None
        info["textures"] = tex
    base = mat.get_base_material()
    info["base"] = base.get_path_name()
    info["used_textures"] = [add_texture(t) for t in MEL.get_used_textures(base if isinstance(mat, unreal.MaterialInstance) else mat) if t]
    info["blend_mode"] = plain(base.get_editor_property("blend_mode"))
    info["shading_model"] = plain(base.get_editor_property("shading_model"))
    info["two_sided"] = base.get_editor_property("two_sided")
    return path


try:
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).new_level("/Temp/Player3DLevel")
    spawn = unreal.EditorLevelLibrary.spawn_actor_from_class
    player = spawn(unreal.load_object(None, "/Game/Blueprints/Characters/Abiotic_PlayerCharacter.Abiotic_PlayerCharacter_C"),
                   unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    comps = {c.get_name(): c for c in player.get_components_by_class(unreal.ActorComponent)}
    anim = unreal.load_asset(ANIM)
    result["anim"] = {"path": anim.get_path_name(), "length": anim.get_play_length(),
                      "frames": unreal.AnimationLibrary.get_num_frames(anim),
                      "rate": plain(unreal.AnimationLibrary.get_frame_rate(anim)) if hasattr(unreal.AnimationLibrary, "get_frame_rate") else None,
                      "skeleton": anim.get_editor_property("skeleton").get_path_name(), "time": TIME}

    cam = comps["CharacterPane_RenderTarget"]
    result["camera"] = dict(frame(cam), **{p: plain(cam.get_editor_property(p)) for p in CAPTURE})
    pp = cam.get_editor_property("post_process_settings")
    result["camera"]["post_process"] = {n[len("override_"):]: plain(pp.get_editor_property(n[len("override_"):]))
                                        for n in dir(pp) if n.startswith("override_") and pp.get_editor_property(n)}
    result["camera"]["post_process_blend_weight"] = cam.get_editor_property("post_process_blend_weight")
    rt = cam.get_editor_property("texture_target")
    result["camera"]["target"] = {"path": rt.get_path_name(), "size": [rt.get_editor_property("size_x"), rt.get_editor_property("size_y")],
                                  "format": plain(rt.get_editor_property("render_target_format"))}
    for c in player.get_components_by_class(unreal.LightComponent):
        result["lights"][c.get_name()] = dict(frame(c), cls=c.get_class().get_name(), visible=c.is_visible(),
                                              **{p: plain(c.get_editor_property(p)) for p in LIGHT if hasattr(c, p) or p in dir(c)})
    result["rig"] = {}
    for n in RIG:
        c = comps[n]
        chain, p = [], c.get_attach_parent()
        while p:
            chain.append(p.get_name())
            p = p.get_attach_parent()
        info = result["rig"][n] = dict(frame(c), cls=c.get_class().get_name(), parents=chain, socket=str(c.get_attach_socket_name()),
                                       relative_location=plain(c.get_editor_property("relative_location")),
                                       relative_rotation=plain(c.get_editor_property("relative_rotation")))
        if isinstance(c, unreal.SpringArmComponent):
            for a in ARM:
                try:
                    info[a] = plain(c.get_editor_property(a))
                except Exception as e:
                    info[a] = "unreadable: %s" % e

    for n in PARTS:
        part = comps.get(n)
        mesh = part.get_editor_property("skeletal_mesh_asset") if part else None
        if not mesh:
            continue
        mats = [add_material(m) for m in part.get_materials()]
        slots = [str(s.get_editor_property("material_slot_name")) for s in mesh.get_editor_property("materials")]
        anim.set_preview_skeletal_mesh(mesh)
        opts = unreal.FbxExportOption()
        opts.set_editor_property("export_preview_mesh", True)
        opts.set_editor_property("export_morph_targets", False)
        fn = os.path.join(OUT, n + ".fbx")
        export(anim, fn, unreal.AnimSequenceExporterFBX(), opts)
        result["parts"][n] = dict(frame(part), mesh=mesh.get_path_name(), materials=mats, slots=slots, file=n + ".fbx",
                                  leader=plain(part.get_editor_property("leader_pose_component")))
        log("%s: %s" % (n, mesh.get_name()))

    # bone world locations of the posed head mesh at TIME, the reference for the axis conversion check
    k = spawn(unreal.SkeletalMeshActor, comps["CharacterMesh0"].get_world_location(), comps["CharacterMesh0"].get_world_rotation()).get_component_by_class(unreal.SkeletalMeshComponent)
    k.set_animation_mode(unreal.AnimationMode.ANIMATION_SINGLE_NODE)
    k.override_animation_data(anim, False, False, TIME, 0.0)
    k.set_skeletal_mesh_asset(comps["CharacterMesh0"].get_editor_property("skeletal_mesh_asset"))
    k.set_position(TIME, False)
    result["bones"] = {str(k.get_bone_name(i)): plain(k.get_socket_location(k.get_bone_name(i))) for i in range(k.get_num_bones())}
except Exception:
    result["error"] = traceback.format_exc()
json.dump(result, open(os.path.join(OUT, "scene.json"), "w"), indent=1)
