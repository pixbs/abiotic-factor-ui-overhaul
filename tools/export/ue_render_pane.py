"""
Runs INSIDE the Abiotic Factor Mod Editor (commandlet with -AllowCommandletRendering), started by run_ue_render_pane.ps1.
Renders the inventory character pane (W_Inventory_3DCharacter) at ABF_PANE_SCALE x the game's render target:

  camera   the player's CharacterPane_RenderTarget capture (position, FOV, capture settings), copied onto an engine
           SceneCapture2D: the player's own capture stays hidden outside the inventory
  light    CharacterPane_SpotLight
  meshes   the player's default body parts, rebuilt as plain SkeletalMeshActors with the same meshes, materials and
           transforms: the blueprint's leader-pose parts do not draw without a world tick
  pose     ABF_PANE_ANIM at ABF_PANE_TIME (default: the inventory loop, frame 0)
  source   ABF_PANE_SOURCE: another capture source (e.g. SCS_BASE_COLOR) to check one layer of the shading; default the pane's own
  flags    ABF_PANE_SHOW_OFF: show flags to turn off (comma list, e.g. AmbientOcclusion), to check what one feature adds

Writes <ABF_PANE_OUT>/player_pane_x<scale>_raw.png (alpha inverted, as the pane material reads it) and _result_pane.json.
"""
import json
import os
import traceback

import unreal

OUT = os.environ["ABF_PANE_OUT"]
SCALE = int(os.environ.get("ABF_PANE_SCALE", "4"))
ANIM = os.environ.get("ABF_PANE_ANIM", "/Game/Animations/Characters/Scientist/ThirdPerson/Retargeted/Anim_Player_Inventory_Looprt")
TIME = float(os.environ.get("ABF_PANE_TIME", "0"))
SOURCE = os.environ.get("ABF_PANE_SOURCE", "")
SHOW_OFF = [f for f in os.environ.get("ABF_PANE_SHOW_OFF", "").split(",") if f]
PARTS = ("CharacterMesh0", "TorsoMesh", "PantsMesh", "HairMesh", "HeadAccessoryMesh", "BeardMesh",
         "Armor_Torso", "Armor_Arms", "Armor_Legs", "Armor_Helmet", "Armor_Suit")
COPY = ("fov_angle", "capture_source", "projection_type", "ortho_width", "show_flag_settings", "post_process_settings",
        "post_process_blend_weight", "max_view_distance_override", "enable_clip_plane")
result = {"log": []}
log = result["log"].append

try:
    game_rt = unreal.load_asset("/Game/Blueprints/Characters/InventoryCharacterPane_RT")
    w, h = game_rt.get_editor_property("size_x"), game_rt.get_editor_property("size_y")
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).new_level("/Temp/PaneLevel")   # a fresh world has a render scene
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    spawn = unreal.EditorLevelLibrary.spawn_actor_from_class
    player = spawn(unreal.load_object(None, "/Game/Blueprints/Characters/Abiotic_PlayerCharacter.Abiotic_PlayerCharacter_C"),
                   unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    comps = {c.get_name(): c for c in player.get_components_by_class(unreal.ActorComponent)}
    src = comps["CharacterPane_RenderTarget"]
    comps["CharacterPane_SpotLight"].set_visibility(True, False)
    anim = unreal.load_asset(ANIM)

    cap = spawn(unreal.SceneCapture2D, src.get_world_location(), src.get_world_rotation()).get_component_by_class(unreal.SceneCaptureComponent2D)
    for p in COPY:
        cap.set_editor_property(p, src.get_editor_property(p))
    cap.set_editor_property("capture_every_frame", False)
    if SOURCE:
        cap.set_editor_property("capture_source", getattr(unreal.SceneCaptureSource, SOURCE))
    if SHOW_OFF:
        cap.set_editor_property("show_flag_settings", list(cap.get_editor_property("show_flag_settings")) +
                                [unreal.EngineShowFlagsSetting(show_flag_name=f, enabled=False) for f in SHOW_OFF])
    cap.set_editor_property("primitive_render_mode", unreal.SceneCapturePrimitiveRenderMode.PRM_USE_SHOW_ONLY_LIST)

    for n in PARTS:
        part = comps.get(n)
        mesh = part.get_editor_property("skeletal_mesh_asset") if part else None
        if not mesh:
            continue
        k = spawn(unreal.SkeletalMeshActor, part.get_world_location(), part.get_world_rotation()).get_component_by_class(unreal.SkeletalMeshComponent)
        k.set_animation_mode(unreal.AnimationMode.ANIMATION_SINGLE_NODE)
        k.override_animation_data(anim, False, False, TIME, 0.0)
        k.set_skeletal_mesh_asset(mesh)   # registering evaluates the single-node pose once
        for i, m in enumerate(part.get_materials()):
            k.set_material(i, m)
        k.set_position(TIME, False)
        part.set_visibility(False, False)
        cap.show_only_component(k)
        log("%s: %s" % (n, mesh.get_name()))

    rt = unreal.RenderingLibrary.create_render_target2d(world, w * SCALE, h * SCALE, unreal.TextureRenderTargetFormat.RTF_RGBA8_SRGB,
                                                        unreal.LinearColor(0, 0, 0, 1), False)
    cap.set_editor_property("texture_target", rt)
    cap.capture_scene()
    unreal.RenderingLibrary.export_render_target(world, rt, OUT, "player_pane_x%d_raw.png" % SCALE)
    log("%dx%d, %s at %.2f, %s, off: %s" % (w * SCALE, h * SCALE, anim.get_name(), TIME, cap.get_editor_property("capture_source"), SHOW_OFF))
except Exception:
    result["error"] = traceback.format_exc()
json.dump(result, open(os.path.join(OUT, "_result_pane.json"), "w"), indent=1)
