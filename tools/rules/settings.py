# Rules of the settings screens (agent `settings`): W_SettingsMenu and the pages it switches between
# (Gameplay, Controls, Keybinds, Accessibility, Video, Audio). Runs inside tools/build_design.py's namespace (load_rule_files), so every
# helper here is prefixed `_st_` / `ST_` and nothing is defined that another rule file could clash with.
#
# State drawn (stated in every board title): the menu right after it was created -- the settings pages are filled by their Construct
# (W_SettingsPage_<X>.GetSettingsFromTable -> W_SettingsPage.PopulateSettingsList), every control shows the DEFAULT value of its setting
# (what the settings system holds before a config file / save exists), nothing is hovered (the description panel stays empty).
# Platform assumed: PC (EGSPT_Windows, Steam), release build.
#
# Sources
#  - rows, order, labels, control type, options, slider limits, defaults: data tables DT_<X>Settings (struct GameSetting, /Script/AbioticFactor),
#    exported by the Mod Editor (tools/export/run_ue_export_settings.ps1 -> ui_logic/_data/DT_<X>Settings.json). A property the JSON omits
#    holds the struct's default (ui_logic/_data/GameSetting.struct_defaults.json: bOverrideEngineDefault=True, bCustomCVar=False,
#    SettingType=Checkbox, SliderSettings = Min 0 / Max 100 / Default 50 / Delta 1 / Digits 0 / Multiplier 0.01).
#  - what code builds from them: ui_logic/cfg/Blueprints/Widgets/MenuSystem/W_SettingsPage.txt (PopulateSettingsList),
#    ui_logic/cfg/SettingsMenu_MP/UI/W_SettingSubCategory.txt (AddSetting), SettingRow.txt, StyledSliderSetting.txt, StyledRadioButton.txt.
import os as _st_os
import re as _st_re
import sys as _st_sys

ST_ASSET_PAGE = "/Game/Blueprints/Widgets/MenuSystem/W_SettingsPage_"
ST_SUBCATEGORY = "/Game/SettingsMenu_MP/UI/W_SettingSubCategory"
ST_SETTING_ROW = "/Game/SettingsMenu_MP/UI/SettingRow"
ST_CHECKBOX = "/Game/SettingControls/DefaultCheckBoxSetting"
ST_SLIDER = "/Game/SettingsMenu_MP/UI/StyledAutoSettings/SettingControls/StyledSliderSetting"
ST_COMBO = "/Game/SettingsMenu_MP/UI/StyledAutoSettings/SettingControls/StyledComboBoxSetting"
ST_RADIO_SETTING = "/Game/SettingControls/DefaultRadioSelectSetting"
ST_RADIO_BUTTON = "/Game/SettingsMenu_MP/UI/StyledAutoSettings/StyledRadioButton"
ST_INPUT_ROW = "/Game/SettingsMenu_MP/UI/InputRow"
ST_INPUT = "/Game/SettingsMenu_MP/UI/StyledAutoSettings/Input/"

# page widget -> (data table, index in SettingsMenu_WidgetSwitcher, SettingsPanelMode enum value, MenuText key of the tab name)
# (W_SettingsMenu.txt: tab handlers set SettingsPanelMode 3 Gameplay, 4 Controls, 5 Keybinds, 2 Accessibility, 1 Graphics, 0 Audio; UncheckAllTabs
#  maps the mode to settings_<x>; switcher children order from the widget definition)
ST_PAGES = {
    "W_SettingsPage_Gameplay": ("DT_GameplaySettings", 0, 3, "settings_gameplay"),
    "W_SettingsPage_Controls": ("DT_ControlSettings", 1, 4, "settings_controls"),
    "W_SettingsPage_Keybinds": (None, 2, 5, "menu_inputbindings"),
    "W_SettingsPage_Accessibility": ("DT_AccessibilitySettings", 3, 2, "settings_accessibility"),
    "W_SettingsPage_Video": ("DT_VideoSettings", 4, 1, "settings_graphics"),
    "W_SettingsPage_Audio": ("DT_AudioSettings", 5, 0, "settings_audio"),
}
ST_TAB_ICONS = ["Icon_Gameplay", "Icon_Controls", "Icon_Keybinds", "Icon_Accessibility", "Icon_Graphics", "Icon_Audio"]   # switcher order
ST_PLATFORM = "EGSPT_Windows"   # assumption: PC build (Steam on Windows); ShouldShowSetting / GetDefaultValueForSetting are native, see _st_note
ST_NOTES = {}


def _st_note(key, text):
    """Rules that depend on native code we cannot read: listed under `assumptions` in <out>.needed.json."""
    assumptions.add(text)


def _st_active_tab():
    """Index of the SettingsMenu_WidgetSwitcher child shown (--switch SettingsMenu_WidgetSwitcher=N; default 0 = Gameplay, as in the definition)."""
    argv = _st_sys.argv
    for i, a in enumerate(argv):
        if a == "--switch" and i + 1 < len(argv) and argv[i + 1].startswith("SettingsMenu_WidgetSwitcher="):
            return int(argv[i + 1].split("=")[1])
    return 0


