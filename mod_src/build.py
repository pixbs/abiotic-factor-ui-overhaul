"""Builds every asset of the UIOverhaul mod that a script can build. Safe to run again.

In the Mod Editor with the mod open: run this file with UIO_SRC, or the editor MCP's run_python_file args {"src": ...},
set to this folder. Dry run without the mod (headless, nothing saved): also set UIO_DRY_ROOT=/Game/__uio_dry and run
with -run=pythonscript.

Not built here: Blueprint graphs (no script API in 5.4.4, see .claude/skills/mod-editor).
"""
import codecs
import json
import os
import re
import uuid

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
SRC = os.environ.get("UIO_SRC") or (globals().get("ARGS") or {}).get("src") or os.path.dirname(os.path.abspath(__file__))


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


def has_property(obj, name):
    try:
        obj.get_editor_property(name)
        return True
    except Exception:
        return False


def handle(struct, row_name):
    h = struct()
    h.set_editor_property("row_name", unreal.Name(row_name))
    return h


def widget(folder, name, build, parent=None):
    """A Widget Blueprint with a canvas root; build(root, add) fills it, add(cls, name, parent=None) -> (widget, slot).
    parent: a game widget class. The child then draws its own tree instead of the parent's and the parent's code drives
    the elements that carry the parent's element names (.claude/skills/mod-editor). build=None: no tree of its own,
    the child draws the parent's tree and only its graph differs."""
    # WidgetBlueprintFactory makes the root from these editor settings (WidgetBlueprintFactory.cpp, FactoryCreateNew).
    settings = unreal.find_object(None, "/Script/UMGEditor.Default__UMGEditorProjectSettings")
    settings.set_editor_property("bUseWidgetTemplateSelector", False)
    settings.set_editor_property("DefaultRootWidget", unreal.CanvasPanel if build else None)
    factory = unreal.WidgetBlueprintFactory()
    if parent:
        factory.set_editor_property("parent_class", parent)
    inherited = unreal.get_default_object(parent) if parent else None
    bp, created = load_or_create(folder, name, unreal.WidgetBlueprint, factory)
    tree_path = bp.get_path_name() + ":WidgetTree"
    tree = unreal.find_object(None, tree_path)
    root = unreal.find_object(None, tree_path + ".CanvasPanel_0")
    if build is None:
        if root:
            raise RuntimeError("%s has a tree of its own; delete the asset to rebuild it without one" % name)
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        log("%s widget %s (parent's tree)" % ("created" if created else "updated", bp.get_path_name()))
        return bp
    root.clear_children()

    def add(cls, child_name, parent=None):
        child = unreal.find_object(None, "%s.%s" % (tree_path, child_name))
        wanted = cls.static_class() if isinstance(cls, type) else cls      # an engine class comes as a Python type
        if child is not None and child.get_class() != wanted:
            # Its class changed. A name already taken there is a fatal engine error, hence the unique one.
            child.rename("%s_replaced_%s" % (child_name, uuid.uuid4().hex), unreal.find_object(None, "/Engine/Transient"))
            child = None
        if child is None:
            child = unreal.new_object(cls, tree, child_name)
        elif isinstance(child, unreal.PanelWidget):
            child.clear_children()
        if inherited and has_property(inherited, child_name):
            # An element named like an inherited variable must not make a variable of its own (compile error otherwise).
            HELPER.call_method("SetBool", args=(child, "bIsVariable", False))
        target = parent or root
        slot = target.add_child_to_canvas(child) if isinstance(target, unreal.CanvasPanel) else target.add_child(child)
        return child, slot

    add.find = lambda child_name: unreal.find_object(None, "%s.%s" % (tree_path, child_name))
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

# Build-time only, never uploaded (.claude/skills/mod-editor, "Before upload"): its SetBool event (graph in mod_src/graphs)
# sets a bool that Python cannot reach, e.g. a widget's bIsVariable:
#   unreal.get_default_object(generated_class(build_helper)).call_method("SetBool", args=(widget, "bIsVariable", False))
build_helper = blueprint("Dev", "BP_UIO_BuildHelper", unreal.Object, {})
HELPER = unreal.get_default_object(unreal.BlueprintEditorLibrary.generated_class(build_helper))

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


def linear(rgba):
    """Board colours are sRGB, Slate colours linear (.claude/skills/ui-layout-rules)."""
    ch = [c / 255.0 for c in rgba[:3]]
    return unreal.LinearColor(*[c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in ch], rgba[3])


