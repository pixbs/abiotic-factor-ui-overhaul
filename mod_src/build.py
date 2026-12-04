"""Builds every asset of the UIOverhaul mod that a script can build. Safe to run again.

In the Mod Editor with the mod open:   py "<repo>/mod_src/build.py"
Dry run without the mod (headless, nothing saved): set UIO_DRY_ROOT=/Game/__uio_dry and run with -run=pythonscript.

Not built here: Blueprint graphs (no script API in 5.4.4, see .claude/skills/mod-editor).
"""
import os

import unreal

eal = unreal.EditorAssetLibrary
tools = unreal.AssetToolsHelpers.get_asset_tools()

config = unreal.AbioticFactorEditorCookedFunctionLibrary.get_active_mod_configuration()
if config:
    ROOT = "/" + config.get_path_name().split("/")[1]
    PREFIX = str(config.get_editor_property("mod_prefix"))
else:
    ROOT, PREFIX = os.environ["UIO_DRY_ROOT"], "DRY"
SAVE = config is not None


def log(message):
    unreal.log("UIO: " + message)


def load_or_create(folder, name, asset_class, factory):
    path = "%s/%s/%s" % (ROOT, folder, name)
    if SAVE and eal.does_asset_exist(path):
        return eal.load_asset(path), False
    return tools.create_asset(name, "%s/%s" % (ROOT, folder), asset_class, factory), True


def blueprint(folder, name, parent, defaults):
    factory = unreal.BlueprintFactory()
    factory.set_editor_property("parent_class", parent)
    bp, created = load_or_create(folder, name, unreal.Blueprint, factory)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    cdo = unreal.get_default_object(unreal.BlueprintEditorLibrary.generated_class(bp))
    for prop, value in defaults.items():
        cdo.set_editor_property(prop, value)
    log("%s %s" % ("created" if created else "updated", bp.get_path_name()))
    return bp


def row(table, name, asset_class, struct, values):
    """One mod row asset; the game names the row <mod prefix>_<name>."""
    factory = unreal.DataAssetFactory()
    factory.set_editor_property("data_asset_class", asset_class)
    asset, created = load_or_create("DataTables/" + table, name, asset_class, factory)
    data = struct()
    for prop, value in values.items():
        data.set_editor_property(prop, value)
    asset.set_editor_property("row_name", unreal.Name(name))
    asset.set_editor_property("row", data)
    log("%s row %s: %s" % ("created" if created else "updated", name, data.export_text()))
    return asset


def handle(struct, row_name):
    h = struct()
    h.set_editor_property("row_name", unreal.Name(row_name))
    return h


def widget(folder, name, build):
    """A Widget Blueprint with a canvas root; build(add) fills it, add(cls, name, parent=None) -> (widget, slot)."""
    # WidgetBlueprintFactory makes the root from these editor settings (WidgetBlueprintFactory.cpp, FactoryCreateNew).
    settings = unreal.find_object(None, "/Script/UMGEditor.Default__UMGEditorProjectSettings")
    settings.set_editor_property("bUseWidgetTemplateSelector", False)
    settings.set_editor_property("DefaultRootWidget", unreal.CanvasPanel)
    bp, created = load_or_create(folder, name, unreal.WidgetBlueprint, unreal.WidgetBlueprintFactory())
    tree_path = bp.get_path_name() + ":WidgetTree"
    tree = unreal.find_object(None, tree_path)
    root = unreal.find_object(None, tree_path + ".CanvasPanel_0")
    root.clear_children()

    def add(cls, child_name, parent=None):
        child = unreal.find_object(None, "%s.%s" % (tree_path, child_name)) or unreal.new_object(cls, tree, child_name)
        target = parent or root
        slot = target.add_child_to_canvas(child) if isinstance(target, unreal.CanvasPanel) else target.add_child(child)
        return child, slot

    build(root, add)
    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    log("%s widget %s (%d root children)" % ("created" if created else "rebuilt", bp.get_path_name(), root.get_children_count()))
    return bp


