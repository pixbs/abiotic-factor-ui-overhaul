"""
Runs INSIDE the Abiotic Factor Mod Editor (commandlet with -AllowCommandletRendering), started by run_ue_render_item.ps1.
Renders the crafting preview of one item (W_Inventory_CraftingArea.CraftingImage3D) at ABF_ITEM_SCALE x the game's render target:

  mesh     the item row's DeployHologramMesh if set, else WorldStaticMesh (W_Inventory_CraftingArea.txt blocks 2190/2242/2348)
  placing  3D_ItemDisplay_BP's own "Calculate Offset", with CosmeticRow = Conv_GlobalItemToItemCosmetic(item)
  camera   the actor's Item_RenderTarget capture, copied onto an engine SceneCapture2D showing only the actor
  turn     ABF_ITEM_YAW degrees on the Rotator (ReceiveTick spins it; 0 = the frame it starts on)

Writes <ABF_ITEM_OUT>/item_<row>_x<scale>_raw.png (alpha inverted, as M_3D_ItemDisplay_RT reads it) and _result_item.json.
"""
import json
import os
import traceback

import unreal

OUT = os.environ["ABF_ITEM_OUT"]
SCALE = int(os.environ.get("ABF_ITEM_SCALE", "4"))
ROW = os.environ.get("ABF_ITEM_ROW", "shiv")
YAW = float(os.environ.get("ABF_ITEM_YAW", "0"))
COPY = ("fov_angle", "capture_source", "projection_type", "ortho_width", "show_flag_settings", "post_process_settings",
        "post_process_blend_weight", "max_view_distance_override", "enable_clip_plane")
result = {"log": []}
log = result["log"].append


def find_asset(name):
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    hits = [a for a in reg.get_assets_by_path("/Game", recursive=True) if str(a.asset_name) == name]
    if len(hits) != 1:
        raise RuntimeError("%s: %d assets" % (name, len(hits)))
    return hits[0].get_asset()


def column(dt, name):
    lib = unreal.DataTableFunctionLibrary
    return dict(zip([str(n) for n in lib.get_data_table_row_names(dt)], lib.get_data_table_column_as_string(dt, name)))


try:
    items = find_asset("ItemTable_Global")
    holo, world_mesh, variant = (column(items, c)[ROW] for c in ("DeployHologramMesh", "WorldStaticMesh", "TextureVariant"))
    log("row %s: DeployHologramMesh=%s WorldStaticMesh=%s TextureVariant=%s" % (ROW, holo, world_mesh, variant))
    if variant not in ("(RowName=\"\")", "(RowName=\"None\")"):
        raise RuntimeError("texture variants are not applied by this script yet: " + variant)
    mesh_path = holo if holo not in ("", "None") else world_mesh
    mesh = unreal.load_asset(mesh_path.strip("\"'"))

    game_rt = unreal.load_asset("/Game/Blueprints/Environment/Special/3DItem_RenderTarget")
    w, h = game_rt.get_editor_property("size_x"), game_rt.get_editor_property("size_y")
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).new_level("/Temp/ItemLevel")
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    spawn = unreal.EditorLevelLibrary.spawn_actor_from_class
    disp = spawn(unreal.load_object(None, "/Game/Blueprints/Environment/Special/3D_ItemDisplay_BP.3D_ItemDisplay_BP_C"),
                 unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    comps = {c.get_name(): c for c in disp.get_components_by_class(unreal.ActorComponent)}
    log("components: %s" % sorted("%s:%s" % (n, c.get_class().get_name()) for n, c in comps.items()))
    for c in comps.values():
        if isinstance(c, unreal.LightComponentBase):
            c.set_visibility(True, False)

    smc = comps["StaticMesh"]
    smc.set_static_mesh(mesh)
    # "Calculate Offset" (3D_ItemDisplay_BP.txt): GetItemCosmeticRow(CosmeticRow) -> path 0 and OverrideInventory3DOrientation:
    # block 178 places from the row; path 0 without override, or path 1: block 441 fits the mesh bounds (reads no row data).
    # CosmeticRow cannot be set from Python, so block 178 is done here and block 441 runs in the blueprint on its default row.
    handle = unreal.GlobalItemRowHandle()
    handle.set_editor_property("row_name", ROW)
    get_row = unreal.ItemCosmeticHandleFunctionLibrary.get_item_cosmetic_row
    data, path_enum = get_row(unreal.ItemFunctionLibrary.conv_global_item_to_item_cosmetic(handle))
    path = path_enum.value   # the blueprint compares the byte value
    log("cosmetic row path %s (%s), override %s" % (path, path_enum, data.get_editor_property("override_inventory3d_orientation") if path == 0 else "-"))
    if path == 0 and data.get_editor_property("override_inventory3d_orientation"):
        comps["Rotator"].set_relative_location(data.get_editor_property("inventory3d_location"), False, True)
        comps["Rotator"].set_relative_rotation(unreal.Rotator(0, 0, 0), False, False)
        smc.set_relative_rotation(data.get_editor_property("inventory3d_rotation"), False, False)
        smc.set_relative_location(unreal.Vector(0, 0, 0), False, False)
    elif path in (0, 1):
        default_path = get_row(disp.get_editor_property("CosmeticRow"))[1].value
        if default_path != 1:
            raise RuntimeError("an empty cosmetic row gives path %s, not 1: block 441 would not run" % default_path)
        disp.call_method("Calculate Offset")
    else:
        raise RuntimeError("cosmetic row path %s: the game places nothing" % path)
    comps["Rotator"].add_world_rotation(unreal.Rotator(0, 0, YAW), False, False)   # MakeRotator(Roll, Pitch, Yaw)
    log("mesh %s at %s, rotator at %s" % (mesh.get_name(), smc.get_world_transform(), comps["Rotator"].get_world_transform()))

    src = comps["Item_RenderTarget"]
    cap = spawn(unreal.SceneCapture2D, src.get_world_location(), src.get_world_rotation()).get_component_by_class(unreal.SceneCaptureComponent2D)
    for p in COPY:
        cap.set_editor_property(p, src.get_editor_property(p))
    cap.set_editor_property("capture_every_frame", False)
    cap.set_editor_property("primitive_render_mode", unreal.SceneCapturePrimitiveRenderMode.PRM_USE_SHOW_ONLY_LIST)
    cap.set_editor_property("show_only_actors", [disp])   # ReceiveBeginPlay: Item_RenderTarget.ShowOnlyActors = [Self]
    smc.set_editor_property("owner_no_see", False)

    rt = unreal.RenderingLibrary.create_render_target2d(world, w * SCALE, h * SCALE, game_rt.get_editor_property("render_target_format"),
                                                        unreal.LinearColor(0, 0, 0, 1), False)
    cap.set_editor_property("texture_target", rt)
    cap.capture_scene()
    unreal.RenderingLibrary.export_render_target(world, rt, OUT, "item_%s_x%d_raw.png" % (ROW, SCALE))
    log("%dx%d (game %dx%d, %s), yaw %.1f" % (w * SCALE, h * SCALE, w, h, game_rt.get_editor_property("render_target_format"), YAW))
except Exception:
    result["error"] = traceback.format_exc()
json.dump(result, open(os.path.join(OUT, "_result_item.json"), "w"), indent=1)
