# Rules of the agent `terminals` (in-world computer screens and the stand-alone screens listed in the brief). Runs inside
# tools/build_design.py's namespace (see load_rule_files()); every key is (widget short name, element name) of widgets that only these
# screens use, so no other screen changes.
#
# A screen can be drawn in more than one state; the state is chosen with the environment variable TERMINALS_STATE (comma separated names). Without the variable
# every widget is in the state its own Construct / PreConstruct produces with class defaults.
#
# Generator hooks used: INHERIT_TREE and SLOT_RULES (same as the `menu` agent's), UNIFORM_STATIC
# (grids whose definition children are drawn), ListView / TreeView rows built by code, `--size WxH`, and the engine fixes listed in the diff
# (content-less Button size, Overlay stacking, EditableTextBox hint justification). The sandbox page also needs the `settings` agent's rule file (tools/rules/settings.py).
import os as _os
import re as _re

_T_STATE = set(filter(None, _os.environ.get("TERMINALS_STATE", "").split(",")))
globals().setdefault("INHERIT_TREE", {})
globals().setdefault("SLOT_RULES", {})

_OSD = "/Game/Blueprints/Widgets/OperatingSystem/"
_OSTEX = "/Game/Textures/GUI/OperatingSystem/"
_T_IM = "/Game/Blueprints/Widgets/ItemManager/"


def _t_tex(path):
    return "%s.%s" % (path, path.rsplit("/", 1)[-1])


def _t_slate(rgba):
    return "(SpecifiedColor=(R=%g,G=%g,B=%g,A=%g),ColorUseRule=UseColor_Specified)" % rgba


# ---------------------------------------------------------------- in-world computer (ComputerTerminal_* actors)
# The screen is a WidgetComponent of the terminal actor: DrawSize (860, 600), WidgetClass W_OperatingSystem_Main
# (ui_logic/_data/ComputerTerminal_Standard_OSWidget.obj.t3d, exported from the Mod Editor: component template OperatingSystemWidget_GEN_VARIABLE);
# the database terminal sets W_OperatingSystem_Database (ComputerTerminal_Database_OSWidget.obj.t3d), same DrawSize (inherited archetype).
# -> boards are made with `--size 860x600`.
#
# W_OperatingSystem_Database has an empty widget tree: it is a child blueprint of W_OperatingSystem_Main (its GetEmails calls
# W_OperatingSystem_Main_C->GetEmails, W_OperatingSystem_Database.txt block 5; its class defaults list the same variables as Main and
# only change DefaultApp / Apps, W_OperatingSystem_Database.defaults.t3d lines 35-36).
INHERIT_TREE[_OSD + "W_OperatingSystem_Database"] = _OSD + "W_OperatingSystem_Main"
_OS_ROOTS = ("W_OperatingSystem_Main", "W_OperatingSystem_Database")

# Theme of the terminal: ComputerTerminal_Standard / _Database class default Terminal_OS_Theme (ui_logic/_data/ComputerTerminal_*.defaults.t3d)
# = GATE_OS. InitWidget (ComputerTerminal_Standard.txt, function InitWidget): OperatingSystemWidget_Ref.OS_Visual_Theme = Terminal_OS_Theme,
# then SetTheme(), TerminalParent = the terminal. Placed terminals can override the theme per instance (level data, not in the files).
_OS_THEME_NAMES = ["GATE_OS", "Order_OS", "Signal_OS", "NONE_DONOTDELETE"]    # enum EOSThemes (tools/usmap_enum.py EOSThemes), byte 0..3
_OS_THEME = 0
for _n in _OS_THEME_NAMES:
    if "os_theme_" + _n.split("_")[0].lower() in _T_STATE:
        _OS_THEME = _OS_THEME_NAMES.index(_n)


def _os_theme_rules(root):
    """W_OperatingSystem_Main.SetTheme (ui_logic/cfg/Blueprints/Widgets/OperatingSystem/W_OperatingSystem_Main.txt, function SetTheme): every
    `switch(OS_Visual_Theme; case 0 .. 3)` below picks the value of the theme in use. Colours are the class defaults OS_Visual_*_Color maps."""
    t = _OS_THEME
    suffix = ["", "_stone", "_signal", None][t]
    d = load(_OSD + "W_OperatingSystem_Main")["by_name"]

    def brush(element, path):
        return swap_resource(d[element]["props"]["brush"], path)
    P = {}
    if suffix is not None:
        P["DesktopTaskbarBG"] = {"brush": brush("DesktopTaskbarBG", _t_tex(_OSTEX + "os_taskbar" + suffix))}        # block 15
        P["MouseCursor"] = {"brush": brush("MouseCursor", _t_tex(_OSTEX + "os_cursor" + suffix))}
        P["EmailWindowBG"] = {"brush": brush("EmailWindowBG", _t_tex(_OSTEX + "os_email_bg" + suffix))}
        P["AttachmentBG"] = {"brush": brush("AttachmentBG", _t_tex(_OSTEX + "os_generic_window_bg" + suffix))}
        P["Email_BG_Image"] = {"brush": brush("Email_BG_Image", ["/Game/Textures/Decals/T_Signage_Gate_02.T_Signage_Gate_02",
                                                                 "/Game/Textures/Decals/T_StoneDecal.T_StoneDecal",
                                                                 "/Game/Models/Environment/VOTV/Textures/T_votv_Logo_Stolas_02.T_votv_Logo_Stolas_02"][t])}
    # EmailWindowTitleText.SetText(case 0 "GATE E-Mail Client v0.93" | 1 "Supremus Ordo Petrae" | 2 LOCTABLE StringTable_MenuText os_email | 3 empty)
    title = ["GATE E-Mail Client v0.93", "Supremus Ordo Petrae", loctable('LOCTABLE("/Game/StringTables/StringTable_MenuText.StringTable_MenuText", "os_email")'), ""][t]
    main_color = _os_color_map("OS_Visual_MainText_Color")
    xbtn = _os_color_map("OS_Visual_XButton_Color")
    names = _OS_THEME_NAMES[t]
    P["EmailWindowTitleText"] = {"text": title, "color_and_opacity": _t_slate(main_color[names])}     # SetText + SetColorAndOpacity(MainText colour)
    P["EmailParagraph"] = {"color_and_opacity": _t_slate(main_color[names])}
    P["Button_ExitImage"] = {"background_color": "(R=%g,G=%g,B=%g,A=%g)" % xbtn[names]}               # SetBackgroundColor(XButton colour)
    P["Button_ExitEmails"] = {"background_color": "(R=%g,G=%g,B=%g,A=%g)" % xbtn[names]}
    # AttachmentBar_BG.SetVisibility: case 0 -> 4 (SelfHitTestInvisible), 1 / 2 / 3 -> 2 (Hidden)
    P["AttachmentBar_BG"] = {"visibility": "SELF_HIT_TEST_INVISIBLE" if t == 0 else "HIDDEN"}
    # Button_Logout style: Normal.TintColor = case 0 (0.976, 0.161458, 0.161458) | 1 (0.979167, 0.947995, 0.234592) | 2 (0.567708, 0, 0)
    ws = dict(parse(d["Button_Logout"]["props"]["widget_style"]))
    nrm = dict(ws["Normal"])
    nrm["TintColor"] = {"SpecifiedColor": dict(zip("RGBA", [(0.976, 0.161458, 0.161458, 1), (0.979167, 0.947995, 0.234592, 1), (0.567708, 0, 0, 1)][min(t, 2)])),
                        "ColorUseRule": "UseColor_Specified"}
    ws["Normal"] = nrm
    P["Button_Logout"] = {"widget_style": ws}
    return P