# Per-player entry: a level-0 skill perk gives every player a hidden trait buff. The game re-applies perks from the table
# on every load (Abiotic_CharacterProgressionComponent.ApplySkillPerksAfterLoad), so a disabled mod leaves no trait.
# A trait runs its buff object on the server only and spawns no buff actor (tested in Play), so the buff object
# spawns a replicated actor whose own graph runs on each client. Graphs: mod_src/graphs.
client_actor = blueprint("Blueprints", "A_UIO", unreal.Actor, {"replicates": True, "always_relevant": True})
buff_object = blueprint("Blueprints", "BL_UIO", unreal.load_object(
    None, "/Game/Blueprints/BuffsDebuffs/Traits/BuffObject_ParentBP.BuffObject_ParentBP_C"), {})

row("DT_BuffDebuff", "Perk_UIOverhaul", unreal.BuffDebuffModRowAsset, unreal.BuffDebuff, {
    "display_name": unreal.Text("UI Overhaul"),
    "buff_type": unreal.BuffType.TRAIT,
    "buff_logic_object": unreal.BlueprintEditorLibrary.generated_class(buff_object),
    "no_expiration": True,
    "buff_visibility": unreal.BuffVisibility.HIDDEN,
})

row("DT_SkillPerks", "skillperk_UIOverhaul", unreal.SkillPerkModRowAsset, unreal.SkillPerk, {
    "display_name": unreal.Text("UI Overhaul"),
    "display_description": unreal.Text("Loads the UI Overhaul mod's interface."),
    "required_level": 0,
    "buff_debuff": handle(unreal.BuffDebuffRowHandle, PREFIX + "_Perk_UIOverhaul"),
    "skill_row": handle(unreal.SkillRowHandle, "Crafting"),
})



# Our inventory screen. A_UIO adds one instance to the game inventory's screen switcher (W_PlayerInventory_Main.
# InventoryCustomSwitcher, 1920x1080); its own graph makes it the active screen whenever the game reports the plain
# backpack mode (InventoryModeRefreshed fires after the game's own SetActiveWidget in RefreshInventoryMode).
FILL = unreal.Anchors(minimum=unreal.Vector2D(0, 0), maximum=unreal.Vector2D(1, 1))


def inventory_screen(root, add):
    root.set_editor_property("visibility", unreal.SlateVisibility.SELF_HIT_TEST_INVISIBLE)
    back, slot = add(unreal.Border, "Border_Placeholder")
    back.set_brush_color(unreal.LinearColor(0.01, 0.03, 0.04, 0.85))
    back.set_editor_property("visibility", unreal.SlateVisibility.HIT_TEST_INVISIBLE)
    slot.set_anchors(FILL)
    slot.set_offsets(unreal.Margin(60, 60, 60, 60))
    label, slot = add(unreal.TextBlock, "Text_Placeholder")
    label.set_editor_property("text", unreal.Text("UI Overhaul: our backpack screen (placeholder)"))
    label.set_editor_property("visibility", unreal.SlateVisibility.HIT_TEST_INVISIBLE)
    slot.set_position(unreal.Vector2D(96, 88))
    slot.set_auto_size(True)


widget("Widgets", "W_UIO_Inventory", inventory_screen)

if SAVE:
    # Replaced: the buff-actor attempt, the host-only DT_ClassManager entry, the marker and layer widgets.
    for stale in ["/Blueprints/BuffActor_UIO", "/DataTables/DT_ClassManager/UIOverhaul", "/Blueprints/UIOverhaulDirectorComponent",
                  "/Widgets/W_UIO_Marker", "/Widgets/W_UIO_InventoryLayer"]:
        if not eal.does_asset_exist(ROOT + stale):
            continue
        users = [str(p) for p in eal.find_package_referencers_for_asset(ROOT + stale, False)]
        if users:
            log("kept %s, still used by %s" % (stale, users))
        else:
            log("deleted %s: %s" % (stale, eal.delete_asset(ROOT + stale)))
    log("saved: %s" % eal.save_directory(ROOT, only_if_is_dirty=True, recursive=True))
log("done (%s)" % ("saved" if SAVE else "dry run"))