def box_brush(color, corner=0, texture=None):
    brush = unreal.SlateBrush()
    brush.set_editor_property("tint_color", unreal.SlateColor(linear(color)))
    if texture:
        brush.set_editor_property("resource_object", texture)
    elif corner:
        outline = unreal.SlateBrushOutlineSettings()
        outline.set_editor_property("corner_radii", unreal.Vector4(corner, corner, corner, corner))
        outline.set_editor_property("rounding_type", unreal.SlateBrushRoundingType.FIXED_RADIUS)
        brush.set_editor_property("draw_as", unreal.SlateBrushDrawType.ROUNDED_BOX)
        brush.set_editor_property("outline_settings", outline)
    return brush


FONT = "/Game/Blueprints/Widgets/Fonts/texgyreadventor_Font"
REPO = os.path.dirname(SRC)
T3D_SKIP = {"Slot", "Slots", "bIsVariable", "RootWidget"}       # structure, rebuilt by add(); the flag is set by add()
GAME_SLOT = 84      # W_InventoryItemSlot: its BG, borders and glow span 84 x 84
GAME_PITCH = 90     # W_InventoryGrid: a slot of that size plus SlotPadding 3 on each side
SLOT_PROPS = ["layout_data", "auto_size", "z_order", "padding", "size", "horizontal_alignment", "vertical_alignment"]


def t3d_values(asset):
    """(element name -> names of the properties the game set on it, root element name), from ui_source/<asset>.class.t3d."""
    raw = open(os.path.join(REPO, "ui_source", asset + ".class.t3d"), "rb").read()
    text = raw.decode("utf-16") if raw[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE) else raw.decode("utf-8", "replace")
    out, stack, root = {}, [], None
    for line in text.splitlines():
        begin = re.match(r"\s*Begin Object (Class=\S+ )?Name=\"([^\"]+)\"", line)
        if begin:
            stack.append(None if begin.group(1) else begin.group(2))
        elif re.match(r"\s*End Object", line):
            stack.pop()
        elif stack and stack[-1]:
            prop = re.match(r"\s*([A-Za-z_]\w*)(\(\d+\))?=", line)
            if prop:
                out.setdefault(stack[-1], set()).add(prop.group(1))
                if prop.group(1) == "RootWidget":
                    root = re.search(r"'([^']+)'", line).group(1)
    return out, root


def editor_name(t3d_name):
    """Brush -> brush, ColorAndOpacity -> color_and_opacity, bAutoSize -> auto_size."""
    name = re.sub(r"^b(?=[A-Z])", "", t3d_name)
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


def copy_game_tree(asset, root, add, swap=None):
    """Rebuilds the game widget's own element tree under root: same names, classes, order, slots and every property
    the game set (read from the live game class, listed by its .class.t3d). Stops on a property it cannot copy.
    swap: element name or game class path -> our class to use in its place. Returns the copy of the game's root."""
    values, root_name = t3d_values(asset)
    game_class = "/Game/%s.%s_C" % (asset, asset.rsplit("/", 1)[1])
    swap = swap or {}

    def copy(source, target, names):
        for name in names:
            for candidate in (name, editor_name(name)):     # a Blueprint variable keeps its name, an engine property is snake_case
                if has_property(source, candidate):
                    target.set_editor_property(candidate, source.get_editor_property(candidate))
                    break
            else:
                raise RuntimeError("%s: cannot copy %s.%s" % (asset, source.get_name(), name))

    def children(source, target):
        for index in range(source.get_children_count()):
            child = source.get_child_at(index)
            name = child.get_name()
            cls = swap.get(name) or swap.get(child.get_class().get_path_name()) or child.get_class()
            twin, slot = add(cls, name, target)
            copy(child, twin, sorted(values.get(name, set()) - T3D_SKIP))
            copy(child.slot, slot, [n for n in SLOT_PROPS if has_property(child.slot, n)])
            if isinstance(child, unreal.PanelWidget):
                children(child, twin)

    source_root = unreal.find_object(None, "%s:WidgetTree.%s" % (unreal.load_object(None, game_class).get_path_name(), root_name))
    if source_root.get_name() != root.get_name():           # the game's root is a variable of its code: keep it, under ours
        root, slot = add(source_root.get_class(), source_root.get_name(), root)
        slot.set_anchors(FILL)
        slot.set_offsets(unreal.Margin(0, 0, 0, 0))
    copy(source_root, root, sorted(values.get(source_root.get_name(), set()) - T3D_SKIP))
    children(source_root, root)
    return root