# ---------------------------------------------------------------- text helpers
def _st_text(t):
    """NSLOCTEXT("ns", "key", "text") / LOCTABLE(...) (as the table export writes them) / plain text -> the English text."""
    if not t:
        return ""
    m = _st_re.search(r'NSLOCTEXT\("(?:[^"\\]|\\.)*",\s*"(?:[^"\\]|\\.)*",\s*"((?:[^"\\]|\\.)*)"\)', t)
    if m:
        return m.group(1).replace('\\"', '"').replace("\\\\", "\\").replace("\\n", "\n")
    if t.startswith("LOCTABLE("):
        return loctable(t) or ""
    return t


def _st_options(row):
    """[(label, value)] of a row's Options array: '(Label=NSLOCTEXT(..),Value="w")'. An empty Value means the option's index (AutoSettings)."""
    out = []
    for i, o in enumerate(row.get("Options", [])):
        m = _st_re.match(r'\(Label=(.*),Value="((?:[^"\\]|\\.)*)"\)$', o)
        label, value = (_st_text(m.group(1)), m.group(2)) if m else (o, "")
        out.append((label, value if value != "" else str(i)))
    return out


def _st_slider(row):
    """GameSliderSettings of a row: the JSON holds the whole struct text when it differs from the struct default."""
    d = {"MinSliderValue": 0.0, "MaxSliderValue": 100.0, "DefaultSliderValue": 50.0, "SliderDelta": 1.0, "SliderFractionalDigits": 0,
         "SliderMultiplier": 0.01, "SliderSlideScalar": 1.0}
    for k, v in _st_re.findall(r"(\w+)=([-\d.]+)", row.get("SliderSettings", "")):
        d[k] = float(v)
    return d


# ---------------------------------------------------------------- which rows a page shows, and their values
def _st_default(row):
    """DefaultValue the row's setting widget gets in W_SettingSubCategory.AddSetting: `bCustomCVar OR bOverrideEngineDefault` ? GetDefaultValue(row) : ''.
    GetDefaultValue = GameSettingFunctionLibrary::GetDefaultValueForSetting (native, body not readable): taken as
    CVarPlatformDefaultOverrides[platform] when present, else CVarDefaultValue. Returns None when the widget keeps the engine cvar's own value."""
    if not (row.get("bCustomCVar", False) or row.get("bOverrideEngineDefault", True)):
        return None
    _st_note("default", "GameSettingFunctionLibrary::GetDefaultValueForSetting (native, body not readable): taken as CVarPlatformDefaultOverrides[%s] "
                        "when present, else CVarDefaultValue" % ST_PLATFORM)
    return row.get("CVarPlatformDefaultOverrides", {}).get(ST_PLATFORM, row.get("CVarDefaultValue"))


# engine cvar values for rows that keep the engine's own value (bOverrideEngineDefault = False, bCustomCVar = False)
ST_ENGINE_CVARS = {
    # t.MaxFPS: TAutoConsoleVariable default 0.f (engine_src/Engine/Source/Runtime/Engine/Private/UnrealEngine.cpp:11190); no override in the game's ini files
    "t.MaxFps": "0",
}


def _st_current(row):
    """Value the control shows right after creation (state: default), or None when it is not derivable from the files."""
    v = _st_default(row)
    if v is None:
        v = ST_ENGINE_CVARS.get(row.get("CVarName"))
    return v


def _st_rows(table):
    """Rows PopulateSettingsList + the page's GetSettingsFromTable put on the page, in table order.
      GetSettingsFromTable (W_SettingsPage_<X>.txt): rows whose handle resolves and GameSettingFunctionLibrary::ShouldShowSetting(row, False);
      PopulateSettingsList (W_SettingsPage.txt blocks 267 / 374): IsFeatureEnabled(row.FeatureName) and not (bUnimplemented and IsReleaseMode).
    ShouldShowSetting, IsFeatureEnabled, IsReleaseMode are native: ShouldShowSetting is taken as 'RestrictToPlatforms empty or contains the platform',
    IsReleaseMode as True (the shipped game); a row whose FeatureName is set is NOT drawn (IsFeatureEnabled not readable)."""
    out = []
    for name, row in data_table(table).items():
        if row.get("RestrictToPlatforms") and ST_PLATFORM not in row["RestrictToPlatforms"]:
            continue
        if row.get("FeatureName"):
            missing.add("settings row %s.%s not drawn: IsFeatureEnabled(%s) is native code (AbioticFunctionLibrary), result unknown" % (table, name, row["FeatureName"]))
            continue
        if row.get("bUnimplemented", False):
            _st_note("release", "AbioticFunctionLibrary::IsReleaseMode (native): taken as True (shipped game), so rows with bUnimplemented are skipped")
            continue
        if row.get("CVarVisibilityName"):
            # SettingRow.CVarVisibilityWidget (AbioticVisibilityWidget::UpdateVisibility, native) shows the row by the value of that cvar
            vis = _st_visibility(row["CVarVisibilityName"])
            if not vis:
                continue
        out.append(row)
    return out