def _os_color_map(prop):
    """OS_Visual_*_Color of the widget class defaults: ((Order_OS, (R=..,G=..,B=..,A=..)),(GATE_OS, ...),(Signal_OS, ...)) -> {theme: (r, g, b, a)}"""
    text = default_value(_OSD + "W_OperatingSystem_Main", prop)
    return {m.group(1): tuple(float(m.group(i)) for i in range(2, 6))
            for m in _re.finditer(r"\((\w+), \(R=([-\d.]+),G=([-\d.]+),B=([-\d.]+),A=([-\d.]+)\)\)", text)}


for _root in _OS_ROOTS:
    for _el, _p in _os_theme_rules(_root).items():
        RUNTIME_PROPS[(_root, _el)] = _p
    # StartMenuWindow is Visible in the definition (W_OperatingSystem_Main.class.t3d line 658) and nothing ever hides it:
    # ToggleStartMenu is defined but never called (grep over ui_logic/cfg), the Start button's click handler (ubergraph block 4526) is empty.
    # Button_Email / EmailFolder_NameText (Collapsed in the definition) are the old fixed shortcut; the icons come from the Apps map.


# Desktop icons: UpdateAppIcons (W_OperatingSystem_Main.txt, function UpdateAppIcons) runs from Begin_TerminalInteract (ubergraph block
# 3219, behind a DoOnce): DesktopIconGrid.ClearChildren, then for every key of the Apps map (in map order) one W_OsAppIconButton with
# DisplayName = the entry's DisplayName, IconTexture = switch(OS_Visual_Theme: 0 DefaultIcon | 1 OrderIcon | 2 os_folder_paper_signal | 3 os_folder),
# ButtonID = the key, added with AddDesktopIcon: UniformGridSlot Column = count % 4, Row = count / 4 (function AddDesktopIcon).
# Apps = class default of the widget (W_OperatingSystem_Main.defaults.t3d / W_OperatingSystem_Database.defaults.t3d).
def os_apps(asset):
    """Apps map of the widget class defaults -> [(key, {display, default_icon, order_icon, app_class, wrapper})] in map order."""
    text = default_value(asset, "Apps") or ""
    out, depth, start = [], 0, None
    body = text[1:-1] if text.startswith("(") else text
    for i, ch in enumerate(body):             # split the top-level entries ("key", (fields...))
        if ch == "(":
            if depth == 0:
                start = i
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                out.append(body[start:i + 1])
    apps = []
    for entry in out:
        key = _re.match(r'\("([^"]+)"', entry).group(1)
        f = lambda pat: (_re.search(pat, entry) or [None, None])[1]
        apps.append((key, {"display": loctable(f(r'DisplayName_\d+_[0-9A-F]+=(LOCTABLE\("[^"]+", "[^"]+"\))')),
                           "default_icon": f(r'DefaultIcon_\d+_[0-9A-F]+="([^"]+)"'), "order_icon": f(r'OrderIcon_\d+_[0-9A-F]+="([^"]+)"'),
                           "app_class": f(r'AppClass_\d+_[0-9A-F]+="([^"]+)"'),
                           # UseWindowWrapper is only listed when it differs from the struct default; the `email` entry lists False, the
                           # `database` entry lists nothing -> the struct default is True
                           "wrapper": f(r"UseWindowWrapper_\d+_[0-9A-F]+=(\w+)") != "False"}))
    return apps


def _os_icon_texture(app):
    return [app["default_icon"], app["order_icon"], _OSTEX + "os_folder_paper_signal.os_folder_paper_signal", _OSTEX + "os_folder.os_folder"][_OS_THEME]