def fixed_size(root, add, width, height):
    """Gives the widget this size whatever its elements reach: they keep their places, in a canvas inside a size box.
    (The game slot's Icon is 87.43 wide in an 84 slot, which makes the game's grid columns 93.43 apart.)"""
    moved = [(root.get_child_at(i), {n: root.get_child_at(i).slot.get_editor_property(n) for n in ("layout_data", "auto_size", "z_order")})
             for i in range(root.get_children_count())]
    size_box, slot = add(unreal.SizeBox, "Face", root)
    size_box.set_editor_property("visibility", unreal.SlateVisibility.SELF_HIT_TEST_INVISIBLE)
    size_box.set_width_override(width)
    size_box.set_height_override(height)
    slot.set_auto_size(True)
    canvas, _ = add(unreal.CanvasPanel, "FaceCanvas", size_box)
    for child, values in moved:
        inner = canvas.add_child_to_canvas(child)
        for name, value in values.items():
            inner.set_editor_property(name, value)


# The live parts of the screen are our children of game panels, so their content and behaviour stay the game's code.
# group -> (name, our panel): fills the screen (its elements carry screen coordinates), drawn with that group.
# W_UIO_Inventory's graph wires them up.
PANELS_ON_SCREEN = {"Player": ("Equipment", "W_UIO_Equipment"), "Backpack": ("Backpack", "W_UIO_Backpack"),
                    "Footer": ("Hotbar", "W_UIO_Hotbar")}


# Key hints are the game's key picture widget (it follows rebinding and the gamepad), scaled into the board's key box.
# board key -> input row: the rows of Keybind_MenuLeft / Right in W_Inventory_NavBar and of W_ButtonPromptHelperBar in
# W_Inventory_PlayerBackpack (ActionPromptsToDisplay), in the board's order.
KEYS = {"Header_Key_1": "PreviousMenuTab", "Header_Key_2": "NextMenuTab", "Footer_Key_1": "ShiftModifier",
        "Footer_Key_2": "UseItem", "Footer_Key_3": "ContextMenu", "Footer_Key_4": "UIDropItem"}
KEY_WIDGET = "/Game/Blueprints/Widgets/W_Keybind.W_Keybind_C"
# Tabs of the other screens: board label -> the W_PlayerInventory_Main function an unseen button over the tab calls
# (W_UIO_Inventory's graph). The Backpack tab is this screen.
TABS = {"Health": "Tab_Health", "Crafting": "Tab_Crafting", "Journal": "Tab_Journal", "Skills": "Tab_Skills"}