def _st_visibility(cvar):
    """Value of a visibility cvar: a cvar the settings table itself registers (bCustomCVar rows) has its default value; others are unknown (False)."""
    for table in ("DT_GameplaySettings", "DT_VideoSettings", "DT_AudioSettings", "DT_ControlSettings", "DT_AccessibilitySettings"):
        for row in data_table(table).values():
            if row.get("CVarName") == cvar and row.get("bCustomCVar"):
                v = row.get("CVarPlatformDefaultOverrides", {}).get(ST_PLATFORM, row.get("CVarDefaultValue"))
                _st_note("visibility", "AbioticVisibilityWidget::UpdateVisibility (native): a row with CVarVisibilityName is shown when that cvar is non-zero")
                return v not in (None, "", "0")
    missing.add("settings row visibility cvar %s: value unknown (cvar registered by native code)" % cvar)
    return False


def _st_categories(rows):
    """PopulateSettingsList: one W_SettingSubCategory per distinct Conv_TextToString(SubCategory), created when its first row is met;
    rows are appended to their category in table order."""
    cats = {}
    for row in rows:
        cats.setdefault(_st_text(row.get("SubCategory", "")), []).append(row)
    return cats


# ---------------------------------------------------------------- the page: sub categories -> rows -> controls
def _st_make_page_children(page_short):
    table = ST_PAGES[page_short][0]

    def children(r):
        out = []
        for n, (title, rows) in enumerate(_st_categories(_st_rows(table)).items()):
            out.append(created_widget(ST_SUBCATEGORY, "SubCategory_%d" % n, inst={"CategoryText": title, "_rows": rows},
                                      slot={"padding": "(Left=0.000000,Top=4.000000,Right=0.000000,Bottom=0.000000)"}))
        return out
    return children


def _st_category_rows(r):
    """Rows W_SettingSubCategory.AddSetting adds to its VerticalBox_21 (AddChildToVerticalBox + SetPadding(0, 4, 0, 0): W_SettingSubCategory.txt block 965);
    AddActionKeybind / AddAxisKeybind add an InputRow the same way (blocks 0-333 of those functions)."""
    out = []
    for n, kb in enumerate(r.inst.get("_keybinds", [])):
        out.append(created_widget(ST_INPUT_ROW, "InputRow_%d" % n, inst={"Label": _st_text(kb["DisplayName"]), "_kb": kb},
                                  slot={"padding": "(Left=0.000000,Top=4.000000,Right=0.000000,Bottom=0.000000)"}))
    for n, row in enumerate(r.inst.get("_rows", [])):
        out.append(created_widget(ST_SETTING_ROW, "SettingRow_%s" % row["Name"],
                                  inst={"Label": _st_text(row["DisplayName"]), "NotFinished": bool(row.get("bUnimplemented")), "_row": row},
                                  slot={"padding": "(Left=0.000000,Top=4.000000,Right=0.000000,Bottom=0.000000)"}))
    return out


def _st_row_content(r):
    """SettingRow.SettingContent <- the control AddSetting created for the row's SettingType (W_SettingSubCategory.txt blocks 512 / 1499 / 1960 / 2512)."""
    row = r.inst.get("_row")
    if row is None:
        return []
    kind = row.get("SettingType", "Checkbox")
    asset = {"Checkbox": ST_CHECKBOX, "Slider": ST_SLIDER, "Radio": ST_RADIO_SETTING, "Combo": ST_COMBO}[kind]
    return [created_widget(asset, "Setting_%s" % row["Name"], inst={"_row": row, "CVarName": row.get("CVarName"), "DefaultValue": _st_current(row)})]


# ---------------------------------------------------------------- per-instance rules
def _st_chain(name, fn):
    """Install an INSTANCE_RULES entry without dropping one another rule file installed for the same shared widget."""
    prev = INSTANCE_RULES.get(name)

    def both(r, inst, e, p):
        if prev is not None:
            p = prev(r, inst, e, p)
        return fn(r, inst, e, p)
    INSTANCE_RULES[name] = both


def _st_rule_subcategory(r, inst, e, p):
    # PreConstruct (W_SettingSubCategory.txt block 43): CategoryTextBlock.SetText(ToUpper(CategoryText));
    # ControlCategories.SetVisibility(ShowInputCategories ? SelfHitTestInvisible(4) : Collapsed(1))
    if e["name"] == "CategoryTextBlock" and inst.get("CategoryText") is not None:
        p = dict(p, text=_st_text(inst["CategoryText"]).upper())   # created by code: plain text; placed in a page's definition: LOCTABLE(...)
    elif e["name"] == "ControlCategories":
        p = dict(p, visibility="SELF_HIT_TEST_INVISIBLE" if inst.get("ShowInputCategories") else "COLLAPSED")
    return p


