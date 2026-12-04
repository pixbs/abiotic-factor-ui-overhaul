"""
Renders a game widget (from ui_layouts/ JSON) to a Design-canvas artboard (.dc.html)
using the game's own layout values, textures and fonts.

    python -I tools/build_design.py <widget asset> <out.dc.html> [assets.json]

Pass 1 (no assets.json, or a file missing entries): writes <out>.needed.json listing the
local files (textures, fonts) that must be uploaded. assets.json maps local path -> URL.
"""
import html
import json
import math
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DUMP = os.path.join(ROOT, "ui_layouts")
TEX = os.path.join(ROOT, "extracted")
FONTS = os.path.join(ROOT, "fonts")

INDEX = {w["asset"]: w for w in json.load(open(os.path.join(DUMP, "_index.json"), encoding="utf-8"))["widgets"]}
_cache = {}

# Things the game's code changes right after creating a widget (from ui_logic listings),
# applied so the static render is not misleading. (asset short name, element) -> visibility
RUNTIME_VISIBILITY = {
    ("W_InventoryItemSlot", "RechargeIcon"): "HIDDEN",
    ("W_PlayerInventory_Main", "W_SplitStackMenu"): "COLLAPSED",   # only shown while splitting a stack
    ("StyledKeyLabel", "LabelText"): "COLLAPSED",                  # placeholder text; the game swaps in a key icon
    ("StyledKeyLabel", "IconImage"): "HIDDEN",                     # blank until the game assigns the key's picture
    # Health tab, state "no health issues, no medical items in the bag". Source:
    #  RefreshVisibilityOnLimbCategoriesAndBuffLists (ui_logic/cfg/Blueprints/Widgets/W_Inventory_HealthPanel.txt, block 1043):
    #   NoHealthIssues_BG / _Icon / _Text .SetVisibility(HasAtLeastOneVisibleChild ? Hidden(2) : SelfHitTestInvisible(4));
    #   every W_HealthEntry_LimbCategory is Collapsed in the definition and only shown when its limb has a buff.
    #  RefreshMedicalItemGrid (same file, block 6468): no medical items -> NoMedicalItems_BG / NoMedicalItemsText = SelfHitTestInvisible(4)
    #   and every MedicalItemButtons[i] = Hidden(2).
    ("W_Inventory_HealthPanel", "NoHealthIssues_BG"): "SELF_HIT_TEST_INVISIBLE",
    ("W_Inventory_HealthPanel", "NoHealthIssuesIcon"): "SELF_HIT_TEST_INVISIBLE",
    ("W_Inventory_HealthPanel", "NoHealthIssues_Text"): "SELF_HIT_TEST_INVISIBLE",
    ("W_Inventory_HealthPanel", "NoMedicalItems_BG"): "SELF_HIT_TEST_INVISIBLE",
    ("W_Inventory_HealthPanel", "NoMedicalItemsText"): "SELF_HIT_TEST_INVISIBLE",
}
# Property values code writes into elements of ONE instance of a nested widget (the nested widget's own tree is shared by every instance, so
# RUNTIME_PROPS keyed by asset would hit all of them): (owner widget short name, instance element name, inner element name) -> {property: value}.
# Used for `<instance>.<element>.SetVisibility(...)` calls in the owner's code, e.g. W_CookingPrompt.Construct: CookingSlot1.BG.SetVisibility(Collapsed).
NESTED_PROPS = {}
# Property values the game's code sets at runtime. (asset short name, element) -> {property: value}
RUNTIME_PROPS = {
    # UpdateHealthBar (W_Inventory_HealthPanel.txt, ubergraph block 7675, offsets 8477-8537):
    #   HealthBar.SetPercent(FMin(GetLimbPercentage(3), GetTotalHealth / GetMaxTotalHealth)).  Undamaged player = 1.0 (state assumption).
    ("W_Inventory_HealthPanel", "HealthBar"): {"percent": 1.0},
}
# W_HealthEntry (ubergraph block 253 / 948 in ui_logic/cfg/Blueprints/Widgets/Inventory/W_HealthEntry.txt): the entry colours Icon, SelectionBG,
# StatusNameText, SeverityIcon and StatProgressBar by BuffData.Severity and picks the SeverityIcon picture.
# Enum EBuffSeverity order (tools/usmap_enum.py EBuffSeverity): Positive, Minor, Moderate, Severe = byte 0..3.
SEVERITY = {   # name: (SeverityIcon picture, colour)
    "Positive": ("/Game/Textures/GUI/Icons/icon_thumbsup.icon_thumbsup", {"R": 0.262251, "G": 1.0, "B": 0.964687, "A": 1.0}),
    "Minor": ("/Game/Textures/GUI/Icons/icon_thumbsdown.icon_thumbsdown", {"R": 0.974565, "G": 1.0, "B": 0.15625, "A": 1.0}),
    "Moderate": ("/Game/Textures/GUI/Icons/icon_warning.icon_warning", {"R": 0.976, "G": 0.38805, "B": 0.171612, "A": 1.0}),
    "Severe": ("/Game/Textures/GUI/icon_sadskull.icon_sadskull", {"R": 0.976, "G": 0.161458, "B": 0.161458, "A": 1.0}),
}
# String tables (LOCTABLE("<asset>", "<key>") in the native export). Made with
#   tools/retoc/retoc.exe to-legacy --version UE5_4 --no-shaders -f "Content/StringTables/" <game Paks folder> <dir>
STRING_DIR = os.path.join(ROOT, "ui_logic", "_strings", "AbioticFactor", "Content", "StringTables")
# Text that code puts into a widget at runtime. (asset short name, element) -> text
RUNTIME_TEXT = {
    # W_Player_Journal_Main Construct (ubergraph block 1526) adds one option per E_WaypointMode value and selects the
    # option whose value is 2 (SetSelectedOption); W_PlayerHUD_Main.defaults.t3d:111 Current Waypoint Mode=NewEnumerator2.
    # E_WaypointMode DisplayNameMap (kismet-analyzer to-json): NewEnumerator2 -> StringTable_Inventory "journal_waypoint_showboth" = "Both"
    ("W_Player_Journal_Main", "Dropdown_WaypointMode"): "Both",
}
# Crafting tab, default state = "no recipe selected". Construct -> RefreshRecipeList ends in SetNoRecipeSelected when
# LastSelectedRecipe is not valid (W_Inventory_CraftingArea.txt: ubergraph block 3269 'SetNoRecipeSelected', reached by
# EX_JumpIfNot 3269 at offsets 1506 / block 1520). SetNoRecipeSelected (function listing line ~5518) calls SetVisibility:
#   ByteConst 2 (Hidden) on the elements below, ByteConst 1 (Collapsed) on Cold_HBox / Heat_Hbox / VBOX_Buffs / Border_ModIcon.
# Button_EditCraftingBenchName: Hidden (ubergraph block 4778) when BenchRef is not a Deployed_CraftingBench_Default.
for _n in ("CraftingImage3D", "Checkbox_AddToFavorites", "Button_ShareRecipe", "Button_CraftItem", "RequiresBenchWarning",
           "Button_PinRecipe", "CurrentRecipeGrid", "Button_CraftQueue_Left", "Button_CraftQueue_Right",
           "Button_CraftQueue_RightMax", "Button_CraftQueue_LeftMin", "NearbyItem_Amount", "Button_EditCraftingBenchName"):
    RUNTIME_VISIBILITY[("W_Inventory_CraftingArea", _n)] = "HIDDEN"
for _n in ("Cold_HBox", "Heat_Hbox", "VBOX_Buffs", "Border_ModIcon"):
    RUNTIME_VISIBILITY[("W_Inventory_CraftingArea", _n)] = "COLLAPSED"
# SetNoRecipeSelected also calls SetText with an empty literal (EX_TextConst with no payload) on these:
RUNTIME_TEXT.update({("W_Inventory_CraftingArea", n): "" for n in (
    "CurrentItem_Details", "CurrentItemDescription_text", "CurrentItemFlavor_text", "CurrentItem_SlotType", "RecipeDebugText")})
# Inventory grids are empty in the definition; code adds one W_InventoryItemSlot per slot.
GRID_COLUMNS = 6
GRID_SLOTS = {"W_BackpackGrid": 30, "W_InventoryGrid": 30}
# Filled-in states (--state FILE): the save-game state, and how rule files turn it into pictures (see tools/rules/filled.py).
STATE = None            # the sample state (tools/sample_state.json) given with --state; None = the empty / fresh state
STATE_HOOKS = []        # functions(state) called once after --state is read: rule files fill RUNTIME_* tables / the tables below from it
DISPLAY_GAMMA = 2.2     # GEngine DisplayGamma = the player's Video.Gamma setting (DT_VideoSettings row Gamma, default 2.2; console "Gamma <v>",
                        # Abiotic_GameInstance.GammaCallback); a state may set it
SLOT_ITEMS = {}         # (owner widget short name, element name) -> fn(renderer, inst) -> item dict | None : the item of a W_InventoryItemSlot placed in a layout
GRID_ITEMS = {}         # (owner widget short name, grid element name) -> fn(renderer) -> [item dict | None, ...] : W_InventoryGrid.RefreshGrid creates one
                        # slot per entry of MainInventoryComponent.CurrentInventory, so the list length is the slot count
ITEM_ELEMENT_RULES = {} # (widget short name, element name) -> fn(renderer, item, element, props) -> props : what the widget's code does with `item`
LIST_ENTRIES = {}       # (owner widget short name, ListView / TileView element) -> fn(renderer) -> [entry context dict, ...] : the objects code puts into the list
                        # (BP_SetListItems); each becomes one instance of the view's EntryWidgetClass, drawn with `Renderer.rec` = its context
REC_ELEMENT_RULES = {}  # (entry widget short name, element name) -> fn(renderer, rec, element, props) -> props : what OnListItemObjectSet does with the list item
SLOT_ASSET = "/Game/Blueprints/Widgets/Inventory/W_InventoryItemSlot"
HEALTH_ENTRY = "/Game/Blueprints/Widgets/Inventory/W_HealthEntry"

FONT_FILES = {
    ("Poppins-Black_Font", "Default"): ("Poppins-Black.ufont", "ABF Poppins", 900, "normal"),
    ("texgyreadventor_Font", "Default"): ("texgyreadventor-regular.ufont", "ABF Adventor", 400, "normal"),
    ("texgyreadventor_Font", "Bold"): ("texgyreadventor-bold.ufont", "ABF Adventor", 700, "normal"),
    ("texgyreadventor_Font", "Italic"): ("texgyreadventor-italic.ufont", "ABF Adventor", 400, "italic"),
    ("texgyreadventor_Font", "BoldItalic"): ("texgyreadventor-bolditalic.ufont", "ABF Adventor", 700, "italic"),
    # Engine font /Engine/EngineFonts/Roboto, typeface "Bold" (fonts/RobotoBold.ufont: TrueType, name table "Roboto Bold").
    ("Roboto", "Bold"): ("RobotoBold.ufont", "ABF Roboto", 700, "normal"),
}
SRC = os.path.join(ROOT, "ui_source")
INPUT_INI = os.path.join(ROOT, "ui_logic", "config", "DefaultInput.ini")
KEY_ICON = "/Game/ButtonIcons/KeyboardMouse/Keyboard_Black_%s"
# Unreal's display names for keys whose name differs from what is printed
KEY_DISPLAY = {"One": "1", "Two": "2", "Three": "3", "Four": "4", "Five": "5", "Six": "6", "Seven": "7", "Eight": "8", "Nine": "9", "Zero": "0"}
KEY_ICON_NAMES = {}   # Unreal key name -> the file name part of its Keyboard_Black_<name> picture, used only for a key the game's own table
                      # (KeyIconSets in DefaultGame.ini, see key_icon_path) does not list (rule files)
KEY_ROW_ACTIONS = {"TakeAllFromContainer": "UITakeAll"}   # key rows whose input action has another name
_inst_cache = {}