def inventory_screen(root, add):
    """Everything in mod_src/layouts/inventory.json (made from the redesign board by tools/board_to_layout.py), at its
    board position, except what the panels in PANELS_ON_SCREEN draw live: their groups' slots and LIVE_ITEMS."""
    layout = LAYOUT
    root.set_editor_property("visibility", unreal.SlateVisibility.SELF_HIT_TEST_INVISIBLE)
    font_object = unreal.load_object(None, FONT + "." + FONT.rsplit("/", 1)[1])
    groups = {}
    for group in layout["groups"]:
        canvas, slot = add(unreal.CanvasPanel, "Group_" + group)
        canvas.set_editor_property("visibility", unreal.SlateVisibility.SELF_HIT_TEST_INVISIBLE)
        slot.set_anchors(FILL)
        slot.set_offsets(unreal.Margin(0, 0, 0, 0))
        groups[group] = canvas
    groups["Container"].set_editor_property("visibility", unreal.SlateVisibility.COLLAPSED)     # no container in the plain backpack
    for item in layout["items"]:
        kind, parent = item["kind"], groups[item["group"]]
        if kind == "slot" and item["group"] in PANELS_ON_SCREEN or item["name"] in LIVE_ITEMS:
            continue
        if kind in ("box", "slot", "icon"):
            texture = unreal.load_object(None, item["asset"]) if item.get("asset") else None
            if kind == "icon" and texture is None:
                continue                                # no game texture known for this icon yet
            child, slot = add(unreal.Image, item["name"], parent)
            child.set_editor_property("brush", box_brush(item["color"], item.get("corner", 0), texture))
            slot.set_size(unreal.Vector2D(item["w"], item["h"]))
        elif kind == "text":
            child, slot = add(unreal.TextBlock, item["name"], parent)
            font = unreal.SlateFontInfo()
            font.set_editor_property("font_object", font_object)
            font.set_editor_property("typeface_font_name", unreal.Name("Bold" if item["bold"] else "Default"))
            font.set_editor_property("size", item["px"] * 72.0 / 96.0)      # px = Size * 96 / 72 (ui-layout-rules)
            child.set_editor_property("font", font)
            child.set_editor_property("text", unreal.Text(item["text"]))
            child.set_editor_property("color_and_opacity", unreal.SlateColor(linear(item["color"])))
            slot.set_auto_size(True)
        elif item["name"] in KEYS:
            wrap, slot = add(unreal.ScaleBox, "Fit_" + item["name"], parent)
            wrap.set_editor_property("stretch", unreal.Stretch.SCALE_TO_FIT)
            child = unreal.find_object(None, wrap.get_outer().get_path_name() + "." + item["name"]) or unreal.new_object(
                unreal.load_object(None, KEY_WIDGET), wrap.get_outer(), item["name"])
            row_handle = child.get_editor_property("Keybind")
            row_handle.set_editor_property("row_name", unreal.Name(KEYS[item["name"]]))
            child.set_editor_property("Keybind", row_handle)
            wrap.add_child(child)
            slot.set_size(unreal.Vector2D(item["w"], item["h"]))
            child = wrap
        else:
            continue                                    # areas, and the container's key hints
        child.set_editor_property("visibility", unreal.SlateVisibility.HIT_TEST_INVISIBLE)
        slot.set_position(unreal.Vector2D(item["x"], item["y"]))
    items = layout["items"]
    for index, item in enumerate(items):
        if item["kind"] == "text" and item["group"] == "Header" and item["text"] in TABS:
            parts = [items[index - 1], item]            # the tab's icon, then its label
            x, y = min(i["x"] for i in parts), min(i["y"] for i in parts)
            button, slot = add(unreal.Button, "Button_" + TABS[item["text"]], groups["Header"])
            button.set_editor_property("render_opacity", 0.0)       # the board's icon and label show; the button only takes the click
            slot.set_position(unreal.Vector2D(x, y))
            slot.set_size(unreal.Vector2D(max(i["x"] + i["w"] for i in parts) - x, max(i["y"] + i["h"] for i in parts) - y))
    for group, (name, panel) in PANELS_ON_SCREEN.items():
        child, slot = add(unreal.load_object(None, "%s/Widgets/%s.%s_C" % (ROOT, panel, panel)), name, groups[group])
        slot.set_anchors(FILL)                              # its elements carry screen coordinates (place_on_board)
        slot.set_offsets(unreal.Margin(0, 0, 0, 0))


# Our item slot: the game's slot code (parent class) on our own copy of its layout.
SLOT_ASSET = "Blueprints/Widgets/Inventory/W_InventoryItemSlot"
item_slot = widget("Widgets", "W_UIO_ItemSlot", lambda root, add: fixed_size(copy_game_tree(SLOT_ASSET, root, add), add, GAME_SLOT, GAME_SLOT),
                   parent=unreal.load_object(None, "/Game/%s.W_InventoryItemSlot_C" % SLOT_ASSET))

# Our grid: the game's grid code, except that it fills itself with our slots (graph in mod_src/graphs).
item_grid = widget("Widgets", "W_UIO_Grid", None,
                   parent=unreal.load_object(None, "/Game/Blueprints/Widgets/Inventory/W_InventoryGrid.W_InventoryGrid_C"))