def _st_rule_setting_row(r, inst, e, p):
    # PreConstruct (SettingRow.txt block 504): Settings_Text.SetText(ToUpper(Label)); NotFinished -> MissingFeatureIcon visible (block 596)
    if e["name"] == "Settings_Text" and inst.get("Label") is not None:
        p = dict(p, text=inst["Label"].upper())
    elif e["name"] == "MissingFeatureIcon" and inst.get("NotFinished"):
        p = dict(p, visibility="VISIBLE")
    elif e["name"] == "BG_Left":
        if inst.get("_row"):
            _st_hover_description(r, inst["_row"], "SettingRow_" + inst["_row"]["Name"])
        if "/* settings row hover */" not in r.rules:
            # OnMouseEnter (SettingRow.txt block 1422) BG_Left.SetBrushTintColor(0, 0.035601, 0.06301, 1); OnMouseLeave (block 1427) sets
            # (0, 0.009134, 0.015996, 1) back. The row's background is the only picture that changes, so hover = a stylesheet rule on the row root.
            r.rules.append("/* settings row hover */")
            r.rules.append('[data-w="CVarVisibilityWidget"]:hover [data-w="BG_Left"]{background-color:%s !important}' % color({"R": 0.0, "G": 0.035601, "B": 0.06301, "A": 1.0})[0])
    return p


def _st_truthy(v):
    return str(v).strip().lower() in ("1", "true")


def _st_rule_checkbox(r, inst, e, p):
    # AutoSettingWidget::UpdateSelection(value) (native, AutoSettings plugin): the check box state follows the value; "1" / "true" = checked
    if e["name"] == "CheckBox" and inst.get("DefaultValue") is None and inst.get("_row"):
        missing.add("check box %s: value comes from the engine cvar %s (not derivable); drawn unchecked" % (inst["_row"]["Name"], inst["_row"].get("CVarName")))
    if e["name"] == "CheckBox" and inst.get("DefaultValue") is not None:
        _st_note("checkbox", "AutoSettings CheckBoxSetting (native): a check box is checked when the setting's value is 1 / true")
        p = dict(p, checked_state="Checked" if _st_truthy(inst["DefaultValue"]) else "Unchecked")
    return p


def _st_rule_slider(r, inst, e, p):
    # StyledSliderSetting.PreConstruct (block 279) copies SliderSettings into the spin box (digits, delta, min / max slider value, min / max value);
    # UpdateSelection(value) (block 944) then SetValue(value / SliderMultiplier). The value is the setting's current value = its default.
    if e["name"] == "Slider":
        row = inst["_row"]
        s = _st_slider(row)
        v = inst.get("DefaultValue")
        value = float(v) / s["SliderMultiplier"] if v not in (None, "") else s["DefaultSliderValue"]
        p = dict(p, value=value, min_slider_value=s["MinSliderValue"], max_slider_value=s["MaxSliderValue"], delta=s["SliderDelta"],
                 min_fractional_digits=int(s["SliderFractionalDigits"]), max_fractional_digits=0, override_min_slider_value=True,
                 override_max_slider_value=True)
    return p


def _st_selected_label(row, value):
    for label, v in _st_options(row):
        if value is not None and str(v) == str(value):
            return label
    return None


def _st_rule_combo(r, inst, e, p):
    # StyledComboBoxSetting: the combo box lists the row's Options (SetArrayPropertyByName Options) and shows the one whose value is the current value
    if e["name"] == "ComboBox":
        label = _st_selected_label(inst["_row"], inst.get("DefaultValue"))
        if label:
            p = dict(p, selected_option=label)
        elif inst["_row"].get("OptionFactory"):
            missing.add("combo box %s: options come from a native OptionFactory (%s); selected option not drawn" % (
                inst["_row"]["Name"], inst["_row"]["OptionFactory"].rsplit(".", 1)[-1].rstrip("'")))
    return p


def _st_radio_options(r):
    """DefaultRadioSelectSetting.RadioSelect (HorizontalRadioSelect): the options code puts into the radio select (RadioButtonClass = StyledRadioButton,
    W_SettingSubCategory.txt block 1960)."""
    inst = r.inst or {}
    row = inst.get("_row")
    return {"_row": row, "_value": inst.get("DefaultValue")} if row else {}


def _st_radio_buttons(r):
    """HorizontalRadioSelect.ButtonContainer <- one StyledRadioButton per option (AutoSettings RadioSelect, native: buttons are added with
    AddChildToHorizontalBox defaults, Label / Value from the option, Selected for the current value)."""
    row = (r.inst or {}).get("_row")
    if row is None:
        return []
    _st_note("radio", "AutoSettings RadioSelect / RadioSelectSetting (native, not readable): one RadioButtonClass widget per option, added with the "
                      "HorizontalBox slot defaults; the button whose Value equals the current value is Selected")
    cur = (r.inst or {}).get("_value")
    out = []
    for n, (label, value) in enumerate(_st_options(row)):
        out.append(created_widget(ST_RADIO_BUTTON, "Radio_%d" % n, inst={"Label": label, "Value": value, "Selected": cur is not None and str(cur) == str(value)}))
    if cur is None:
        missing.add("radio %s: current value comes from the engine / hardware (%s); no button drawn selected" % (row["Name"], row.get("CVarName")))
    return out


def _st_rule_radio_button(r, inst, e, p):
    # StyledRadioButton: LabelText.Text <- GetLabel (Label), LabelText.ColorAndOpacity <- GetColour: selected = white, otherwise black
    # (StyledRadioButton.txt GetColour: bool switch returns (1,1,1,1) when Selected, (0,0,0,1) when not)
    if e["name"] == "LabelText":
        p = dict(p, text=inst.get("Label", ""),
                 color_and_opacity="(SpecifiedColor=%s,ColorUseRule=UseColor_Specified)" % ("(R=1,G=1,B=1,A=1)" if inst.get("Selected") else "(R=0,G=0,B=0,A=1)"))
    return p