def read_text(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8", "replace")


def instance_values(asset):
    """Per-element values of blueprint variables set on nested widgets, read from the native export."""
    asset = INHERIT_TREE.get(asset, asset)   # a child blueprint with an empty tree: the nested widgets are the parent's
    if asset not in _inst_cache:
        out = {}
        path = os.path.join(SRC, asset[len("/Game/"):].replace("/", os.sep) + ".class.t3d")
        if os.path.exists(path):
            stack = []
            for line in read_text(path).splitlines():
                t = line.strip()
                m = re.match(r'Begin Object (?:Class=\S+ )?Name="([^"]+)"', t)
                if m:
                    stack.append(m.group(1))
                elif t == "End Object":
                    if stack:
                        stack.pop()
                elif stack:
                    m = re.match(r'([A-Za-z_][A-Za-z0-9_ ]*)=(.*)$', t)
                    if m:
                        out.setdefault(stack[-1], {})[m.group(1)] = m.group(2).strip()
        _inst_cache[asset] = out
    return _inst_cache[asset]


def key_for_row(row):
    """Default keyboard key bound to a key row (from the game's DefaultInput.ini)."""
    if not os.path.exists(INPUT_INI):
        return None
    text = read_text(INPUT_INI)
    for action in (KEY_ROW_ACTIONS.get(row), "UI" + row, row):
        if not action:
            continue
        for m in re.finditer(r'ActionMappings=\(ActionName="%s",[^)]*Key=(\w+)\)' % re.escape(action), text):
            if not m.group(1).startswith("Gamepad"):
                return m.group(1)
    return None


_key_icons = None


def key_icon_path(key):
    """Picture of a key: the entry of KeyIconSets (DefaultGame.ini [/Script/AutoSettingsInput.AutoSettingsInputProjectConfig]) that lists it, preferring the
    keyboard / mouse set (tag "Icons"); falls back to the file name Keyboard_Black_<Key>."""
    global _key_icons
    if _key_icons is None:
        _key_icons = []
        ini = os.path.join(ROOT, "ui_logic", "config", "DefaultGame.ini")
        if os.path.exists(ini):
            for line in read_text(ini).splitlines():
                m = re.match(r'\+KeyIconSets=\(Tags=\(GameplayTags=\(\(TagName="([^"]+)"\)\)\),IconMap=\((.*)\)\)\s*$', line)
                if m:
                    _key_icons.append((m.group(1), dict(re.findall(r'\((\w+),\s*"([^"]+)"\)', m.group(2)))))
    for tag, icons in sorted(_key_icons, key=lambda t: t[0] != "Icons"):
        if key in icons:
            return icons[key]
    path = KEY_ICON % KEY_ICON_NAMES.get(key, key)   # not in the game's table: the file name, or the name a rule file gives (KEY_ICON_NAMES)
    return "%s.%s" % (path, path.rsplit("/", 1)[-1])


SLATE = os.path.join(TEX, "_slate")   # engine widget pictures named by brushes (ResourceName)
# EPaintColor (C++ enum of the game, order = index used by the slot's colour table)
PAINT_COLORS = ["White", "Blue", "Red", "Green", "Orange", "Purple", "Yellow", "Black", "Cyan", "Lime", "Pink", "Brown", "None", "Glitch"]
_theme_table = None


def slot_theme_colors():
    """Colour per theme, parsed out of W_InventoryItemSlot.SetNewBackgroundColorFromTheme (bytecode listing).
    That function selects one of 14 LinearColor constants by SlotTheme and stores it in DefaultBG_Color,
    which the slot then applies to its BG image."""
    global _theme_table
    if _theme_table is None:
        _theme_table = {}
        path = os.path.join(ROOT, "ui_logic", "cfg", "Blueprints", "Widgets", "Inventory", "W_InventoryItemSlot.txt")
        if os.path.exists(path):
            lines = read_text(path).splitlines()
            start = next((i for i, l in enumerate(lines) if l.startswith("FunctionExport SetNewBackgroundColorFromTheme")), None)
            if start is not None:
                consts = {}
                i = start + 1
                while i < len(lines) and not lines[i].startswith("FunctionExport"):
                    m = re.search(r"EX_LocalVariable \[(Temp_struct_Variable(?:_\d+)?)\]", lines[i])
                    if m and i + 5 < len(lines) and "LinearColor" in lines[i + 1]:
                        vals = [float(re.search(r"EX_FloatConst (\S+)", lines[i + 2 + t]).group(1)) for t in range(4)]
                        consts[m.group(1)] = dict(zip("RGBA", vals))
                    i += 1
                order = ["Temp_struct_Variable_%d" % n for n in range(13, 0, -1)] + ["Temp_struct_Variable"]
                for idx, name in enumerate(order):
                    if name in consts and idx < len(PAINT_COLORS):
                        _theme_table[PAINT_COLORS[idx]] = consts[name]
    return _theme_table


_string_tables = {}


def loctable(text):
    """LOCTABLE("/Game/StringTables/<table>.<table>", "<key>") -> the table's English text (None when not resolvable)."""
    m = re.search(r'LOCTABLE\("[^"]*?([A-Za-z0-9_]+)\.[A-Za-z0-9_]+",\s*"([^"]+)"\)', text or "")
    if not m:
        return None
    table, key = m.groups()
    if table not in _string_tables:
        entries = {}
        path = os.path.join(STRING_DIR, table + ".uexp")
        if os.path.exists(path):
            b = open(path, "rb").read()

            def fstr(p):
                (n,) = struct.unpack_from("<i", b, p)
                p += 4
                if n >= 0:
                    return b[p:p + n - 1].decode("utf8", "replace"), p + n
                return b[p:p - 2 * n - 2].decode("utf-16-le"), p - 2 * n
            # layout (checked on StringTable_Inventory.uexp): 10 header bytes, namespace FString, int32 count, count x (key, value)
            _ns, p = fstr(10)
            (count,) = struct.unpack_from("<i", b, p)
            p += 4
            for _ in range(count):
                k, p = fstr(p)
                v, p = fstr(p)
                entries[k] = v
        _string_tables[table] = entries
    value = _string_tables[table].get(key)
    if value is None:
        missing.add("string table entry not extracted: %s / %s" % (table, key))
    return value
def engine_default(cls_name, key):
    """Default of a property of an engine class, from ui_source/_engine_defaults/<Class>.t3d."""
    path = os.path.join(SRC, "_engine_defaults", cls_name + ".t3d")
    if os.path.exists(path):
        m = re.search(r"^\s*%s=(.*)$" % re.escape(key), read_text(path), re.M)
        if m:
            return m.group(1).strip()
    return None


def default_value(asset, key):
    """Default of a blueprint variable, from the native export of the class defaults."""
    path = os.path.join(SRC, asset[len("/Game/"):].replace("/", os.sep) + ".defaults.t3d")
    if os.path.exists(path):
        m = re.search(r"^\s*%s=(.*)$" % re.escape(key), read_text(path), re.M)
        if m:
            return m.group(1).strip()
    return None


needed = {}      # local path -> kind
missing = set()  # resources that cannot be drawn (materials, unknown textures)
assumptions = set()   # rules that depend on game code we could not read (native C++): listed in <out>.needed.json
live_bundles = {}     # MATERIAL_LIVE bundle local path -> its address, for the page's <head>
live_canvases = []    # MATERIAL_LIVE canvases of this page, in order: each gets its own ref (live3d.c<i>)


# ---------------------------------------------------------------- game data that code reads at runtime
# Data tables and class default objects are decoded by the engine itself: tools/ue_export_skills.py runs inside the Mod Editor
# (like tools/dump_widgets.ps1) and writes ui_logic/_data/<Table>.json (rows in table order) and ui_logic/_data/<Class>.defaults.t3d
# (Unreal's text export of the class default object = what a freshly created object holds before a save game / code changes it).
DATA_DIR = os.path.join(ROOT, "ui_logic", "_data")
LISTING_DIR = os.path.join(ROOT, "ui_logic", "cfg")
_data_cache = {}


def data_table(name):
    """Rows of a data table as a dict RowName -> row (table order), {} when the table was not exported."""
    key = ("table", name)
    if key not in _data_cache:
        path = os.path.join(DATA_DIR, name + ".json")
        if os.path.exists(path):
            _data_cache[key] = {r["Name"]: r for r in json.load(open(path, encoding="utf-8"))}
        else:
            missing.add("data table not exported: " + name)
            _data_cache[key] = {}
    return _data_cache[key]


def class_default(cls_name, prop):
    """Value text of a property of <cls>.defaults.t3d (class default object of a blueprint class); None when it is not listed
    (the export lists only properties that differ from the C++ default)."""
    path = os.path.join(DATA_DIR, cls_name + ".defaults.t3d")
    if not os.path.exists(path):
        missing.add("class defaults not exported: " + cls_name)
        return None
    m = re.search(r"^\s*%s=(.*)$" % re.escape(prop), read_text(path), re.M)
    return m.group(1).strip() if m else None


def row_name(handle):
    """'(RowName="X")' -> 'X'"""
    m = re.search(r'RowName="([^"]*)"', handle or "")
    return m.group(1) if m else None


def listing_function(asset, function):
    """Lines of one function of the bytecode listing ui_logic/cfg/<asset path>.txt."""
    key = ("listing", asset)
    if key not in _data_cache:
        path = os.path.join(LISTING_DIR, asset[len("/Game/"):].replace("/", os.sep) + ".txt")
        funcs, cur = {}, None
        for line in read_text(path).splitlines():
            if line.startswith("FunctionExport "):
                cur = funcs.setdefault(line[len("FunctionExport "):].strip(), [])
            elif cur is not None:
                cur.append(line)
        _data_cache[key] = funcs
    return _data_cache[key].get(function, [])


def usmap_enum(name):
    """Values of a C++ enum in order (index = the byte the bytecode uses), from ui_logic/Mappings.usmap (tools/usmap_enum.py)."""
    if "usmap" not in _data_cache:
        import importlib.util
        spec = importlib.util.spec_from_file_location("usmap_enum", os.path.join(ROOT, "tools", "usmap_enum.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _data_cache["usmap"] = mod.read_enums(os.path.join(ROOT, "ui_logic", "Mappings.usmap"))
    return _data_cache["usmap"][name]


def swap_resource(brush, texture_path):
    """The brush with another picture (SetBrushFromTexture(tex, bMatchSize=False) keeps size, margins and tint)."""
    tex = "/Script/Engine.Texture2D'%s'" % texture_path
    if re.search(r'ResourceObject="[^"]*"', brush):
        return re.sub(r'ResourceObject="[^"]*"', 'ResourceObject="%s"' % tex, brush)
    return brush[:-1] + ',ResourceObject="%s")' % tex


# Widgets that code creates with WidgetBlueprintLibrary::Create get the class defaults of the widget, nothing else.
_VIS = {"Visible": "VISIBLE", "Collapsed": "COLLAPSED", "Hidden": "HIDDEN", "HitTestInvisible": "HIT_TEST_INVISIBLE",
        "SelfHitTestInvisible": "SELF_HIT_TEST_INVISIBLE"}


def created_widget(asset, name, inst=None, props=None, slot=None):
    """Element for a widget the game's code creates and adds to a panel. Properties = the class defaults (<asset>.defaults.t3d);
    `inst` = the blueprint variables the code sets on it (ExposeOnSpawn / SetXByName); `slot` = what AddChildToX leaves (engine slot defaults)."""
    cls = asset.rsplit("/", 1)[-1] + "_C"
    p = {"visibility": _VIS.get(default_value(asset, "Visibility") or "Visible", "VISIBLE"),
         "render_opacity": float(default_value(asset, "RenderOpacity") or 1.0),
         "render_transform": default_value(asset, "RenderTransform") or "()",
         "render_transform_pivot": default_value(asset, "RenderTransformPivot") or "(X=0.5,Y=0.5)",
         "is_enabled": (default_value(asset, "bIsEnabled") or "True") == "True",
         "clipping": {"ClipToBounds": "CLIP_TO_BOUNDS"}.get(default_value(asset, "Clipping") or "", "INHERIT")}
    p.update(props or {})
    return {"name": name, "class": cls, "class_path": "%s.%s" % (asset, cls), "props": p, "slot": slot or {}, "inst": dict(inst or {}), "index": 0}


# ---------------------------------------------------------------- Skills tab (W_Player_Skills)
# State: a freshly created character. Everything here follows what the widgets' code does with the class defaults of
#   Abiotic_CharacterProgressionComponent (skills map, traits), Abiotic_GameInstance (MaxSkillLevel), Abiotic_PlayerState (PhD).
W_PLAYER_SKILLS = "/Game/Blueprints/Widgets/W_Player_Skills"
SKILL_ROW = "/Game/Blueprints/Widgets/W_PlayerSkill_Row"
SKILL_PIP = "/Game/Blueprints/Widgets/W_PlayerSkill_Pip"
CATEGORY_BAR = "/Game/Blueprints/Widgets/Inventory/W_SkillCategoryTitleBar"
JOB_SUMMARY = "/Game/Blueprints/Widgets/TraitSelect/W_Character_JobSummary"
PERK_FALLBACK_ICON = "/Game/Textures/GUI/SectorIcons/icon_questionmark_small.icon_questionmark_small"   # W_PlayerSkill_Pip.txt block 54
PERK_SCALE = "(Translation=(X=0.000000,Y=0.000000),Scale=(X=1.000000,Y=1.250000),Shear=(X=0.000000,Y=0.000000),Angle=0.000000)"
PIP_EMPTY_TINT = "(R=0.526042,G=0.526042,B=0.526042,A=1.000000)"


def skills_layout():
    """What W_Player_Skills.Construct builds in Vbox_Skills, read from ui_logic/cfg/Blueprints/Widgets/W_Player_Skills.txt:
      - it walks `CharacterSkills_Keys` of the player's Abiotic_CharacterProgressionComponent. That array is Map_Keys(CharacterSkills)
        (Abiotic_CharacterProgressionComponent.txt, Server_InitializeDefaultStats: Map_Keys -> CharacterSkills_Keys), so its order is the
        order of the map in the class default object (a map keeps insertion order; Map_Add on an existing key keeps its place);
      - keys whose ECharacterSkills value is one of SKIP are ignored (ubergraph block 979: NotEqual_ByteByte x3);
      - for every other key it calls AddCategoryIfNecessary(<array index>) and creates a W_PlayerSkill_Row whose `SkillRow`
        is the row name the switch of block 1316 returns for the key's ECharacterSkills value."""
    if "skills_layout" in _data_cache:
        return _data_cache["skills_layout"]
    fn = listing_function(W_PLAYER_SKILLS, "ExecuteUbergraph_W_Player_Skills")
    # row name per local struct variable: `Temp_struct_Variable_N = SkillRowHandle(RowName = X)`
    consts = {}
    for i, l in enumerate(fn):
        m = re.search(r"EX_LocalVariable \[(Temp_struct_Variable(?:_\d+)?)\]", l)
        if m and i + 2 < len(fn) and "SkillRowHandle" in fn[i + 1]:
            n = re.search(r"EX_NameConst (\S+)", fn[i + 2])
            if n:
                consts[m.group(1)] = n.group(1)
    # the switch that fills `SkillRow`: case <ECharacterSkills value> -> that local variable
    rows = {}
    start = next(i for i, l in enumerate(fn) if "EX_NameConst SkillRow" in l)
    i = start
    while i < len(fn) and "default:" not in fn[i]:
        m = re.search(r"case (\d+):", fn[i])
        if m:
            var = re.search(r"EX_LocalVariable \[(Temp_struct_Variable(?:_\d+)?)\]", fn[i + 2])
            rows[int(m.group(1))] = consts[var.group(1)]
        i += 1
    # keys that are skipped: the three NotEqual_ByteByte(Array_Get_Item, const) tests of the loop body
    skip = set()
    for i, l in enumerate(fn):
        if "NotEqual_ByteByte" in l and "[CallFunc_Array_Get_Item_1]" in fn[i + 1] and "EX_ByteConst" in fn[i + 2]:
            skip.add(int(fn[i + 2].split()[-1]))
    # AddCategoryIfNecessary(Int): header only when Int equals one of the EqualEqual_IntInt constants; title text from the switch
    cat = listing_function(W_PLAYER_SKILLS, "AddCategoryIfNecessary")
    header_at = set()
    for i, l in enumerate(cat):
        if "EqualEqual_IntInt" in l and "[Int]" in cat[i + 1] and "EX_IntConst" in cat[i + 2]:
            header_at.add(int(cat[i + 2].split()[-1]))
    texts = {}    # Temp_text_Variable_N -> LOCTABLE key (empty literal -> None)
    for i, l in enumerate(cat):
        m = re.search(r"EX_LocalVariable \[(Temp_text_Variable(?:_\d+)?)\]", l)
        if m and i + 1 < len(cat) and "EX_TextConst" in cat[i + 1]:
            k = re.search(r"TableKey\s*=\s*(\S+)", cat[i + 3]) if i + 3 < len(cat) and "TableId" in cat[i + 2] else None
            tid = re.search(r"TableId\s*=\s*(\S+)", cat[i + 2]) if k else None
            texts[m.group(1)] = 'LOCTABLE("%s", "%s")' % (tid.group(1), k.group(1)) if k else None
    titles = {}
    start = next(i for i, l in enumerate(cat) if "EX_NameConst TitleText" in l)
    i = start
    while i < len(cat) and "default:" not in cat[i]:
        m = re.search(r"case (\d+):", cat[i])
        if m:
            var = re.search(r"EX_LocalVariable \[(Temp_text_Variable(?:_\d+)?)\]", cat[i + 2])
            titles[int(m.group(1))] = texts.get(var.group(1))
        i += 1
    skills_map = class_default("Abiotic_CharacterProgressionComponent", "CharacterSkills")   # ((Key, (Skill=(RowName="..."))), ...)
    keys = [item[0] for item in parse(skills_map)] if skills_map else []
    _data_cache["skills_layout"] = {"rows": rows, "skip": skip, "header_at": header_at, "titles": titles, "keys": keys,
                                    "enum": usmap_enum("ECharacterSkills")}
    return _data_cache["skills_layout"]


def skills_panel_children(r):
    """Children W_Player_Skills.Construct adds to Vbox_Skills (AddChildToVerticalBox: slot = engine default, Automatic / Fill / Fill)."""
    L = skills_layout()
    out = []
    for idx, key in enumerate(L["keys"]):
        value = L["enum"].index(key)
        if value in L["skip"]:
            continue
        if idx in L["header_at"] and L["titles"].get(idx):
            # W_SkillCategoryTitleBar.Construct: Title.SetText(ToUpper(TitleText))
            out.append(created_widget(CATEGORY_BAR, "SkillCategory_%d" % idx, inst={"TitleText": (loctable(L["titles"][idx]) or "").upper()}))
        out.append(created_widget(SKILL_ROW, "SkillRow_%d" % idx, inst={"SkillRow": L["rows"][value]}))
    return out


def skill_perk_at_level(skill, level):
    """First perk of a skill at a level. PlayerFunctionLibrary::GetSkillPerksAtLevel is native game code (no source available);
    it is taken to return the DT_SkillPerks rows whose SkillRow is `skill` and whose RequiredLevel is `level`, in table order
    (the pips of the real screenshot show exactly these levels). W_PlayerSkill_Row Construct uses Array_Get(FoundPerkRows, 0)."""
    assumptions.add("PlayerFunctionLibrary::GetSkillPerksAtLevel (native, body not readable): taken as DT_SkillPerks rows with SkillRow == skill and "
                    "RequiredLevel == level, in table order")
    for name, row in data_table("DT_SkillPerks").items():
        if row_name(row.get("SkillRow")) == skill and int(row.get("RequiredLevel", 0)) == level:
            return name, row
    return None, None


def skill_row_pips(r):
    """W_PlayerSkill_Row.Construct (ui_logic/cfg/Blueprints/Widgets/W_PlayerSkill_Row.txt, ubergraph blocks 751 / 569 / 20 / 399): while HBox_SkillLevels
    is empty it creates MaxSkillLevel pips (loop i = 0 .. MaxSkillLevel-1: W_PlayerSkill_Pip with PipIndex = i, AddChildToHorizontalBox,
    then Get Skill Perks(SkillRow, i + 1) and SetPerk(first row) when one exists). MaxSkillLevel = class default of Abiotic_GameInstance."""
    skill = r.inst.get("SkillRow")
    maxlevel = int(class_default("Abiotic_GameInstance", "MaxSkillLevel") or 0)
    out = []
    for i in range(maxlevel):
        perk, row = skill_perk_at_level(skill, i + 1)
        inst, props = {"PipIndex": i}, {}
        if row is not None:
            # W_PlayerSkill_Pip.SetPerk (blocks 70 / 157 / 340 / 290 / 377): GetSkillPerkRow valid -> SetRenderScale(1, 1.25) on the pip;
            # GetBuffDebuffRow(perk.BuffDebuff) valid -> AsyncLoad_PerkIcon(row.Icon); not valid (ERowValid 1) -> AsyncLoad_PerkIcon(empty)
            # -> icon_questionmark_small. AsyncLoad_PerkIcon (blocks 375, 105, 199, 54): PerkIcon.SetBrushFromTexture + SetVisibility(4).
            buff = data_table("DT_BuffsDebuffs").get(row_name(row.get("BuffDebuff")))
            inst["Perk"] = perk
            inst["PerkIcon"] = (buff or {}).get("Icon") or PERK_FALLBACK_ICON
            props["render_transform"] = PERK_SCALE
        out.append(created_widget(SKILL_PIP, "Pip_%d" % i, inst=inst, props=props))
    return out


def skills_job_data(r):
    """RefreshAllSkills (W_Player_Skills.txt, block 594): W_Character_JobSummary.RefreshSummary(Conv_NameToAnyTrait(Conv_PhDToName(PlayerState.PhD))).
    PlayerState.PhD of a new player state = class default of Abiotic_PlayerState."""
    return {"JobData": row_name(class_default("Abiotic_PlayerState", "PhD"))}


TRAIT_ENTRY = "/Game/Blueprints/Widgets/W_PlayerTrait_Entry"
TRAIT_COLUMNS = 5


def skills_trait_entries(r):
    """RefreshAllSkills (W_Player_Skills.txt block 736 / 1089): TraitGrid.ClearChildren, then for every trait of GetTraits(IncludePhD=False)
    one W_PlayerTrait_Entry (TraitRow = trait) added with AddChildToUniformGrid(Row = index / 5, Column = index % 5), slot HorizontalAlignment = 2 (Center).
    GetTraits (Abiotic_CharacterProgressionComponent.txt): the component's `Traits` and, for every trait in that list, the traits its row forces
    (TraitsForcedByThisTrait, AddUnique). The class default of `Traits` is empty (a character's traits come from the save game),
    so a fresh character has no entries."""
    initial = re.findall(r'RowName="([^"]*)"', class_default("Abiotic_CharacterProgressionComponent", "Traits") or "")
    i = 0
    while i < len(initial):                       # the loop walks the list while AddUnique grows it
        row = data_table("CDT_AllTraits").get(initial[i])
        for forced in re.findall(r'RowName="([^"]*)"', (row or {}).get("TraitsForcedByThisTrait", "")) if row else []:
            if forced not in initial:
                initial.append(forced)
        i += 1
    return [created_widget(TRAIT_ENTRY, "Trait_%d" % n, inst={"TraitRow": t},
                           slot={"row": n // TRAIT_COLUMNS, "column": n % TRAIT_COLUMNS,
                                 "horizontal_alignment": "H_ALIGN_CENTER", "vertical_alignment": "V_ALIGN_TOP"})   # UniformGridSlot defaults: Left / Top
            for n, t in enumerate(initial)]


# Rules that change the properties of elements inside a widget instance. fn(renderer, instance variables, element, props) -> props
def _rule_category_bar(r, inst, e, p):
    if e["name"] == "Title" and inst.get("TitleText") is not None:
        p = dict(p, text=inst["TitleText"])
    return p


def _rule_skill_row(r, inst, e, p):
    if e["name"] == "SkillIcon":
        # RefreshSkillInfo (W_PlayerSkill_Row.txt block 1164): SkillIcon.SetBrushFromSoftTexture(GetSkillRow(SkillRow).Icon, bMatchSize=False)
        icon = data_table("DT_Skills").get(inst.get("SkillRow"), {}).get("Icon")
        if icon:
            p = dict(p, brush=swap_resource(p["brush"], icon))
    return p


def _rule_skill_pip(r, inst, e, p):
    if e["name"] == "PipBorder":
        # RefreshSkillInfo with CurrentXP == 0 (block 1808 -> 1860) calls SetPipState(0, Disabled=False); SetPipState (W_PlayerSkill_Pip.txt
        # block 288, Percentage <= 0): PipBorder Visible(0), brush Inventory_SkillPip_Empty, BrushColor (0.526042 x3, 1); SkillProgressBar Hidden(2)
        p = dict(p, visibility="VISIBLE", brush_color=PIP_EMPTY_TINT)
    elif e["name"] == "SkillProgressBar":
        p = dict(p, visibility="HIDDEN")
    elif e["name"] == "PerkIcon" and inst.get("PerkIcon"):
        p = dict(p, visibility="SELF_HIT_TEST_INVISIBLE", brush=swap_resource(p["brush"], inst["PerkIcon"]))
    return p


def _rule_trait_entry(r, inst, e, p):
    # W_PlayerTrait_Entry.Construct (W_PlayerTrait_Entry.txt blocks 275 / 314 / 397 / 746 / 90): GetAnyTraitRow(TraitRow) valid ->
    # LoadAsset(TraitIcon) -> PhDIcon.SetBrushFromTexture(icon, bMatchSize=False) + SetVisibility(Visible(0))
    row = data_table("CDT_AllTraits").get(inst.get("TraitRow"))
    if e["name"] == "PhDIcon" and row and row.get("TraitIcon"):
        p = dict(p, visibility="VISIBLE", brush=swap_resource(p["brush"], row["TraitIcon"]))
    return p


def _rule_job_summary(r, inst, e, p):
    # RefreshSummary (W_Character_JobSummary.txt blocks 497 / 585 / 397 / 644): GetAnyTraitRow(JobData) -> CurrentJobTitle_Text.SetText(TraitName),
    # Image_JobIcon <- LoadAsset(TraitIcon); GetJobBannerRow(JobData) -> JobImage <- LoadAsset(Texture2D).
    # GetAnyTraitRow / GetJobBannerRow are native; AnyTrait rows = CDT_AllTraits (composite of DT_PhDs + DT_Traits), banners = DT_JobBanners.
    row = data_table("CDT_AllTraits").get(inst.get("JobData"))
    if row is None:
        return p
    assumptions.add("AnyTraitHandleFunctionLibrary::GetAnyTraitRow (native): taken as the row of CDT_AllTraits with that name")
    if e["name"] == "CurrentJobTitle_Text" and loctable(row.get("TraitName")):
        p = dict(p, text=loctable(row["TraitName"]))
    elif e["name"] == "Image_JobIcon" and row.get("TraitIcon"):
        p = dict(p, brush=swap_resource(p["brush"], row["TraitIcon"]))
    elif e["name"] == "JobImage":
        banner = data_table("DT_JobBanners").get(inst.get("JobData"))
        if banner and banner.get("Texture2D"):
            p = dict(p, brush=swap_resource(p["brush"], banner["Texture2D"]))
    return p


# Slot values code changes at runtime: (widget short name, element) -> fn(renderer, instance variables, element, slot dict) -> slot dict
SLOT_RULES = {}
INSTANCE_RULES = {"W_SkillCategoryTitleBar": _rule_category_bar, "W_PlayerSkill_Row": _rule_skill_row,
                  "W_PlayerSkill_Pip": _rule_skill_pip, "W_Character_JobSummary": _rule_job_summary,
                  "W_PlayerTrait_Entry": _rule_trait_entry}
# Widgets code adds to a panel: (owner widget, panel element) -> fn(renderer) -> list of created_widget() elements
RUNTIME_CHILDREN = {("W_Player_Skills", "Vbox_Skills"): skills_panel_children,
                    ("W_Player_Skills", "TraitGrid"): skills_trait_entries,
                    ("W_PlayerSkill_Row", "HBox_SkillLevels"): skill_row_pips}
# Blueprint variables code sets on a widget that is already in the tree: (owner widget, element) -> fn(renderer) -> {variable: value}
RUNTIME_INST = {("W_Player_Skills", "W_Character_JobSummary"): skills_job_data}


# ---------------------------------------------------------------- data helpers
# Child widget blueprints that add no widgets of their own (empty WidgetTree) show the widget tree of their parent class
# (UMG: a child blueprint inherits its parent's WidgetTree). asset -> parent asset; the table is filled by the rule files
# (each entry cites how the parent was identified). One mechanism for every user of the table:
#   - load(child) returns the parent's tree (marked d["inherited"] = parent asset), instance_values(child) the parent's nested-widget values;
#   - whose rules apply to a nested instance of the child (Renderer.render, "a nested game widget"; rules_of_own()):
#       a rule table names the child (its code was traced as a class of its own: W_MainMenuButton_Mods, W_GameCommand_ShortcutItem ...) -> the child's
#       rules, with the instance values as exported; those rules read the child's class defaults themselves;
#       no rule names it -> it is drawn as its parent class: the parent's rules and the engine-side special cases written for the parent apply, and
#       the child's class defaults (<child>.defaults.t3d) are the base of its instance variables: the child's defaults override the parent's,
#       values set on the instance override both (W_TransmogItemSlot -> W_InventoryItemSlot).
INHERIT_TREE = {}
WIDGET_PARENTS = INHERIT_TREE   # the same table under the name the `invmodes` rule file uses
# UniformGridPanels whose definition children are real (not placeholders that code replaces): (widget short name, element) -> drawn with their Row / Column slots
UNIFORM_STATIC = set()


def load(asset):
    if asset not in _cache:
        d = json.load(open(os.path.join(DUMP, INDEX[asset]["file"]), encoding="utf-8"))
        if not d["elements"] and asset in INHERIT_TREE:
            d = json.load(open(os.path.join(DUMP, INDEX[INHERIT_TREE[asset]]["file"]), encoding="utf-8"))
            d["inherited"] = INHERIT_TREE[asset]
        d["by_name"] = {e["name"]: e for e in d["elements"]}
        kids = {}
        for e in d["elements"]:
            kids.setdefault(e.get("parent"), []).append(e)
        for k in kids.values():
            k.sort(key=lambda e: e.get("index", 0))
        d["kids"] = kids
        _cache[asset] = d
    return _cache[asset]


def class_defaults(asset):
    """Every variable of the native export of a widget's class defaults (<asset>.defaults.t3d): {name: value text}."""
    path = os.path.join(SRC, asset[len("/Game/"):].replace("/", os.sep) + ".defaults.t3d")
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"^\s*(\w+)=(.*)$", read_text(path), re.M)} if os.path.exists(path) else {}


def rules_of_own(short):
    """True when a rule table has an entry for the widget `short` (key = the short name, or a tuple that starts with it)."""
    g = globals()
    for table in ("INSTANCE_RULES", "RUNTIME_VISIBILITY", "RUNTIME_TEXT", "RUNTIME_PROPS", "RUNTIME_CHILDREN", "RUNTIME_INST", "SLOT_RULES", "NESTED_PROPS",
                  "UNIFORM_STATIC", "RUNTIME_PASSIVE", "SLOT_ITEMS", "GRID_ITEMS", "ITEM_ELEMENT_RULES", "LIST_ENTRIES", "REC_ELEMENT_RULES", "TIP_ALIAS"):
        for key in g.get(table, ()):
            if key == short or (isinstance(key, tuple) and key and key[0] == short):
                return True
    return False


def parse(text):
    """Parses Unreal's struct text '(A=1,B=(X=2),C="s")' into dicts / lists / scalars."""
    pos = 0

    def value():
        nonlocal pos
        if pos < len(text) and text[pos] == "(":
            pos += 1
            out, items, keyed = {}, [], False
            while pos < len(text) and text[pos] != ")":
                m = re.compile(r"[A-Za-z_][A-Za-z0-9_ ]*(?:\(\d+\))?=").match(text, pos)
                if m:
                    key = m.group()[:-1]
                    pos = m.end()
                    out[key] = value()
                    keyed = True
                else:
                    items.append(value())
                if pos < len(text) and text[pos] == ",":
                    pos += 1
            pos += 1
            return out if keyed or not items else items
        if pos < len(text) and text[pos] == '"':
            end = pos + 1
            while end < len(text) and text[end] != '"':
                end += 2 if text[end] == "\\" else 1
            s = text[pos + 1:end]
            pos = end + 1
            return s
        m = re.compile(r"[^,()]*(?:'[^']*')?").match(text, pos)
        tok = m.group()
        pos = m.end()
        try:
            return float(tok)
        except ValueError:
            return tok
    return value() if isinstance(text, str) and text.startswith("(") else text


def srgb(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def color(c, mul=None):
    """Linear colour dict (optionally multiplied by another) -> (css rgba string, alpha, is_white)."""
    r, g, b, a = c.get("R", 1.0), c.get("G", 1.0), c.get("B", 1.0), c.get("A", 1.0)
    if mul:
        r, g, b, a = r * mul.get("R", 1.0), g * mul.get("G", 1.0), b * mul.get("B", 1.0), a * mul.get("A", 1.0)
    white = r > 0.999 and g > 0.999 and b > 0.999
    css = "rgba(%d, %d, %d, %.3g)" % (round(srgb(r) * 255), round(srgb(g) * 255), round(srgb(b) * 255), a)
    return css, a, white


def slate_color(v):
    """FSlateColor text -> linear colour dict or None (use the inherited foreground)."""
    d = parse(v) if isinstance(v, str) else v
    if not isinstance(d, dict):
        return None
    if "SpecifiedColor" in d or "ColorUseRule" in d:
        if str(d.get("ColorUseRule", "UseColor_Specified")) != "UseColor_Specified":
            return None
        return d.get("SpecifiedColor", {})
    return d


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24])


def font_metrics(file_name):
    """Line height / em from the font's own tables (what the engine uses)."""
    data = open(os.path.join(FONTS, file_name), "rb").read()
    num = struct.unpack_from(">H", data, 4)[0]
    tables = {}
    for i in range(num):
        tag, _c, off, _l = struct.unpack_from(">4sIII", data, 12 + 16 * i)
        tables[tag] = off
    upm = struct.unpack_from(">H", data, tables[b"head"] + 18)[0]
    asc, desc, gap = struct.unpack_from(">hhh", data, tables[b"hhea"] + 4)
    return (asc - desc + gap) / upm


_glyph_cache = {}