LAYOUT = json.load(open(os.path.join(SRC, "layouts", "inventory.json"), encoding="utf-8"))
ITEMS = {item["name"]: item for item in LAYOUT["items"]}
EYE = (6, 16)       # Backpack_Grid board, m-eye in a slot: 6 px from the slot's top right corner, 16 px wide
# Where the board (LAYOUT) puts each element of our panels. What is not listed is not on the board: it stays in the
# tree for the game's code, parked in a collapsed panel.
#   ("slot", group, n)    the group's n-th slot, scaled from the game's slot size to the board's
#   ("over", group, n)    stretched over that slot
#   ("eye", group, n)     that slot's transmog toggle
#   ("text", item, x)     the item's place, font and colour; x = the point of the text that stays put (0 left, 0.5 middle)
#   ("rect", item)        the item's box
#   ("tall", item, w, h)  as tall as the item's box and centred on it, in the proportions w : h it has in the game
#   ("fit", items)        scaled into the box around the items
#   ("at", item)          its own size, at the item's top left
#   ("grid", item)        the item grid's scroll box over that area, slots scaled to the board's pitch
#   ("bar", track, fill)  a progress bar over the track item, drawn as the board's flat bar (track None: no track)
#   ("screen",)           fills the screen: a panel of ours whose own elements carry screen coordinates
#   ("row", group)        a box of slots at the group's first slot: its children stay its children, in order (the
#                         hotbar's gamepad navigation goes by their index), scaled and padded to the board's size and pitch
#   ("plain",)            stays where it is, without the render transform the game gave it
PLACE = {
    "W_UIO_Equipment": {
        "W_Inventory_3DCharacter": ("tall", "Player_Area_2", 825.4, 796.9),      # first: the slots lie over it
        "EquipSlot_Pager": ("over", "Player", 2), "PageLocationButton": ("over", "Player", 2),
        "EquipSlot_Wristwatch": ("slot", "Player", 3), "EquipSlot_HackingDevice": ("slot", "Player", 4),
        "EquipSlot_Companion": ("slot", "Player", 5), "EquipSlot_Trinket": ("slot", "Player", 6),
        "EquipSlot_Trinket2": ("slot", "Player", 7), "EquipSlot_Headlamp": ("slot", "Player", 8),
        "EquipSlot_Head": ("slot", "Player", 9), "EquipSlot_Arms": ("slot", "Player", 10),
        "EquipSlot_Torso": ("slot", "Player", 11), "EquipSlot_Legs": ("slot", "Player", 12),
        "EquipSlot_Shield": ("slot", "Player", 13), "EquipSlot_Suit": ("slot", "Player", 14),
        "W_TransmogToggleButton_Headlamp": ("eye", "Player", 8), "W_TransmogToggleButton_Head": ("eye", "Player", 9),
        "W_TransmogToggleButton_Arms": ("eye", "Player", 10), "W_TransmogToggleButton_Chest": ("eye", "Player", 11),
        "W_TransmogToggleButton_Legs": ("eye", "Player", 12), "W_TransmogToggleButton_Suit": ("eye", "Player", 14),
        "PlayerNameText": ("text", "Player_Text_1", 0.5), "PhDText": ("text", "Player_Text_2", 0.5),
        "Armor_Text": ("text", "Header_Text_2", 0),
    },
    "W_UIO_Backpack": {
        "EquipSlot_Backpack": ("slot", "Player", 1), "W_TransmogToggleButton_Backpack": ("eye", "Player", 1),
        "InventoryBackpackText": ("text", "Backpack_Text_1", 0), "Button_SortWeight": ("fit", ["Backpack_Icon_1"]),
        "ScrollBox_0": ("grid", "Backpack_Area_2"),
        "MoneyText": ("text", "Header_Text_4", 0), "WeightNumberText": ("text", "Header_Text_10", 0),
        "W_InventoryWeight": ("screen",),
    },
    "W_UIO_Weight": {
        "MainCanvas": ("plain",),       # the game draws it at 1.1 times its size
        "WeightBar": ("bar", "Header_Box_2", "Header_Box_3"), "CurrentItemWeightBar": ("bar", None, "Header_Box_3"),
        "HeavyBar": ("rect", "Header_Icon_8"), "EncumberedBar": ("rect", "Header_Icon_9"),
        "WeightIcon": ("rect", "Header_Icon_7"), "TooltipBorder": ("rect", "Header_Box_2"),
    },
    # The board shows the row with the two fanny pack slots; without them the game's eight stay where the board has them.
    "W_UIO_Hotbar": {"HorizontalBox_0": ("row", "Footer"), "CurrentItem": ("text", "Footer_Text_1", 0)},
}
# Board items the panels draw live; the screen leaves them out. The second list: parts of what a "fit" or "at" replaces.
def named_items(how):
    names = [name for part in how[1:] for name in (part if isinstance(part, list) else [part])]
    return [name for name in names if isinstance(name, str) and name in ITEMS]


LIVE_ITEMS = {name for places in PLACE.values() for how in places.values() for name in named_items(how)} | {"Header_Box_3"}


def board_slot(group, n):
    return [item for item in LAYOUT["items"] if item["kind"] == "slot" and item["group"] == group][n - 1]