# ---------------------------------------------------------------- keybinds page
# W_SettingsPage_Keybinds.PopulateKeybindList (ui_logic/cfg/Blueprints/Widgets/MenuSystem/W_SettingsPage_Keybinds.txt):
#  for every row of DT_KeybindSettings (table order): InputMapCheck (a name / axis+scale is taken once), KeybindSettingFunctionLibrary::ShouldShowKeybind
#  (native), GetInputCategory(SubCategory) (a W_SettingSubCategory with ShowInputCategories = True per distinct SubCategory text, added to KeybindList
#  with padding (0, 4, 0, 0)), then AddActionKeybind(DisplayName, KeybindName) / AddAxisKeybind(DisplayName, KeybindName, AxisValue). Afterwards every
#  action / axis mapping of the project that no row covered gets an entry in a category "Add Me to DT_Keybinds" / "{MISSING_DT_KEYBINDS_ENTRY}":
#  DefaultInput.ini has none (every ActionName / AxisName is a KeybindName of the table).
ST_INPUT_INI = _st_os.path.join(ROOT, "ui_logic", "config", "DefaultInput.ini")
ST_GAME_INI = _st_os.path.join(ROOT, "ui_logic", "config", "DefaultGame.ini")
_st_cache = {}


def _st_mappings():
    """ActionMappings / AxisMappings of DefaultInput.ini, in file order: ('action'|'axis', name, scale, key). (BaseInput.ini of the engine defines none;
    DefaultInput.ini removes none: checked.)"""
    if "map" not in _st_cache:
        out = []
        for line in read_text(ST_INPUT_INI).splitlines():
            m = _st_re.match(r"\+?(ActionMappings|AxisMappings)=\((.*)\)\s*$", line)
            if not m:
                continue
            d = dict(_st_re.findall(r'(\w+)=("[^"]*"|[^,)]+)', m.group(2)))
            if m.group(1) == "ActionMappings":
                out.append(("action", d["ActionName"].strip('"'), None, d["Key"]))
            else:
                out.append(("axis", d["AxisName"].strip('"'), float(d["Scale"]), d["Key"]))
        _st_cache["map"] = out
    return _st_cache["map"]


def _st_icon_sets():
    """[(tag, {key: '/Game/...'})] = AutoSettingsInputProjectConfig.KeyIconSets of DefaultGame.ini, in file order."""
    if "icons" not in _st_cache:
        out = []
        for line in read_text(ST_GAME_INI).splitlines():
            m = _st_re.match(r'\+KeyIconSets=\(Tags=\(GameplayTags=\(\(TagName="([^"]+)"\)\)\),IconMap=\((.*)\)\)\s*$', line)
            if m:
                out.append((m.group(1), dict(_st_re.findall(r'\((\w+),\s*"([^"]+)"\)', m.group(2)))))
        _st_cache["icons"] = out
    return _st_cache["icons"]


def _st_key_icon(key):
    """KeyLabel::GetIcon (AutoSettingsInput, native): picture of a key from KeyIconSets. A StyledKeyLabel on PC keeps its class-default IconTags (empty);
    taken as 'the first KeyIconSets entry that lists the key' (gamepad keys -> the Icons.Xbox set, keyboard / mouse keys -> the Icons set)."""
    for tag, icons in _st_icon_sets():
        if key in icons:
            _st_note("keyicon", "AutoSettingsInput KeyLabel::GetIcon (native): with the class-default empty IconTags the first KeyIconSets entry that lists "
                                "the key is used (gamepad keys: Icons.Xbox, keyboard / mouse keys: Icons)")
            return icons[key]
    return None


def _st_is_gamepad(key):
    return key.startswith("Gamepad_")   # KeyGroups of DefaultGame.ini: KeyGroup.Gamepad = bUseGamepadKeys, KeyGroup.KeyboardMouse = bUseNonGamepadKeys


def _st_keybind_keys(kb):
    """Keys bound to a keybind row, as [kbm 0, kbm 1, gamepad 0, gamepad 1] (None = nothing bound): AddActionKeybind / AddAxisKeybind create four
    mappings (MappingGroup 0 / 1 of KeyGroup.KeyboardMouse in InputRow.Content1 / Content2_1, of KeyGroup.Gamepad in Content2 / Content2_2); the
    n-th mapping of a KeyGroup shows the n-th key of that group bound to the action (axis: with the row's scale). Key=None = unbound."""
    name = kb.get("KeybindName")
    if kb.get("KeybindType", "Action") == "Axis":
        keys = [k for kind, n, scale, k in _st_mappings() if kind == "axis" and n == name and abs(scale - float(kb.get("AxisValue", 1.0))) < 1e-6]
    else:
        keys = [k for kind, n, scale, k in _st_mappings() if kind == "action" and n == name]
    keys = [k for k in keys if k != "None"]
    kbm = [k for k in keys if not _st_is_gamepad(k)]
    pad = [k for k in keys if _st_is_gamepad(k)]
    _st_note("keymap", "AutoSettingsInput ActionMapping / AxisMapping / KeyLabel (native): the n-th mapping of a KeyGroup shows the n-th key of that group "
                       "bound to the action in DefaultInput.ini (file order); a slot without a key shows an empty bind button")
    return [(kbm + [None, None])[0], (kbm + [None, None])[1], (pad + [None, None])[0], (pad + [None, None])[1]]