def text_em_width(file_name, text):
    """Width of a single line of text in em, from the font's own tables (cmap format 4 / 12 + hmtx); None when it cannot be read.
    Slate lays text out with the glyph advances of the font at the pixel size; no kerning is applied here (the fonts' kerning lives in GPOS,
    which FreeType's FT_Get_Kerning does not read)."""
    if file_name not in _glyph_cache:
        data = open(os.path.join(FONTS, file_name), "rb").read()
        num = struct.unpack_from(">H", data, 4)[0]
        tables = {}
        for i in range(num):
            tag, _c, off, _l = struct.unpack_from(">4sIII", data, 12 + 16 * i)
            tables[tag] = off
        upm = struct.unpack_from(">H", data, tables[b"head"] + 18)[0]
        nhm = struct.unpack_from(">H", data, tables[b"hhea"] + 34)[0]
        cmap = tables[b"cmap"]
        ntab = struct.unpack_from(">H", data, cmap + 2)[0]
        sub = None
        for i in range(ntab):
            pid, eid, off = struct.unpack_from(">HHI", data, cmap + 4 + 8 * i)
            fmt = struct.unpack_from(">H", data, cmap + off)[0]
            if fmt in (4, 12) and (sub is None or fmt == 12 or (pid, eid) == (3, 1)):
                sub = (cmap + off, fmt)
        adv = [struct.unpack_from(">H", data, tables[b"hmtx"] + 4 * g)[0] for g in range(nhm)]
        _glyph_cache[file_name] = (data, sub, adv, upm)
    data, sub, adv, upm = _glyph_cache[file_name]
    if sub is None:
        return None

    def glyph(cp):
        off, fmt = sub
        if fmt == 12:
            n = struct.unpack_from(">I", data, off + 12)[0]
            for i in range(n):
                s, e, g = struct.unpack_from(">III", data, off + 16 + 12 * i)
                if s <= cp <= e:
                    return g + cp - s
            return 0
        segx2 = struct.unpack_from(">H", data, off + 6)[0]
        ends, starts = off + 14, off + 16 + segx2
        deltas, ranges = starts + segx2, starts + 2 * segx2
        for i in range(segx2 // 2):
            end = struct.unpack_from(">H", data, ends + 2 * i)[0]
            if cp <= end:
                start = struct.unpack_from(">H", data, starts + 2 * i)[0]
                if cp < start:
                    return 0
                delta = struct.unpack_from(">h", data, deltas + 2 * i)[0]
                rng = struct.unpack_from(">H", data, ranges + 2 * i)[0]
                if rng == 0:
                    return (cp + delta) & 0xFFFF
                g = struct.unpack_from(">H", data, ranges + 2 * i + rng + 2 * (cp - start))[0]
                return (g + delta) & 0xFFFF if g else 0
        return 0
    total = 0
    for ch in text:
        g = glyph(ord(ch))
        total += adv[min(g, len(adv) - 1)]
    return total / upm


def text_fit(self, out, e):
    """Measures the rendering `out` of a TextBlock (e): (out, number of lines, widest line in em) or None when it cannot be measured. A text that wraps at WrapTextAt
    (auto_wrap_text) is first broken into lines at its natural size (greedy at spaces, like FTextLayout, each line break starting a new paragraph) and `out`
    then carries those line breaks (white-space: pre)."""
    import html as _html
    fam, wt, sl = (re.search(r"font-family: '([^']+)'", out), re.search(r"font-weight: (\d+)", out), re.search(r"font-style: (\w+)", out))
    body = re.search(r'>(?:<span style="display: block[^"]*">)?([^<]*)(?:</span>)?</div>\s*$', out)
    fonts = getattr(self, "fonts_used", {})
    if not (fam and wt and sl and body and (fam.group(1), int(wt.group(1)), sl.group(1)) in fonts):
        return None
    try:
        ff = fonts[(fam.group(1), int(wt.group(1)), sl.group(1))]
        text = _html.unescape(body.group(1))
        mspan = re.search(r'<span style="display: block; max-width: ([\d.]+)px', out)   # the renderer's wrapped text: a block with max-width = WrapTextAt
        wrap_at = float(mspan.group(1)) if mspan else 0.0
        fpx = re.search(r"font-size: ([\d.]+)px", out)
        lines = text.split("\n")
        if wrap_at >= 1 and fpx:
            limit, lines = wrap_at / float(fpx.group(1)), []
            for para in text.split("\n"):
                cur = ""
                for word in para.split(" "):
                    cand = (cur + " " + word) if cur else word
                    if cur and text_em_width(ff, cand) > limit:
                        lines.append(cur)
                        cur = word
                    else:
                        cur = cand
                lines.append(cur)
            out = re.sub(r'<span style="display: block[^"]*">[^<]*</span>', _html.escape("\n".join(lines), quote=False).replace("{", "&#123;").replace("}", "&#125;"), out, count=1)
            out = out.replace("white-space: pre-wrap", "white-space: pre", 1)
        return out, len(lines), max(text_em_width(ff, ln) for ln in lines)
    except Exception:
        return None


# Canvas children the game's code makes visible as SelfHitTestInvisible (short asset name, element); filled by the rule files (see passive_over_interactive)
RUNTIME_PASSIVE = set()
UGRID_STATIC = UNIFORM_STATIC   # the same table under the name the `character` rule file uses


SWITCH_INDEX = {}   # WidgetSwitcher element name -> index of the child to show (default 0)
EXTRA_ROOTS = []    # [(widget asset, {css placement})]: more widgets drawn on the same artboard after the main one (rule files fill it: specimen sheets)
PLACE = []          # --place L,T,W,H: the root widget is drawn at that rectangle of the artboard (where its parent places it in the game) instead of filling it
SCREEN_MODES = {}   # widget asset -> fn(mode name) -> state text. Rule files register how one MODE of a screen is derived from the game's code
                    # (it fills RUNTIME_VISIBILITY / RUNTIME_PROPS / RUNTIME_TEXT / SWITCH_INDEX / NAV_ACTIVE); chosen with --mode NAME
FILTER_TAB = "W_Tab_General"   # checked W_RecipeFilterTab: Construct -> ChangeFilter(False, W_Tab_General); rule files set the tab a state selects
NAV_ACTIVE = None   # name of the checked nav bar tab ("" = none) when a mode decides it (UncheckAllTabs); None = follow --switch WS_Primary
PANES = set()       # WidgetSwitcher names drawn with ALL their tab children, the visible one chosen by the nav bar's radio buttons (--panes NAME)
# Which nav-bar tab belongs to which WS_Primary child (DESIGN_GENERATOR.md: 0 backpack, 1 health, 2 crafting, 3 journal, 4 skills) and the icon
# colours W_PlayerInventory_Main.UncheckAllTabs writes (ui_logic/cfg/Blueprints/Widgets/Inventory/W_PlayerInventory_Main.txt: block 538-696
# sets every tab icon to (0.074214, 0.212231, 0.187821); block 1932-2083 sets the active tab icon to (0.262251, 1, 0.964687)).
NAV_TABS = ["Tab_Backpack", "Tab_Health", "Tab_Crafting", "Tab_Journal", "Tab_Skills"]
NAV_ICON_ACTIVE = "(R=0.262251,G=1,B=0.964687,A=1)"
NAV_ICON_INACTIVE = "(R=0.074214,G=0.212231,B=0.187821,A=1)"


# ---------------------------------------------------------------- tooltips
# The game gives its widgets a tooltip with AbioticFunctionLibrary.CreateNewButtonGenericTooltip(Target, Text, Text_Additional, Text_Negative,
# WorldContext) (ui_logic/cfg/Blueprints/Libraries/AbioticFunctionLibrary.txt, listing line 3093): it creates a W_GenericTooltip, sets its three
# text properties and calls Target.SetToolTip(it). UWidget::SetToolTip wraps the widget in an SToolTip with TextMargin 0 and no border image
# (UMG/Private/Components/Widget.cpp:532-548), so the picture is W_GenericTooltip itself (W_GenericTooltip.RefreshTooltip: a text that is empty
# is Collapsed, otherwise SetText + SelfHitTestInvisible; W_GenericTooltip.txt).
# Calls the generator draws (asset short name -> target elements; "Self" = the widget itself). Each of these runs unconditionally in Construct
# (checked with the control-flow path from Construct to the call), except where noted:
TIP_TARGETS = {
    "W_Inventory_NavBar": {"Tab_Backpack", "Tab_Health", "Tab_Crafting", "Tab_Journal", "Tab_Skills"},   # Construct block 1018
    "W_RecipeFilterTab": {"Self"},                                          # Construct block 891; Text = instance variable DisplayText
    "W_Inventory_PlayerBackpack": {"Button_SortWeight"},                    # Construct block 123, behind IsValid() checks of the inventory references
    "W_InventoryWeight": {"TooltipBorder"},                                 # Construct block 1122
    "W_Inventory_HealthPanel": {"HeadIndicator", "HealthBar"},              # Construct (!RanConstruct branch), block 637; HealthBarIcon shares HealthBar's tooltip widget
    "W_Player_Journal_Main": {"ClearCorpseWaypointsButton"},                # Construct block 2381
}
# W_Inventory_HealthPanel Construct block 637: HealthBarIcon.SetToolTip(HealthBar.ToolTipWidget) -> the icon shows the health bar's tooltip
TIP_ALIAS = {("W_Inventory_HealthPanel", "HealthBarIcon"): "HealthBar"}
_tip_cache = {}


def tooltip_calls(asset):
    """CreateNewButtonGenericTooltip calls in the listing of a widget: {target: (text, additional, negative)}; each argument is
    ("loc", table, key) | ("empty",) | ("var", name) | ("dyn",)."""
    if asset in _tip_cache:
        return _tip_cache[asset]
    out = {}
    path = os.path.join(ROOT, "ui_logic", "cfg", asset[len("/Game/"):].replace("/", os.sep) + ".txt")
    if os.path.exists(path):
        lines = read_text(path).splitlines()
        for i, l in enumerate(lines):
            if "EX_LocalVirtualFunction CreateNewButtonGenericTooltip" not in l:
                continue
            base = len(re.match(r"\d+:(\s+)EX_", l).group(1))
            args, cur, j = [], None, i + 1
            while j < len(lines) and len(args) < 5:
                m = re.match(r"\d+:(\s+)(EX_\w+)(.*)$", lines[j])
                if m and len(m.group(1)) == base + 4:
                    cur = {"op": m.group(2), "rest": m.group(3).strip(), "extra": []}
                    args.append(cur)
                elif m and len(m.group(1)) <= base:
                    break
                elif not m and cur is not None:
                    cur["extra"].append(lines[j].strip())
                j += 1
            if len(args) < 5:
                continue

            def text(a):
                if a["op"] == "EX_TextConst":
                    key = next((re.search(r"=\s*(\S+)", x).group(1) for x in a["extra"] if x.startswith("TableKey")), None)
                    tab = next((re.search(r"=\s*(\S+)", x).group(1) for x in a["extra"] if x.startswith("TableId")), None)
                    return ("loc", tab, key) if key and tab else (("empty",) if not a["extra"] else ("dyn",))
                v = re.search(r"\[([^\]]+)\]", a["rest"])
                return ("var", v.group(1)) if a["op"] == "EX_InstanceVariable" and v else ("dyn",)
            t = args[0]
            tv = re.search(r"\[([^\]]+)\]", t["rest"])
            target = "Self" if t["op"] == "EX_Self" else (tv.group(1) if t["op"] == "EX_InstanceVariable" and tv else None)
            if target and target not in out:
                out[target] = (text(args[1]), text(args[2]), text(args[3]))
    _tip_cache[asset] = out
    return out


def tooltip_texts(asset, target, inst):
    """The three strings of the generic tooltip of `target` in `asset` (None when dynamic or not defined)."""
    short = asset.rsplit("/", 1)[-1]
    if target not in TIP_TARGETS.get(short, ()):
        return None
    call = tooltip_calls(asset).get(target)
    if not call:
        return None
    res = []
    for a in call:
        if a[0] == "empty":
            res.append("")
        elif a[0] == "loc":
            s = loctable('LOCTABLE("%s", "%s")' % (a[1], a[2]))
            if s is None:
                return None
            res.append(s)
        elif a[0] == "var":
            raw = inst.get(a[1]) or default_value(asset, a[1])
            s = loctable(raw) if raw and "LOCTABLE" in raw else None
            if s is None:
                return None
            res.append(s)
        else:
            return None
    return tuple(res)


# ---------------------------------------------------------------- widget animations started by hover events
# A Button's OnHovered / OnUnhovered play a widget animation (UserWidget.PlayAnimation) forwards / backwards. Listings:
#   W_HealthEntry.txt: OnHovered -> ubergraph block 2504 PlayAnimation(ShowDescription, start, 1 loop, PlayMode 0 = Forward, speed 1.5);
#     OnUnhovered -> block 2735 PlayAnimation(ShowDescription, End - Current, 1, PlayMode 1 = Reverse, speed 2) (bindings: W_HealthEntry.class.t3d
#     ComponentDelegateBindings: Button_0 OnHovered = ..._1_, OnUnhovered = ..._2_; EUMGSequencePlayMode: 0 Forward, 1 Reverse).
#   W_Inventory_NavBar.txt: Button_LeftArrow OnHovered -> block 10 (Forward) / OnUnhovered -> block 243 (Reverse), animation LArrow_Bloom;
#     Button_RightArrow OnHovered -> block 139 / OnUnhovered -> block 87, animation RArrow_Bloom.
# The animations' keys are in the widget's .class.t3d (MovieScene tracks). WHAT IS NOT KNOWN from the files at hand: the interpolation between
# keys (the export lists only non-default key fields; the default of FMovieSceneFloatValue is in the MovieScene module, not in engine_src) and the
# tick resolution (seconds per tick) -> the curve and the duration of the transition are NOT emulated: while hovered every animated property has
# the value of its last key (the end state; the BP passes bRestoreState = False, so the animation's last value stays), when not hovered the
# definition's value. (After a full hover cycle the game would leave the FIRST key's value instead, e.g. DescText Top 23.148 instead of 20: needs
# state, not emulated.) See hover_rules.
HOVER_ANIMS = {
    "W_HealthEntry": [("Button_0", "ShowDescription")],
    "W_Inventory_NavBar": [("Button_LeftArrow", "LArrow_Bloom"), ("Button_RightArrow", "RArrow_Bloom")],
}


def anim_tracks(asset, anim):
    """Tracks of a widget animation from the native export: [{widget, slot (bool: the track animates the widget's slot), prop, curves {channel: (times, values)}}]."""
    path = os.path.join(SRC, asset[len("/Game/"):].replace("/", os.sep) + ".class.t3d")
    lines = read_text(path).splitlines()
    start = next((i for i, l in enumerate(lines) if re.match(r'\s*Begin Object Name="%s_INST"' % re.escape(anim), l)), None)
    if start is None:
        return []
    indent = len(lines[start]) - len(lines[start].lstrip())
    end = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == "End Object" and len(lines[i]) - len(lines[i].lstrip()) == indent)
    block = lines[start:end]
    tracks = {}
    cur = None
    for l in block:
        m = re.match(r'\s*Begin Object Name="(\w+Track_\d+)"', l)
        if m:
            cur = tracks.setdefault(m.group(1), {"prop": None, "curves": {}})
            continue
        if cur is None:
            continue
        m = re.match(r'\s*UniqueTrackName="([^"]+)"', l)
        if m:
            cur["prop"] = m.group(1)
            cur = None
            continue
        m = re.match(r'\s*(\w+(?:\(\d+\))?)=(\(Times=.*\))\s*$', l)
        if m:
            d = parse(m.group(2))
            if isinstance(d, dict) and isinstance(d.get("Times"), (list, dict)):
                times = d["Times"] if isinstance(d["Times"], list) else []
                vals = d.get("Values", [])
                vals = vals if isinstance(vals, list) else []
                cur["curves"][m.group(1)] = ([t.get("Value", 0) if isinstance(t, dict) else 0 for t in times],
                                             [v.get("Value", 0.0) if isinstance(v, dict) else 0.0 for v in vals])
    guid_tracks, binds = {}, {}
    for l in block:
        m = re.match(r'\s*ObjectBindings\(\d+\)=\(ObjectGuid=(\w+),BindingName="[^"]*",Tracks=\((.*)\)\)', l)
        if m:
            guid_tracks[m.group(1)] = re.findall(r"'(\w+Track_\d+)'", m.group(2))
        m = re.match(r'\s*AnimationBindings\(\d+\)=\(WidgetName="(\w+)"(?:,SlotWidgetName="\w+")?,AnimationGuid=(\w+)\)', l)
        if m:
            binds[m.group(2)] = (m.group(1), "SlotWidgetName" in l)
    out = []
    for g, names in guid_tracks.items():
        if g in binds:
            for n in names:
                if n in tracks and tracks[n]["prop"]:
                    out.append({"widget": binds[g][0], "slot": binds[g][1], "prop": tracks[n]["prop"], "curves": tracks[n]["curves"]})
    return out


def transform_css(p, scale=None):
    """The element's RenderTransform as CSS (same rule as render()), optionally with another scale."""
    rt = parse(p.get("render_transform", "()"))
    rt = rt if isinstance(rt, dict) else {}
    t, sc, ang = rt.get("Translation", {}), rt.get("Scale", {}), rt.get("Angle", 0)
    if scale:
        sc = {"X": scale[0], "Y": scale[1]}
    parts = []
    if t.get("X") or t.get("Y"):
        parts.append("translate(%s, %s)" % (px(t.get("X", 0)), px(t.get("Y", 0))))
    if ang:
        parts.append("rotate(%gdeg)" % ang)
    if sc.get("X", 1) != 1 or sc.get("Y", 1) != 1:
        parts.append("scale(%g, %g)" % (sc.get("X", 1), sc.get("Y", 1)))
    return " ".join(parts)


class Assets:
    """Maps a local texture / font file to the address the page uses.
    Normal mode: addresses of files uploaded to the canvas (assets.json).
    Local mode (--local DIR): files are copied to DIR/a/ and addressed relatively, for checking
    a screen in a browser before anything is uploaded. Only DIR/index.html keeps those addresses:
    <out>.dc.html is the page that gets published, so canvas() puts the uploaded addresses back."""

    def __init__(self, mapping, local_dir=None):
        self.map = {self.key(k): v for k, v in mapping.items()}
        self.local_dir = local_dir
        self.uploaded = {}   # local mode: relative address -> address of the uploaded file

    @staticmethod
    def key(local):
        """Table key of a local path: the same file however its path is spelled (slashes, case)."""
        return os.path.normcase(os.path.normpath(local))

    def canvas(self, page):
        """The page with every local-mode address replaced by the uploaded file's address (a file not uploaded yet keeps its local address)."""
        return re.sub(r"(url\(|src=\")(a/[0-9a-f]{16}\.\w+)", lambda m: m.group(1) + self.uploaded.get(m.group(2), m.group(2)), page)

    def url(self, local, kind):
        needed[local] = kind
        if self.local_dir:
            import hashlib
            import shutil
            ext = os.path.splitext(local)[1].replace(".ufont", ".ttf")
            name = hashlib.md5(local.encode("utf-8")).hexdigest()[:16] + ext
            target = os.path.join(self.local_dir, "a", name)
            if not os.path.exists(target):
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy(local, target)
            if self.key(local) in self.map:
                self.uploaded["a/" + name] = self.map[self.key(local)]
            return "a/" + name
        return self.map.get(self.key(local))


def css(d):
    return "; ".join("%s: %s" % (k, v) for k, v in d.items() if v is not None)


def px(v):
    return "%gpx" % round(float(v), 3)


def esc(text):
    return html.escape(text, quote=False).replace("{", "&#123;").replace("}", "&#125;")


# ---------------------------------------------------------------- brushes
# Material brushes whose output was rendered offline: material path -> picture (repo-relative), drawn like a texture.
MATERIAL_BAKES = {
    # render target of the player's CharacterPane_RenderTarget capture, alpha already un-inverted: tools/export/run_ue_render_pane.ps1
    "/Game/Blueprints/Characters/InventoryCharacterPane_Mat": "extracted/Renders/player_pane_x4.png",
}


# Material brushes redrawn live in the browser: material path -> (key the bundle registers in window.AbfLive3D, bundle).
# The bundle (tools/viewer/build_pane3d.mjs) is loaded in the page's <head>; the brush becomes a <canvas data-live3d="key"> that the
# page logic hands to window.AbfLive3D[key] (see page()). Wins over MATERIAL_BAKES.
MATERIAL_LIVE = {
    "/Game/Blueprints/Characters/InventoryCharacterPane_Mat": ("InventoryCharacterPane_Mat", "extracted/Player3D/pane3d.js"),
}


def live_layer(resource, white, alpha, assets):
    """(style, layers) drawing a MATERIAL_LIVE material brush, or None when the resource is not one."""
    m = re.match(r"/Script/Engine\.(\w+)'(/Game/[^.']+)", str(resource))
    live = MATERIAL_LIVE.get(m.group(2)) if m and m.group(1) != "Texture2D" else None
    if not live:
        return None
    key, bundle = live
    local = os.path.join(ROOT, bundle)
    if not os.path.exists(local):   # bundle not built: MATERIAL_BAKES draws it, if any
        return None
    if not white:   # a tinted live brush would need the tint on the drawing: not handled
        missing.add(str(resource) + " (tinted live material)")
        return None
    live_bundles[local] = assets.url(local, "script")
    canvas = {"position": "absolute", "inset": "0", "width": "100%", "height": "100%", "opacity": "%.3g" % alpha if alpha < 1 else None}
    live_canvases.append(key)
    return {}, ['<canvas data-live3d="%s" ref="{{ live3d.c%d }}" style="%s"></canvas>' % (key, len(live_canvases) - 1, css(canvas))]


def texture_path(resource):
    m = re.match(r"/Script/Engine\.(\w+)'(/Game/[^.']+)", str(resource))
    if not m:
        return None
    if m.group(1) != "Texture2D":
        baked = MATERIAL_BAKES.get(m.group(2))
        if baked and os.path.exists(os.path.join(ROOT, baked)):
            return os.path.join(ROOT, baked)
        missing.add(str(resource))
        return None
    local = os.path.join(TEX, m.group(2)[len("/Game/"):].replace("/", os.sep) + ".png")
    if not os.path.exists(local):
        missing.add(str(resource))
        return None
    return local


def slate_file(resource_name):
    """Local copy of an engine Slate picture a brush names (extracted with tools/pak_extract.py)."""
    m = re.search(r"Engine/Content/Slate/(.+\.png)$", str(resource_name or ""))
    if not m:
        return None
    local = os.path.join(SLATE, m.group(1).replace("/", os.sep))
    if not os.path.exists(local):
        missing.add("slate file not extracted: " + m.group(1))
        return None
    return local


def brush_layers(brush, mul, assets):
    """Returns (style for the element, list of extra absolutely-positioned layer divs, natural size)."""
    b = parse(brush) if isinstance(brush, str) else (brush or {})
    if not isinstance(b, dict):
        return {}, [], None
    size = b.get("ImageSize", {})
    natural = (size.get("X", 32.0), size.get("Y", 32.0)) if isinstance(size, dict) else (32.0, 32.0)
    draw = str(b.get("DrawAs", "Image"))
    if draw == "NoDrawType":
        return {}, [], natural
    tint_lin = slate_color(b.get("TintColor", {})) or {}
    tint, alpha, white = color(tint_lin, mul)
    if alpha <= 0:
        return {}, [], natural
    resource = b.get("ResourceObject")
    # Engine pictures that are pure white: WhiteSquareTexture, and T_EV_BlankWhite_01 (/Engine/ArtTools/RenderToTexture/Textures, 4x4 DXT1; exported
    # with tools/extract_textures.py "ArtTools/RenderToTexture/Textures/T_EV_BlankWhite_01": every texel is 255,255,255). The UMG progress bars of the HUD
    # (health / stamina / bleed-out / gadget / durability) name it as ResourceObject; a brush that holds a UObject is drawn with that texture, the
    # ResourceName (ProgressBar_Fill.png) is only looked up when it has none (SlateRHIResourceManager.cpp:649-690 GetShaderResource: `!HasUObject()` ->
    # ResourceMap by name, else the object's texture). On a white texture a Box brush is a plain colour quad as well.
    live = live_layer(resource, white, alpha, assets) if resource else None
    if live:
        return live[0], live[1], natural
    white_square = bool(resource and ("WhiteSquareTexture" in str(resource) or "T_EV_BlankWhite_01" in str(resource)))
    if white_square:
        resource = None  # the engine's 1x1 white texture: a plain colour quad
    local = texture_path(resource) if resource and str(resource) != "None" else None
    if not local and (not resource or str(resource) == "None"):
        local = slate_file(b.get("ResourceName"))
    if resource and str(resource) != "None" and not local and draw != "RoundedBox":
        return {}, [], natural  # material / missing texture: cannot be drawn here

    if draw == "RoundedBox" and local and not white_square:
        # engine: the RoundedBox fill is texture x tint, clipped by the corner radii
        # (SlateElementPixelShader.usf GetRoundedBoxElementColor -> GetColor(); ElementBatcher.cpp AddBoxElements gives the element its
        # texture and, when Margin is set, cuts it in 9 pieces exactly as for Box). So draw it as Image / Box, then round the corners.
        o = b.get("OutlineSettings", {}) if isinstance(b.get("OutlineSettings"), dict) else {}
        m = b.get("Margin", {}) if isinstance(b.get("Margin"), dict) else {}
        sub = dict(b)
        sub["DrawAs"] = "Box" if any(m.get(k, 0) > 0 for k in ("Left", "Top", "Right", "Bottom")) else "Image"
        tstyle, tlayers, _n = brush_layers(sub, mul, assets)
        if str(o.get("RoundingType", "FixedRadius")) == "HalfHeightRadius":
            radius = "9999px"
        else:
            r = o.get("CornerRadii", {})
            radius = "%s %s %s %s" % (px(r.get("X", 0)), px(r.get("Y", 0)), px(r.get("Z", 0)), px(r.get("W", 0))) if isinstance(r, dict) else None
        if radius and radius != "0px 0px 0px 0px":
            tstyle = dict(tstyle)
            tstyle.update({"border-radius": radius, "overflow": "hidden"})
        return tstyle, tlayers, natural

    if draw == "RoundedBox":
        o = b.get("OutlineSettings", {}) if isinstance(b.get("OutlineSettings"), dict) else {}
        style = {"background-color": tint}
        if str(o.get("RoundingType", "FixedRadius")) == "HalfHeightRadius":
            style["border-radius"] = "9999px"
        else:
            r = o.get("CornerRadii", {})
            if isinstance(r, dict):
                style["border-radius"] = "%s %s %s %s" % (px(r.get("X", 0)), px(r.get("Y", 0)), px(r.get("Z", 0)), px(r.get("W", 0)))
        width = o.get("Width", 0) or 0
        if width > 0:
            ocol = dict(slate_color(o.get("Color", {})) or {})
            if str(o.get("bUseBrushTransparency")) == "True":
                ocol["A"] = tint_lin.get("A", 1.0) * (mul.get("A", 1.0) if mul else 1.0)
            oc, oa, _ = color(ocol)
            if oa > 0:
                style["box-shadow"] = "inset 0 0 0 %s %s" % (px(width), oc)
        return style, [], natural

    if not local:  # plain colour quad
        return {"background-color": tint}, [], natural

    url = assets.url(local, "image")
    if not url:
        return {}, [], natural
    tw, th = png_size(local)
    solid = "rgba(%s)" % tint[5:-1].rsplit(",", 1)[0].strip() if tint.startswith("rgba(") else tint
    solid = "rgb(%s)" % tint[5:-1].rsplit(",", 1)[0]
    m = b.get("Margin", {}) if isinstance(b.get("Margin"), dict) else {}
    margins = [m.get("Top", 0), m.get("Right", 0), m.get("Bottom", 0), m.get("Left", 0)]
    if draw == "Box" and (margins[0] + margins[2] >= 1 or margins[1] + margins[3] >= 1):
        # Margins that overlap inside the texture (e.g. 0.552 + 0.552). CSS border-image then drops the edges and the centre, the
        # engine does not: ElementBatcher.cpp AddBoxElements (lines 824-898) always builds the 3x3 grid. Positions: left = Margin.Left
        # x texture width, right = width - Margin.Right x texture width; when they cross both go to the middle (lines 867-877).
        # UVs: 0, Margin.Left, 1 - Margin.Right, 1, so a centre piece whose UVs run backwards shows that strip of the texture mirrored.
        def piece(u0, u1, v0, v1, flex):
            st = {"flex": flex, "min-width": "0", "min-height": "0", "background-image": "url(%s)" % url, "background-repeat": "no-repeat"}
            flips, size, pos = [], [], []
            for a0, a1, dim, axis in ((u0, u1, tw, "X"), (v0, v1, th, "Y")):
                if a1 < a0:
                    a0, a1 = a1, a0
                    flips.append("scale%s(-1)" % axis)
                d = max(a1 - a0, 1.0 / dim)   # never thinner than one texel
                size.append("%.6g%%" % (100.0 / d))
                pos.append("%.6g%%" % (100.0 * a0 / (1 - d)) if d < 1 else "0%")
            st.update({"background-size": " ".join(size), "background-position": " ".join(pos), "transform": " ".join(flips) or None})
            if not white:
                st.update({"background-color": solid, "background-blend-mode": "multiply",
                           "-webkit-mask-image": "url(%s)" % url, "-webkit-mask-repeat": "no-repeat", "-webkit-mask-size": " ".join(size),
                           "-webkit-mask-position": " ".join(pos), "mask-image": "url(%s)" % url, "mask-repeat": "no-repeat",
                           "mask-size": " ".join(size), "mask-position": " ".join(pos)})
            return '<div style="%s"></div>' % css(st)
        us = (0.0, margins[3], 1 - margins[1], 1.0)
        vs = (0.0, margins[0], 1 - margins[2], 1.0)
        # whole pixels: Slate snaps element vertices to pixels; fractional piece sizes leave hairline seams in the browser
        cflex = ("0 1 %s" % px(round(margins[3] * tw)), "1 1 0px", "0 1 %s" % px(round(margins[1] * tw)))
        rflex = ("0 1 %s" % px(round(margins[0] * th)), "1 1 0px", "0 1 %s" % px(round(margins[2] * th)))
        rows = []
        for r in range(3):
            cells = "".join(piece(us[c], us[c + 1], vs[r], vs[r + 1], cflex[c]) for c in range(3))
            rows.append('<div style="display: flex; flex: %s; min-height: 0">%s</div>' % (rflex[r], cells))
        box = {"position": "absolute", "inset": "0", "display": "flex", "flex-direction": "column", "opacity": "%.3g" % alpha if alpha < 1 else None}
        return {"isolation": "isolate"}, ['<div style="%s">%s</div>' % (css(box), "".join(rows))], natural
    if draw in ("Box", "Border") and any(v > 0 for v in margins):
        slice_px = "%d %d %d %d" % tuple(max(1, round(v * dim)) if v > 0 else 0 for v, dim in zip(margins, (th, tw, th, tw)))
        widths = "%s %s %s %s" % (px(margins[0] * th), px(margins[1] * tw), px(margins[2] * th), px(margins[3] * tw))
        fill = " fill" if draw == "Box" else ""
        base = {"position": "absolute", "inset": "0", "box-sizing": "border-box", "border-style": "solid", "border-width": widths,
                "border-image": "url(%s) %s%s / %s stretch" % (url, slice_px, fill, widths), "opacity": "%.3g" % alpha if alpha < 1 else None}
        layers = ['<div style="%s"></div>' % css(base)]
        if not white:
            over = {"position": "absolute", "inset": "0", "background-color": solid, "mix-blend-mode": "multiply",
                    "-webkit-mask-box-image-source": "url(%s)" % url, "-webkit-mask-box-image-slice": slice_px + fill,
                    "-webkit-mask-box-image-width": widths, "-webkit-mask-box-image-repeat": "stretch"}
            layers.append('<div style="%s"></div>' % css(over))
        return {"isolation": "isolate"}, layers, natural

    style = {"background-image": "url(%s)" % url, "background-size": "100% 100%", "background-repeat": "no-repeat"}
    if not white:
        style.update({"background-color": solid, "background-blend-mode": "multiply",
                      "-webkit-mask-image": "url(%s)" % url, "-webkit-mask-size": "100% 100%", "-webkit-mask-repeat": "no-repeat",
                      "mask-image": "url(%s)" % url, "mask-size": "100% 100%", "mask-repeat": "no-repeat"})
    if alpha < 1:
        style["opacity"] = "%.3g" % alpha
    return style, [], natural