def text_style(widget, item):
    font = unreal.SlateFontInfo()
    font.set_editor_property("font_object", unreal.load_object(None, FONT + "." + FONT.rsplit("/", 1)[1]))
    font.set_editor_property("typeface_font_name", unreal.Name("Bold" if item["bold"] else "Default"))
    font.set_editor_property("size", item["px"] * 72.0 / 96.0)      # px = Size * 96 / 72 (ui-layout-rules)
    widget.set_editor_property("font", font)
    widget.set_editor_property("color_and_opacity", unreal.SlateColor(linear(item["color"])))


def place_on_board(panel, game_root, root, add):
    """Moves the elements listed in PLACE[panel] to their board places (screen coordinates: the panel fills the screen)."""
    board = game_root if isinstance(game_root, unreal.CanvasPanel) else root      # a canvas that fills the screen

    def box(widget, x, y, w, h):
        slot = board.add_child_to_canvas(widget)
        slot.set_position(unreal.Vector2D(x, y))
        slot.set_size(unreal.Vector2D(w, h))
        return slot

    def scaled(name, x, y, w, h, scale=None, parent_box=True):
        """The element inside a scale box: by `scale` from its top left, or (scale None) as large as fits the box."""
        wrap, _ = add(unreal.ScaleBox, "Fit_" + name, board)
        wrap.set_editor_property("visibility", unreal.SlateVisibility.SELF_HIT_TEST_INVISIBLE)
        wrap.set_editor_property("stretch", unreal.Stretch.USER_SPECIFIED if scale else unreal.Stretch.SCALE_TO_FIT)
        if scale:
            wrap.set_editor_property("user_specified_scale", scale)
        inner = wrap.add_child(add.find(name))
        if scale:
            inner.set_editor_property("horizontal_alignment", unreal.HorizontalAlignment.H_ALIGN_LEFT)
            inner.set_editor_property("vertical_alignment", unreal.VerticalAlignment.V_ALIGN_TOP)
        if parent_box:
            box(wrap, x, y, w, h)
        return wrap

    for name, how in PLACE[panel].items():
        kind = how[0]
        if kind in ("slot", "over", "eye"):
            s = board_slot(how[1], how[2])
            if kind == "slot":
                scaled(name, s["x"], s["y"], s["w"], s["h"], s["w"] / float(GAME_SLOT))
            elif kind == "over":
                box(add.find(name), s["x"], s["y"], s["w"], s["h"])
            else:
                scaled(name, s["x"] + s["w"] - EYE[0] - EYE[1], s["y"] + EYE[0], EYE[1], EYE[1])
        elif kind == "text":
            item, widget = ITEMS[how[1]], add.find(name)
            text_style(widget, item)
            slot = board.add_child_to_canvas(widget)
            slot.set_auto_size(True)
            slot.set_alignment(unreal.Vector2D(how[2], 0))
            slot.set_position(unreal.Vector2D(item["x"] + item["w"] * how[2], item["y"]))
        elif kind == "tall":
            item = ITEMS[how[1]]
            width = item["h"] * how[2] / how[3]
            box(add.find(name), item["x"] + (item["w"] - width) / 2.0, item["y"], width, item["h"])
        elif kind == "rect":
            item = ITEMS[how[1]]
            box(add.find(name), item["x"], item["y"], item["w"], item["h"])
        elif kind == "fit":
            parts = [ITEMS[n] for n in how[1]]
            x, y = min(i["x"] for i in parts), min(i["y"] for i in parts)
            scaled(name, x, y, max(i["x"] + i["w"] for i in parts) - x, max(i["y"] + i["h"] for i in parts) - y)
        elif kind == "bar":
            track, fill, widget = ITEMS.get(how[1]), ITEMS[how[2]], add.find(name)
            style = widget.get_editor_property("widget_style")
            style.set_editor_property("background_image", box_brush(track["color"] if track else [0, 0, 0, 0], fill["corner"]))
            style.set_editor_property("fill_image", box_brush([255, 255, 255, 1], fill["corner"]))      # coloured by the game's fill colour
            widget.set_editor_property("widget_style", style)
            where = track or ITEMS[PLACE[panel][next(n for n, h in PLACE[panel].items() if h[0] == "bar" and h[1])][1]]
            box(widget, where["x"], where["y"], where["w"], where["h"])
        elif kind == "row":
            first, second = board_slot(how[1], 1), board_slot(how[1], 2)
            scale = first["w"] / float(GAME_SLOT)
            row = add.find(name)
            for index in range(row.get_children_count()):
                row.get_child_at(index).slot.set_editor_property("padding", unreal.Margin(0, 0, (second["x"] - first["x"]) / scale - GAME_SLOT, 0))
            wrap = scaled(name, 0, 0, 0, 0, scale, parent_box=False)
            slot = board.add_child_to_canvas(wrap)
            slot.set_auto_size(True)
            slot.set_position(unreal.Vector2D(first["x"], first["y"]))
        elif kind == "plain":
            add.find(name).set_editor_property("render_transform", unreal.WidgetTransform())
        elif kind == "screen":
            slot = board.add_child_to_canvas(add.find(name))
            slot.set_anchors(FILL)
            slot.set_offsets(unreal.Margin(0, 0, 0, 0))
        elif kind == "at":
            slot = board.add_child_to_canvas(add.find(name))
            slot.set_auto_size(True)
            slot.set_position(unreal.Vector2D(ITEMS[how[1]]["x"], ITEMS[how[1]]["y"]))
        elif kind == "grid":
            area = ITEMS[how[1]]
            columns = sorted({item["x"] for item in LAYOUT["items"] if item["kind"] == "slot" and item["group"] == area["group"]})
            scale = (columns[1] - columns[0]) / float(GAME_PITCH)
            pad = (GAME_PITCH - GAME_SLOT) / 2.0 * scale            # the grid's own padding around its first slot
            scroll = add.find(name)
            grid = scroll.get_child_at(0)
            scroll.clear_children()
            wrap, _ = add(unreal.ScaleBox, "Fit_" + grid.get_name(), scroll)
            wrap.set_editor_property("visibility", unreal.SlateVisibility.SELF_HIT_TEST_INVISIBLE)
            wrap.set_editor_property("stretch", unreal.Stretch.USER_SPECIFIED)
            wrap.set_editor_property("user_specified_scale", scale)
            inner = wrap.add_child(grid)
            inner.set_editor_property("horizontal_alignment", unreal.HorizontalAlignment.H_ALIGN_LEFT)
            inner.set_editor_property("vertical_alignment", unreal.VerticalAlignment.V_ALIGN_TOP)
            box(scroll, area["x"] - pad, area["y"] - pad, area["w"] + 2 * pad, area["h"] + pad)
    parked, _ = add(unreal.CanvasPanel, "NotOnBoard", root)
    parked.set_editor_property("visibility", unreal.SlateVisibility.COLLAPSED)
    placed = set(PLACE[panel]) | {"Fit_" + name for name in PLACE[panel]} | {"NotOnBoard", game_root.get_name()}
    for child in [board.get_child_at(i) for i in range(board.get_children_count())]:
        if child.get_name() not in placed:
            parked.add_child_to_canvas(child)