def _st_keybind_rows():
    out = []
    for name, row in data_table("DT_KeybindSettings").items():
        # ShouldShowKeybind (KeybindSettingFunctionLibrary, native): taken as not hidden, not development only, platform allowed
        if row.get("bHiddenKeybind") or row.get("bDevelopmentOnly"):
            continue
        if row.get("RestrictToPlatforms") and ST_PLATFORM not in row["RestrictToPlatforms"]:
            continue
        out.append(row)
    return out


def _st_keybind_children(r):
    cats = {}
    for row in _st_keybind_rows():
        cats.setdefault(_st_text(row.get("SubCategory", "")), []).append(row)
    return [created_widget(ST_SUBCATEGORY, "KeybindCategory_%d" % n, inst={"CategoryText": title, "ShowInputCategories": True, "_keybinds": rows},
                           slot={"padding": "(Left=0.000000,Top=4.000000,Right=0.000000,Bottom=0.000000)"})
            for n, (title, rows) in enumerate(cats.items())]


def _st_input_slot(index):
    """InputRow.Content1 / Content2_1 / Content2 / Content2_2 <- a StyledActionMapping / StyledAxisMapping. The root of both is their BindCaptureButton
    (RootWidget in StyledActionMapping.class.t3d), so the button is created directly; its NamedSlotBindings(Content) = the ActionLabel / AxisLabel."""
    def children(r):
        kb = r.inst.get("_kb")
        if kb is None:
            return []
        key = _st_keybind_keys(kb)[index]
        return [created_widget(ST_INPUT + "StyledBindCaptureButton", "BindCapture_%d" % index,
                               inst={"_key": key, "_axis": kb.get("KeybindType", "Action") == "Axis"})]
    return children


def _st_bind_button_content(r):
    """StyledBindCaptureButton.Content <- the mapping's label (NamedSlotBindings of StyledActionMapping / StyledAxisMapping)."""
    key = r.inst.get("_key")
    if key and r.inst.get("_axis"):
        return [created_widget(ST_INPUT + "StyledAxisLabel", "AxisLabel", inst={"_key": key})]
    return [created_widget(ST_INPUT + "StyledActionLabel", "ActionLabel", inst={"_key": key})]


def _st_key_container(r):
    """StyledActionLabel.KeyContainer <- one StyledKeyLabel per key of the mapping (AutoSettingsInput ActionLabel::UpdateLabel, native)."""
    key = r.inst.get("_key")
    return [created_widget(ST_INPUT + "StyledKeyLabel", "KeyLabel", inst={"_stkey": key})] if key else []


def _st_axis_key(r):
    return {"_stkey": r.inst.get("_key")}


def _st_rule_input_row(r, inst, e, p):
    # InputRow.PreConstruct (InputRow.txt block 58): Keybind_Text.SetText(ToUpper(Label)) when Label is not empty
    if e["name"] == "Keybind_Text" and inst.get("Label"):
        p = dict(p, text=inst["Label"].upper())
    return p


def _st_rule_key_label(r, inst, e, p):
    # StyledKeyLabel.UpdateKeyLabel (StyledKeyLabel.txt blocks 54 / 242 / 1219): a key with a picture shows IconImage (brush = GetIconBrush: DrawAs Image,
    # size 36 x 36, tint white, picture from KeyIconSets) and hides LabelText; GetIconVisibility / GetDisplayNameVisibility are native
    key = inst.get("_stkey")   # only labels this file creates (W_Keybind's own StyledKeyLabel has a design-time Key and is handled by the core)
    if key is None:
        return p
    icon = _st_key_icon(key)
    if e["name"] == "IconImage" and icon:
        brush = ('(DrawAs=Image,Tiling=NoTile,ImageSize=(X=36.000000,Y=36.000000),Margin=(Left=0,Top=0,Right=0,Bottom=0),'
                 'TintColor=(SpecifiedColor=(R=1,G=1,B=1,A=1),ColorUseRule=UseColor_Specified),ResourceObject="/Script/Engine.Texture2D\'%s\'")' % icon)
        p = dict(p, brush=brush, runtime_visibility="SELF_HIT_TEST_INVISIBLE")
    elif e["name"] == "LabelText":
        p = dict(p, runtime_visibility="COLLAPSED" if icon else "SELF_HIT_TEST_INVISIBLE")
        if not icon:
            missing.add("key %s has no picture in KeyIconSets: its text comes from EKeys display names (InputCore, not in engine_src)" % key)
    return p


# ---------------------------------------------------------------- chrome of W_SettingsMenu
def _st_own_build():
    """True when the asset being built is one of the settings screens: the rules for widgets other screens share (W_MainMenuButton, W_MenuTitleBig)
    only act then, so they cannot change another agent's board."""
    return any("W_SettingsMenu" in a or "W_SettingsPage" in a for a in _st_sys.argv)