# ---------------------------------------------------------------- desired size (Slate "desired size" approximation)
def desired(asset, e, depth=0):
    cls = e["class"]
    p = e["props"]
    if p.get("visibility") == "COLLAPSED" or depth > 12:
        return (0.0, 0.0)
    d = load(asset)
    kids = [k for k in d["kids"].get(e["name"], []) if k["props"].get("visibility") != "COLLAPSED"]
    cp = e["class_path"].rsplit(".", 1)[0]
    if cp in INDEX:
        sub = load(cp)
        if not sub["roots"]:
            return None
        return desired(cp, sub["by_name"][sub["roots"][0]], depth + 1)
    if cls == "Image":
        b = parse(p.get("brush", "()"))
        s = b.get("ImageSize", {}) if isinstance(b, dict) else {}
        return (s.get("X", 32.0), s.get("Y", 32.0))
    if cls == "ScaleBox" and str(p.get("stretch", "")).startswith("USER_SPECIFIED"):
        # SScaleBox::ComputeDesiredSize: child desired size x the user scale
        inner = desired(asset, kids[0], depth + 1) if kids else (0.0, 0.0)
        sc = float(p.get("user_specified_scale", 1.0))
        return (inner[0] * sc, inner[1] * sc) if inner and inner[0] is not None and inner[1] is not None else None
    if cls == "UniformGridPanel":
        return (0.0, 0.0)  # empty in the definition; its real size comes from the slots added to it
    if cls == "Spacer":
        s = parse(p.get("size", "(X=1,Y=1)"))
        return (s.get("X", 1.0), s.get("Y", 1.0))
    if cls in ("Border", "AbioticVisibilityWidget"):
        # SBorder::ComputeDesiredSize = DesiredSizeScale * (child desired size + content padding)
        inst = instance_values(asset).get(e["name"], {})
        scale = parse(inst["DesiredSizeScale"]) if "DesiredSizeScale" in inst else None
        if isinstance(scale, dict):
            inner = desired(asset, kids[0], depth + 1) if kids else (0.0, 0.0)
            pad = parse(p.get("padding", "()"))
            pad = pad if isinstance(pad, dict) else {}
            if inner is None or inner[0] is None or inner[1] is None:
                return None
            return ((inner[0] + pad.get("Left", 0) + pad.get("Right", 0)) * scale.get("X", 1.0),
                    (inner[1] + pad.get("Top", 0) + pad.get("Bottom", 0)) * scale.get("Y", 1.0))
        return None
    if cls == "SizeBox":
        inner = desired(asset, kids[0], depth + 1) if kids else None
        w = p.get("width_override") if p.get("override_width_override") else (inner[0] if inner else None)
        h = p.get("height_override") if p.get("override_height_override") else (inner[1] if inner else None)
        return (w, h) if w is not None and h is not None else None
    if cls == "Overlay":
        # engine: SOverlay::ComputeDesiredSize (SlateCore/Private/Widgets/SOverlay.cpp:159) = max over non-collapsed
        # children of (child desired size + slot padding); unknown while any child's size is unknown
        w = h = 0.0
        for k in kids:
            ds = desired(asset, k, depth + 1)
            if ds is None or ds[0] is None or ds[1] is None:
                return None
            pad = parse(k.get("slot", {}).get("padding", "()"))
            pad = pad if isinstance(pad, dict) else {}
            w = max(w, ds[0] + pad.get("Left", 0) + pad.get("Right", 0))
            h = max(h, ds[1] + pad.get("Top", 0) + pad.get("Bottom", 0))
        return (w, h)
    if cls == "Button" and not d["kids"].get(e["name"]):
        # engine: SButton::ComputeDesiredSize (Slate/Private/Widgets/Input/SButton.cpp:544): "When there is no widget in the button, it sizes itself
        # based on the border image specified by the style" = the ImageSize of the brush of the current state (Normal at rest)
        ws = parse(p.get("widget_style", "()"))
        nb = ws.get("Normal") if isinstance(ws, dict) else None
        s = nb.get("ImageSize", {}) if isinstance(nb, dict) else {}
        return (s.get("X", 0.0), s.get("Y", 0.0)) if s else None
    if cls == "CheckBox":
        # engine: toggle button = SBorder(content, Padding = style Padding) (SCheckBox.cpp BuildCheckBox); desired = content + padding
        ws = parse(p.get("widget_style", "()"))
        if not isinstance(ws, dict) or str(ws.get("CheckBoxType", "CheckBox")) != "ToggleButton" or not kids:
            return None
        ds = desired(asset, kids[0], depth + 1)
        if ds is None or ds[0] is None or ds[1] is None:
            return None
        pad = ws.get("Padding", {}) if isinstance(ws.get("Padding"), dict) else {}
        return (ds[0] + pad.get("Left", 0) + pad.get("Right", 0), ds[1] + pad.get("Top", 0) + pad.get("Bottom", 0))
    if cls == "CanvasPanel":
        # engine: max over non-collapsed children of size (+ |offset| when anchored at 0 or 1 on that axis)
        w = h = 0.0
        unknown = False   # an auto-sized child whose desired size is not known here (its content decides, e.g. a box whose children code adds)
        for k in kids:
            ld = parse(k.get("slot", {}).get("layout_data", "()"))
            if not isinstance(ld, dict):
                continue
            o = ld.get("Offsets", {})
            a = ld.get("Anchors", {})
            mn, mx = a.get("Minimum", {}), a.get("Maximum", {})
            cw, ch = o.get("Right", 0), o.get("Bottom", 0)
            if k.get("slot", {}).get("auto_size"):
                ds = desired(asset, k, depth + 1)
                unknown = unknown or ds is None or ds[0] is None or ds[1] is None
                cw, ch = (ds[0] or 0, ds[1] or 0) if ds else (0, 0)
            docked_x = mn.get("X", 0) == mx.get("X", 0) and mn.get("X", 0) in (0, 1)
            docked_y = mn.get("Y", 0) == mx.get("Y", 0) and mn.get("Y", 0) in (0, 1)
            w = max(w, cw + (abs(o.get("Left", 0)) if docked_x else 0))
            h = max(h, ch + (abs(o.get("Top", 0)) if docked_y else 0))
        # The size the other children give is a lower bound of the real desired size (the unknown child can only add to the maximum): it is kept, so
        # canvases laid out by their sized children stay as they were (W_ResetSettings rows of the settings pages). Only when nothing else gives the
        # canvas a size is it unknown as a whole (W_ButtonPromptHelper_Entry: one auto-sized box that code fills) -> None, the content decides.
        return None if unknown and not w and not h else (w, h)
    return None


def content_desired(r, asset, e, depth=0):
    """Slate desired size of the subtree `e` as drawn by Renderer `r` (same property rules, instance values and code-created children), for
    SScaleBox (NormalizedContentDesiredSize = the child's unscaled desired size). Hidden still takes space, Collapsed does not. None = not known here."""
    short, p = asset.rsplit("/", 1)[-1], e["props"]
    if depth > 30:
        return None
    if (short, e["name"]) in RUNTIME_PROPS:
        p = dict(p, **RUNTIME_PROPS[(short, e["name"])])
    if r.ctx and (r.ctx + (e["name"],)) in NESTED_PROPS:
        p = dict(p, **NESTED_PROPS[r.ctx + (e["name"],)])
    if r.inst is not None and short in INSTANCE_RULES:
        p = INSTANCE_RULES[short](r, r.inst, e, p)
    if (p.get("runtime_visibility") or RUNTIME_VISIBILITY.get((short, e["name"]), p.get("visibility", "VISIBLE"))) == "COLLAPSED":
        return (0.0, 0.0)
    cls, d = e["class"], load(asset)
    kids = d["kids"].get(e["name"], [])
    if (short, e["name"]) in RUNTIME_CHILDREN:
        kids = kids + RUNTIME_CHILDREN[(short, e["name"])](r)

    def margin(text):
        m = parse(text or "()")
        m = m if isinstance(m, dict) else {}
        return m.get("Left", 0) + m.get("Right", 0), m.get("Top", 0) + m.get("Bottom", 0)

    def sizes():
        out = []
        for k in kids:
            s = content_desired(r, asset, k, depth + 1)
            if s is None or s[0] is None or s[1] is None:
                return None
            mx, my = margin(k.get("slot", {}).get("padding"))
            out.append((k, s[0], s[1], mx, my))
        return out

    cp = e["class_path"].rsplit(".", 1)[0]
    if cp in INDEX:   # nested widget: its root, with this instance's variables (as Renderer.render sets them), plus UserWidget.Padding
        sub, child_defaults = load(cp), {}
        if sub.get("inherited") and not rules_of_own(cp.rsplit("/", 1)[-1]):
            child_defaults, cp = class_defaults(cp), sub["inherited"]
            sub = load(cp)
        if not sub["roots"]:
            return None
        inst = dict(child_defaults, **(dict(e["inst"]) if "inst" in e else instance_values(asset).get(e["name"], {})))
        if (short, e["name"]) in RUNTIME_INST:
            inst = dict(inst, **RUNTIME_INST[(short, e["name"])](r))
        saved, (r.inst, r.ctx) = (r.inst, r.ctx), (inst, (short, e["name"]))
        try:
            s = content_desired(r, cp, sub["by_name"][sub["roots"][0]], depth + 1)
        finally:
            r.inst, r.ctx = saved
        mx, my = margin(p.get("padding"))
        return None if s is None or s[0] is None or s[1] is None else (s[0] + mx, s[1] + my)
    if cls == "TextBlock":
        # the text as the renderer draws it (font metrics line height, widest line): text_fit; rendering here must leave no ids or rules behind
        uid, nrules = r.uid, len(r.rules)
        out = r.render(asset, e, {"flex": "0 0 auto"}, depth=depth + 1)
        r.uid, r.rules[:] = uid, r.rules[:nrules]
        fit = text_fit(r, out, e) if out else None
        fpx, lh = re.search(r"font-size: ([\d.]+)px", out or ""), re.search(r"line-height: ([\d.]+)", out or "")
        return (fit[2] * float(fpx.group(1)), fit[1] * float(fpx.group(1)) * float(lh.group(1))) if fit and fpx and lh else None
    if cls == "ProgressBar":   # SProgressBar::ComputeDesiredSize (Slate/Private/Widgets/Notifications/SProgressBar.cpp:499) = MarqueeImage.ImageSize
        ws = parse(p.get("widget_style", "()"))
        mq = ws.get("MarqueeImage", {}) if isinstance(ws, dict) else {}
        s = mq.get("ImageSize", {}) if isinstance(mq, dict) else {}
        return (s.get("X", 0.0), s.get("Y", 0.0))
    if cls in ("HorizontalBox", "VerticalBox"):
        # SBoxPanel ComputeDesiredSizeForBox (SlateCore/Private/Widgets/SBoxPanel.cpp:139): sum along the axis, max across, slot padding included
        ks = sizes()
        if ks is None:
            return None
        if cls == "HorizontalBox":
            return (sum(w + mx for _k, w, _h, mx, _my in ks), max([h + my for _k, _w, h, _mx, my in ks] or [0.0]))
        return (max([w + mx for _k, w, _h, mx, _my in ks] or [0.0]), sum(h + my for _k, _w, h, _mx, my in ks))
    if cls in ("Overlay", "WidgetSwitcher"):   # SOverlay::ComputeDesiredSize (SOverlay.cpp:159): max of child + padding; a switcher: its active child
        if cls == "WidgetSwitcher":
            i = SWITCH_INDEX.get(e["name"], 0)
            kids = kids[i:i + 1]
        ks = sizes()
        return None if ks is None else (max([w + mx for _k, w, _h, mx, _my in ks] or [0.0]), max([h + my for _k, _w, h, _mx, my in ks] or [0.0]))
    if cls == "SizeBox":   # SBox: child + slot padding, then the overrides
        ks = sizes()
        w = p.get("width_override") if p.get("override_width_override") else (ks[0][1] + ks[0][3] if ks else (0.0 if ks == [] else None))
        h = p.get("height_override") if p.get("override_height_override") else (ks[0][2] + ks[0][4] if ks else (0.0 if ks == [] else None))
        return None if w is None or h is None else (w, h)
    if cls == "CanvasPanel":   # as desired(): max of child size (+ |offset| when docked at 0 or 1); auto-sized children by their content
        w = h = 0.0
        for k in kids:
            ld = parse(k.get("slot", {}).get("layout_data", "()"))
            if not isinstance(ld, dict):
                continue
            o, a = ld.get("Offsets", {}), ld.get("Anchors", {})
            mn, mxa = a.get("Minimum", {}), a.get("Maximum", {})
            cw, ch = o.get("Right", 0), o.get("Bottom", 0)
            if k.get("slot", {}).get("auto_size"):
                s = content_desired(r, asset, k, depth + 1)
                if s is None or s[0] is None or s[1] is None:
                    return None
                cw, ch = s
            w = max(w, cw + (abs(o.get("Left", 0)) if mn.get("X", 0) == mxa.get("X", 0) and mn.get("X", 0) in (0, 1) else 0))
            h = max(h, ch + (abs(o.get("Top", 0)) if mn.get("Y", 0) == mxa.get("Y", 0) and mn.get("Y", 0) in (0, 1) else 0))
        return (w, h)
    if cls == "ScaleBox":   # SScaleBox::ComputeDesiredSize (SScaleBox.cpp:378): the child's size (user scale: times the scale)
        ks = sizes()
        if not ks:
            return None if ks is None else (0.0, 0.0)
        sc = float(p.get("user_specified_scale", 1.0)) if str(p.get("stretch", "")).startswith("USER_SPECIFIED") else 1.0
        return (ks[0][1] * sc, ks[0][2] * sc)
    return desired(asset, dict(e, props=p))


# ---------------------------------------------------------------- rendering
H_ALIGN = {"H_ALIGN_FILL": None, "H_ALIGN_LEFT": "flex-start", "H_ALIGN_CENTER": "center", "H_ALIGN_RIGHT": "flex-end"}
V_ALIGN = {"V_ALIGN_FILL": None, "V_ALIGN_TOP": "flex-start", "V_ALIGN_CENTER": "center", "V_ALIGN_BOTTOM": "flex-end"}


def cross_height(asset, e):
    """Height (px) dictated to a Fill-aligned child of a horizontal box that sits in a canvas slot with a point anchor
    (slot Offsets Bottom = height), minus the child's top/bottom slot padding; None when it is not known this way."""
    d = load(asset)
    par = d["by_name"].get(e.get("parent"))
    s = e.get("slot", {})
    if not par or par["class"] != "HorizontalBox" or s.get("vertical_alignment") != "V_ALIGN_FILL":
        return None
    pslot = par.get("slot", {})
    ld = parse(pslot.get("layout_data", "()"))
    if not isinstance(ld, dict) or pslot.get("auto_size"):
        return None
    a = ld.get("Anchors", {})
    if a.get("Minimum", {}).get("Y") != a.get("Maximum", {}).get("Y"):
        return None
    pad = parse(s.get("padding", "()"))
    pad = pad if isinstance(pad, dict) else {}
    return ld.get("Offsets", {}).get("Bottom", 0) - pad.get("Top", 0) - pad.get("Bottom", 0)


def margin_of(text):
    m = parse(text) if isinstance(text, str) else None
    if not isinstance(m, dict):
        return None
    vals = [m.get("Top", 0), m.get("Right", 0), m.get("Bottom", 0), m.get("Left", 0)]
    return None if not any(vals) else " ".join(px(v) for v in vals)