def _os_desktop_icons(root):
    def fn(r):
        out = []
        for n, (key, app) in enumerate(os_apps(_OSD + root)):
            out.append(created_widget(_OSD + "W_OsAppIconButton", "AppIcon_%s" % key,
                                      inst={"DisplayName": app["display"], "IconTexture": _os_icon_texture(app), "ButtonID": key},
                                      slot={"row": n // 4, "column": n % 4, "horizontal_alignment": "H_ALIGN_FILL", "vertical_alignment": "V_ALIGN_FILL"}))
        return out
    return fn


def _rule_os_icon_button(r, inst, e, p):
    # W_OsAppIconButton.Construct -> Init(DisplayName, IconTexture) (W_OsAppIconButton.txt): EmailFolder_NameText.SetText(DisplayName),
    # Image_44.SetBrushFromSoftTexture(IconTexture, bMatchSize=False) (the brush keeps its size from the definition)
    if e["name"] == "EmailFolder_NameText" and inst.get("DisplayName") is not None:
        p = dict(p, text=inst["DisplayName"])
    elif e["name"] == "Image_44" and inst.get("IconTexture"):
        p = dict(p, brush=swap_resource(p["brush"], inst["IconTexture"]))
    return p


INSTANCE_RULES["W_OsAppIconButton"] = _rule_os_icon_button
for _root in _OS_ROOTS:
    RUNTIME_CHILDREN[(_root, "DesktopIconGrid")] = _os_desktop_icons(_root)


# ---------------------------------------------------------------- what the player has open on the desktop
# Begin_TerminalInteract (called when the player starts using the terminal) -> ubergraph block 3219: UpdateAppIcons(); then, when DefaultApp is not
# None (NotEqual_NameName, block 3244): DefaultApp == "email" -> ToggleEmail(True) (block 3352), else OpenApp(DefaultApp) (block 3368).
# OpenApp (blocks 6757 / 6836): Map_Find(Apps, id); IsValidSoftClassReference(AppClass) false -> ToggleEmail(True) (block 6962, the `email` entry has no
# class); valid -> LoadAssetClass -> OnLoaded (block 681 -> 775): Create(W_...) ; UseWindowWrapper false -> the widget itself is added to
# CanvasPanel_0 with SetPosition(20, 20) + SetSize(800, 500) (block 925); true -> block 920 / 247: Create(W_OsAppWrapper), Theme = OS_Visual_Theme,
# AppContent = the created widget, DisplayName = the entry's DisplayName, AddChildToCanvas(wrapper), SetPosition(20, 20), SetSize(800, 500).
# Clicking an icon (ClickAppIcon -> OpenApp(ButtonID)) does the same: state `email_open` = the player clicked the E-MAILS icon.
def _os_open_apps(root):
    asset = _OSD + root
    apps = dict(os_apps(asset))
    default = (default_value(asset, "DefaultApp") or '""').strip('"')
    opened = [default] if default else []
    if "email_open" in _T_STATE:
        opened.append("email")
    return [(k, apps[k]) for k in opened if k in apps]


def _os_asset_of_class(path):
    return path.split(".")[0] if path else None


def _os_window_children(root):
    def fn(r):
        out = []
        for key, app in _os_open_apps(root):
            if not app["app_class"]:
                continue                     # OpenApp -> ToggleEmail(True): the e-mail window is part of the definition (RUNTIME_VISIBILITY below)
            content = _os_asset_of_class(app["app_class"])
            slot = {"layout_data": "(Offsets=(Left=20,Top=20,Right=800,Bottom=500),Anchors=(Minimum=(X=0,Y=0),Maximum=(X=0,Y=0)),Alignment=(X=0,Y=0))",
                    "auto_size": False, "z_order": 0}
            if app["wrapper"]:
                out.append(created_widget(_OSD + "W_OsAppWrapper", "AppWindow_%s" % key,
                                          inst={"Theme": _OS_THEME, "AppContent": content, "DisplayName": app["display"]}, slot=slot))
            else:
                out.append(created_widget(content, "AppContent_%s" % key, slot=slot))
        return out
    return fn


for _root in _OS_ROOTS:
    RUNTIME_CHILDREN[(_root, "CanvasPanel_0")] = _os_window_children(_root)
    if any(k == "email" and a["app_class"] is None for k, a in _os_open_apps(_root)):
        RUNTIME_VISIBILITY[(_root, "EmailWindow")] = "VISIBLE"     # ToggleEmail(True): EmailWindow.SetVisibility(Visible(0)) (ubergraph block 3420)


# W_OsAppWrapper: Construct (ExecuteUbergraph block 418): SoftTexture not valid -> Image_Icon.SetVisibility(Collapsed(1)) (block 595); DisplayNameText.SetText(DisplayName);
# AppContent valid -> ContentSlot.AddChild(AppContent) (block 267). PreConstruct (block 10): WindowBG.SetBrushFromTexture(switch(Theme): 0 os_generic_window_bg |
# 1 os_generic_window_bg_stone | 2, 3 None) when it is not design time.
def _rule_os_wrapper(r, inst, e, p):
    if e["name"] == "DisplayNameText" and inst.get("DisplayName") is not None:
        p = dict(p, text=inst["DisplayName"])
    elif e["name"] == "Image_Icon":
        p = dict(p, visibility="COLLAPSED")
    elif e["name"] == "WindowBG" and "Theme" in inst:
        suffix = ["", "_stone"][inst["Theme"]] if inst["Theme"] in (0, 1) else None
        if suffix is not None:
            p = dict(p, brush=swap_resource(p["brush"], _t_tex(_OSTEX + "os_generic_window_bg" + suffix)))
    return p


def _os_wrapper_content(r):
    return [created_widget(r.inst["AppContent"], "AppContent")] if r.inst and r.inst.get("AppContent") else []


INSTANCE_RULES["W_OsAppWrapper"] = _rule_os_wrapper
RUNTIME_CHILDREN[("W_OsAppWrapper", "ContentSlot")] = _os_wrapper_content


# ---------------------------------------------------------------- W_ItemManager (the `database` app of the database terminal)
# State: the player uses a ComputerTerminal_Database and no container inventory is in range (Refresh -> AbioticFunctionLibrary Inventories(CurrentTerminal,
# 2000, ...) finds none; nearby containers are world state, not in the files).
#  - Construct (W_ItemManager.txt ubergraph block 1768): Refresh(), 5 s Refresh timer, UpdateFilters().
#  - UpdateFilters (function UpdateFilters): for every key of FilterData (class default, 8 tags) one BP_ItemFilterListEntry (DisplayName = the map's text,
#    Tags = the tag), SortListEntries(entries, 0 = SortMethod Name, ReverseSort False) (native, body not readable: taken as ascending by DisplayName),
#    ListView_Filter.BP_SetListItems. The list's EntryWidgetClass is W_ItemListCheckbox (class.t3d line 416); its OnListItemObjectSet (ubergraph block 25-325):
#    DisplayName.SetText(entry.DisplayName), CheckBox_25.SetCheckedState(entry.CheckedState).
#  - Refresh with no inventory: Sort() (block 960) -> TreeView.BP_SetListItems([]) then CheckForErrors (function CheckForErrors): InventoryData empty ->
#    ShowErrorMessage(StringTable_Notices "itemmangager_error_noitems") = a BP_ItemManagerListEntry (Error = True, DisplayName = text) added to
#    TreeView_InventoryItems. The tree's EntryWidgetClass is W_ItemListEntry (class.t3d line 239); its OnListItemObjectSet with no Inventory: Button_0.SetStyle(DefaultStyle),
#    DisplayName.SetText(entry.DisplayName), Amount Collapsed, SizeBox_Buttons Collapsed, Image_109 / Image_255 Hidden, then DisplayName.SetColorAndOpacity(
#    SelectColor(red (1,0,0,1), black (0,0,0,1), Error)) -> red.
#  The tree's scroll bar (AlwaysShowScrollbar=True, ScrollBarStyle thumb images only) is not drawn: SScrollBar paint rules are not in engine_src.
def _im_filters(r):
    text = default_value(_T_IM + "W_ItemManager", "FilterData") or ""
    entries = [loctable(m.group(1)) for m in _re.finditer(r'\(\(TagName="[^"]+"\), (LOCTABLE\("[^"]+", "[^"]+"\))\)', text)]
    assumptions.add("SortListEntries (native, body not readable): taken as ascending by DisplayName for SortMethod Name")
    return [created_widget(_T_IM + "W_ItemListCheckbox", "Filter_%d" % n, inst={"DisplayName": name})
            for n, name in enumerate(sorted(x for x in entries if x))]


def _im_tree(r):
    text = loctable('LOCTABLE("/Game/StringTables/StringTable_Notices.StringTable_Notices", "itemmangager_error_noitems")')
    return [created_widget(_T_IM + "W_ItemListEntry", "ErrorMessage", inst={"DisplayName": text, "Error": "True"})]


def _rule_im_checkbox(r, inst, e, p):
    if e["name"] == "DisplayName" and inst.get("DisplayName") is not None:
        p = dict(p, text=inst["DisplayName"])
    return p


def _rule_im_entry(r, inst, e, p):
    if inst.get("Error") == "True" or inst.get("DisplayName") is not None:
        if e["name"] == "DisplayName":
            p = dict(p, text=inst["DisplayName"])
            if inst.get("Error") == "True":
                p["color_and_opacity"] = _t_slate((1.0, 0.0, 0.0, 1.0))
        elif e["name"] in ("Amount", "SizeBox_Buttons"):
            p = dict(p, visibility="COLLAPSED")
        elif e["name"] in ("Image_109", "Image_255"):
            p = dict(p, visibility="HIDDEN")
    return p


INSTANCE_RULES["W_ItemListCheckbox"] = _rule_im_checkbox
INSTANCE_RULES["W_ItemListEntry"] = _rule_im_entry
RUNTIME_CHILDREN[("W_ItemManager", "ListView_Filter")] = _im_filters
RUNTIME_CHILDREN[("W_ItemManager", "TreeView_InventoryItems")] = _im_tree


# ---------------------------------------------------------------- W_EditableSignBox (sign editing, opened by Deployed_Sign)
# State: dialog shown for a sign with no text (StartingString = class default "", an ExposeOnSpawn variable the sign sets: sign text is save-game state).
# Construct (ui_logic/cfg/Blueprints/Widgets/TextChat/W_EditableSignBox.txt, ubergraph block 1710 -> 861): loops over ParseIntoArray(StartingString, "}|!|{")
# (no entries) and then, in a loop that runs on every tick while the widget is visible (blocks 98 / 132): when TextBox_Line1 has no keyboard focus ->
# SetKeyboardFocus on it (block 288). So Line1 is drawn with its Focused background (SEditableTextBox::GetBorderImage, SEditableTextBox.cpp:252).
# The hint text "ENTER TEXT..." stays (painted whenever the text is empty, SlateEditableTextLayout.cpp:3556).
def _focused_box(asset, element):
    ws = dict(parse(load(asset)["by_name"][element]["props"]["widget_style"]))
    ws["BackgroundImageNormal"] = ws["BackgroundImageHovered"] = ws["BackgroundImageFocused"]
    return {"widget_style": ws}


RUNTIME_PROPS[("W_EditableSignBox", "TextBox_Line1")] = _focused_box("/Game/Blueprints/Widgets/TextChat/W_EditableSignBox", "TextBox_Line1")

# ---------------------------------------------------------------- W_EditableIcons (beacon waypoint editing, opened by Deployed_Beacon)
# State: new waypoint (StartingString = class default ""). Construct (W_EditableIcons.txt ubergraph blocks 1282-2189): StartingString has no icon part ->
# ArrowCount = 0, Array_Get(GetAllBeaconIconRowNames, 0) -> GetBeaconIconRow -> LoadAsset(Icon) -> Icon.SetBrushFromTexture(tex, bMatchSize=False)
# (blocks 956 / 2265). GetAllBeaconIconRowNames is native: taken as the row names of DT_BeaconIcons in table order (ui_logic/_data/DT_BeaconIcons.json,
# first row `circle` = icon_objective_circle, which is also the texture the definition holds). IsUGCAllowed (block 2773) on PC: TextBox_Line stays visible
# (otherwise block 3145 hides it); the profanity filter only runs on a non-empty StartingString. No SetKeyboardFocus call in this widget.
def _beacon_first_icon(r=None):
    rows = data_table("DT_BeaconIcons")
    first = next(iter(rows.values()), None)
    # assumption (not added to `assumptions` here: this runs for every build of every agent): GetAllBeaconIconRowNames (native) = the DT_BeaconIcons row names in table order
    return first["Icon"] if first else None


_t_ei = load("/Game/Blueprints/Widgets/TextChat/W_EditableIcons")["by_name"]["Icon"]["props"]["brush"]
if _beacon_first_icon():
    RUNTIME_PROPS[("W_EditableIcons", "Icon")] = {"brush": swap_resource(_t_ei, _beacon_first_icon())}


# ---------------------------------------------------------------- W_SettingsPage_Sandbox (sandbox settings of a world) + W_SandboxSubCategory
# State: the page right after Construct with its class defaults (DontShowHiddenOptions = True, HideLocalOnlyModOption = True: W_SettingsPage_Sandbox.defaults.t3d),
# every control at the row's DefaultValue (nothing changed: SandboxPreviewSubsystem untouched, so no reset button).
#  - Construct -> RefreshSettings -> GetSettingsFromTable (ui_logic/cfg/Blueprints/Widgets/MenuSystem/W_SettingsPage_Sandbox.txt): every row of DT_SandboxOptions
#    (GetAllSandboxOptionRowHandles = table order) goes into the map SettingArray; PopulateSandboxList walks the map keys in that order:
#      skip RowName == AllowLocalOnlyMods when HideLocalOnlyModOption (block 414-470); skip a row whose SubCategory is "{hidden}" when DontShowHiddenOptions, or an
#      unimplemented row in a demo build (block 714-944, IsDemoMode = False in the full game); one W_SandboxSubCategory per distinct SubCategory text, in order of first
#      appearance (CategoryText = SubCategory, SetPadding(0, 4, 0, 0) in SettingsList: blocks 1249-1740); then AddSetting(RowName, row).
#  - W_SandboxSubCategory.AddSetting (ui_logic/cfg/SettingsMenu_MP/UI/W_SandboxSubCategory.txt): GameDifficulty -> SettingRow_SandboxDifficulty, else SettingRow
#    (Label = DisplayName, NotFinished = bUnimplemented, ShowResetButton = True), added to VerticalBox_21 with padding (0, 4, 0, 0); the value widget by OptionType:
#    Checkbox -> DefaultCheckBoxSetting, Slider -> StyledSliderSetting (SliderSettings), Radio -> DefaultRadioSelectSetting, Combo -> StyledComboBoxSetting (Options),
#    put into SettingRow.SettingContent. SettingRow, its value widgets and their rules are the `settings` agent's (tools/rules/settings.py: _st_row_content ...);
#    rows are handed to them in their GameSetting shape (SettingType / CVarName / CVarDefaultValue).
#  - Button_Reset of SettingRow: visible only when SandboxPreviewSubsystem.IsPreviewSettingModified (SettingRow.OnCurrentValueUpdated): not at the defaults.
#  - DT_SandboxOptions rows that omit SliderSettings hold the struct default of SandboxOption (ui_logic/_data/_result_terminals.json struct_SandboxOption:
#    min 0 / max 5 / default 1 / delta 0.1 / digits 1 / multiplier 1); OptionType omitted = Checkbox.
_SBP = "/Game/Blueprints/Widgets/MenuSystem/W_SettingsPage_Sandbox"
_SBC = "/Game/SettingsMenu_MP/UI/W_SandboxSubCategory"
_SB_SLIDER_DEFAULT = ("(MinSliderValue=0.000000,MaxSliderValue=5.000000,DefaultSliderValue=1.000000,SliderDelta=0.100000,SliderFractionalDigits=1,"
                      "SliderMultiplier=1.000000,SliderSlideScalar=1.000000)")


def _sb_text(t):
    return _st_text(t) if "_st_text" in globals() else (loctable(t) or t)


def _sb_row(r):
    """DT_SandboxOptions row -> the GameSetting-shaped dict the settings rules read."""
    return {"Name": r["Name"], "DisplayName": r["DisplayName"], "SettingType": r.get("OptionType") or "Checkbox", "CVarName": r["Name"],
            "CVarDefaultValue": r.get("DefaultValue"), "bUnimplemented": bool(r.get("bUnimplemented")),
            "SliderSettings": r.get("SliderSettings") or _SB_SLIDER_DEFAULT, "Options": r.get("Options", []), "OptionFactory": r.get("OptionFactory")}


def _sb_categories():
    hidden_off = (default_value(_SBP, "DontShowHiddenOptions") or "True") == "True"
    local_off = (default_value(_SBP, "HideLocalOnlyModOption") or "True") == "True"
    cats = {}
    for name, row in data_table("DT_SandboxOptions").items():
        title = _sb_text(row["SubCategory"])
        if local_off and name == "AllowLocalOnlyMods":
            continue
        if title.lower() == "{hidden}" and hidden_off:
            continue
        cats.setdefault(title, []).append(row)
    return cats


def _sb_page_children(r):
    return [created_widget(_SBC, "SandboxCategory_%d" % n, inst={"CategoryText": title, "_sbrows": rows},
                           slot={"padding": "(Left=0.000000,Top=4.000000,Right=0.000000,Bottom=0.000000)"})
            for n, (title, rows) in enumerate(_sb_categories().items())]


def _sb_category_rows(r):
    return [created_widget("/Game/SettingsMenu_MP/UI/SettingRow", "SettingRow_%s" % row["Name"],
                           inst={"Label": _sb_text(row["DisplayName"]), "NotFinished": bool(row.get("bUnimplemented")), "_row": _sb_row(row)},
                           slot={"padding": "(Left=0.000000,Top=4.000000,Right=0.000000,Bottom=0.000000)"})
            for row in (r.inst or {}).get("_sbrows", [])]


def _rule_sb_category(r, inst, e, p):
    # PreConstruct (W_SandboxSubCategory.txt ubergraph block 10 / 92 / 240): CategoryTextBlock.SetText(ToUpper(CategoryText)); ControlCategories.SetVisibility(
    # ShowInputCategories ? SelfHitTestInvisible(4) : Collapsed(1)) (ShowInputCategories = False, class default); CategoryText "{hidden}" -> CategoryTextBlock Hidden(2)
    if e["name"] == "CategoryTextBlock" and inst.get("CategoryText") is not None:
        p = dict(p, text=inst["CategoryText"].upper())
        if inst["CategoryText"].lower() == "{hidden}":
            p["visibility"] = "HIDDEN"
    elif e["name"] == "ControlCategories":
        p = dict(p, visibility="COLLAPSED")
    return p


if "_st_row_content" in globals():      # needs the settings agent's rule file (loaded before this one: tools/rules/settings.py)
    INSTANCE_RULES["W_SandboxSubCategory"] = _rule_sb_category
    RUNTIME_CHILDREN[("W_SettingsPage_Sandbox", "SettingsList")] = _sb_page_children
    RUNTIME_CHILDREN[("W_SandboxSubCategory", "VerticalBox_21")] = _sb_category_rows


# ---------------------------------------------------------------- e-mail app of a debug terminal (state `email_debug`)
# The inbox of a terminal is the terminal actor's `Emails` array (ComputerTerminal_Standard: InitEmails / W_OperatingSystem_Main.GetEmails): placed-actor data, not in the
# files, EXCEPT for a terminal with DebugTerminal = True, whose Emails = every row handle of DT_Emails (GetAllEmailRowHandles = table order; W_OperatingSystem_Main.txt
# function GetEmails block 5 -> 41 -> 323). State `email_debug` draws that: the player clicked the E-MAILS icon of a debug terminal (ToggleEmail(True) -> GetEmails ->
# PopulateEmailInbox, ubergraph blocks 3420-3698 / 4527-2688):
#  - ScrollBox_Emails.ClearChildren, then for every email (GetEmailRow valid) one W_OperatingSystem_InboxEntry (EmailStruct = row, ParentOperatingSystem = the OS);
#    when it is the first child (GetChildrenCount == 1) SetAsActiveEmail() runs (block 2652): EmailCheckbox.SetCheckedState(Checked), DisplayNewEmail, DeselectOtherEmails.
#  - InboxEntry.Construct (W_OperatingSystem_InboxEntry.txt block 416): EmailTitle.SetText(SubjectLineText); colour = OS_Visual_MainText_Color[theme]; Paperclip Visible when
#    the email has attachments; the check box style is CheckBoxStyle_DefaultTheme for GATE_OS (the definition's own style is used: not compared).
#  - DisplayNewEmail (same file, function DisplayNewEmail): EmailMessage_ScrollBox.ClearChildren (the placeholder EmailParagraph disappears), then W_Email_BigTitle (title text =
#    EmailTitle text, colour = MainText), and per section W_Email_SectionFromLine (NameString = EmailSenderName, FromStyle = theme), W_Email_SectionBodyText (BodyText =
#    EmailText, OSTheme = theme) and, unless it is the last section, W_Email_SectionDivider (BarColor = MainText); BiggerFont = accessibility LargerText (default False).
#    Then Main.PopulateAttachments(Attachments): HBOX_Attachments cleared, one W_OperatingSystem_Email_Attachment per attachment, NoAttachmentsText Hidden(2) when there are
#    any, else SelfHitTestInvisible(4).
_T_EM = "email_debug" in _T_STATE
_EM_ROWS = None


def _em_rows():
    global _EM_ROWS
    if _EM_ROWS is None:
        _EM_ROWS = list(data_table("DT_Emails").values())
    return _EM_ROWS


def _em_text(t):
    """NSLOCTEXT("ns", "key", "text") -> text (the table export writes texts that way)."""
    m = _re.search(r'NSLOCTEXT\("(?:[^"\\]|\\.)*",\s*"(?:[^"\\]|\\.)*",\s*"((?:[^"\\]|\\.)*)"\)', t or "")
    if m:
        # C-style escapes of the export: \" \' \\ \n \r \t
        return _re.sub(r"\\(.)", lambda c: {"n": "\n", "r": "\r", "t": "\t"}.get(c.group(1), c.group(1)), m.group(1))
    return loctable(t) if (t or "").startswith("LOCTABLE") else (t or "")


def _em_sections(row):
    out = []
    for s in row.get("EmailSections", []):
        sender = _re.search(r'EmailSenderName="((?:[^"\\]|\\.)*)"', s)
        body = _re.search(r'EmailText=(NSLOCTEXT\("(?:[^"\\]|\\.)*",\s*"(?:[^"\\]|\\.)*",\s*"(?:[^"\\]|\\.)*"\))', s)
        out.append((sender.group(1) if sender else "", _em_text(body.group(1)) if body else ""))
    return out


def _em_main_color():
    return _os_color_map("OS_Visual_MainText_Color")[_OS_THEME_NAMES[_OS_THEME]]


def _em_inbox(r):
    return [created_widget(_OSD + "W_OperatingSystem_InboxEntry", "Email_%s" % row["Name"], inst={"_row": row, "_first": n == 0})
            for n, row in enumerate(_em_rows())]


def _em_message(r):
    rows = _em_rows()
    if not rows:
        return []
    row = rows[0]
    c = _em_main_color()
    out = [created_widget(_OSD + "W_Email_BigTitle", "BigTitle", inst={"TitleText": _em_text(row["SubjectLineText"]), "_color": c})]
    secs = _em_sections(row)
    for i, (sender, text) in enumerate(secs):
        out.append(created_widget(_OSD + "W_Email_SectionFromLine", "From_%d" % i, inst={"NameString": sender, "_color": c}))
        out.append(created_widget(_OSD + "W_Email_SectionBodyText", "Body_%d" % i, inst={"BodyText": text, "_color": c}))
        if i != len(secs) - 1:
            out.append(created_widget(_OSD + "W_Email_SectionDivider", "Divider_%d" % i, inst={"_color": c}))
    return out


def _t_rgba(c):
    return "(R=%g,G=%g,B=%g,A=%g)" % c


def _rule_em_entry(r, inst, e, p):
    row = inst.get("_row")
    if row is None:
        return p
    if e["name"] == "EmailTitle":
        p = dict(p, text=_em_text(row["SubjectLineText"]), color_and_opacity=_t_slate(_em_main_color()))
    elif e["name"] == "Paperclip" and row.get("Attachments"):
        p = dict(p, visibility="SELF_HIT_TEST_INVISIBLE")
    elif e["name"] == "EmailCheckbox" and inst.get("_first"):
        p = dict(p, checked_state="Checked")
    return p


def _rule_em_bigtitle(r, inst, e, p):
    if e["name"] == "BigTitleText" and "TitleText" in inst:
        p = dict(p, text=inst["TitleText"], color_and_opacity=_t_slate(inst["_color"]))
    return p


def _rule_em_from(r, inst, e, p):
    # Construct: NameText.SetText(Format("{from}{symbol} {name}", from = StringTable_MenuText menu_os_from, symbol = ":" for GATE_OS (FromStyle 0), name = NameString or "REDACTED"))
    if e["name"] == "NameText" and "NameString" in inst:
        frm = loctable('LOCTABLE("/Game/StringTables/StringTable_MenuText.StringTable_MenuText", "menu_os_from")')
        p = dict(p, text="%s%s %s" % (frm, ":" if _OS_THEME == 0 else "", inst["NameString"] or "REDACTED"), color_and_opacity=_t_slate(inst["_color"]))
    return p


def _rule_em_body(r, inst, e, p):
    # Construct: EmailParagraph.SetText(BodyText) (empty -> "< E-MAIL DATA NOT FOUND, PLEASE CONTACT SYSTEM ADMINISTRATOR >"), SetColorAndOpacity(TextColor),
    # font typeface = switch(OSTheme): 0 Bold, 1 Default, 2 / 3 None
    if e["name"] == "EmailParagraph" and "BodyText" in inst:
        p = dict(p, text=inst["BodyText"] or "< E-MAIL DATA NOT FOUND, PLEASE CONTACT SYSTEM ADMINISTRATOR >", color_and_opacity=_t_slate(inst["_color"]))
        if _OS_THEME == 0 and isinstance(p.get("font"), str):
            p["font"] = _re.sub(r'TypefaceFontName="[^"]*"', 'TypefaceFontName="Bold"', p["font"])
    return p


def _rule_em_divider(r, inst, e, p):
    if e["name"] == "DividerImage" and "_color" in inst:
        p = dict(p, color_and_opacity=_t_rgba(inst["_color"]))
    return p


if _T_EM:
    for _root in _OS_ROOTS:
        RUNTIME_VISIBILITY[(_root, "EmailWindow")] = "VISIBLE"
        RUNTIME_VISIBILITY[(_root, "EmailParagraph")] = "COLLAPSED"
        RUNTIME_CHILDREN[(_root, "ScrollBox_Emails")] = _em_inbox
        RUNTIME_CHILDREN[(_root, "EmailMessage_ScrollBox")] = _em_message
    INSTANCE_RULES["W_OperatingSystem_InboxEntry"] = _rule_em_entry
    INSTANCE_RULES["W_Email_BigTitle"] = _rule_em_bigtitle
    INSTANCE_RULES["W_Email_SectionFromLine"] = _rule_em_from
    INSTANCE_RULES["W_Email_SectionBodyText"] = _rule_em_body
    INSTANCE_RULES["W_Email_SectionDivider"] = _rule_em_divider


# ---------------------------------------------------------------- game command shortcuts (developer / marketing overlays)
# W_GameCommandShortcuts, W_GameCommandMarketingShortcuts: grids of W_GameCommand_ShortcutBase (and its child W_GameCommand_ShortcutItem, empty tree = ShortcutBase's) whose
# per-instance variables (GameCommandRow, Params, Icon, ShowText, ShowCurrentState) are set in the parent's definition (instance_values). No code of the game creates these
# two widgets (grep over ui_logic/cfg): state = the widget as defined, each shortcut after its Construct -> Init (W_GameCommand_ShortcutBase.txt, ubergraph block 576 / 561,
# function Init):
#  1. GameCommandRow valid (IsRowHandleValid: a row of DT_GameCommands): Params = TrimTrailing(Trim(Replace(Params, <row name>, ""))); not valid: the first word of Params
#     (Split at the last space: left part, or the whole Params) is looked up as a game command (Conv_NameToGameCommand, FName = case-insensitive) and becomes GameCommandRow
#     when it exists (blocks 1808-2217; otherwise the widget prints an error to the screen).
#  2. LastArg = text after the last space of Params, or Params itself (blocks 706-815). Item commands (SpawnItem, SpawnItemEquipped, SpawnItemOnGround, SpawnUpgradeItems)
#     -> SetFromItem(global item row of LastArg): the text becomes the item's ItemName and the picture a material (M_IconImage, not drawable); recipe commands likewise.
#     Otherwise the text is the command's name when LastArg is empty, else LastArg unless it is "true" / "false" / a number (then Params) (blocks 847-3426).
#  3. UpdateIcon: Icon valid (the instance's Icon, class default icon_questionmark_small) -> Image Visible with that picture; TextBlock_35 Visible when ShowText, else Collapsed;
#     ScaleBox_Text slot size = ShowText ? Fill : Automatic, ScaleBox_Image slot size = ShowText ? Automatic : Fill (blocks 1118-1766).
#  Not derivable: UpdateTint (ShowCurrentState: tint = green when GetCurrentState is "true" / > 0 else grey, from the live GameCommandSubsystem state), the tooltip,
#  pictures whose texture is not in the game's files (icon_ghost, icon_map, icon_waterbottle, Keyboard_Black_Print_Screen, the engine's SkyLight light icon).
_GCD = "/Game/Blueprints/Widgets/GameCommand/"
_GC_SHORTCUT_NAMES = ("W_GameCommand_ShortcutBase", "W_GameCommand_ShortcutItem")
INHERIT_TREE[_GCD + "W_GameCommand_ShortcutItem"] = _GCD + "W_GameCommand_ShortcutBase"   # empty tree; its listing / class are a child of ShortcutBase (creates W_GameCommand_ShortcutBase in UI_MAP)
globals().setdefault("UNIFORM_STATIC", set())
for _w, _g in (("W_GameCommandShortcuts", "UniformGridPanel_165"), ("W_GameCommandMarketingShortcuts", "UniformGridPanel"),
               ("W_GameCommandMarketingShortcuts", "UniformGridPanel_165"), ("W_GameCommandMarketingShortcuts", "UniformGridPanel_1"),
               ("W_GameCommandMarketingShortcuts", "UniformGridPanel_140")):
    UNIFORM_STATIC.add((_w, _g))
_GC_ITEM_COMMANDS = {"spawnitem", "spawnitemequipped", "spawnitemonground", "spawnupgradeitems"}
_GC_RECIPE_COMMANDS = {"spawnchemistryitems", "spawnrecipeitems", "spawnsoupitems"}


def _gc_unquote(v):
    return (v or "").strip().strip('"')


def _gc_state(inst):
    """(row name or None, Params, LastArg, text, is_item) the shortcut shows after Init."""
    rows = {n.lower(): n for n in data_table("DT_GameCommands")}
    params = _gc_unquote(inst.get("Params"))
    row = (row_name(inst.get("GameCommandRow")) or "") if inst.get("GameCommandRow") else ""
    row = rows.get(row.lower()) if row else None
    if row:
        params = params.replace(row, "").strip()
    else:
        head = params.rsplit(" ", 1)[0] if " " in params else params
        row = rows.get(head.lower())
    last = params.rsplit(" ", 1)[1] if " " in params else params
    is_item = bool(row) and row.lower() in _GC_ITEM_COMMANDS
    if not last:
        text = row or ""
    elif is_item:
        item = data_table("ItemTable_Global").get(last)
        text = _em_text(item["ItemName"]) if item else last
    else:
        plain = last not in ("true", "false") and not _re.fullmatch(r"-?\d+(\.\d+)?", last)
        text = last if plain else params
    return row, params, last, text, is_item


def _rule_gc_shortcut(r, inst, e, p):
    show_text = inst.get("ShowText") == "True"
    row, params, last, text, is_item = _gc_state(inst)
    if e["name"] == "TextBlock_35":
        p = dict(p, text=text, visibility="VISIBLE" if show_text else "COLLAPSED")
    elif e["name"] == "Image":
        icon = (inst.get("Icon") or default_value(_GCD + "W_GameCommand_ShortcutBase", "Icon") or "").strip('"')
        m = _re.search(r"'([^']+)'", icon)
        if is_item:
            p = dict(p, visibility="HIDDEN")        # SetBrushFromMaterial(M_IconImage) + the item's InventoryIcon: material, not drawable
        elif m:
            p = dict(p, brush=swap_resource(p["brush"], m.group(1)))
    return p


def _slot_gc_shortcut(r, inst, child, s):
    show_text = inst.get("ShowText") == "True"
    if child["name"] == "ScaleBox_Text":
        s["size"] = "(Value=1.000000,SizeRule=%s)" % ("Fill" if show_text else "Automatic")
    elif child["name"] == "ScaleBox_Image":
        s["size"] = "(Value=1.000000,SizeRule=%s)" % ("Automatic" if show_text else "Fill")
    return s


for _n in _GC_SHORTCUT_NAMES:
    INSTANCE_RULES[_n] = _rule_gc_shortcut
    for _el in ("ScaleBox_Text", "ScaleBox_Image"):
        SLOT_RULES[(_n, _el)] = _slot_gc_shortcut