def _st_rule_menu_button(r, inst, e, p):
    # W_MainMenuButton.PreConstruct (W_MainMenuButton.txt blocks 15 / 368 / 283 / 557): ButtonLabelText.SetText(ToUpper(ButtonText)),
    # label and icon colour = DefaultTextColor, IconImage <- Icon (SetBrushFromTexture, HitTestInvisible) or Hidden when there is no Icon
    if not _st_own_build():
        return p
    text = inst.get("ButtonText")
    color_ = inst.get("DefaultTextColor") or default_value("/Game/Blueprints/Widgets/MenuSystem/W_MainMenuButton", "DefaultTextColor")
    if e["name"] == "ButtonLabelText" and text is not None:
        t = _st_text(text) if "(" in text or text.startswith("LOCTABLE") else text.strip('"')
        p = dict(p, text=(_st_text(text) if text.startswith(("LOCTABLE", "NSLOCTEXT")) else (_st_re.sub(r'^INVTEXT\("(.*)"\)$', r"\1", text))).upper(),
                 color_and_opacity="(SpecifiedColor=%s,ColorUseRule=UseColor_Specified)" % color_)
    elif e["name"] == "IconImage":
        icon = (inst.get("Icon") or "").strip('"')
        if icon:
            m = _st_re.search(r"'(/Game/[^']+)'", icon)
            p = dict(p, visibility="HIT_TEST_INVISIBLE", color_and_opacity=color_)
            if m:
                p["brush"] = swap_resource(p["brush"], m.group(1))
    return p


def _st_rule_title_big(r, inst, e, p):
    # W_MenuTitleBig.PreConstruct (W_MenuTitleBig.txt block 10): BigTitle.SetText(ToUpper(TitleText))
    if _st_own_build() and e["name"] == "BigTitle" and inst.get("TitleText") is not None:
        t = inst["TitleText"]
        p = dict(p, text=(_st_text(t) if t.startswith(("LOCTABLE", "NSLOCTEXT")) else t).upper())
    return p


def _st_menu_title(r):
    """W_SettingsMenu.UncheckAllTabs (W_SettingsMenu.txt block 826): W_MenuTitleBig.TitleText = Format("{SetttingMenu} - {SettingPage}") with SetttingMenu =
    menu_settings and SettingPage = the tab's name by SettingsPanelMode; BigTitle.SetText(TitleText); the title widget's own PreConstruct (ToUpper) runs
    when its Slate widget is built, after OnInitialized."""
    page = [k for k, v in ST_PAGES.items() if v[1] == _st_active_tab()][0]
    return {"TitleText": "%s - %s" % (loctable('LOCTABLE("/Game/StringTables/StringTable_MenuText.StringTable_MenuText", "menu_settings")'),
                                      loctable('LOCTABLE("/Game/StringTables/StringTable_MenuText.StringTable_MenuText", "%s")' % ST_PAGES[page][3]))}


def _st_css_text(t):
    """Text for a CSS content string: backslash and quote escaped, a line break becomes the CSS escape for a line feed."""
    return t.replace("\\", "\\\\").replace('"', '\\"').replace(chr(13), "").replace(chr(10), "\\A ")


def _st_hover_description(r, row, element):
    """Hovering a SettingRow shows its setting in the description panel (W_SettingSubCategory.AddSetting binds the row's UpdateSettingDisplay to
    W_SettingsPage.DisplayDescrChanged -> W_SettingsMenu.DisplayDescrUpdated / OnSettingHovered, W_SettingsMenu.txt block 4227: Title = DisplayName,
    Description = DisplayDescription, SampleImage = DisplayImage, RefreshDisplay, SetVisibility(SelfHitTestInvisible)). Drawn as stylesheet rules on the row's
    hover: the panel's three elements stay hidden until a row is hovered (a row without a description / picture hides that element, RefreshDisplay)."""
    if "/* settings description */" not in r.rules:
        r.rules.append("/* settings description */")
        scope = '[data-w="W_DescriptiveSettingDisplay"]'
        r.rules.append('%s [data-w="DisplayTextLabel"],%s [data-w="DisplayDescText"]{display:none !important}' % (scope, scope))
        r.rules.append('%s [data-w="VerticalBox_136"]>div:has(>[data-w="Image_172"]){display:none !important}' % scope)
    sel = '[data-ab]:has([data-w="%s"]:hover) [data-w="W_DescriptiveSettingDisplay"]' % element
    title = _st_text(row.get("DisplayName", ""))
    desc = _st_text(row.get("DisplayDescription", ""))
    r.rules.append('%s [data-w="DisplayTextLabel"]{display:block !important}' % sel)
    r.rules.append('%s [data-w="DisplayTextLabel"]::after{content:"%s"}' % (sel, _st_css_text(title)))
    if desc:
        r.rules.append('%s [data-w="DisplayDescText"]{display:block !important}' % sel)
        r.rules.append('%s [data-w="DisplayDescText"]::after{content:"%s"}' % (sel, _st_css_text(desc)))
    image = row.get("DisplayImage")
    if image:
        local = texture_path("/Script/Engine.Texture2D'%s'" % image)
        if local:
            r.rules.append('%s [data-w="VerticalBox_136"]>div:has(>[data-w="Image_172"]){display:flex !important}' % sel)
            r.rules.append('%s [data-w="Image_172"]{display:block !important;background-image:url(%s);background-size:100%% 100%%;background-repeat:no-repeat}' % (
                sel, r.assets.url(local, "image")))