class Renderer:
    def __init__(self, assets):
        self.assets = assets
        self.fonts_used = {}
        self.empty_icon = None   # texture shown in the empty item slot being rendered
        self.key_icon = None     # key picture for the key label being rendered
        self.slot_theme = None   # EPaintColor name for the item slot being rendered
        self.hotkey = None       # key shown in the top-left corner of the item slot being rendered
        self.item = None         # item (dict from the sample state, see rules/filled.py) in the W_InventoryItemSlot being rendered; None = empty slot
        self.rec = None          # list item (entry context from LIST_ENTRIES) of the list entry widget being rendered
        self.entry = None        # runtime data of the W_HealthEntry being rendered (fallback buff data, severity)
        self.sector_icon = None  # Icon_Texture of the journal sector tab being rendered
        self.tab = None          # (icon texture, checked) of the W_RecipeFilterTab being rendered
        self.ctx = None          # (owner widget short name, instance element name) of the nested widget being rendered (NESTED_PROPS)
        self.inst = None         # blueprint variables of the nested widget instance being rendered (per-instance values, INSTANCE_RULES)
        self.rules = []          # extra stylesheet rules (hover / pressed states)
        self.scroll_bars = {}    # styled scroll bars already in the stylesheet: (thickness, padding, tint) -> attribute value
        self.uid = 0             # counter for ids of check boxes / state-dependent elements / groups
        self.pfx = ""            # per-artboard prefix of generated ids (see new_id)
        self.cb = []             # stack of check boxes being rendered: (id, checked at rest)
        self.ft_group = None     # radio group of the crafting filter tabs being rendered
        self._override = None    # property overrides for the next element rendered (state variants)
        self.tip_text = None     # texts of the W_GenericTooltip being rendered {element: text}
        self.tip_boxes = []      # tooltip elements, appended to the artboard (see make_tip)
        self.hover_done = set()  # widgets whose hover-animation rules are already in the stylesheet
        self.nav_ids = {}        # nav bar tab name -> id of its radio input (panes mode)

    def new_id(self, prefix):
        # ids, radio group names and anchor names live in the page's one namespace; the prefix (set in main from the artboard's identity) keeps
        # two artboards in the same document from sharing radio groups or ids
        self.uid += 1
        return "%s%s%d" % (self.pfx, prefix, self.uid)

    # a "cell" = the area a parent gives a child; the child is aligned inside it.
    # bounded = whether the cell's width / height is dictated from above (True) or grows with content.
    def cell(self, asset, child, cell_style, depth, bounded=(True, True), extra_padding=None):
        s = child.get("slot", {})
        slot_rule = SLOT_RULES.get((asset.rsplit("/", 1)[-1], child["name"]))
        if slot_rule is not None and self.inst is not None:
            s = slot_rule(self, self.inst, child, dict(s))   # slot values the widget's code writes (SetHorizontalAlignment ...)
        ha = H_ALIGN.get(s.get("horizontal_alignment", "H_ALIGN_FILL"))
        va = V_ALIGN.get(s.get("vertical_alignment", "V_ALIGN_FILL"))
        pad = parse(s.get("padding", "()"))
        pad = pad if isinstance(pad, dict) else {}
        sides = [pad.get(k, 0) + (extra_padding or {}).get(k, 0) for k in ("Top", "Right", "Bottom", "Left")]
        style = dict(cell_style)
        style.update({"display": "flex", "box-sizing": "border-box", "pointer-events": "none",
                      "padding": " ".join(px(max(0, v)) for v in sides) if any(v > 0 for v in sides) else None,
                      "justify-content": ha, "min-width": "0", "min-height": "0"})
        place = {"flex": "1 1 auto" if ha is None else "0 1 auto", "align-self": "stretch" if va is None else va,
                 "max-width": "100%", "max-height": "100%", "min-width": "0"}
        if any(v < 0 for v in sides):  # Slate allows negative padding: the child grows past the cell
            place["margin"] = " ".join(px(min(0, v)) for v in sides)
            # AlignChild: size = min(desired, allotted - (pre + post)); negative padding enlarges the limit
            grow_x = -(min(0, sides[1]) + min(0, sides[3]))
            grow_y = -(min(0, sides[0]) + min(0, sides[2]))
            place["max-width"] = "calc(100%% + %s)" % px(grow_x) if grow_x else "100%"
            place["max-height"] = "calc(100%% + %s)" % px(grow_y) if grow_y else "100%"
        # AlignChild: a centred child sits at (allotted - size) / 2 + pre - post. Padding alone gives
        # half of (pre - post), so the other half is added as a relative offset.
        if ha == "center" and sides[3] != sides[1]:
            place.update({"position": "relative", "left": px((sides[3] - sides[1]) / 2)})
        if va == "center" and sides[0] != sides[2]:
            place.update({"position": "relative", "top": px((sides[0] - sides[2]) / 2)})
        inner = self.render(asset, child, place, fill=(ha is None, va is None), depth=depth, bounded=bounded)
        if not inner:
            return ""
        return '<div style="%s">%s</div>' % (css(style), inner)

    def scroll_bar(self, asset, e, style):
        """Vertical scroll bar of a ScrollBox, as a styled native scroll bar (see the note in the generator's patch list)."""
        inst = instance_values(asset).get(e["name"], {})
        bar = parse(engine_default("ScrollBox", "WidgetBarStyle")) or {}
        over = parse(inst.get("WidgetBarStyle", "")) if inst.get("WidgetBarStyle") else {}
        for k, v in (over.items() if isinstance(over, dict) else []):
            bar[k] = dict(bar.get(k, {}), **v) if isinstance(v, dict) and isinstance(bar.get(k), dict) else v
        thick = parse(inst.get("ScrollbarThickness") or engine_default("ScrollBox", "ScrollbarThickness") or "()")
        pad = parse(inst.get("ScrollbarPadding") or engine_default("ScrollBox", "ScrollbarPadding") or "()")
        thick = thick.get("X", 9.0) if isinstance(thick, dict) else 9.0
        pad = pad if isinstance(pad, dict) else {}
        tint = color(slate_color((bar.get("NormalThumbImage") or {}).get("TintColor")) or {})[0]
        key = (thick, tuple(sorted(pad.items())), tint)
        if key not in self.scroll_bars:
            self.scroll_bars[key] = "sb%d" % (len(self.scroll_bars) + 1)
            n = self.scroll_bars[key]
            l, t, r, b = pad.get("Left", 0), pad.get("Top", 0), pad.get("Right", 0), pad.get("Bottom", 0)
            # the slot (padding) around the 16 px bar: the thumb / track are inset by it with a transparent border
            inset = "border-style: solid; border-color: transparent; border-width: %s %s %s %s; background-clip: padding-box" % (px(t), px(r), px(b), px(l))
            self.rules.append("[data-sb=%s]::-webkit-scrollbar{width:%s;height:0}" % (n, px(thick + l + r)))
            self.rules.append("[data-sb=%s]::-webkit-scrollbar-track{background-image:linear-gradient(rgba(255,255,255,.5),rgba(255,255,255,.5));"
                              "background-size:1px 100%%;background-repeat:no-repeat;background-position:center;%s}" % (n, inset))
            self.rules.append("[data-sb=%s]::-webkit-scrollbar-thumb{background-color:%s;border-radius:%s;min-height:35px;%s}" % (n, tint, px(l + 2), inset))
        style["overflow-y"] = "scroll"
        style["overflow-x"] = "hidden"
        style["overflow"] = None
        return ' data-sb="%s"' % self.scroll_bars[key]

    def entry_context(self, inst):
        """What a static W_HealthEntry shows when the character has no matching buff: UpdateStaticBuffEntries
        (W_Inventory_HealthPanel.txt block 1536/1632) calls RefreshHealthEntryWidget(True, FallBackBuffData)."""
        fb = inst.get("FallBackBuffData") or default_value(HEALTH_ENTRY, "FallBackBuffData")
        if not fb:
            return None
        sev = re.search(r"Severity=(\w+)", fb) or re.search(r"Severity=(\w+)", default_value(HEALTH_ENTRY, "FallBackBuffData") or "")
        icon = re.search(r'Icon="([^"]+)"', fb)
        field = lambda key: loctable(re.search(key + r"=(LOCTABLE\([^)]*\))", fb).group(1)) if re.search(key + r"=(LOCTABLE\([^)]*\))", fb) else None
        return {"name": field("DisplayName"), "desc": field("DisplayDescription"),
                "icon": icon.group(1) if icon else None, "severity": sev.group(1) if sev else "Positive",
                "show_bar": (inst.get("ShowProgressBar") or default_value(HEALTH_ENTRY, "ShowProgressBar")) == "True"}

    def entry_props(self, name, p):
        """Property values W_HealthEntry's code writes (RefreshHealthEntryWidget -> ubergraph blocks 15, 253, 948)."""
        ctx = self.entry
        sicon, scol = SEVERITY.get(ctx["severity"], SEVERITY["Positive"])
        col = "(R=%g,G=%g,B=%g,A=%g)" % (scol["R"], scol["G"], scol["B"], scol["A"])
        tex = lambda path: "/Script/Engine.Texture2D'%s'" % path
        swap = lambda brush, path: re.sub(r'ResourceObject="[^"]*"', 'ResourceObject="%s"' % tex(path), brush)
        q = dict(p)
        if name == "StatusNameText":
            if ctx["name"] is not None:
                q["text"] = ctx["name"]
            q["color_and_opacity"] = "(SpecifiedColor=%s,ColorUseRule=UseColor_Specified)" % col
        elif name == "DescText":   # block 15: DescText.SetText(BuffData.DisplayDescription); faded in on hover (ShowDescription animation)
            if ctx["desc"] is not None:
                q["text"] = ctx["desc"]
        elif name == "Icon":
            if ctx["icon"]:
                q["brush"] = swap(p["brush"], ctx["icon"])
            q["color_and_opacity"] = col
        elif name == "SelectionBG":
            q["color_and_opacity"] = col
        elif name == "SeverityIcon":
            q["brush"] = swap(p["brush"], sicon)
            q["color_and_opacity"] = col
        elif name == "StatProgressBar":
            q["fill_color_and_opacity"] = col
        return q

    def render(self, asset, e, place, fill=(False, False), depth=0, bounded=(True, True)):
        p = e["props"]
        short = asset.rsplit("/", 1)[-1]
        ov, self._override = self._override, None   # a state variant (see _render / _state_variant) applies to this element only
        if short == "W_HealthEntry" and self.entry:
            p = self.entry_props(e["name"], p)
        if (short, e["name"]) in RUNTIME_PROPS:
            p = dict(p, **RUNTIME_PROPS[(short, e["name"])])
        if self.ctx and (self.ctx + (e["name"],)) in NESTED_PROPS:
            p = dict(p, **NESTED_PROPS[self.ctx + (e["name"],)])   # code writes into this instance only
        if self.rec is not None and (short, e["name"]) in REC_ELEMENT_RULES:
            p = REC_ELEMENT_RULES[(short, e["name"])](self, self.rec, e, p)   # list entry: what OnListItemObjectSet does with its item (--state)
        if self.item is not None and (short, e["name"]) in ITEM_ELEMENT_RULES:
            p = ITEM_ELEMENT_RULES[(short, e["name"])](self, self.item, e, p)   # what the slot code does with the item it holds (--state)
        if self.inst is not None and short in INSTANCE_RULES:
            p = INSTANCE_RULES[short](self, self.inst, e, p)   # per-instance values code writes (Skills tab)
        if ov:   # state variant: property overrides (keys starting with "_" are read by the element's own branch below)
            p = dict(p, **{k: v for k, v in ov.items() if not k.startswith("_")})
        tip_self = None   # tooltip the nested widget being rendered gives itself (target "Self")
        nested_attr = ""   # marks the root of an instance of a widget whose hover animations are emulated (hover_rules)
        if short == "W_GenericTooltip" and self.tip_text is not None and e["name"] in self.tip_text:
            # W_GenericTooltip.RefreshTooltip (W_GenericTooltip.txt, blocks 419-501 / 67-149 / 272-320): empty text -> Collapsed, else SetText + SelfHitTestInvisible
            t = self.tip_text[e["name"]]
            if not t:
                return ""
            p = dict(p, text=t, visibility="SELF_HIT_TEST_INVISIBLE")
        vis = p.get("runtime_visibility") or RUNTIME_VISIBILITY.get((short, e["name"]), p.get("visibility", "VISIBLE"))
        if short == "W_InventoryItemSlot" and self.hotkey and e["name"] in ("HotkeyNumberBox", "HotkeyNumberText"):
            vis = "VISIBLE"
        if short == "W_HealthEntry" and e["name"] == "StatProgressBar" and self.entry:
            # W_HealthEntry.txt ubergraph offsets 63-161: StatProgressBar.SetVisibility(ShowProgressBar ? SelfHitTestInvisible(4) : Hidden(2)).
            # The fill (SetPercent, offset 875) is the character's stat: save-game state, the definition's percent is kept.
            vis = "SELF_HIT_TEST_INVISIBLE" if self.entry["show_bar"] else "HIDDEN"
        if vis == "COLLAPSED" or depth > 40:
            return ""
        cls = e["class"]
        if cls == "AbioticVisibilityWidget":
            # /Script/AbioticFactor.AbioticVisibilityWidget: a Border (Background, BrushColor, Padding, one BorderSlot child) that the game shows per
            # platform: VisibilityControls = (("PS5", b), ("XSX", b), ("PC", b)) (+ CVarVisibilityName). Native class, its body is not readable here: it is taken
            # as a Border that is shown when the entry of the platform being drawn (PC) is True and removed otherwise.
            vc = instance_values(asset).get(e["name"], {}).get("VisibilityControls") or engine_default("AbioticVisibilityWidget", "VisibilityControls") or ""
            assumptions.add("AbioticVisibilityWidget (native game class, body not readable): taken as a Border shown when VisibilityControls[PC] is True")
            if '("PC", True)' not in vc:
                return ""
            cls = "Border"
        d = load(asset)
        kids = d["kids"].get(e["name"], [])
        if (short, e["name"]) in RUNTIME_CHILDREN:
            kids = kids + RUNTIME_CHILDREN[(short, e["name"])](self)   # widgets the game's code adds to this panel
        style = {}
        layers, body = [], ""
        empty_icon_scale = None
        state_attr = ""
        want = desired(asset, e)

        # sized by the parent (canvas slot with a size, or stretched between anchors)
        explicit = ("width" in place or "right" in place, "height" in place or "bottom" in place)

        # is this element's own size dictated from above? (decides how its children may size themselves)
        own = [explicit[i] or (fill[i] and bounded[i]) for i in (0, 1)]

        def intrinsic(size):
            # Slate: the desired size sets the size of an auto-sized parent; inside a parent whose
            # size is dictated, a filling child simply takes the space it is given (even if smaller).
            if size:
                for axis, key in ((0, "width"), (1, "height")):
                    if explicit[axis] or size[axis] is None:
                        continue
                    if fill[axis]:
                        if not bounded[axis]:
                            style.setdefault("min-" + key, px(size[axis]))
                    else:
                        style.setdefault(key, px(size[axis]))

        cp = e["class_path"].rsplit(".", 1)[0]
        if cp in INDEX:  # a nested game widget
            sub = load(cp)
            child_defaults = {}
            if sub.get("inherited") and not rules_of_own(cp.rsplit("/", 1)[-1]):
                # a derived widget blueprint without a tree of its own (INHERIT_TREE; load() gave the parent's tree) that no rule names: it is drawn as
                # its parent class, so the parent's rules apply, and the child's class defaults are the base of the per-instance variables (the parent's
                # rules would otherwise fall back to the PARENT's defaults). A child with rules of its own keeps its name and its raw instance values:
                # its rules read the class defaults themselves (default_value(child, ...), e.g. rules/menu.py _button_chain).
                child_defaults = class_defaults(cp)
                cp = sub["inherited"]
                sub = load(cp)
            intrinsic(want)
            style["display"] = "flex"
            # An aligned (not Fill) nested widget gets min(desired, allotted) (LayoutUtils.h AlignChild; `intrinsic` sets the
            # width, the cell clamps it with max-width: 100%), so its root's size is dictated: the root must not add
            # desired-size minimums of its own, they would overflow the clamped cell (tab icons in the crafting category column).
            own = [own[i] or (not fill[i] and bool(want) and want[i] is not None) for i in (0, 1)]
            saved = (self.empty_icon, self.key_icon, self.slot_theme, self.hotkey, self.entry, self.sector_icon, self.tab, self.inst, self.item)
            # variables of this instance: set in the parent's native export, or by the code that created it (e["inst"]),
            # plus what code writes into it afterwards (RUNTIME_INST)
            inst = dict(child_defaults, **(dict(e["inst"]) if "inst" in e else instance_values(asset).get(e["name"], {})))
            if (short, e["name"]) in RUNTIME_INST:
                inst = dict(inst, **RUNTIME_INST[(short, e["name"])](self))
            self.inst = inst
            saved_ctx, self.ctx = self.ctx, (short, e["name"])
            # UserWidget.Padding (instance property / UUserWidget::SetPadding): SObjectWidget puts it around the widget's root (UMG/Private/UserWidget.cpp:363,
            # SObjectWidget::SetPadding -> ChildSlot.Padding), so it adds to the size the widget asks for
            npad = parse(p.get("padding", "()"))
            npad = npad if isinstance(npad, dict) else {}
            nsides = [npad.get(k, 0) for k in ("Top", "Right", "Bottom", "Left")]
            if any(nsides):
                style["padding"] = " ".join(px(v) for v in nsides)
                style["box-sizing"] = "border-box"
                for key, add in (("width", nsides[1] + nsides[3]), ("min-width", nsides[1] + nsides[3]), ("height", nsides[0] + nsides[2]),
                                 ("min-height", nsides[0] + nsides[2])):
                    if key in style and add:
                        style[key] = px(float(style[key][:-2]) + add)
            if cp == HEALTH_ENTRY:
                self.entry = self.entry_context(inst)
            if cp.endswith("/W_InventoryGrid"):
                # the grid hands its SlotThemeColor to every slot it creates
                self.slot_theme = inst.get("SlotThemeColor") or default_value(cp, "SlotThemeColor")
            if cp == SLOT_ASSET:
                self.slot_theme = inst.get("SlotTheme") or default_value(cp, "SlotTheme")
                self.hotkey = None
                if inst.get("ShowTopLeftHotkeyNumber") == "True":
                    # slot code (ubergraph block 8473) shows the box and writes the bound key's display name
                    key = key_for_row(inst.get("TopLeftHotkeyBinding", "").strip('"'))
                    self.hotkey = KEY_DISPLAY.get(key, key)
                self.empty_icon = None
                self.item = SLOT_ITEMS[(short, e["name"])](self, inst) if (short, e["name"]) in SLOT_ITEMS else None
                if inst.get("HasEmptySlotIcon") == "True" and inst.get("EmptySlotIcon") and self.item is None:
                    self.empty_icon = "/Script/Engine.Texture2D'%s'" % inst["EmptySlotIcon"].strip('"')
            if cp.endswith("/W_Player_JournalSectorTab"):
                # W_Player_JournalSectorTab PreConstruct (ubergraph block 15): IconImage.SetBrushFromTexture(Icon_Texture, bMatchSize=False)
                self.sector_icon = (inst.get("Icon_Texture") or default_value(cp, "Icon_Texture") or "").strip('"') or None
            if cp.rsplit("/", 1)[-1] in HOVER_ANIMS:
                self.hover_rules(cp)
                nested_attr = ' data-c="%s"' % cp.rsplit("/", 1)[-1]
            if self.tip_text is None:
                tip_self = tooltip_texts(cp, "Self", inst)   # W_RecipeFilterTab.Construct: CreateNewButtonGenericTooltip(Self, DisplayText, "", "")
            if cp.endswith("/W_RecipeFilterTab"):
                # PreConstruct (W_RecipeFilterTab.txt block 15): Icon.SetBrushFromTexture(Icon_Texture) when valid, else icon_broken.
                # Icon_Texture is an instance variable of the tab in W_Inventory_CraftingArea.class.t3d (e.g. line 2257).
                # Default tab: Construct -> ChangeFilter(False, W_Tab_General) -> UncheckAllOtherFilterTabs ->
                # StayCheckedTab.SetNewCheckState(Checked) (CraftingArea.txt ubergraph offsets 1954-1968; W_RecipeFilterTab.txt block 152).
                tex = inst.get("Icon_Texture", "").strip('"')
                self.tab = (tex or None, e["name"] == FILTER_TAB)
            if cp.endswith("/W_Keybind"):
                m = re.search(r'RowName="([^"]+)"', inst.get("Keybind", ""))
                key = key_for_row(m.group(1)) if m else None
                self.key_icon = "/Script/Engine.Texture2D'%s'" % key_icon_path(key) if key else None
            if sub["roots"]:
                name = e["name"]
                body = self.render(cp, sub["by_name"][sub["roots"][0]], {"flex": "1 1 auto", "align-self": "stretch", "min-width": "0"},
                                   fill=(True, True), depth=depth + 1, bounded=tuple(own)) if not (cp.endswith("/W_InventoryGrid") and name in GRID_SLOTS) else (
                                   self.grid(GRID_SLOTS[name], depth) if (short, name) not in GRID_ITEMS else self.grid(None, depth, GRID_ITEMS[(short, name)](self)))
            self.empty_icon, self.key_icon, self.slot_theme, self.hotkey, self.entry, self.sector_icon, self.tab, self.inst, self.item = saved
            self.ctx = saved_ctx
        elif cls == "CanvasPanel":
            # isolate: negative Z orders must stay inside this canvas, not fall behind its ancestors
            style.update({"position": "relative", "isolation": "isolate"})
            intrinsic(want)
            passive = self.passive_over_interactive(asset, kids)
            body = "".join(self.canvas_child(asset, k, depth, passive=k["name"] in passive) for k in kids)
        elif cls in ("Overlay", "WidgetSwitcher", "RetainerBox"):
            style.update({"display": "grid", "grid-template-columns": "minmax(0, 1fr)", "grid-template-rows": "minmax(0, 1fr)"})
            shown = kids
            if cls == "WidgetSwitcher":   # only the active child is shown (default index 0; set with --switch NAME=N)
                index = SWITCH_INDEX.get(e["name"], 0)
                shown = kids[index:index + 1]
            if cls == "WidgetSwitcher" and e["name"] in PANES:
                # panes mode: the five tab panels (WS_Primary children 0-4: backpack, health, crafting, journal, skills) are all drawn; the nav
                # bar's radio buttons choose (pane_rules). W_PlayerInventory_Main.Tab_* events set InventoryMode and RefreshInventoryMode
                # (W_PlayerInventory_Main.txt, listing line 2400) calls WS_Primary.SetActiveWidgetIndex(Panel_X) (blocks 1647 journal, 1565
                # health, 2771 skills, 2831 crafting, 1895 backpack).
                body = "".join(self.cell(asset, k, {"grid-area": "1 / 1", "position": "relative"}, depth + 1, tuple(own)).replace("<div style=", '<div data-pane="%d" style=' % i, 1)
                               for i, k in enumerate(kids[:5]))
            else:
                body = "".join(self.cell(asset, k, {"grid-area": "1 / 1", "position": "relative"}, depth + 1, tuple(own)) for k in shown)
        elif cls in ("HorizontalBox", "VerticalBox", "ScrollBox", "StackBox"):
            column = cls != "HorizontalBox" and p.get("orientation", "ORIENT_VERTICAL") != "ORIENT_HORIZONTAL"
            style.update({"display": "flex", "flex-direction": "column" if column else "row"})
            if cls == "ScrollBox":
                style["overflow"] = "hidden"
                if column and p.get("scroll_bar_visibility") == "VISIBLE" and p.get("always_show_scrollbar"):
                    nested_attr += self.scroll_bar(asset, e, style)
            parts = []
            saved_group = self.ft_group
            if short == "W_Inventory_CraftingArea" and e["name"] == "CraftingCategoryVBox":
                self.ft_group = self.new_id("ftg")   # the filter tabs in this box are one exclusive set (UncheckAllOtherFilterTabs)
            for k in kids:
                size = parse(k.get("slot", {}).get("size", "(Value=1,SizeRule=Automatic)"))
                is_fill = isinstance(size, dict) and str(size.get("SizeRule")) == "Fill"
                kb = list(own)
                if not is_fill:
                    kb[1 if column else 0] = False   # an Automatic slot grows with its content along the box
                parts.append(self.cell(asset, k, {"flex": "%g 1 0px" % size.get("Value", 1.0) if is_fill else "0 0 auto"}, depth + 1, tuple(kb)))
            self.ft_group = saved_group
            body = "".join(parts)
        elif cls == "SizeBox":
            if p.get("override_width_override"):
                style["width"] = px(p["width_override"])
            if p.get("override_height_override"):
                style["height"] = px(p["height_override"])
            # USizeBox: bOverride_MinDesiredWidth / Height (only in the .t3d) -> SBox::ComputeDesiredWidth / Height = max(child desired, MinDesired)
            # (engine_src/Engine/Source/Runtime/Slate/Private/Widgets/Layout/SBox.cpp:140-185); the value is also in the dump (min_desired_*)
            iv = instance_values(asset).get(e["name"], {})
            if iv.get("bOverride_MinDesiredWidth") == "True" and p.get("min_desired_width"):
                style["min-width"] = px(p["min_desired_width"])
            if iv.get("bOverride_MinDesiredHeight") == "True" and p.get("min_desired_height"):
                style["min-height"] = px(p["min_desired_height"])
            style.update({"display": "grid", "grid-template-columns": "minmax(0, 1fr)", "grid-template-rows": "minmax(0, 1fr)"})
            sb = (own[0] or bool(p.get("override_width_override")), own[1] or bool(p.get("override_height_override")))
            body = "".join(self.cell(asset, k, {"grid-area": "1 / 1", "position": "relative"}, depth + 1, sb) for k in kids)
        elif cls == "ScaleBox" and str(p.get("stretch", "")).startswith("USER_SPECIFIED"):
            # SScaleBox (Slate/Private/Widgets/Layout/SScaleBox.cpp): ComputeContentScale = UserSpecifiedScale; OnArrangeChildren: the child keeps its desired size
            # (a Fill alignment gets area / scale), is aligned inside the area with its SCALED size (AlignChild(..., FinalScale)), and is painted with that scale
            # (MakeChild(..., FinalScale)); ComputeDesiredSize = child desired size x scale. CSS: a flex cell aligns the child; the child's wrapper is scaled
            # about the aligned corner (Fill: wrapper = area / scale).
            sc = float(p.get("user_specified_scale", 1.0))
            style.update({"display": "grid", "grid-template-columns": "minmax(0, 1fr)", "grid-template-rows": "minmax(0, 1fr)"})
            intrinsic(want)
            parts = []
            for k in kids:
                sl = k.get("slot", {})
                ha = H_ALIGN.get(sl.get("horizontal_alignment", "H_ALIGN_CENTER"))
                va = V_ALIGN.get(sl.get("vertical_alignment", "V_ALIGN_CENTER"))
                ox = {"flex-start": "left", "center": "center", "flex-end": "right"}.get(ha, "left")
                oy = {"flex-start": "top", "center": "center", "flex-end": "bottom"}.get(va, "top")
                wrap = {"flex": "0 0 auto", "display": "flex", "transform": "scale(%g)" % sc, "transform-origin": "%s %s" % (ox, oy),
                        "width": "calc(100%% / %g)" % sc if ha is None else None, "height": "calc(100%% / %g)" % sc if va is None else None,
                        "pointer-events": "none"}
                inner = self.render(asset, k, {"flex": "1 1 auto" if ha is None else "0 0 auto", "align-self": "stretch" if va is None else "auto"},
                                    fill=(ha is None, va is None), depth=depth + 1, bounded=(False, False))
                if inner:
                    parts.append('<div style="grid-area: 1 / 1; display: flex; justify-content: %s; align-items: %s; pointer-events: none; min-width: 0; min-height: 0">'
                                 '<div style="%s">%s</div></div>' % (ha or "stretch", va or "stretch", css(wrap), inner))
            body = "".join(parts)
        elif cls == "ScaleBox":
            sized_box = explicit[0] and explicit[1]
            style.update({"display": "flex", "align-items": "center", "container-type": "size" if sized_box else None, "overflow": "visible"})
            parts = []
            fit_modes = {"SCALE_TO_FIT": "min", "SCALE_TO_FIT_X": "x", "SCALE_TO_FIT_Y": "y", "SCALE_TO_FILL": "max"}
            for k in kids:
                st, ks = p.get("stretch", "SCALE_TO_FIT"), k.get("slot", {})
                cs = content_desired(self, asset, k, depth + 1) if k["class"] != "TextBlock" and st in fit_modes and not margin_of(ks.get("padding")) else None
                if cs and cs[0] and cs[1]:
                    # SScaleBox (Slate/Private/Widgets/Layout/SScaleBox.cpp): ComputeContentScale (184-212) from the area (this box, a size container) and the
                    # child's unscaled desired size (content_desired); OnArrangeChildren (240-287): an aligned axis keeps desired x scale, a Fill axis gets
                    # area / scale, the child is drawn scaled; ComputeDesiredSize (378) = the unscaled child size. Number from two lengths: tan(atan2(a, b)) = a / b.
                    sx, sy = "tan(atan2(100cqw, %s))" % px(cs[0]), "tan(atan2(100cqh, %s))" % px(cs[1])
                    s = {"min": "min(%s, %s)" % (sx, sy), "x": sx, "y": sy, "max": "max(%s, %s)" % (sx, sy)}[fit_modes[st]]
                    s = {"DOWN_ONLY": "min(%s, 1)", "UP_ONLY": "max(%s, 1)"}.get(p.get("stretch_direction", "BOTH"), "%s") % s
                    ha, va = H_ALIGN.get(ks.get("horizontal_alignment", "H_ALIGN_CENTER")), V_ALIGN.get(ks.get("vertical_alignment", "V_ALIGN_CENTER"))
                    style.update({"container-type": "size", "justify-content": ha or "flex-start", "align-items": va or "flex-start"})
                    intrinsic(cs)
                    box = {"flex": "0 0 auto", "position": "relative", "pointer-events": "none",
                           "width": "100cqw" if ha is None else "calc(%s * %s)" % (px(cs[0]), s), "height": "100cqh" if va is None else "calc(%s * %s)" % (px(cs[1]), s)}
                    inner = {"position": "absolute", "left": "0", "top": "0", "display": "flex", "pointer-events": "none",
                             "width": "calc(100cqw / %s)" % s if ha is None else px(cs[0]), "height": "calc(100cqh / %s)" % s if va is None else px(cs[1]),
                             "transform": "scale(%s)" % s, "transform-origin": "0 0"}
                    out = self.render(asset, k, {"flex": "1 1 auto", "align-self": "stretch", "min-width": "0"}, fill=(True, True), depth=depth + 1)
                    if out:
                        parts.append('<div style="%s"><div style="%s">%s</div></div>' % (css(box), css(inner), out))
                    continue
                ha = H_ALIGN.get(k.get("slot", {}).get("horizontal_alignment", "H_ALIGN_CENTER")) or "center"
                style["justify-content"] = ha
                scale = sized_box and k["class"] == "TextBlock" and p.get("stretch", "SCALE_TO_FIT") in ("SCALE_TO_FIT", "SCALE_TO_FIT_Y", "SCALE_TO_FILL")
                # scale_to_height = "fit": ScaleToFit, the text is limited by the width of the area as well (see _render); True: height only
                out = self.render(asset, k, {"flex": "0 0 auto"}, depth=depth + 1,
                                  scale_to_height=("fit" if p.get("stretch", "SCALE_TO_FIT") == "SCALE_TO_FIT" else True) if scale else False)
                if (out and not scale and not sized_box and e.get("slot_class") == "OverlaySlot" and own[1] and k["class"] == "TextBlock"
                        and e.get("slot", {}).get("horizontal_alignment", "H_ALIGN_FILL") != "H_ALIGN_FILL"
                        and p.get("stretch", "SCALE_TO_FIT") == "SCALE_TO_FIT" and p.get("stretch_direction", "BOTH") == "BOTH"):
                    fit = text_fit(self, out, k)
                    fpx = re.search(r"font-size: ([\d.]+)px", out)
                    if fit and fpx:
                        style["container-type"] = "size"
                        style["width"] = px(fit[2] * float(fpx.group(1)))
                        out = self.render(asset, k, {"flex": "0 0 auto"}, depth=depth + 1, scale_to_height="fit")
                # ScaleBox in an Automatic slot of a horizontal box whose height is dictated (canvas slot with a size):
                # its area is (natural content width, box height), so ScaleToFit gives min(1, areaH / childH)
                # (SScaleBox.cpp ComputeDesiredSize returns NormalizedContentDesiredSize; ComputeContentScale = min(areaW/childW, areaH/childH))
                ah = cross_height(asset, e)
                if (out and not sized_box and ah and k["class"] == "TextBlock" and p.get("stretch", "SCALE_TO_FIT") == "SCALE_TO_FIT"
                        and p.get("stretch_direction", "BOTH") in ("BOTH", "DOWN_ONLY")
                        and "Automatic" in str(e.get("slot", {}).get("size", ""))):
                    mf, ml = re.search(r"font-size: ([\d.]+)px", out), re.search(r"line-height: ([\d.]+)", out)
                    if mf and ml:
                        fs = float(mf.group(1))
                        k_scale = min(1.0, ah / (fs * float(ml.group(1))))
                        out = out.replace(mf.group(0), "font-size: %spx" % round(fs * k_scale, 3), 1)
                parts.append(out)
            body = "".join(parts)
        elif cls in ("Border", "AbioticVisibilityWidget"):   # AbioticVisibilityWidget extends UMG Border (usmap)
            bstyle, layers, _n = brush_layers(p.get("background"), parse(p.get("brush_color", "()")) or None, self.assets)
            style.update(bstyle)
            style.update({"display": "grid", "grid-template-columns": "minmax(0, 1fr)", "grid-template-rows": "minmax(0, 1fr)", "position": "relative" if layers else None, "box-sizing": "border-box"})
            intrinsic(want)   # only non-empty when the Border has a DesiredSizeScale
            fg = parse(p.get("content_color_and_opacity", "()"))
            # The Border's Padding and its slot's Padding are ONE value (UMG Border.cpp:103 `BorderSlot->Padding = Padding`,
            # BorderSlot.cpp:54 SetPadding -> Border->SetPadding). cell() already applies the slot padding; adding the Border's too
            # doubled it (health rows were 82 px apart instead of the real 80).
            pad = None if any("padding" in k.get("slot", {}) for k in kids) else margin_of(p.get("padding"))
            body = "".join(self.cell(asset, k, {"grid-area": "1 / 1", "position": "relative", "margin": pad}, depth + 1, tuple(own)) for k in kids)
            if isinstance(fg, dict) and fg.get("A", 1) < 1:
                style["--content-alpha"] = "%.3g" % fg.get("A", 1)
        elif cls == "Button":
            ws = parse(p.get("widget_style", "()"))
            ws = ws if isinstance(ws, dict) else {}
            # SButton draws the Normal / Hovered / Pressed brush of its style, tinted by BackgroundColor
            pictures, natural = self.state_pictures(ws.get("Normal"), ws.get("Hovered"), ws.get("Pressed"),
                                                    parse(p.get("background_color", "()")) or None)
            state_attr = " data-st"
            if not kids:
                intrinsic(want)   # SButton without content: desired size = the style's border image size (see desired())
            pad = ws.get("NormalPadding", {})
            pad = pad if isinstance(pad, dict) else {"Top": 2, "Right": 4, "Bottom": 2, "Left": 4}
            style.update({"display": "grid", "grid-template-columns": "minmax(0, 1fr)", "grid-template-rows": "minmax(0, 1fr)", "position": "relative", "box-sizing": "border-box",
                          "padding": "0", "border": "0", "font": "inherit", "color": "inherit", "background-color": "transparent", "isolation": "isolate"})
            # Slate adds the style's padding and the slot's padding (the sum may be negative)
            body = pictures + "".join(self.cell(asset, k, {"grid-area": "1 / 1", "position": "relative"}, depth + 1, tuple(own), extra_padding=pad) for k in kids)
        elif cls == "Image" and short == "W_InventoryItemSlot" and e["name"] == "Icon" and self.empty_icon:
            # what the slot's code does for an empty slot with an icon: black picture at 20% opacity
            vis = "VISIBLE"
            bstyle, layers, natural = brush_layers({"DrawAs": "Image", "ResourceObject": self.empty_icon, "ImageSize": {"X": 64.0, "Y": 64.0}},
                                                   {"R": 0.0, "G": 0.0, "B": 0.0, "A": 1.0}, self.assets)
            style.update(bstyle)
            style["opacity"] = "0.2"
            empty_icon_scale = 0.8   # W_InventoryItemSlot ubergraph block 5199: Icon.SetRenderScale(0.8, 0.8)
        elif cls == "Image" and short == "W_InventoryItemSlot" and e["name"] == "BG" and (self.slot_theme or default_value(SLOT_ASSET, "SlotTheme")) in slot_theme_colors():
            # the slot's code recolours BG with the colour of its theme (SetNewBackgroundColorFromTheme)
            theme = slot_theme_colors()[self.slot_theme or default_value(SLOT_ASSET, "SlotTheme")]
            if self.item is not None and self.item.get("bg_color"):
                theme = self.item["bg_color"]   # BG.SetColorAndOpacity(RedBG_Color) etc.: what the slot code writes over the theme colour
            bstyle, layers, natural = brush_layers(p.get("brush"), theme, self.assets)
            style.update(bstyle)
            if layers:
                style["position"] = "relative"
            intrinsic(natural)
        elif cls == "Image" and short == "W_Player_JournalSectorTab" and e["name"] == "IconImage" and self.sector_icon:
            b = parse(p.get("brush", "()"))
            b = dict(b) if isinstance(b, dict) else {}
            b["ResourceObject"] = self.sector_icon      # the brush keeps its size / tint, only the picture is swapped
            bstyle, layers, natural = brush_layers(b, parse(p.get("color_and_opacity", "()")) or None, self.assets)
            style.update(bstyle)
            if layers:
                style["position"] = "relative"
            intrinsic(natural)
        elif cls == "Image" and short == "StyledKeyLabel" and e["name"] == "IconImage" and self.key_icon:
            vis = "VISIBLE"
            bstyle, layers, natural = brush_layers({"DrawAs": "Image", "ResourceObject": self.key_icon, "ImageSize": {"X": 32.0, "Y": 32.0}},
                                                   parse(p.get("color_and_opacity", "()")) or None, self.assets)
            style.update(bstyle)
            intrinsic(natural)
        elif cls == "Image" and short == "W_RecipeFilterTab" and e["name"] == "Icon" and self.tab:
            # tab icon: picture from the instance's Icon_Texture (brush size stays 128x128: SetBrushFromTexture(bMatchSize=False));
            # colour from SetNewCheckState: Icon_CheckedColor / Icon_UncheckedColor (defaults of W_RecipeFilterTab)
            tex, checked = self.tab
            if ov and "_checked" in ov:   # state variant: SetNewCheckState recolours the icon on every change of the tab's check state
                checked = ov["_checked"]
            col = parse(default_value(asset, "Icon_CheckedColor" if checked else "Icon_UncheckedColor") or "()")
            brush = dict(parse(p.get("brush", "()")))
            if tex:
                brush["ResourceObject"] = tex
            bstyle, layers, natural = brush_layers(brush, col if isinstance(col, dict) else None, self.assets)
            style.update(bstyle)
            if layers:
                style["position"] = "relative"
            intrinsic(natural)
        elif cls == "Image":
            bstyle, layers, natural = brush_layers(p.get("brush"), parse(p.get("color_and_opacity", "()")) or None, self.assets)
            style.update(bstyle)
            if layers:
                style["position"] = "relative"
            intrinsic(natural)
        elif cls == "Spacer":
            intrinsic(want)
        elif cls == "Slider":
            # SSlider::OnPaint (SSlider.cpp:65-140), horizontal: thumb size = thumb ImageSize, indent = thumb width if IndentHandle;
            # bar from thumb/2 to width - thumb/2, BarThickness high, centred, tint x SliderBarColor; thumb top-left at
            # (pct x (width - indent - thumb) + indent/2, height/2 - thumb/2), tint x SliderHandleColor; pct = (Value - Min) / (Max - Min), 1 if Max = Min.
            # Hovered: HoveredBarImage / HoveredThumbImage (GetBarImage / GetThumbImage). Desired size 16 x max(BarThickness, thumb heights).
            # SliderBarColor, SliderHandleColor, IndentHandle are not in the layout dump: read from the native export, else the class default.
            ws = parse(p.get("widget_style", "()"))
            ws = ws if isinstance(ws, dict) else {}
            raw = instance_values(asset).get(e["name"], {})

            def sval(key):
                return raw.get(key) or engine_default("Slider", key)
            lo, hi, v = float(p.get("min_value", 0)), float(p.get("max_value", 1)), float(p.get("value", 0))
            pct = 1.0 if hi == lo else max(0.0, min(1.0, (v - lo) / (hi - lo)))
            size = (ws.get("NormalThumbImage") or {}).get("ImageSize") or {}
            tw, tht = float(size.get("X", 0)), float(size.get("Y", 0))
            hov = (ws.get("HoveredThumbImage") or {}).get("ImageSize") or {}
            indent = tw if str(sval("IndentHandle")) == "True" else 0.0
            thick = float(ws.get("BarThickness", 2))
            intrinsic((16.0, max(thick, tht, float(hov.get("Y", 0)))))
            bar, _n = self.state_pictures(ws.get("NormalBarImage"), ws.get("HoveredBarImage"), ws.get("HoveredBarImage"), parse(sval("SliderBarColor") or "()") or None)
            thumb, _n = self.state_pictures(ws.get("NormalThumbImage"), ws.get("HoveredThumbImage"), ws.get("HoveredThumbImage"),
                                            parse(sval("SliderHandleColor") or "()") or None)
            style["position"] = "relative"
            body = ('<div data-sb style="position: absolute; left: %s; right: %s; top: calc(50%% - %s); height: %s; pointer-events: none">%s</div>'
                    '<div data-sb style="position: absolute; left: calc(%s + %s * (100%% - %s)); top: calc(50%% - %s); width: %s; height: %s; pointer-events: none">%s</div>'
                    % (px(tw / 2), px(tw / 2), px(thick / 2), px(thick), bar,
                       px(indent / 2), "%.6f" % pct, px(indent + tw), px(tht / 2), px(tw), px(tht), thumb))
            state_attr = " data-sl"
            rule = ("[data-sl]>[data-sb]>[data-s=h],[data-sl]>[data-sb]>[data-s=p],[data-sl]:hover>[data-sb]>[data-s=n]{display:none}"
                    "[data-sl]:hover>[data-sb]>[data-s=h]{display:block}")
            if rule not in self.rules:
                self.rules.append(rule)
        elif cls == "TextBlock":
            style.update(self.text_style(p, "TextBlock"))
            # a line break is "\r\n", "\r" or "\n" (FTextLayout splits lines at any of them): one "\n" here
            body = esc(re.sub(r"\r\n?", "\n", self.hotkey if (short == "W_InventoryItemSlot" and e["name"] == "HotkeyNumberText" and self.hotkey)
                              else RUNTIME_TEXT.get((short, e["name"]), p.get("text", ""))))
            wrap = float(p.get("wrap_text_at") or 0)
            wrap_alone = self.tip_text is not None and not p.get("auto_wrap_text") and wrap >= 1
            if wrap_alone:
                # WrapTextAt alone also wraps (SlateTextBlockLayout.cpp:392-403 CalculateWrappingWidth: WrappingWidth = CachedWrapTextAt, the
                # auto-wrap width only lowers it). Applied here for the tooltip widget only; the same holds for every TextBlock with
                # WrapTextAt >= 1 (not applied to the screens: it would change their resting state).
                style["white-space"] = "pre-wrap"
            if (p.get("auto_wrap_text") or wrap_alone) and wrap >= 1:
                # engine: wrapping width = min(WrapTextAt, allotted width) (FSlateTextBlockLayout::CalculateWrappingWidth); justification
                # is still relative to the full allotted width (FTextLayout::JustifyLayout, max(DrawWidth, ViewSize.X))
                side = {"CENTER": "0 auto", "RIGHT": "0 0 0 auto"}.get(str(p.get("justification", "LEFT")).split(".")[-1], "0")
                body = '<span style="display: block; max-width: %s; margin: %s">%s</span>' % (px(wrap), side, body)
            if p.get("text_transform_policy") == "TO_UPPER":
                style["text-transform"] = "uppercase"
        elif cls == "CheckBox":
            ws = parse(p.get("widget_style", "()"))
            ws = ws if isinstance(ws, dict) else {}
            # UCheckBox::CheckedState: the native export (per-instance value in the parent's definition) or a value the game's code writes
            # (INSTANCE_RULES -> props["checked_state"])
            checked = (p.get("checked_state") or instance_values(asset).get(e["name"], {}).get("CheckedState")) == "Checked"
            group = None   # radio group name when the game's code keeps the check boxes of a set exclusive
            if "_checked" in p:   # INSTANCE_RULES: the state code gave this instance (SetCheckedState) and the exclusive set it belongs to
                checked = bool(p["_checked"])
                group = p.get("_group") or group
            if short == "W_RecipeFilterTab" and e["name"] == "CheckBox" and self.tab:
                checked = self.tab[1]   # the selected filter tab got SetNewCheckState(Checked)
                # W_Inventory_CraftingArea.UncheckAllOtherFilterTabs (ui_logic/cfg/.../W_Inventory_CraftingArea.txt, listing line 6718):
                #   StayCheckedTab.SetNewCheckState(Checked); every other W_RecipeFilterTab in CraftingCategoryVBox.SetNewCheckState(Unchecked).
                # A checked tab's Border_InteractBlocker is Visible (W_RecipeFilterTab.txt, SetNewCheckState block 152), so clicking
                # the checked tab does nothing: exactly the behaviour of a radio button.
                group = self.ft_group
            if short == "W_Inventory_NavBar" and e["name"] in NAV_TABS and ("WS_Primary" in SWITCH_INDEX or NAV_ACTIVE is not None):
                # W_PlayerInventory_Main.UncheckAllTabs (W_PlayerInventory_Main.txt, listing line 4102) leaves exactly the tab of the
                # current InventoryMode with the active icon colour; the Tab_* events (blocks 3142-3232) re-run it on every click
                # (also when the active tab is clicked: it is then unchecked again and the event fires with bIsChecked=True).
                group = self.pfx + "navtabs"
                checked = e["name"] == (NAV_ACTIVE if NAV_ACTIVE is not None else NAV_TABS[SWITCH_INDEX["WS_Primary"]])
            pad = ws.get("Padding", {}) if isinstance(ws.get("Padding"), dict) else {}
            # Slate's ToggleCheckedState (SCheckBox.cpp): Unchecked -> Checked, Checked / Undetermined -> Unchecked, unless the state is
            # bound. A radio input gives the same for the group (clicking the checked member changes nothing).
            cid = self.new_id("c")
            inp = '<input type="%s" id="%s"%s%s%s>' % ("radio" if group else "checkbox", cid, ' name="%s"' % group if group else "",
                                                       " checked" if checked else "", " disabled" if p.get("is_enabled") is False else "")
            state_attr = ' data-lb="%s"' % cid
            if short == "W_Inventory_NavBar" and e["name"] in NAV_TABS:
                self.nav_ids[e["name"]] = cid
            self.cb.append((cid, checked))
            self.ck_rules()
            bbc = slate_color(ws.get("BorderBackgroundColor")) or None
            if str(ws.get("CheckBoxType", "CheckBox")) == "ToggleButton":
                # SCheckBox (toggle): the state picture is the border behind the content, tinted by BorderBackgroundColor.
                # OnGetCheckImage picks Unchecked / Checked x (normal | hovered | pressed) (SCheckBox.cpp OnGetCheckImage)
                pu, _n = self.state_pictures(ws.get("UncheckedImage"), ws.get("UncheckedHoveredImage"), ws.get("UncheckedPressedImage"), bbc, "u")
                pc, _n = self.state_pictures(ws.get("CheckedImage"), ws.get("CheckedHoveredImage"), ws.get("CheckedPressedImage"), bbc, "c")
                style.update({"display": "grid", "grid-template-columns": "minmax(0, 1fr)", "grid-template-rows": "minmax(0, 1fr)",
                              "position": "relative", "isolation": "isolate"})
                body = inp + pu + pc + "".join(self.cell(asset, k, {"grid-area": "1 / 1", "position": "relative"}, depth + 1, tuple(own), extra_padding=pad) for k in kids)
            else:
                # SCheckBox (check box): [background picture + state picture] then the content
                pu, nat_u = self.state_pictures(ws.get("UncheckedImage"), ws.get("UncheckedHoveredImage"), ws.get("UncheckedPressedImage"), None, "u")
                pc, nat_c = self.state_pictures(ws.get("CheckedImage"), ws.get("CheckedHoveredImage"), ws.get("CheckedPressedImage"), None, "c")
                natural = nat_c if checked else nat_u
                if nat_u != nat_c:
                    missing.add("check box %s: checked / unchecked pictures differ in size (box would resize on toggle)" % e["name"])
                bg_style, _l, _n = brush_layers(ws.get("BackgroundImage"), None, self.assets)
                box = {"flex": "0 0 auto", "align-self": "center", "position": "relative", "pointer-events": "auto",
                       "width": px(natural[0]) if natural else None, "height": px(natural[1]) if natural else None}
                box.update(bg_style)
                style.update({"display": "flex", "flex-direction": "row", "align-items": "center"})
                body = inp + '<div style="%s">%s%s</div>' % (css(box), pu, pc) + "".join(
                    self.cell(asset, k, {"flex": "0 0 auto"}, depth + 1, (False, False), extra_padding=pad) for k in kids)
            self.cb.pop()
        elif cls == "ProgressBar":
            ws = parse(p.get("widget_style", "()"))
            ws = ws if isinstance(ws, dict) else {}
            bstyle, layers, natural = brush_layers(ws.get("BackgroundImage"), None, self.assets)
            style.update(bstyle)
            style.update({"position": "relative", "overflow": "hidden"})
            mq = ws.get("MarqueeImage", {})
            mq = mq.get("ImageSize", {}) if isinstance(mq, dict) else {}
            intrinsic((mq.get("X", 0.0), mq.get("Y", 0.0)) if isinstance(mq, dict) and mq else None)
            fstyle, flayers, _n = brush_layers(ws.get("FillImage"), parse(p.get("fill_color_and_opacity", "()")) or None, self.assets)
            # SProgressBar::OnPaint: the fill picture is drawn over the whole bar and clipped to the fraction
            rest = "%g%%" % (100 * (1 - max(0.0, min(1.0, float(p.get("percent", 0))))))
            clip = {"LEFT_TO_RIGHT": "inset(0 %s 0 0)", "RIGHT_TO_LEFT": "inset(0 0 0 %s)", "TOP_TO_BOTTOM": "inset(0 0 %s 0)",
                    "BOTTOM_TO_TOP": "inset(%s 0 0 0)"}.get(str(p.get("bar_fill_type", "LEFT_TO_RIGHT")).split(".")[-1])
            fstyle.update({"position": "absolute", "inset": "0", "clip-path": clip % rest if clip else None})
            body = '<div style="%s">%s</div>' % (css(fstyle), "".join(flayers))
        elif cls == "BackgroundBlur":
            style.update({"display": "grid", "grid-template-columns": "minmax(0, 1fr)", "grid-template-rows": "minmax(0, 1fr)", "backdrop-filter": "blur(%s)" % px(p.get("blur_strength", 0))})
            body = "".join(self.cell(asset, k, {"grid-area": "1 / 1"}, depth + 1, tuple(own)) for k in kids)
        elif cls == "UniformGridPanel":
            style.update({"display": "grid", "grid-template-columns": "minmax(0, 1fr)", "grid-template-rows": "minmax(0, 1fr)"})
            # only the children code adds (RUNTIME_CHILDREN, flagged by "inst"): the placeholders the definition holds (e.g. the health tab's
            # MedicalItem1..8) are replaced / hidden by code and stay undrawn as before
            # (short, element) in UNIFORM_STATIC: the grid keeps the children its definition places (code does not replace them): drawn too
            slotted = [k for k in kids if ("inst" in k or (short, e["name"]) in UNIFORM_STATIC) and "row" in k.get("slot", {})]
            if slotted:
                # engine: SUniformGridPanel.cpp ComputeDesiredSize: NumColumns = max Column + 1, NumRows = max Row + 1;
                # ArrangeChildren: cell = allotted size / (NumColumns, NumRows), the child is aligned inside its cell (slot padding 0 here)
                ncol = max(k["slot"]["column"] for k in slotted) + 1
                nrow = max(k["slot"]["row"] for k in slotted) + 1
                style.update({"grid-template-columns": "repeat(%d, minmax(0, 1fr))" % ncol, "grid-template-rows": "repeat(%d, minmax(0, 1fr))" % nrow})
                body = "".join(self.cell(asset, k, {"grid-area": "%d / %d" % (k["slot"]["row"] + 1, k["slot"]["column"] + 1)}, depth + 1, tuple(own))
                               for k in slotted)
        elif cls == "ComboBoxString":
            # UComboBoxString -> SComboBox -> SComboButton -> SButton [ HBox( content fill | down arrow auto ) ]
            ws = parse(p.get("widget_style", "()"))
            ws = ws if isinstance(ws, dict) else {}
            cbs = ws.get("ComboButtonStyle", {}) if isinstance(ws.get("ComboButtonStyle"), dict) else {}
            bst = cbs.get("ButtonStyle", {}) if isinstance(cbs.get("ButtonStyle"), dict) else {}
            inst = instance_values(asset).get(e["name"], {})
            fg = slate_color(inst.get("ForegroundColor") or engine_default("ComboBoxString", "ForegroundColor")) or {}
            cpad = dict(parse(engine_default("ComboBoxString", "ContentPadding")) or {})
            cpad.update(parse(inst["ContentPadding"]) if isinstance(parse(inst.get("ContentPadding", "")), dict) else {})
            npad = bst.get("NormalPadding", {}) if isinstance(bst.get("NormalPadding"), dict) else {}
            # SButton::GetCombinedPadding = ContentPadding + style NormalPadding
            comb = " ".join(px(cpad.get(k, 0) + npad.get(k, 0)) for k in ("Top", "Right", "Bottom", "Left"))
            pictures, _n = self.state_pictures(bst.get("Normal"), bst.get("Hovered"), bst.get("Pressed"), None)
            state_attr = " data-st"
            style.update({"display": "grid", "grid-template-columns": "minmax(0, 1fr)", "grid-template-rows": "minmax(0, 1fr)",
                          "position": "relative", "box-sizing": "border-box", "isolation": "isolate"})
            arrow_img = cbs.get("DownArrowImage", {}) if isinstance(cbs.get("DownArrowImage"), dict) else {}
            astyle, alayers, anat = brush_layers(arrow_img, fg, self.assets)   # arrow uses the foreground colour
            dap = cbs.get("DownArrowPadding", {}) if isinstance(cbs.get("DownArrowPadding"), dict) else {}
            astyle.update({"flex": "0 0 auto", "width": px(anat[0]) if anat else None, "height": px(anat[1]) if anat else None,
                           "margin": " ".join(px(dap.get(k, 0)) for k in ("Top", "Right", "Bottom", "Left")),
                           "align-self": {"VAlign_Top": "flex-start", "VAlign_Bottom": "flex-end"}.get(str(cbs.get("DownArrowAlign", "VAlign_Center")), "center"),
                           "pointer-events": "none"})
            label = ""
            # the selected option text: UComboBoxString::SelectedOption written by code (INSTANCE_RULES -> props["selected_option"]) or RUNTIME_TEXT
            selected = p.get("selected_option") or RUNTIME_TEXT.get((short, e["name"]))
            if selected:
                # the selected option text is put into ComboBoxContent by code.
                # STextBlock(Font) in an SBox: left aligned, centred vertically in the content slot (SComboButton VAlign_Center),
                # colour = the button foreground = the combo box ForegroundColor
                tstyle = self.text_style({"font": p.get("font", "()")}, "ComboBoxString")
                tstyle["color"] = color(fg)[0]
                label = '<div style="%s">%s</div>' % (css(tstyle), esc(selected))
            row = '<div style="grid-area: 1 / 1; position: relative; display: flex; box-sizing: border-box; pointer-events: none; padding: %s">%s</div>'
            cell_html = '<div style="flex: 1 1 0; min-width: 0; display: flex; align-items: center">%s</div><div style="%s">%s</div>' % (label, css(astyle), "".join(alayers))
            body = pictures + row % (comb, cell_html)
        elif cls == "EditableTextBox":
            # SEditableTextBox (Slate/Private/Widgets/Input/SEditableTextBox.cpp Construct): SBorder whose BorderImage is
            # BackgroundImageNormal / Hovered / Focused / ReadOnly, tinted by BackgroundColor, around a padded (style Padding),
            # vertically centred SEditableText. Empty text -> the hint text is painted with the text style colour at alpha 0.35
            # (SlateEditableTextLayout.cpp OnPaint, HintTextStyle.ColorAndOpacity = (R,G,B,0.35)).
            ws = parse(p.get("widget_style", "()"))
            ws = ws if isinstance(ws, dict) else {}
            ts = ws.get("TextStyle", {}) if isinstance(ws.get("TextStyle"), dict) else {}
            pictures, _n = self.state_pictures(ws.get("BackgroundImageNormal"), ws.get("BackgroundImageHovered"),
                                               ws.get("BackgroundImageFocused"), slate_color(ws.get("BackgroundColor")) or None)
            state_attr = " data-st"
            pad = ws.get("Padding", {}) if isinstance(ws.get("Padding"), dict) else {}
            hint_color = dict(slate_color(ts.get("ColorAndOpacity")) or {})
            hint_color["A"] = 0.35
            hint = self.text_style({"font": ts.get("Font"), "color_and_opacity": {"SpecifiedColor": hint_color, "ColorUseRule": "UseColor_Specified"}})
            hint.update({"pointer-events": "none"})
            style.update({"display": "grid", "grid-template-columns": "minmax(0, 1fr)", "grid-template-rows": "minmax(0, 1fr)",
                          "position": "relative", "isolation": "isolate", "box-sizing": "border-box"})
            cell = {"grid-area": "1 / 1", "position": "relative", "display": "flex", "align-items": "center", "box-sizing": "border-box",
                    "padding": " ".join(px(pad.get(k, 0)) for k in ("Top", "Right", "Bottom", "Left")), "overflow": "hidden", "pointer-events": "none",
                    # Justification of the box: the hint layout is justified like the text (FSlateEditableTextLayout::CacheDesiredSize passes
                    # Justification.Get() to HintTextLayout->ComputeDesiredSize, which sets the layout's justification, SlateEditableTextLayout.cpp:3622)
                    "justify-content": {"CENTER": "center", "RIGHT": "flex-end"}.get(str(p.get("justification", "LEFT")).split(".")[-1])}
            body = pictures + '<div style="%s"><div style="%s">%s</div></div>' % (css(cell), css(hint), esc(p.get("hint_text", "")))
        elif cls in ("TileView", "ListView") and (short, e["name"]) in LIST_ENTRIES:
            # UListView / UTileView -> STileView: the items code gave BP_SetListItems become instances of EntryWidgetClass, EntryWidth x EntryHeight each,
            # wrapped into as many columns as fit (STileView: NumItemsPerLine = floor(width / ItemWidth)); the view's own height is cut by the SizeBox
            # that holds it (MaxDesiredHeight) and the rest is reached by scrolling.
            iv = instance_values(asset).get(e["name"], {})
            entry_asset = re.search(r"'(/Game/[^'.]+)\.", iv.get("EntryWidgetClass", "")).group(1)
            ew, eh = float(iv.get("EntryWidth", 0) or 0), float(iv.get("EntryHeight", 0) or 0)
            esub = load(entry_asset)
            eroot = esub["by_name"][esub["roots"][0]]
            vertical = cls == "ListView"   # SListView: one entry per row, as wide as the view, as tall as its own desired height
            if not (ew and eh) and not vertical:
                ew, eh = desired(entry_asset, eroot)
            parent = d["by_name"].get(e.get("parent"))
            piv = instance_values(asset).get(parent["name"], {}) if parent else {}
            maxh = float(piv["MaxDesiredHeight"]) if piv.get("bOverride_MaxDesiredHeight") == "True" else None
            style.update({"display": "flex", "flex-direction": "column"} if vertical else {"display": "grid", "grid-template-columns": "repeat(auto-fill, %s)" % px(ew),
                          "align-content": "start"})
            style.update({"overflow": "hidden", "max-height": px(maxh) if maxh else None})
            saved_rec, parts = self.rec, []
            for ctx in LIST_ENTRIES[(short, e["name"])](self):
                self.rec = ctx
                parts.append(self.render(entry_asset, eroot, {"flex": "0 0 auto", "align-self": "stretch"} if vertical else {"width": px(ew), "height": px(eh)},
                                         fill=(True, not vertical), depth=depth + 1, bounded=(True, not vertical)))
            self.rec = saved_rec
            body = "".join(parts)
        elif cls in ("ListView", "TreeView", "AbioticTreeView", "TileView") and any("inst" in k for k in kids):
            # The rows a list / tree view builds from its items (STableViewBase: rows stacked vertically, each row as wide as the list, as tall as
            # its widget; the widgets are the ones code puts there: RUNTIME_CHILDREN).
            made = [k for k in kids if "inst" in k]
            intrinsic(want)
            style.update({"display": "flex", "flex-direction": "column", "overflow": "hidden"})
            body = "".join(self.cell(asset, k, {"flex": "0 0 auto"}, depth + 1, (own[0], False)) for k in made)
        elif cls == "NamedSlot":
            # UNamedSlot::RebuildWidget (UMG/Private/Components/NamedSlot.cpp): an SBox without overrides around the content set into the slot
            # (SBox child: Fill / Fill, no padding). Content is whatever the game's code puts there (RUNTIME_CHILDREN) or the parent's definition.
            style.update({"display": "grid", "grid-template-columns": "minmax(0, 1fr)", "grid-template-rows": "minmax(0, 1fr)"})
            body = "".join(self.cell(asset, k, {"grid-area": "1 / 1", "position": "relative"}, depth + 1, tuple(own)) for k in kids)
        elif cls == "SpinBox":
            # USpinBox -> SSpinBox<float> (Slate/Public/Widgets/Input/SSpinBox.h Construct / OnPaint):
            #  - background brush (normal / hovered; dragging uses ActiveBackgroundBrush, else the hovered one) over the whole widget;
            #  - when the slider range is limited (bOverride_MinSliderValue / MaxSliderValue), the fill brush (inactive / hovered / active) is drawn over
            #    FractionFilled * width (value snapped to Delta, FractionFilled = (v - min) / (max - min)), offset by style InsetPadding;
            #  - content: padding ContentPadding (2, 1) around an SHorizontalBox [ value text (Fill, TextPadding, centred vertically, Justification) |
            #    editable text (collapsed) | arrows image (Automatic, ImageSize, drawn only when its brush draws) ].
            #  Value text: TDefaultNumericTypeInterface::ToString (Slate/Public/Widgets/Input/NumericTypeInterface.h): min digits = MinFractionalDigits,
            #  max digits = max(MaxFractionalDigits, MinFractionalDigits), no grouping.
            ws = parse(p.get("widget_style", "()"))
            ws = ws if isinstance(ws, dict) else {}
            inst = instance_values(asset).get(e["name"], {})

            def spin(key, prop, default=0.0):
                v = p.get(key)
                return float(v) if v is not None else float(inst.get(prop, default))
            lo, hi = spin("min_slider_value", "MinSliderValue"), spin("max_slider_value", "MaxSliderValue")
            value, delta = spin("value", "Value"), spin("delta", "Delta")
            digits = int(spin("min_fractional_digits", "MinFractionalDigits", 1))
            maxdigits = int(spin("max_fractional_digits", "MaxFractionalDigits", 6))
            limited = (p.get("override_min_slider_value", inst.get("bOverride_MinSliderValue") == "True")
                       or p.get("override_max_slider_value", inst.get("bOverride_MaxSliderValue") == "True"))
            if delta:
                value = math.floor(value / delta + 0.5) * delta   # FMath::GridSnap
            fraction = max(0.0, min(1.0, (value - lo) / (hi - lo))) if hi > lo else 0.0
            mx = max(maxdigits, digits)
            whole, _dot, frac = ("%.*f" % (mx, value)).partition(".")
            frac = frac.rstrip("0").ljust(digits, "0") if mx > digits else frac
            text = whole + ("." + frac if frac else "")
            spin_fg = slate_color(inst.get("ForegroundColor") or ws.get("ForegroundColor")) or {"R": 1.0, "G": 1.0, "B": 1.0, "A": 1.0}
            bg, _n = self.state_pictures(ws.get("BackgroundBrush"), ws.get("HoveredBackgroundBrush"), ws.get("HoveredBackgroundBrush"), None)
            hov = ws.get("HoveredFillBrush")
            hov_fill = hov if isinstance(hov, dict) and str(hov.get("DrawAs")) != "NoDrawType" else ws.get("ActiveFillBrush")
            fill = ""
            if limited:
                fill, _n = self.state_pictures(ws.get("InactiveFillBrush"), hov_fill, ws.get("ActiveFillBrush"), None)
                inset = ws.get("InsetPadding", {}) if isinstance(ws.get("InsetPadding"), dict) else {}
                fill = fill.replace("inset: 0", "left: %s; top: %s; width: calc(%g%% - %s); height: calc(100%% - %s)" % (
                    px(inset.get("Left", 0)), px(inset.get("Top", 0)), 100 * fraction, px(inset.get("Left", 0) + inset.get("Right", 0)),
                    px(inset.get("Top", 0) + inset.get("Bottom", 0))))
            state_attr = " data-st"
            style.update({"display": "grid", "grid-template-columns": "minmax(0, 1fr)", "grid-template-rows": "minmax(0, 1fr)", "position": "relative",
                          "box-sizing": "border-box", "isolation": "isolate"})
            tm = ws.get("TextPadding", {}) if isinstance(ws.get("TextPadding"), dict) else {}
            arrows = ws.get("ArrowsImage", {}) if isinstance(ws.get("ArrowsImage"), dict) else {}
            asz = arrows.get("ImageSize", {}) if isinstance(arrows.get("ImageSize"), dict) else {}
            tstyle = self.text_style({"font": p.get("font", "()"), "justification": p.get("justification", "LEFT")}, "SpinBox")
            tstyle["color"] = color(spin_fg)[0]
            tcell = {"flex": "1 1 0", "min-width": "0", "display": "flex", "align-items": "center", "box-sizing": "border-box",
                     "padding": " ".join(px(tm.get(k, 0)) for k in ("Top", "Right", "Bottom", "Left"))}
            body = bg + fill + ('<div style="grid-area: 1 / 1; position: relative; display: flex; align-items: center; box-sizing: border-box; pointer-events: none; '
                                'padding: 1px 2px"><div style="%s"><div style="%s; flex: 1 1 auto">%s</div></div>'
                                '<div style="flex: 0 0 auto; width: %s; height: %s"></div></div>') % (css(tcell), css(tstyle), esc(text), px(asz.get("X", 0)), px(asz.get("Y", 0)))
        elif cls == "GridPanel":
            # SGridPanel (Slate/Private/Widgets/Layout/SGridPanel.cpp ComputeDesiredCellSizes / OnArrangeChildren): a column is as wide as its widest slot,
            # a row as tall as its tallest, packed from the top left (no fill coefficients: UGridPanel ColumnFill / RowFill are empty in the widgets drawn
            # so far; a widget that sets them is not handled); the slot's alignment and padding place the child inside its cell. Spans are at least 1
            # (UGridSlot::SetRowSpan / SetColumnSpan clamp).
            slots = [(k, k.get("slot", {})) for k in kids if k.get("slot", {}).get("row") is not None]
            if slots:
                span = lambda sl, key: max(1, int(sl.get(key) or 1))
                ncol = max(int(sl.get("column", 0)) + span(sl, "column_span") for _k, sl in slots)
                nrow = max(int(sl.get("row", 0)) + span(sl, "row_span") for _k, sl in slots)
                style.update({"display": "grid", "grid-template-columns": "repeat(%d, auto)" % ncol, "grid-template-rows": "repeat(%d, auto)" % nrow,
                              "justify-content": "start", "align-content": "start"})
                body = "".join(self.cell(asset, k, {"grid-area": "%d / %d / span %d / span %d" % (int(sl.get("row", 0)) + 1, int(sl.get("column", 0)) + 1,
                                                                                                span(sl, "row_span"), span(sl, "column_span"))},
                                         depth + 1, (False, False)) for k, sl in slots)
        else:  # NamedSlot, ListView, throbbers, inputs: nothing static to draw
            intrinsic(want)

        # Pure layout boxes must not catch the pointer, or they block what is under them.
        draws = bool(layers) or bool(state_attr) or cls in ("TextBlock", "Button", "ProgressBar") or any(
            k in style for k in ("background-color", "background-image", "box-shadow"))
        if style.get("background-color") == "transparent" and cls != "Button":
            draws = False
        style["pointer-events"] = "auto" if draws else "none"
        if vis == "HIDDEN":
            style["visibility"] = "hidden"
        if p.get("is_enabled") is False:
            style["opacity"] = "%.3g" % (float(style.get("opacity", 1)) * 0.45)
        if p.get("render_opacity", 1.0) < 1:
            style["opacity"] = "%.3g" % (float(style.get("opacity", 1)) * p["render_opacity"])
        rt = parse(p.get("render_transform", "()"))
        if isinstance(rt, dict):
            t, sc, ang = rt.get("Translation", {}), rt.get("Scale", {}), rt.get("Angle", 0)
            if empty_icon_scale is not None:
                sc = {"X": empty_icon_scale, "Y": empty_icon_scale}
            parts = []
            if t.get("X") or t.get("Y"):
                parts.append("translate(%s, %s)" % (px(t.get("X", 0)), px(t.get("Y", 0))))
            if ang:
                parts.append("rotate(%gdeg)" % ang)
            if sc.get("X", 1) != 1 or sc.get("Y", 1) != 1:
                parts.append("scale(%g, %g)" % (sc.get("X", 1), sc.get("Y", 1)))
            if parts:
                pv = parse(p.get("render_transform_pivot", "(X=0.5,Y=0.5)"))
                style["transform"] = " ".join(parts)
                style["transform-origin"] = "%g%% %g%%" % (100 * pv.get("X", 0.5), 100 * pv.get("Y", 0.5))
        if p.get("clipping") == "CLIP_TO_BOUNDS":
            style["overflow"] = "hidden"
        host = ""
        if self.tip_text is None and vis != "HIDDEN":
            texts = tip_self or tooltip_texts(asset, e["name"], self.inst or {})
            if texts is None and (short, e["name"]) in TIP_ALIAS:
                texts = tooltip_texts(asset, TIP_ALIAS[(short, e["name"])], {})
            if texts:
                n = self.make_tip(texts)
                style["anchor-name"] = "--" + n
                host = ' data-tp="%s"' % n
        merged = dict(style)
        # the parent's placement wins, except that it may not undo a desired-size minimum
        merged.update({k: v for k, v in place.items() if v is not None and not (k in ("min-width", "min-height") and k in style)})
        tag = {"Button": "button", "CheckBox": "label"}.get(cls, "div")
        label = host + nested_attr + (' aria-label="%s"' % html.escape(e["name"], quote=True) if cls == "Button" else "")
        if p.get("is_enabled") is False:
            # a disabled widget (and everything below it) gets no mouse events: FHittestGrid::GetBubblePath cuts the path at the first
            # disabled widget (SlateCore/Private/Input/HittestGrid.cpp:214-224) -> no hover / pressed picture, no click
            label += " data-dis"
            self.dis_rule()
        return '<%s data-w="%s"%s%s style="%s">%s%s</%s>' % (tag, html.escape(e["name"], quote=True), state_attr, label, css(merged), "".join(layers), body, tag)

    TIP_MARK = "/* tooltips */"
    # Where a tooltip appears. FSlateUser::UpdateTooltip (Slate/Private/Framework/Application/SlateUser.cpp:1186-1420) asks the widgets under the
    # cursor (deepest first) for a tooltip and lets them visualize it (OnVisualizeTooltip, line 1273-1282): when one does, no tooltip window
    # (ShowTooltip, summon delay 0.15 s + 0.1 s fade, offset (12, 8), lines 47-57, 534-558, 1246-1262) is made.
    # The game-layer presenter STooltipPresenter (Slate/Private/Widgets/LayerManager/STooltipPresenter.cpp OnArrangeChildren) puts the
    # tooltip at the cursor + 12 px right and down (cursor rect 12 x 12), and ComputePopupFitInRect (SlateCore/Private/Layout/LayoutUtils.cpp)
    # moves it when it does not fit the viewport: below the cursor box if it fits, else above, x = cursor x, then pushed back inside.
    # NOT VERIFIED: that the game's viewport (SGameLayerManager, Engine module, not in engine_src) routes tooltips to that presenter.
    # If it does not, the window path applies: transition-delay .2 s (0.05 s motionless + 0.15 s) + opacity .1 s linear, offset (12, 8).
    # The cursor position is not known to CSS: the host's centre stands in for it.
    TIP_CSS = [
        "[data-tip]{display:none;position:absolute;z-index:100000;pointer-events:none;width:max-content;"
        "left:calc(anchor(center) + 12px);top:calc(anchor(center) + 12px);position-try-fallbacks:--tipA,--tipB,--tipC,--tipD}",
        "@position-try --tipA{left:anchor(center);right:auto;top:calc(anchor(center) + 12px);bottom:auto}",
        "@position-try --tipB{left:auto;right:0;top:calc(anchor(center) + 12px);bottom:auto}",
        "@position-try --tipC{left:anchor(center);right:auto;top:auto;bottom:anchor(center)}",
        "@position-try --tipD{left:auto;right:0;top:auto;bottom:anchor(center)}",
    ]

    def make_tip(self, texts):
        """A generic tooltip: W_GenericTooltip's Border drawn with the three texts, shown while its host is hovered. It lives at the end of the
        artboard (never clipped by an ancestor, always on top) and is placed with CSS anchor positioning against the host."""
        if self.TIP_MARK not in self.rules:
            self.rules.append(self.TIP_MARK)
            self.rules.extend(self.TIP_CSS)
        n = self.new_id("t")
        cp = "/Game/Blueprints/Widgets/W_GenericTooltip"
        saved_cb, self.cb = self.cb, []
        self.tip_text = {"Tooltip_Text": texts[0], "Tooltip_Text2": texts[1], "Tooltip_Text3": texts[2]}
        inner = self.render(cp, load(cp)["by_name"]["Border_0"], {}, fill=(False, False), depth=1, bounded=(False, False))
        self.tip_text, self.cb = None, saved_cb
        self.rules.append('[data-ab]:has([data-tp="%s"]:hover)>[data-tip="%s"]{display:block}[data-tip="%s"]{position-anchor:--%s}' % (n, n, n, n))
        self.tip_boxes.append('<div data-tip="%s">%s</div>' % (n, inner))
        return n

    def hover_rules(self, cp):
        """Stylesheet rules for the hover animations of a widget (see HOVER_ANIMS): while the trigger button is hovered every animated property
        has the value of its last key. Scope: the instance root (data-c) with :has(trigger:hover), so each instance reacts on its own."""
        short = cp.rsplit("/", 1)[-1]
        if short in self.hover_done:
            return
        self.hover_done.add(short)
        d = load(cp)
        imp = lambda decl: ";".join("%s:%s !important" % kv for kv in decl.items())
        for trigger, anim in HOVER_ANIMS[short]:
            scope = '[data-c="%s"]:has([data-w="%s"]:hover)' % (short, trigger)
            patched = {}   # canvas children whose slot changes: name -> new layout_data text
            for tr in anim_tracks(cp, anim):
                tgt = d["by_name"].get(tr["widget"])
                if not tgt:
                    continue
                last = lambda ch: tr["curves"][ch][1][-1] if ch in tr["curves"] and tr["curves"][ch][1] else None
                decl = {}
                if tr["prop"] == "RenderOpacity" and last("FloatCurve") is not None:
                    decl["opacity"] = "%.6g" % last("FloatCurve")
                elif tr["prop"] == "RenderTransform" and not tr["slot"]:
                    sx, sy = last("Scale(0)"), last("Scale(1)")
                    if sx is not None or sy is not None:
                        rt = parse(tgt["props"].get("render_transform", "()"))
                        base = rt.get("Scale", {}) if isinstance(rt, dict) else {}
                        decl["transform"] = transform_css(tgt["props"], (sx if sx is not None else base.get("X", 1), sy if sy is not None else base.get("Y", 1)))
                elif tr["prop"] == "LayoutData.Offsets" and tr["slot"]:
                    ld = parse(tgt["slot"].get("layout_data", "()"))
                    if not isinstance(ld, dict):
                        continue
                    prev = parse(patched[tr["widget"]]) if tr["widget"] in patched else ld
                    offs = dict(prev.get("Offsets", {}))
                    for ch in ("Left", "Top", "Right", "Bottom"):
                        if last(ch + "Curve") is not None:
                            offs[ch] = last(ch + "Curve")
                    a_, an_ = ld.get("Anchors", {}), ld.get("Alignment", {})
                    patched[tr["widget"]] = ("(Offsets=(Left=%.9g,Top=%.9g,Right=%.9g,Bottom=%.9g),Anchors=(Minimum=(X=%.9g,Y=%.9g),Maximum=(X=%.9g,Y=%.9g)),Alignment=(X=%.9g,Y=%.9g))" % (
                        offs.get("Left", 0), offs.get("Top", 0), offs.get("Right", 0), offs.get("Bottom", 0),
                        a_.get("Minimum", {}).get("X", 0), a_.get("Minimum", {}).get("Y", 0), a_.get("Maximum", {}).get("X", 0), a_.get("Maximum", {}).get("Y", 0),
                        an_.get("X", 0), an_.get("Y", 0)))
                if decl:
                    self.rules.append('%s [data-w="%s"]{%s}' % (scope, tr["widget"], imp(decl)))
            # slots: placement of each child, then the size of the canvases that hold them (CanvasPanel desired size = max over children)
            pars = {}
            for name, text in patched.items():
                tgt = d["by_name"][name]
                p0, _m, _f = self.canvas_place(tgt["slot"], parse(tgt["slot"]["layout_data"]))
                p1, _m, _f = self.canvas_place(tgt["slot"], parse(text))
                decl = {k: v for k, v in p1.items() if v is not None and p0.get(k) != v}
                if decl:
                    self.rules.append('%s [data-w="%s"]{%s}' % (scope, name, imp(decl)))
                par = d["by_name"].get(tgt.get("parent"))
                if par and par["class"] == "CanvasPanel":
                    pars[par["name"]] = par
            if pars:
                before = {n: desired(cp, par) for n, par in pars.items()}
                saved = {n: d["by_name"][n]["slot"]["layout_data"] for n in patched}
                for n, text in patched.items():
                    d["by_name"][n]["slot"]["layout_data"] = text
                after = {n: desired(cp, par) for n, par in pars.items()}
                for n, text in saved.items():
                    d["by_name"][n]["slot"]["layout_data"] = text
                for n in pars:
                    if before[n] and after[n] and after[n] != before[n]:
                        pd = {}
                        if abs(after[n][0] - before[n][0]) > 1e-6:
                            pd["min-width"] = px(after[n][0])
                        if abs(after[n][1] - before[n][1]) > 1e-6:
                            pd["min-height"] = px(after[n][1])
                        self.rules.append('%s [data-w="%s"]{%s}' % (scope, n, imp(pd)))

    def pane_rules(self):
        """Panes mode: show the pane of the checked nav tab; hide the hotbar when the backpack tab is not the checked one
        (W_PlayerInventory_Main.ToggleHotbarVis, see main())."""
        if not PANES or len(self.nav_ids) < len(NAV_TABS):
            return
        self.rules.append("[data-pane]{display:none !important}")
        for i, name in enumerate(NAV_TABS):
            self.rules.append('[data-ab]:has(#%s:checked) [data-pane="%d"]{display:flex !important}' % (self.nav_ids[name], i))
        self.rules.append('[data-ab]:has(#%s:not(:checked)) :is([data-w="W_PlayerHUD_Hotbar"],[data-w="HotbarTipIcon"]){visibility:hidden !important}' % self.nav_ids[NAV_TABS[0]])

    def dis_rule(self):
        rule = "[data-dis],[data-dis] *{pointer-events:none !important}"
        if rule not in self.rules:
            self.rules.append(rule)

    def render_scaled(self, *a, **k):
        return self.render(*a, **k)

    STATE_CSS = [
        "[data-st]>[data-s=h],[data-st]>[data-s=p]{display:none}",
        "[data-st]:hover>[data-s=h]{display:block}", "[data-st]:hover>[data-s=n]{display:none}",
        "[data-st]:active>[data-s=p]{display:block}", "[data-st]:active>[data-s=h]{display:none}",
        # (check boxes use data-lb / data-k: see ck_rules)
    ]

    def state_pictures(self, normal, hovered, pressed, mul, k=None):
        """Normal / hovered / pressed brush of a style as three stacked, absolutely placed pictures.
        k = "u" / "c": the pictures of a check box state (shown by ck_rules for the input's state)."""
        if not self.rules or self.rules[0] != self.STATE_CSS[0]:
            self.rules[:0] = self.STATE_CSS
        out, natural = [], None
        for key, brush in (("n", normal), ("h", hovered), ("p", pressed)):
            st, layers, nat = brush_layers(brush, mul, self.assets)
            natural = natural or nat
            st = dict(st)
            st.update({"position": "absolute", "inset": "0", "pointer-events": "none"})
            out.append('<div data-s="%s"%s style="%s">%s</div>' % (key, ' data-k="%s"' % k if k else "", css(st), "".join(layers)))
        return "".join(out), natural

    CK_MARK = "/* check boxes */"

    def ck_rules(self):
        """Stylesheet rules for check boxes: the input is the first child of the check box element (label[data-lb]); its pictures sit in
        later siblings. SCheckBox::OnGetCheckImage (Slate/Private/Widgets/Input/SCheckBox.cpp): state = Unchecked | Checked, then
        pressed ? <state>PressedImage : hovered ? <state>HoveredImage : <state>Image. IsHovered() is true for the widget and everything
        inside it (:hover); IsPressed() from mouse down on it until mouse up (:active)."""
        if self.CK_MARK in self.rules:
            return
        rules = [self.CK_MARK, "[data-k]{display:none}",
                 "[data-lb]>input{position:absolute;opacity:0;width:0;height:0;margin:0;pointer-events:none}"]

        def pic(pre, state, s):
            sel = {"u": ":not(:checked)", "c": ":checked"}[state]
            return "%s>input%s~[data-k=%s][data-s=%s],%s>input%s~*  [data-k=%s][data-s=%s]" % (pre, sel, state, s, pre, sel, state, s)
        for state in ("u", "c"):
            rules.append("%s{display:block}" % pic("[data-lb]", state, "n"))
        for state in ("u", "c"):
            rules.append("%s{display:none}" % pic("[data-lb]:hover", state, "n"))
            rules.append("%s{display:block}" % pic("[data-lb]:hover", state, "h"))
        for state in ("u", "c"):
            rules.append("%s{display:none}" % pic("[data-lb]:active", state, "h"))
            rules.append("%s{display:none}" % pic("[data-lb]:active", state, "n"))
            rules.append("%s{display:block}" % pic("[data-lb]:active", state, "p"))
        self.rules.extend(rules)

    def state_class(self, normal_style, hovered, pressed, mul):
        """Stylesheet class carrying a picture and its hover / pressed variants (plain pictures only)."""
        name = "s%d" % (len(self.rules) + 1)
        self.rules.append(".%s{%s}" % (name, css(normal_style)))
        for state, brush in ((":hover", hovered), (":active", pressed)):
            if brush is None:
                continue
            st, layers, _n = brush_layers(brush, mul, self.assets)
            if st and not layers:
                self.rules.append(".%s%s{%s}" % (name, state, css(st)))
        return name

    def text_style(self, p, cls=None):
        f = parse(p.get("font", "()"))
        f = f if isinstance(f, dict) else {}
        # a .t3d struct lists only the fields that differ from the archetype (TypefaceFontName="Default" is written because the
        #   TextBlock / ComboBoxString / SpinBox default is "Bold"): an absent field has the class default's value
        base = parse(engine_default(cls, "Font") or "()") if cls else {}
        if isinstance(base, dict):
            f = dict(base, **f)
        m = re.search(r"/([^/.']+)\.[^.']+'?$", str(f.get("FontObject", "")))
        font = m.group(1) if m else "Roboto"
        face = str(f.get("TypefaceFontName", "Default"))
        size = float(f.get("Size", 24)) * 96.0 / 72.0
        style = {"white-space": "pre-wrap" if p.get("auto_wrap_text") else "pre", "font-size": px(size)}
        entry = FONT_FILES.get((font, face)) or FONT_FILES.get((font, "Default"))
        if entry:
            file_name, family, weight, slant = entry
            self.fonts_used[(family, weight, slant)] = file_name
            style.update({"font-family": "'%s'" % family, "font-weight": str(weight), "font-style": slant,
                          "line-height": "%.4f" % font_metrics(file_name)})
        else:
            style.update({"font-family": "Roboto, Arial, sans-serif", "font-weight": "700" if "Bold" in face else "400", "line-height": "1.172"})
        c = slate_color(p.get("color_and_opacity"))
        if c is not None:
            style["color"] = color(c)[0]
        just = p.get("justification", "LEFT")
        style["text-align"] = {"LEFT": "left", "CENTER": "center", "RIGHT": "right"}.get(str(just).split(".")[-1], "left")
        sh = parse(p.get("shadow_color_and_opacity", "()"))
        off = parse(p.get("shadow_offset", "()"))
        if isinstance(sh, dict) and sh.get("A", 0) > 0 and isinstance(off, dict):
            style["text-shadow"] = "%s %s 0 %s" % (px(off.get("X", 1)), px(off.get("Y", 1)), color(sh)[0])
        spacing = f.get("LetterSpacing", 0)
        if spacing:
            style["letter-spacing"] = "%.4fem" % (float(spacing) / 1000.0)
        return style

    def canvas_place(self, s, ld):
        """CSS placement of a canvas slot from its parsed LayoutData: (place, moves, fill)."""
        o, a, al = ld.get("Offsets", {}), ld.get("Anchors", {}), ld.get("Alignment", {})
        mn, mx = a.get("Minimum", {}), a.get("Maximum", {})
        L, T, R, B = o.get("Left", 0), o.get("Top", 0), o.get("Right", 0), o.get("Bottom", 0)
        ax, ay = al.get("X", 0), al.get("Y", 0)
        auto = bool(s.get("auto_size"))
        place = {"position": "absolute", "z-index": str(int(s.get("z_order", 0))) if s.get("z_order") else None, "box-sizing": "border-box"}
        moves = []
        fill = [False, False]
        for axis, (lo, hi, start, extent, align, pos_key, end_key, size_key) in enumerate((
                (mn.get("X", 0), mx.get("X", 0), L, R, ax, "left", "right", "width"),
                (mn.get("Y", 0), mx.get("Y", 0), T, B, ay, "top", "bottom", "height"))):
            if lo == hi:  # point anchor: start = position, extent = size
                place[pos_key] = "calc(%g%% + %s)" % (lo * 100, px(start)) if lo else px(start)
                if not auto:
                    place[size_key] = px(extent)
                    fill[axis] = True
                    if align:
                        place[pos_key] = "calc(%g%% + %s)" % (lo * 100, px(start - align * extent)) if lo else px(start - align * extent)
                elif align:
                    moves.append((axis, align))
            else:          # stretched: start / extent are margins from the anchors
                place[pos_key] = "calc(%g%% + %s)" % (lo * 100, px(start)) if lo else px(start)
                place[end_key] = "calc(%g%% + %s)" % ((1 - hi) * 100, px(extent)) if hi != 1 else px(extent)
                fill[axis] = True
        return place, moves, fill

    def interactive(self, asset, e, depth=0):
        """Does this element or anything below it react to the mouse (button, check box, tooltip host, hover animation trigger)?"""
        if depth > 12:
            return False
        short = asset.rsplit("/", 1)[-1]
        if e["class"] in ("Button", "CheckBox", "ComboBoxString", "EditableTextBox"):
            return True
        if e["props"].get("visibility") in ("COLLAPSED", "HIDDEN") and (short, e["name"]) not in RUNTIME_VISIBILITY:
            return False
        if tooltip_texts(asset, e["name"], {}) or (short, e["name"]) in TIP_ALIAS:
            return True
        cp = e["class_path"].rsplit(".", 1)[0]
        if cp in INDEX:
            sub = load(cp)
            return any(self.interactive(cp, sub["by_name"][r], depth + 1) for r in sub["roots"]) or "Self" in TIP_TARGETS.get(cp.rsplit("/", 1)[-1], ())
        return any(self.interactive(asset, k, depth + 1) for k in load(asset)["kids"].get(e["name"], []))

    def passive_over_interactive(self, asset, kids):
        """Canvas children that cover an interactive sibling in CSS but not in the game: drawn, yet SelfHitTestInvisible / HitTestInvisible
        (Slate does not hit-test them: SWidget visibility), stacked above (SConstraintCanvas: z order, then slot order) a child that
        holds a button / check box / tooltip host. They get pointer-events: none. The generator otherwise leaves every drawn element
        selectable on the design canvas, so only these covering elements lose it."""
        order = sorted(range(len(kids)), key=lambda i: (kids[i].get("slot", {}).get("z_order", 0) or 0, i))
        rank = {kids[i]["name"]: n for n, i in enumerate(order)}
        inter = [rank[k["name"]] for k in kids if self.interactive(asset, k)]
        if not inter:
            return set()
        low = min(inter)
        return {k["name"] for k in kids if rank[k["name"]] > low and (k["props"].get("visibility") in ("SELF_HIT_TEST_INVISIBLE", "HIT_TEST_INVISIBLE")
                                                                      or (asset.rsplit("/", 1)[-1], k["name"]) in RUNTIME_PASSIVE)
                and not self.interactive(asset, k)}

    def canvas_child(self, asset, k, depth, passive=False):
        s = k.get("slot", {})
        ld = parse(s.get("layout_data", "()"))
        if not isinstance(ld, dict):
            return self.render(asset, k, {"position": "absolute"}, depth=depth + 1)
        place, moves, fill = self.canvas_place(s, ld)
        a_ = ld.get("Anchors", {})
        o_ = ld.get("Offsets", {})
        if (s.get("auto_size") and k["class"] in ("HorizontalBox", "VerticalBox") and not any(ld.get("Alignment", {}).get(c, 0) for c in "XY")
                and not (o_.get("Left", 0) or o_.get("Top", 0))
                and all(a_.get("Minimum", {}).get(c, 0) == a_.get("Maximum", {}).get(c, 0) == 0 for c in "XY")):
            # SConstraintCanvas::ComputeDesiredSize: an auto-sized box at the origin gives the canvas its own desired size (its content) -> in flow, not
            # absolute, so the canvas takes the size of its content (boxes whose children code adds: W_ButtonPromptHelper_Entry)
            place = {"position": "relative", "z-index": place["z-index"], "box-sizing": "border-box", "width": "max-content"}
            moves = []
        if passive:
            place["pointer-events"] = "none"
        out = self.render(asset, k, place, fill=tuple(fill), depth=depth + 1, bounded=tuple(fill))
        if moves and out:
            tx = next((al_ for ax_, al_ in moves if ax_ == 0), 0)
            ty = next((al_ for ax_, al_ in moves if ax_ == 1), 0)
            out = out.replace('style="', 'style="translate: %g%% %g%%; ' % (-100 * tx, -100 * ty), 1)
        return out

    def grid(self, count, depth, items=None):
        """W_InventoryGrid.RefreshGrid (W_InventoryGrid.txt ubergraph block 2050 on): one W_InventoryItemSlot per entry of CurrentInventory.
        items = the entries (item dict or None = empty slot) of a filled state; without them `count` empty slots."""
        sub = load(SLOT_ASSET)
        root = sub["by_name"][sub["roots"][0]]
        w, h = desired(SLOT_ASSET, root)
        place = {"width": px(w), "height": px(h), "margin": "3px"}
        if items is None:
            one = self.render(SLOT_ASSET, root, place, fill=(True, True), depth=depth + 1)
            html_slots = one * count
        else:
            saved_item, html_slots = self.item, ""
            for it in items:
                self.item = it
                html_slots += self.render(SLOT_ASSET, root, dict(place), fill=(True, True), depth=depth + 1)
            self.item = saved_item
        return '<div style="display: grid; pointer-events: none; grid-template-columns: repeat(%d, max-content); align-content: start">%s</div>' % (GRID_COLUMNS, html_slots)