# Our backpack and equipment panels: the game's panel code on our copy of its layout, with our slots and grid in it.
OUR = {"/Game/%s.W_InventoryItemSlot_C" % SLOT_ASSET: unreal.BlueprintEditorLibrary.generated_class(item_slot)}


def panel(name, asset, swap=None):
    built = widget("Widgets", name, lambda root, add: place_on_board(name, copy_game_tree(asset, root, add, dict(OUR, **(swap or {}))), root, add),
                   parent=unreal.load_object(None, "/Game/%s.%s_C" % (asset, asset.rsplit("/", 1)[1])))
    return unreal.BlueprintEditorLibrary.generated_class(built)


weight_bar = panel("W_UIO_Weight", "Blueprints/Widgets/Inventory/W_InventoryWeight")
panel("W_UIO_Backpack", "Blueprints/Widgets/Inventory/W_Inventory_PlayerBackpack",
      {"W_BackpackGrid": unreal.BlueprintEditorLibrary.generated_class(item_grid), "W_InventoryWeight": weight_bar})
panel("W_UIO_Equipment", "Blueprints/Widgets/Inventory/W_Inventory_EquipSlots")
hotbar = panel("W_UIO_Hotbar", "Blueprints/Widgets/W_PlayerHUD_Hotbar")
# The game moves the whole hotbar sideways by this when the fanny pack slots show; ours has every slot at its board place.
unreal.get_default_object(hotbar).set_editor_property("FannyPackOffset", 0.0)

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