def _st_rule_description(r, inst, e, p):
    # W_DescriptiveSettingDisplay.Construct -> RefreshDisplay (W_DescriptiveSettingDisplay.txt blocks 30-650): empty Title -> DisplayTextLabel Collapsed,
    # empty Description -> DisplayDescText Collapsed, no SampleImage -> Image_172 Collapsed (nothing hovered yet)
    if e["name"] in ("DisplayTextLabel", "DisplayDescText"):
        p = dict(p, text="")   # the hovered setting's texts are put in by the stylesheet rules of _st_hover_description
    return p


def _st_rule_special_button(r, inst, e, p):
    # Button_SpecialImageButton.PreConstruct (Button_SpecialImageButton.txt blocks 15 / 54 / 155): BackgroundImage valid -> BG_Image.SetBrushFromTexture;
    # DisplayText not empty -> MainText.SetText(DisplayText) + SetColorAndOpacity(TextColor)
    if e["name"] == "BG_Image" and inst.get("BackgroundImage"):
        m = _st_re.search(r"'(/Game/[^']+)'", inst["BackgroundImage"])
        if m:
            p = dict(p, brush=swap_resource(p["brush"], m.group(1)))
    elif e["name"] == "MainText" and inst.get("DisplayText"):
        p = dict(p, text=_st_text(inst["DisplayText"]))
        tc = inst.get("TextColor") or default_value("/Game/SettingsMenu_MP/UI/Button_SpecialImageButton", "TextColor")
        if tc:
            p["color_and_opacity"] = "(SpecifiedColor=%s,ColorUseRule=UseColor_Specified)" % tc
    return p


_st_chain("W_SettingSubCategory", _st_rule_subcategory)
_st_chain("SettingRow", _st_rule_setting_row)
_st_chain("DefaultCheckBoxSetting", _st_rule_checkbox)
_st_chain("StyledSliderSetting", _st_rule_slider)
_st_chain("StyledComboBoxSetting", _st_rule_combo)
_st_chain("StyledRadioButton", _st_rule_radio_button)
_st_chain("InputRow", _st_rule_input_row)
_st_chain("StyledKeyLabel", _st_rule_key_label)
_st_chain("Button_SpecialImageButton", _st_rule_special_button)
_st_chain("W_MainMenuButton", _st_rule_menu_button)
_st_chain("W_MenuTitleBig", _st_rule_title_big)
_st_chain("W_DescriptiveSettingDisplay", _st_rule_description)

for _page, (_table, _idx, _mode, _key) in ST_PAGES.items():
    if _table:
        RUNTIME_CHILDREN[(_page, "SettingsList")] = _st_make_page_children(_page)
RUNTIME_CHILDREN[("W_SettingsPage_Keybinds", "KeybindList")] = _st_keybind_children
for _i, _slot in enumerate(("Content1", "Content2_1", "Content2", "Content2_2")):
    RUNTIME_CHILDREN[("InputRow", _slot)] = _st_input_slot(_i)
RUNTIME_CHILDREN[("StyledBindCaptureButton", "Content")] = _st_bind_button_content
RUNTIME_CHILDREN[("StyledActionLabel", "KeyContainer")] = _st_key_container
RUNTIME_INST[("StyledAxisLabel", "KeyLabel")] = _st_axis_key
RUNTIME_CHILDREN[("W_SettingSubCategory", "VerticalBox_21")] = _st_category_rows
RUNTIME_CHILDREN[("SettingRow", "SettingContent")] = _st_row_content
RUNTIME_CHILDREN[("HorizontalRadioSelect", "ButtonContainer")] = _st_radio_buttons
RUNTIME_INST[("DefaultRadioSelectSetting", "RadioSelect")] = _st_radio_options
RUNTIME_INST[("W_SettingsMenu", "W_MenuTitleBig")] = _st_menu_title

# Tab icons: UncheckAllTabs colours every tab's icon (child 0 of the check box) inactive, then the icon of the active tab (SettingsPanelMode) active
# (W_SettingsMenu.txt blocks 667 / 2913: LinearColor (0.074214, 0.212231, 0.187821) / (0.262251, 1, 0.964687)).
for _n, _icon in enumerate(ST_TAB_ICONS):
    RUNTIME_PROPS[("W_SettingsMenu", _icon)] = {"color_and_opacity": "(R=0.262251,G=1,B=0.964687,A=1)" if _n == _st_active_tab()
                                                   else "(R=0.074214,G=0.212231,B=0.187821,A=1)"}
# Construct (W_SettingsMenu.txt block 45): IsReleaseMode -> W_DevSettings Collapsed; block 3902: IsConsoleBuild -> Checkbox_Graphics Collapsed (PC: visible)
RUNTIME_VISIBILITY[("W_SettingsMenu", "W_DevSettings")] = "COLLAPSED"