# patch: text inside a ScaleBox is scaled to the box height
_plain_render = Renderer.render


def _state_variant(self, asset, e):
    """Elements whose look the game's code changes together with the check state of the check box they sit in.
    Returns (check box id, checked at rest, {state: property overrides}) or None."""
    cid, rest = self.cb[-1]
    short = asset.rsplit("/", 1)[-1]
    d = load(asset)
    if short == "W_Inventory_NavBar" and e["class"] == "Image" and ("WS_Primary" in SWITCH_INDEX or NAV_ACTIVE is not None):
        # W_PlayerInventory_Main.UncheckAllTabs (W_PlayerInventory_Main.txt block 538-696 / 1932-2083): Tab.GetChildAt(0) (its Overlay's
        # first child when that is the Overlay) cast to Image -> SetColorAndOpacity(inactive) for every tab, then (active) for the tab of
        # the current InventoryMode. Only that first image is recoloured.
        par, kids = d["by_name"].get(e.get("parent")), d["kids"]
        ok = False
        if par and par["name"] in NAV_TABS:
            ok = kids[par["name"]][0]["name"] == e["name"]
        elif par and par["class"] == "Overlay":
            gp = d["by_name"].get(par.get("parent"))
            ok = bool(gp and gp["name"] in NAV_TABS and kids[gp["name"]][0]["name"] == par["name"] and kids[par["name"]][0]["name"] == e["name"])
        if ok:
            return cid, rest, {True: {"color_and_opacity": NAV_ICON_ACTIVE}, False: {"color_and_opacity": NAV_ICON_INACTIVE}}
    if short == "W_RecipeFilterTab" and e["class"] == "Image" and e["name"] == "Icon" and self.tab:
        # W_RecipeFilterTab.SetNewCheckState (W_RecipeFilterTab.txt block 152): Icon.SetColorAndOpacity(Icon_CheckedColor | Icon_UncheckedColor)
        return cid, rest, {True: {"_checked": True}, False: {"_checked": False}}
    return None


def _decls(style):
    out = {}
    for d in style.split(";"):
        if ":" in d:
            k, v = d.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def _apply_variant(self, out, other, cid, rest):
    """out = element rendered for the check state it has at rest, other = rendered for the opposite state. The declarations that differ
    become a stylesheet rule that applies while the check box is in the opposite state (!important: the resting value is inline)."""
    if not out or not other:
        return out
    m1, m2 = re.search(r'style="([^"]*)"', out), re.search(r'style="([^"]*)"', other)
    if not m1 or not m2 or out[:m1.start()] + out[m1.end():] != other[:m2.start()] + other[m2.end():]:
        missing.add("state variant of an element differs by more than its own style (check box %s)" % cid)
        return out
    d1, d2 = _decls(m1.group(1)), _decls(m2.group(1))
    diff = {k: d2.get(k, "1" if k == "opacity" else None) for k in set(d1) | set(d2) if d1.get(k) != d2.get(k)}
    diff = {k: v for k, v in diff.items() if v is not None}
    if not diff:
        return out
    n = self.new_id("v")
    sel = ":not(:checked)" if rest else ":checked"
    decl = ";".join("%s:%s !important" % kv for kv in sorted(diff.items()))
    self.rules.append('#%s%s~[data-v="%s"],#%s%s~*  [data-v="%s"]{%s}' % (cid, sel, n, cid, sel, n, decl))
    return re.sub(r'( data-w="[^"]*")', r'\1 data-v="%s"' % n, out, count=1)


def _render(self, asset, e, place, fill=(False, False), depth=0, scale_to_height=False, bounded=(True, True)):
    var = _state_variant(self, asset, e) if self.cb else None
    if var:
        cid, rest, variants = var
        self._override = variants[rest]
        out = _plain_render(self, asset, e, place, fill, depth, bounded)
        self._override = variants[not rest]
        other = _plain_render(self, asset, e, place, fill, depth, bounded)
        self._override = None
        out = _apply_variant(self, out, other, cid, rest)
    else:
        out = _plain_render(self, asset, e, place, fill, depth, bounded)
    if scale_to_height and out:
        m = re.search(r"line-height: ([\d.]+)", out)
        if m:
            # SScaleBox::ComputeContentScale (engine_src/Engine/Source/Runtime/Slate/Private/Widgets/Layout/SScaleBox.cpp:184-197):
            #   ScaleToFit  = min(areaW / childW, areaH / childH) -> height limit 100cqh / (lines x line height factor), width limit 100cqw / (widest
            #                 line in em), see text_fit (scale_to_height == "fit");
            #   ScaleToFitY = areaH / childH only -> the height limit alone. (ScaleToFill = max(...), lines 203-206, is still drawn by height only.)
            size = "calc(100cqh / %s)" % m.group(1)
            fit = text_fit(self, out, e) if scale_to_height == "fit" else None
            if fit and fit[2] > 0:   # an empty text has no width: no width limit (the agent copy wrote calc(100cqw / 0.0000), which is not valid CSS)
                out, nlines, wem = fit
                size = "min(calc(100cqh / %s), calc(100cqw / %.4f))" % (round(float(m.group(1)) * nlines, 4), wem)
            out = re.sub(r"font-size: [^;]+;", "font-size: %s;" % size, out, count=1)
    return out


Renderer.render = _render


ROOT_SIZE = [1920, 1080]   # (--size WxH) the root widget is laid out at this size and the artboard has it


def main(argv):
    """build_design.py <widget asset> <out.dc.html> [assets.json] [--local DIR] [--switch NAME=N ...] [--panes NAME] [--mode NAME]
    [--state FILE] [--size WxH] [--place L,T,W,H]"""
    global STATE
    args, local_dir, mode, state_file = [], None, None, None
    i = 0
    while i < len(argv):
        if argv[i] == "--local":
            local_dir = argv[i + 1]
            i += 2
        elif argv[i] == "--switch":
            name, value = argv[i + 1].split("=")
            if name == "WS_Primary" and int(value) in (1, 2, 3, 4):
                # W_PlayerInventory_Main.ToggleHotbarVis(InventoryMode) (listing line 3488): modes Default / ContainerView / RepairBenchView /
                # ArmorStand / Transmog / Butchering / UpgradeView -> hotbar and HotbarTipIcon Visible(0); ChemistryBenchView / Journal /
                # HealthPanel / SkillPanel / Crafting / Custom / Trading -> Hidden(2). Enum order: tools/usmap_enum.py EInventoryMode.
                RUNTIME_VISIBILITY[("W_PlayerInventory_Main", "W_PlayerHUD_Hotbar")] = "HIDDEN"
                RUNTIME_VISIBILITY[("W_PlayerInventory_Main", "HotbarTipIcon")] = "HIDDEN"
            SWITCH_INDEX[name] = int(value)
            i += 2
        elif argv[i] == "--size":   # artboard / root size, e.g. 860x600 for the in-world computer screen (WidgetComponent DrawSize)
            ROOT_SIZE[:] = [int(v) for v in argv[i + 1].lower().split("x")]
            i += 2
        elif argv[i] == "--place":   # L,T,W,H of the root widget in the 1920x1080 artboard (its slot in the widget that contains it)
            PLACE[:] = [float(v) for v in argv[i + 1].split(",")]
            i += 2
        elif argv[i] == "--mode":   # the screen state of one mode of the widget, derived from its code (SCREEN_MODES, rule files)
            mode = argv[i + 1]
            i += 2
        elif argv[i] == "--state":   # a sample save-game state (JSON); STATE_HOOKS (rule files) turn it into rules
            state_file = argv[i + 1]
            i += 2
        elif argv[i] == "--panes":   # draw every tab panel of the switcher NAME; the nav bar's radio buttons choose (needs --switch for the first tab)
            PANES.add(argv[i + 1])
            i += 2
        else:
            args.append(argv[i])
            i += 1
    if state_file:   # after every option is read: the hooks look at SWITCH_INDEX (journal page), whatever the order on the command line
        STATE = json.load(open(state_file, encoding="utf-8"))
        for hook in STATE_HOOKS:
            hook(STATE)
    if "WS_Primary" in PANES:
        SWITCH_INDEX.setdefault("WS_Primary", 0)
        # the hotbar is visible in the backpack pane and hidden by a rule (pane_rules) when another tab is checked
        RUNTIME_VISIBILITY.pop(("W_PlayerInventory_Main", "W_PlayerHUD_Hotbar"), None)
        RUNTIME_VISIBILITY.pop(("W_PlayerInventory_Main", "HotbarTipIcon"), None)
    asset, out = args[0], args[1]
    if mode:
        if asset not in SCREEN_MODES:
            sys.exit("no modes are known for %s (SCREEN_MODES)" % asset)
        print("mode %s: %s" % (mode, SCREEN_MODES[asset](mode)))
    mapping = json.load(open(args[2], encoding="utf-8")) if len(args) > 2 and os.path.exists(args[2]) else {}
    assets = Assets(mapping, local_dir)
    r = Renderer(assets)
    r.inst = {}   # the root widget is an instance with no overrides: INSTANCE_RULES of its own class apply with the class defaults
    import hashlib
    r.pfx = "x" + hashlib.md5(("|".join([asset, os.path.basename(out), repr(sorted(SWITCH_INDEX.items())), repr(sorted(PANES))] + ([mode] if mode else []))).encode()).hexdigest()[:5] + "-"
    d = load(asset)
    root = d["by_name"][d["roots"][0]]
    if PLACE:
        # the root sits in a canvas slot of its parent widget: absolute position, size dictated by the slot (UMG CanvasPanelSlot, Offsets L,T,W,H)
        rect = {"position": "absolute", "left": px(PLACE[0]), "top": px(PLACE[1]), "width": px(PLACE[2]), "height": px(PLACE[3])}
    else:
        rect = {"width": "%dpx" % ROOT_SIZE[0], "height": "%dpx" % ROOT_SIZE[1]}
    body = r.render(asset, root, rect, fill=(True, True))
    for extra_asset, extra_rect in EXTRA_ROOTS:
        dd = load(extra_asset)
        body += r.render(extra_asset, dd["by_name"][dd["roots"][0]], extra_rect, fill=(True, True))
    body += "".join(r.tip_boxes)   # tooltips sit at the end of the artboard (see Renderer.make_tip)
    r.pane_rules()
    faces = []
    if DISPLAY_GAMMA != 2.2:
        # Slate draws every element as LinearToSrgb(linear colour ^ (2.2 / DisplayGamma)) (SlateRHIRenderingPolicy.cpp 727-728, SlateMaterialShader.cpp 123,
        # SlateElementPixelShader.usf GammaCorrect, GammaCorrectionCommon.ush ApplyGammaCorrection), before it is blended with what lies below (alpha unchanged).
        # Here: an SVG gamma filter on every element without child elements (the ones that paint), so blending happens after it as in Slate;
        # not on background blurs (a filter would make the element its own backdrop root).
        body = ('<svg width="0" height="0" style="position: absolute"><filter id="display-gamma" color-interpolation-filters="linearRGB"><feComponentTransfer>%s'
                '</feComponentTransfer></filter></svg><div class="display-gamma" style="position: absolute; inset: 0">%s</div>'
                % ("".join('<feFunc%s type="gamma" exponent="%g"></feFunc%s>' % (c, 2.2 / DISPLAY_GAMMA, c) for c in "RGB"), body))
        faces.append(".display-gamma :not(:has(*)):not([style*='backdrop-filter']){filter:url(#display-gamma)}")
    for (family, weight, slant), file_name in sorted(r.fonts_used.items()):
        url = assets.url(os.path.join(FONTS, file_name), "font")
        if url:
            faces.append("@font-face{font-family:'%s';font-weight:%d;font-style:%s;src:url(%s) format('truetype')}" % (family, weight, slant, url))
    # Uploaded files may only be referenced from the stylesheet, so declarations
    # that use url(...) move out of inline styles into shared classes.
    classes = {}

    def lift(m):
        decls = [d.strip() for d in m.group(1).split(";") if d.strip()]
        with_url = [d for d in decls if "url(" in d]
        if not with_url:
            return m.group(0)
        key = "; ".join(with_url)
        name = classes.setdefault(key, "u%d" % (len(classes) + 1))
        return 'class="%s" style="%s"' % (name, "; ".join(d for d in decls if "url(" not in d))

    body = re.sub(r'style="([^"]*)"', lift, body)
    faces += [".%s{%s}" % (name, key) for key, name in classes.items()]
    faces += r.rules
    title = asset.rsplit("/", 1)[-1]
    head = "".join('<script src="%s"></script>\n' % u for u in live_bundles.values() if u)
    # MATERIAL_LIVE canvases: each ref hands its <canvas> to the view its bundle registered (window.AbfLive3D[key] -> dispose)
    vals, logic = "{}", ""
    if live_canvases:
        vals = "{ live3d: this.live3d || (this.live3d = { %s }) }" % ", ".join("c%d: this.live3dRef()" % i for i in range(len(live_canvases)))
        logic = """
live3dRef() {
let dispose = null, wait = 0;
return (el) => {
clearInterval(wait);
if (dispose) dispose();
dispose = null;
if (!el) return;
const start = () => {
const mount = window.AbfLive3D && window.AbfLive3D[el.getAttribute('data-live3d')];
if (mount) { clearInterval(wait); dispose = mount(el); }
return !!mount;
};
if (!start()) wait = setInterval(start, 100);
};
}"""
    page = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>%s</title>
<script src="./support.js"></script>
%s</head>
<body>
<x-dc>
<helmet>
<style>
body{margin:0}
%s
</style>
</helmet>
<div data-ab style="position: relative; width: %dpx; height: %dpx; overflow: hidden; background: #16383d; color: #ffffff">
%s
</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{"$preview":{"width":%d,"height":%d}}'>
class Component extends DCLogic {
renderVals() {
return %s;
}%s
}
</script>
</body>
</html>
""" % (title, head, "\n".join(faces), ROOT_SIZE[0], ROOT_SIZE[1], body, ROOT_SIZE[0], ROOT_SIZE[1], vals, logic)
    open(out, "w", encoding="utf-8", newline="").write(assets.canvas(page))
    if local_dir:   # also write the page a browser can open directly
        style_text = "\n".join(faces)
        mount = "" if not live_canvases else ("<script>for (const c of document.querySelectorAll('canvas[data-live3d]')) "
                                              "window.AbfLive3D[c.getAttribute('data-live3d')](c);</script>")
        open(os.path.join(local_dir, "index.html"), "w", encoding="utf-8", newline="").write(
            '<!doctype html><html><head><meta charset="utf-8">%s<style>body{margin:0} %s</style></head><body>'
            '<div data-ab style="position: relative; width: %dpx; height: %dpx; overflow: hidden; background: #16383d; color: #ffffff">%s</div>%s</body></html>'
            % (head, style_text, ROOT_SIZE[0], ROOT_SIZE[1], body, mount))
    pending = {k: v for k, v in needed.items() if Assets.key(k) not in assets.map}
    json.dump({"needed": needed, "pending": pending, "not_drawable": sorted(missing), "assumptions": sorted(assumptions)},
              open(out + ".needed.json", "w", encoding="utf-8"), indent=1)
    print("%s: %d bytes, %d assets needed, %d still to upload, %d resources not drawable" % (os.path.basename(out), len(page), len(needed), len(pending), len(missing)))


def load_rule_files():
    """Screen-specific rules live in tools/rules/<name>.py, one file per screen family, so people working in parallel do not edit
    the same file. Each file runs inside this module's namespace: it adds entries to RUNTIME_VISIBILITY, RUNTIME_TEXT, RUNTIME_PROPS,
    RUNTIME_CHILDREN, RUNTIME_INST, INSTANCE_RULES, GRID_SLOTS, FONT_FILES ... and may define helper functions. Engine-wide rules
    (how Slate lays out or paints something) stay in this file."""
    import glob
    import traceback
    for path in sorted(glob.glob(os.path.join(ROOT, "tools", "rules", "*.py"))):
        try:
            exec(compile(open(path, encoding="utf8").read(), path, "exec"), globals())
        except Exception as error:   # a broken rule file of someone else must not stop this build: the page is still written, see rule_file_report()
            RULE_FILE_ERRORS.append((os.path.basename(path), "%s: %s" % (type(error).__name__, error), traceback.format_exc()))
            print("rule file %s skipped: %r" % (os.path.basename(path), error), file=sys.stderr)


RULE_FILE_ERRORS = []   # (file name, error, traceback) of every rule file that could not be loaded


def rule_file_report():
    """A rule file that fails to load is skipped, so every screen it describes silently falls back to its definition state. That must not go
    unnoticed: the page is still written (other people's boards keep building), but the failure is printed as a banner after the build and the
    process ends with exit code 3. Set the environment variable ABF_ALLOW_BROKEN_RULES=1 to get exit code 0 (the banner stays)."""
    if not RULE_FILE_ERRORS:
        return 0
    allowed = os.environ.get("ABF_ALLOW_BROKEN_RULES", "") not in ("", "0")
    bar = "!" * 100
    lines = [bar, "RULE FILE NOT LOADED (%d): the rules of these files were NOT applied to this build" % len(RULE_FILE_ERRORS)]
    for name, error, trace in RULE_FILE_ERRORS:
        lines.append("  tools/rules/%s  ->  %s" % (name, error))
        lines.extend("      " + t for t in trace.rstrip().splitlines()[-4:])
    lines.append("exit code 0 because ABF_ALLOW_BROKEN_RULES is set" if allowed else
                 "exit code 3 (the page was written; set ABF_ALLOW_BROKEN_RULES=1 to build with exit code 0 while the file is being fixed)")
    lines.append(bar)
    for stream in (sys.stderr, sys.stdout):
        print("\n".join(lines), file=stream)
        stream.flush()
    return 0 if allowed else 3


load_rule_files()

if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    finally:
        _code = rule_file_report()   # also after a failed build: the broken rule file may be the reason
    if _code:
        sys.exit(_code)
