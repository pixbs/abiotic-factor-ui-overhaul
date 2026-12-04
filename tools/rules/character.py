# Rules of the agent `character` (character creation: /Game/Blueprints/Widgets/TraitSelect, W_MainMenu_CustomizeCharacter and what it creates,
# W_PlayerCharacterManagement). Runs inside tools/build_design.py's namespace (see load_rule_files()). Keys are (widget short name, element name)
# of widgets only these screens use (W_Character_*, W_Customization*), so nothing here changes another screen.
#
# Generator hooks used: check-box props `_checked` / `_group` written by INSTANCE_RULES,
# SizeBox MinDesired*, SLOT_RULES / INHERIT_TREE (shared with the `menu` agent), UGRID_STATIC (design-time children of a UniformGridPanel are real content),
# RUNTIME_PASSIVE (visible-but-not-hit-testable canvas children), RetainerBox, instance variables for element tooltips, ScaleBox ScaleToFit by width and height
# (text_fit).
# Helper names are prefixed _chr_ / _CHR_ because every rule file runs in one shared namespace.
# STATE (written into every board title): a brand-new player who opens the screen for the first time, class defaults, nothing chosen.
#   Abiotic_GameInstance / Abiotic_SettingsSave defaults: no popup seen yet (UIPopupsSeen empty), HasCreatedACharacter false.
#   W_Character_Trait_Selection defaults (ui_source/Blueprints/Widgets/TraitSelect/W_Character_Trait_Selection.defaults.t3d):
#   Selected_Job = NoPhD, Starting Trait Points = 0, EnteredAmnesiaThreshold = False, InitialJobSelect = False; sandbox BonusPerkPoints = 0
#   (DT_SandboxOptions row BonusPerkPoints DefaultValue, ui_logic/_data/DT_SandboxOptions.json).
import re as _chr_re

_CHR_TS = "/Game/Blueprints/Widgets/TraitSelect/"
_CHR_PHD_ROW = _CHR_TS + "W_Character_Trait_PhDRow"
_CHR_TRAIT_ROW = _CHR_TS + "W_Character_Trait_SelectionRow"
_CHR_SKILL_ROW = _CHR_TS + "W_Character_Trait_SkillRow"
_CHR_PIP = "/Game/Blueprints/Widgets/W_PlayerSkill_TraitSummaryPip"


def _chr_text(raw):
    """Text value of a data table / .t3d field -> English string (None when it cannot be read).
    LOCTABLE("<table>", "<key>") | NSLOCTEXT("ns", "key", "text") | INVTEXT("text")."""
    if raw is None:
        return None
    raw = str(raw).strip()
    if raw.startswith("LOCTABLE"):
        return loctable(raw)
    m = _chr_re.match(r'(?:NSLOCTEXT\("[^"]*",\s*"[^"]*",\s*|INVTEXT\()"((?:[^"\\]|\\.)*)"\)$', raw, _chr_re.S)
    if not m:
        return None
    return _chr_re.sub(r"\\(.)", lambda k: "\n" if k.group(1) == "n" else k.group(1), m.group(1))


def _chr_rowname(raw):
    m = _chr_re.search(r'RowName="([^"]*)"', raw or "")
    return m.group(1) if m else (raw or None)


def _chr_color(r, g, b, a=1.0):
    return "(SpecifiedColor=(R=%g,G=%g,B=%g,A=%g),ColorUseRule=UseColor_Specified)" % (r, g, b, a)


# ------------------------------------------------------------------------------------------------ data the code reads
# GetAllPhDRowHandles / GetAllTraitRowHandles / GetAllSkillRowHandles (native: PhDHandleFunctionLibrary, TraitHandleFunctionLibrary,
# SkillHandleFunctionLibrary; the bodies are not readable) are taken as the row names of DT_PhDs / DT_Traits / DT_Skills in table order.
# GetPhDRow / GetTraitRow / GetAnyTraitRow = the row of that table (CDT_AllTraits is the composite of DT_PhDs + DT_Traits).
_CHR_ASSUMPTION = ("PhDHandleFunctionLibrary::GetAllPhDRowHandles / TraitHandleFunctionLibrary::GetAllTraitRowHandles / "
                 "SkillHandleFunctionLibrary::GetAllSkillRowHandles (native, body not readable): taken as the row names of DT_PhDs / DT_Traits / "
                 "DT_Skills in table order; GetPhDRow / GetTraitRow / GetAnyTraitRow: the row of that table")


def _chr_avail(row):
    # AvailableOnStart: the table export omits values equal to the struct default; rows with an explicit false exist (Trait_FormerGuard ...),
    # so the default is true
    return row.get("AvailableOnStart", True) is not False


def _chr_bonus_points():
    # SandboxOptionSubsystem::GetSandboxOption_Int(BonusPerkPoints) (native): the option's DefaultValue (assumed: no changed sandbox settings)
    assumptions.add("SandboxOptionSubsystem::GetSandboxOption_Int (native): taken as DT_SandboxOptions.DefaultValue of the row (no changed sandbox settings)")
    row = data_table("DT_SandboxOptions").get("BonusPerkPoints", {})
    return int(float(row.get("DefaultValue", 0) or 0))


def _chr_job_list():
    """W_Character_Job_Selection.Construct (W_Character_Job_Selection.txt ubergraph blocks 1004 / 1039 / 1082 / 91 / 230 / 446 / 469): for every handle of
    GetAllPhDRowHandles whose row is valid and AvailableOnStart: a W_Character_Trait_PhDRow (JobRow, ParentTraitSelect) added to Scrollbox_PhDs;
    rows that are not AvailableOnStart are made only when InitialJobSelect (class default False) AND HardcoreMode AND AllowIronMode (blocks 873-999).
    The row made for array index 0 gets SetCheckedState(Checked) and Select() (block 780)."""
    assumptions.add(_CHR_ASSUMPTION)
    out = []
    for i, (name, row) in enumerate(data_table("DT_PhDs").items()):
        if not _chr_avail(row):
            continue
        out.append((i, name, row))
    return out


def _chr_job_row_children(r):
    return [created_widget(_CHR_PHD_ROW, "PhDRow_%d" % i, inst={"JobRow": name, "_selected": i == 0}) for i, name, row in _chr_job_list()]


def _chr_trait_rows(positive):
    """W_Character_Trait_Selection.Construct (ubergraph blocks 3353 / 2263 / 2286 / 2425 / 2641 / 2660): for every handle of GetAllTraitRowHandles whose
    row is valid and AvailableOnStart a W_Character_Trait_SelectionRow (TraitRowName, ParentTraitSelect) is added to Scrollbox_AvailableTraits_Pos
    when PointCost > 0, else to Scrollbox_AvailableTraits_Neg."""
    assumptions.add(_CHR_ASSUMPTION)
    out = []
    for i, (name, row) in enumerate(data_table("DT_Traits").items()):
        if not _chr_avail(row):
            continue
        if (int(row.get("PointCost", 0) or 0) > 0) == positive:
            out.append(created_widget(_CHR_TRAIT_ROW, "TraitRow_%d" % i, inst={"TraitRowName": name}))
    return out


def _chr_summary(job, traits=()):
    """UpdateCharacterStatSummary (W_Character_Trait_Selection.txt, function listing; ubergraph-free): TraitsIncludingJob = [Selected_Job] + keys(TraitsAndPoints);
    for every entry with a non-empty TraitSkillModification map, for every (skill, amount) in map order: the skill row whose SkillType == key
    (GetAllSkillRowHandles order); a line with the same DisplayName (case-insensitive) exists -> UpdateValue(+amount), else a W_Character_Trait_SkillRow
    (Text = DisplayName, Amount, BGColorA = Temp_bool_Variable_2 flipped before each created line, so true, false, true ...) is added to VBox_StartingStats."""
    lines = []   # [name, amount]
    skills = {row.get("SkillType"): row for row in data_table("DT_Skills").values()}
    for t in [job] + list(traits):
        row = data_table("CDT_AllTraits").get(t)
        for key, amount in ((row or {}).get("TraitSkillModification") or {}).items():
            srow = skills.get(key)
            if srow is None:
                continue
            name = _chr_text(srow.get("DisplayName"))
            for ln in lines:
                if ln[0].lower() == (name or "").lower():
                    ln[1] += amount
                    break
            else:
                lines.append([name, amount])
    return lines


def _chr_summary_children(r):
    out, flip = [], False
    for n, (name, amount) in enumerate(_chr_summary("NoPhD")):
        flip = not flip
        out.append(created_widget(_CHR_SKILL_ROW, "SkillLine_%d" % n, inst={"Text": name, "Amount": amount, "BGColorA": flip}))
    return out


def _chr_pips(r):
    """W_Character_Trait_SkillRow.SetAmountValueText (W_Character_Trait_SkillRow.txt, ubergraph-free function listing, blocks 503 / 652 / 657):
    HBox_Pips.ClearChildren, then for i = 0 .. Amount-1 a W_PlayerSkill_TraitSummaryPip (PipIndex = i) added to HBox_Pips and SetPipState(1.0, False)."""
    amount = int((r.inst or {}).get("Amount", 0))
    return [created_widget(_CHR_PIP, "TPip_%d" % i, inst={"PipIndex": i}) for i in range(amount)]


# ------------------------------------------------------------------------------------------------ instance rules
def _chr_rule_phd_row(r, inst, e, p):
    """W_Character_Trait_PhDRow.Construct (W_Character_Trait_PhDRow.txt, ubergraph blocks 1719 / 1847 / 2873 / 2952 / 2214): GetPhDRow(JobRow) valid ->
    JobData = row; JobText.SetText(TraitName); CostCountText.SetText(PointCost) (stays Hidden: nothing shows it); LoadAsset(TraitIcon) ->
    PhDIcon.SetBrushFromTexture + SetVisibility(4) and JobText.SetVisibility(4).
    The first row (array index 0) got SetCheckedState(Checked) + Select() (Select, block 2649: Selected = true, GlowImage.SetVisibility(4)); the check boxes of
    the set are exclusive (Select unchecks every other row, block 608-1035; clicking the checked row sets it Checked again, block 2291/2372)."""
    row = data_table("DT_PhDs").get(inst.get("JobRow"))
    if row is None:
        return p
    name = e["name"]
    if name == "JobText":
        t = _chr_text(row.get("TraitName"))
        p = dict(p, text=t if t is not None else p.get("text"), visibility="SELF_HIT_TEST_INVISIBLE")
    elif name == "CostCountText":
        p = dict(p, text=str(int(row.get("PointCost", 0) or 0)))
    elif name == "PhDIcon" and row.get("TraitIcon"):
        p = dict(p, visibility="SELF_HIT_TEST_INVISIBLE", brush=swap_resource(p["brush"], row["TraitIcon"]))
    elif name == "SelectionCheckbox":
        p = dict(p, _checked=bool(inst.get("_selected")), _group=r.pfx + "jobrows")
    elif name == "GlowImage" and inst.get("_selected"):
        p = dict(p, visibility="SELF_HIT_TEST_INVISIBLE")
    return p


def _chr_rule_trait_row(r, inst, e, p):
    """W_Character_Trait_SelectionRow.Construct (W_Character_Trait_SelectionRow.txt, ubergraph blocks 425 / 553 / 1862): GetTraitRow(TraitRowName) valid ->
    TraitData = row; TraitNameText.SetText(TraitName); TraitNameText and PointCountText colour (0, 0.569388, 1) when PointCost >= 0 else
    (1, 0.005182, 0.057805); PointCountText.SetText(PointCost > 0 ? "-" + IntToString(cost) : "+" + RightChop(IntToString(cost), 1))
    (positive traits cost points: "-5"; negative traits give points: "+4"); LoadAsset(TraitIcon) -> TraitIcon.SetBrushFromTexture and Name / Icon / Count
    SetVisibility(4). TraitCheckbox starts unchecked, GlowImage Hidden (toggled by the check box event, blocks 1991 / 2098)."""
    row = data_table("DT_Traits").get(inst.get("TraitRowName"))
    if row is None:
        return p
    cost = int(row.get("PointCost", 0) or 0)
    col = _chr_color(0.0, 0.569388, 1.0) if cost >= 0 else _chr_color(1.0, 0.005182, 0.057805)
    name = e["name"]
    if name == "TraitNameText":
        t = _chr_text(row.get("TraitName"))
        p = dict(p, text=t if t is not None else p.get("text"), color_and_opacity=col, visibility="SELF_HIT_TEST_INVISIBLE")
    elif name == "PointCountText":
        s = str(cost)
        p = dict(p, text=("-" + s) if cost > 0 else ("+" + s[1:]), color_and_opacity=col, visibility="SELF_HIT_TEST_INVISIBLE")
    elif name == "TraitIcon" and row.get("TraitIcon"):
        p = dict(p, visibility="SELF_HIT_TEST_INVISIBLE", brush=swap_resource(p["brush"], row["TraitIcon"]))
    elif name == "TraitCheckbox":
        p = dict(p, _checked=False)
    return p


def _chr_rule_skill_row(r, inst, e, p):
    """W_Character_Trait_SkillRow.Construct (W_Character_Trait_SkillRow.txt, ubergraph block 29): BG.SetColorAndOpacity(SelectColor(A = (0.033221, 0.072917, 0.072917),
    B = (0.061698, 0.135417, 0.135417), bPickA = BGColorA)); MainText.SetText(Text); SetAmountValueText: Amount != 0 -> CountText = Format(hud_skillrank_number, Amount),
    else empty."""
    name = e["name"]
    if name == "BG":
        c = (0.033221, 0.072917, 0.072917) if inst.get("BGColorA") else (0.061698, 0.135417, 0.135417)
        p = dict(p, color_and_opacity="(R=%g,G=%g,B=%g,A=1)" % c)
    elif name == "MainText" and inst.get("Text") is not None:
        p = dict(p, text=inst["Text"])
    elif name == "CountText":
        fmt = loctable('LOCTABLE("/Game/StringTables/StringTable_HUD.StringTable_HUD", "hud_skillrank_number")')
        amount = int(inst.get("Amount", 0))
        p = dict(p, text=fmt.replace("{0}", str(amount)) if (fmt and amount != 0) else "")
    return p


def _chr_rule_trait_summary_pip(r, inst, e, p):
    """W_PlayerSkill_TraitSummaryPip.SetPipState(Percentage = 1, Disabled = False) (W_PlayerSkill_TraitSummaryPip.txt, block 423, Percentage >= 1): PipBorder
    Hidden(2); SkillProgressBar Visible(0), SetPercent(1), SetFillColorAndOpacity(0.262251, 1, 0.964687)."""
    if e["name"] == "PipBorder":
        p = dict(p, visibility="HIDDEN")
    elif e["name"] == "SkillProgressBar":
        p = dict(p, visibility="VISIBLE", percent=1.0, fill_color_and_opacity="(R=0.262251,G=1,B=0.964687,A=1)")
    return p


INSTANCE_RULES["W_Character_Trait_PhDRow"] = _chr_rule_phd_row
INSTANCE_RULES["W_Character_Trait_SelectionRow"] = _chr_rule_trait_row
INSTANCE_RULES["W_Character_Trait_SkillRow"] = _chr_rule_skill_row
INSTANCE_RULES["W_PlayerSkill_TraitSummaryPip"] = _chr_rule_trait_summary_pip

RUNTIME_CHILDREN[("W_Character_Job_Selection", "Scrollbox_PhDs")] = _chr_job_row_children
RUNTIME_CHILDREN[("W_Character_Trait_Selection", "Scrollbox_AvailableTraits_Pos")] = lambda r: _chr_trait_rows(True)
RUNTIME_CHILDREN[("W_Character_Trait_Selection", "Scrollbox_AvailableTraits_Neg")] = lambda r: _chr_trait_rows(False)
RUNTIME_CHILDREN[("W_Character_Trait_Selection", "VBox_StartingStats")] = _chr_summary_children
RUNTIME_CHILDREN[("W_Character_Trait_SkillRow", "HBox_Pips")] = _chr_pips

# ------------------------------------------------------------------------------------------------ values code writes into widgets that are in the tree
# W_Character_Trait_Selection.Construct (ubergraph block 3026): W_Character_Job_Selection.ParentTraitSelectMenu = Self; UpdateJobSummary ->
# W_Character_JobSummary.RefreshSummary(Selected_Job) with Selected_Job = class default NoPhD.
RUNTIME_INST[("W_Character_Trait_Selection", "W_Character_JobSummary")] = lambda r: {
    "JobData": _chr_rowname(default_value(_CHR_TS + "W_Character_Trait_Selection", "Selected_Job")) or "NoPhD"}


def _chr_job_skills_text(job):
    """PhDRow.PopulateTooltipInfo (W_Character_Trait_PhDRow.txt, function listing, blocks 5 / 223 / 334-1580): TooltipString = "" ; for every entry of the job's
    TraitSkillModification map in map order (index i): find the DT_Skills row whose SkillType == key (loop over GetAllSkillRowHandles) ->
    TooltipString = TooltipString + (i == 0 ? "" : "\\n") + "+" + IntToString(value) + " " + DisplayName.  Select() hands it to
    W_Character_Job_Selection.UpdateSelectedJobInfo(JobData, TooltipString) which shows it in CurrentJobSkillsText (when it is not empty after removing spaces,
    else menu_traitselect_blankslate)."""
    row = data_table("DT_PhDs").get(job) or {}
    skills = {s.get("SkillType"): s for s in data_table("DT_Skills").values()}
    text = ""
    for i, (key, value) in enumerate((row.get("TraitSkillModification") or {}).items()):
        srow = skills.get(key)
        text = text + ("" if i == 0 else "\n") + "+%d %s" % (value, _chr_text((srow or {}).get("DisplayName")) or "")
    if not text.replace(" ", ""):
        text = loctable('LOCTABLE("/Game/StringTables/StringTable_MenuText.StringTable_MenuText", "menu_traitselect_blankslate")') or ""
    return text


def _chr_rule_job_selection(r, inst, e, p):
    """W_Character_Job_Selection.UpdateSelectedJobInfo (W_Character_Job_Selection.txt, function listing), called by the first row's Select():
    CurrentJobTitle_Text = JobData.TraitName; CurrentJobDescText = TraitDescription; StartingPointsCountText = IntToString(PointCost + BonusPerkPoints)
    (then Select() overwrites it with the FinalPoints of ChangeTraitPoints = job cost + bonus + forced traits); CurrentJobSkillsText = skills text;
    Image_JobIcon = TraitIcon; LoadAndDisplayJobBanner(DT_JobBanners row of LastSelectedJob) -> JobBanner.SetBrushFromTexture."""
    job = "NoPhD" if not _chr_job_list() else next((n for i, n, _r in _chr_job_list() if i == 0), None)
    row = data_table("DT_PhDs").get(job)
    if row is None:
        return p
    name = e["name"]
    if name == "CurrentJobTitle_Text":
        p = dict(p, text=_chr_text(row.get("TraitName")) or p.get("text"))
    elif name == "CurrentJobDescText":
        p = dict(p, text=_chr_text(row.get("TraitDescription")) or p.get("text"))
    elif name == "CurrentJobSkillsText":
        p = dict(p, text=_chr_job_skills_text(job))
    elif name == "StartingPointsCountText":
        p = dict(p, text=str(int(row.get("PointCost", 0) or 0) + _chr_bonus_points() + _chr_forced_points(job)))
    elif name == "Image_JobIcon" and row.get("TraitIcon"):
        p = dict(p, brush=swap_resource(p["brush"], row["TraitIcon"]))
    elif name == "JobBanner":
        banner = data_table("DT_JobBanners").get(job)
        if banner and banner.get("Texture2D"):
            p = dict(p, brush=swap_resource(p["brush"], banner["Texture2D"]))
    return p


def _chr_forced_points(job):
    """Change Trait Points(IsJobChange = True) (W_Character_Trait_Selection.txt, function listing, blocks 29 / 3042 / 3240 / 3391): TraitsAndPoints.Clear, then every
    TraitsForcedByThisTrait entry of the job row is added with value PointCost * -1; FinalPoints = Starting Trait Points + sum(values)."""
    total = 0
    for f in (data_table("CDT_AllTraits").get(job) or {}).get("TraitsForcedByThisTrait", []) or []:
        total += -1 * int((data_table("CDT_AllTraits").get(_chr_rowname(f)) or {}).get("PointCost", 0) or 0)
    return total


def _chr_points_props():
    """W_Character_Trait_Selection.CalculatePointsAvailable(Selected_Job) (W_Character_Trait_Selection.txt, function listing, blocks 0 / 87 / 1006 / 1166):
    Starting Trait Points = job PointCost + BonusPerkPoints; PointsCount_Text.SetText(Starting Trait Points + FinalPoints) in colour (0, 0.571125, 1) when
    that sum is >= 0 (else (1, 0.005182, 0.057805)); Button_Finish.SetIsEnabled(sum >= 0), label = OriginalText, colour white.
    (Root widget of a board: INSTANCE_RULES do not run for it, so this is RUNTIME_PROPS.)"""
    job = _chr_rowname(default_value(_CHR_TS + "W_Character_Trait_Selection", "Selected_Job")) or "NoPhD"
    row = data_table("CDT_AllTraits").get(job)
    if row is None:
        return None
    total = int(row.get("PointCost", 0) or 0) + _chr_bonus_points() + _chr_forced_points(job)
    return {"text": str(total), "color_and_opacity": _chr_color(0.0, 0.571125, 1.0) if total >= 0 else _chr_color(1.0, 0.005182, 0.057805)}


def _chr_install_root_props():
    props = _chr_points_props()
    if props:
        RUNTIME_PROPS[("W_Character_Trait_Selection", "PointsCount_Text")] = props


INSTANCE_RULES["W_Character_Job_Selection"] = _chr_rule_job_selection
if os.path.exists(os.path.join(DATA_DIR, "CDT_AllTraits.json")) and os.path.exists(os.path.join(DATA_DIR, "DT_SandboxOptions.json")):
    _chr_install_root_props()


# ------------------------------------------------------------------------------------------------ tutorial popups (W_UIPopup_Generic, ManualPlacement)
# W_UIPopup_ParentBP.Construct (ui_logic/cfg/Blueprints/Widgets/Tutorial/W_UIPopup_ParentBP.txt, ubergraph blocks 29 / 43 / 143 / 208 / 10 / 363): with
# ManualPlacement = True and a valid GameInstance.SettingsSaveFile: PopupRow already in SettingsSaveFile.UIPopupsSeen -> Collapsed, else ApplyManualPopup
# (W_UIPopup_Generic.txt: PopupText.SetText(DT_UIPopups row PopupText), SetVisibility(4 SelfHitTestInvisible)).
# STATE of the boards: a new player (settings save exists, UIPopupsSeen empty), so the popup shows. (The class default of SettingsSaveFile is None, which would leave
# the popup Hidden as defined: that is the only difference to a first session.)
for _chr_owner in ("W_Character_Job_Selection", "W_Character_Trait_Selection"):
    RUNTIME_VISIBILITY[(_chr_owner, "W_UIPopup_Generic")] = "SELF_HIT_TEST_INVISIBLE"

_chr_prev_popup_rule = INSTANCE_RULES.get("W_UIPopup_Generic")


def _chr_rule_popup(r, inst, e, p):
    if _chr_prev_popup_rule is not None:
        p = _chr_prev_popup_rule(r, inst, e, p)
    if e["name"] == "PopupText" and inst.get("ManualPlacement") == "True":
        row = data_table("DT_UIPopups").get(_chr_rowname(inst.get("PopupRow")))
        t = _chr_text((row or {}).get("PopupText"))
        if t is not None:
            # WrapTextAt = 469.17 on PopupText wraps the text even though auto_wrap_text is off (SlateTextBlockLayout.cpp:392-403 CalculateWrappingWidth)
            p = dict(p, text=t, auto_wrap_text=True)
    return p


INSTANCE_RULES["W_UIPopup_Generic"] = _chr_rule_popup


# ================================================================================================ appearance customisation (W_MainMenu_CustomizeCharacter)
# STATE (board title): a new player's first visit to the screen in the main menu level (3D character present), PC release build:
#   Construct -> LoadInitialCustomizationSave: no customization save on disk -> a new Abiotic_CustomizationSave (class defaults) + FixCustomizationSave
#   (Abiotic_GameInstance.txt LoadInitialCustomizationSave; Abiotic_CustomizationSave.txt FixCustomizationSave / FixCustomizationValue: every empty value becomes the FIRST row
#   of its table, GetAllAnyCustomizationRowNames(Table)[0]); then (ubergraph block 195) Populate Customization Button Grid(Head = 1, "Head") and
#   Button_Head.ToggleSelectionState(True).  Not derivable: DLC entitlements / achievements / unlocked cosmetics of the player (taken as none), the 3D character.
_CHR_MS = "/Game/Blueprints/Widgets/MenuSystem/"
_CHR_CUST = _CHR_MS + "W_MainMenu_CustomizeCharacter"
_CHR_BTN = _CHR_MS + "W_CustomizationButton"
_CHR_BLANK = _CHR_MS + "W_CustomizationButton_BlankSpace"
# EAnyCustomizationTable (C++ enum, tools/usmap_enum.py EAnyCustomizationTable): index = byte the listings use; table asset DT_Customization_<name>
_CHR_ANY_TABLES = ["Beards", "Belt", "FannyPacks", "HairColor", "HairStyle", "Head", "HeadAccessory", "IDCard", "Labcoats", "LowerBody", "Makeup",
                   "ShirtColor", "Shoes", "Tie", "UpperBody", "Watch"]
# W_MainMenu_CustomizeCharacter.CustomizationCategoryToAnyCustomization (listing block 595 SwitchValue): E_CustomizationCategories value -> EAnyCustomizationTable value
_CHR_CAT_TO_ANY = {0: 0, 1: 5, 2: 4, 3: 3, 4: 0, 5: 1, 6: 6, 7: 10, 8: 14, 9: 9, 10: 12, 11: 13, 12: 15, 13: 11, 14: 2, 15: 8, 16: 7, 17: 0, 18: 0}
# E_CustomizationCategories (Blueprints/Data/E_CustomizationCategories.uasset, kismet-analyzer to-json Names): the instances name NewEnumeratorN, the byte is the index
_CHR_CAT_VALUE = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 9: 9, 10: 10, 11: 11, 12: 12, 13: 13, 16: 14, 17: 15, 18: 16, 19: 17, 20: 18}
# Populate Customization Button Grid (listing blocks 3567-4107): IconZoom per category value, SetDoublePropertyByName(IconZoom, SwitchValue(category))
_CHR_ICON_ZOOM = {0: 1.0, 1: 1.2, 2: 1.0, 3: 1.0, 4: 1.0, 5: 1.3, 6: 1.2, 7: 1.0, 8: 1.0, 9: 1.0, 10: 1.0, 11: 1.1, 12: 1.1, 13: 1.1, 14: 1.0, 15: 1.0, 16: 1.0, 17: 1.0, 18: 1.0}
_CHR_FIRST_CATEGORY = 1          # Construct: Populate Customization Button Grid(byte 1, "Head")
_CHR_FIRST_CATEGORY_NAME = "Head"
_CHR_GRID_COLUMNS = 8            # MaxColumns = 7 and the wrap test is (column + 1 > MaxColumns): columns 0 .. 7


def _chr_table_for(cat):
    return data_table("DT_Customization_" + _CHR_ANY_TABLES[_CHR_CAT_TO_ANY[cat]])


def _chr_option_children(r):
    """Populate Customization Button Grid (W_MainMenu_CustomizeCharacter.txt, function listing, blocks 5 / 87 / 2498 / 2551 / 2747 / 3133 / 3288 / 6481 / 6039):
    UGrid_CategoryOptions.ClearChildren; for every handle of GetAllAnyCustomizationRowHandles(table of the category) (table order) whose row is valid and for which
    IsCustomizationUnlocked? is true a W_CustomizationButton (CustomizationData = row, CustomizationDataRow, CustomizationType = category, IconZoom) is added at
    (CurrentRow, CurrentColumn), then column + 1, or the next row after column 7; ToggleSelectionState(handle == the saved choice); when none matched the first child is
    selected (block 6481 / 6607); a row with fewer than 8 children is filled with W_CustomizationButton_BlankSpace (blocks 6039 / 6275 / 6280).
    IsCustomizationUnlocked? (listing): UnlockedByDefault -> shown; else the DLC entitlement / the achievement / GameInstance.IsCustomizationRowUnlocked decide (taken as none)."""
    cat = _CHR_FIRST_CATEGORY
    table = _chr_table_for(cat)
    shown = [(n, row) for n, row in table.items() if row.get("UnlockedByDefault", True) is not False]
    current = next(iter(table), None)      # FixCustomizationValue: empty Customization_Head -> first row of the table
    out, row_i, col = [], 0, 0
    found = False
    for n, (name, row) in enumerate(shown):
        sel = name == current
        found = found or sel
        out.append(created_widget(_CHR_BTN, "Opt_%d" % n, inst={"_name": name, "_row": row, "_type": cat, "_selected": sel},
                                  slot={"row": row_i, "column": col, "horizontal_alignment": "H_ALIGN_LEFT", "vertical_alignment": "V_ALIGN_TOP"}))
        if col + 1 > _CHR_GRID_COLUMNS - 1:
            row_i, col = row_i + 1, 0
        else:
            col += 1
    if out and not found:
        out[0]["inst"]["_selected"] = True
    if len(out) < _CHR_GRID_COLUMNS:
        for k in range(_CHR_GRID_COLUMNS - len(out)):
            out.append(created_widget(_CHR_BLANK, "Blank_%d" % k, inst={}, slot={"row": 0, "column": len(out) + k, "horizontal_alignment": "H_ALIGN_LEFT",
                                                                              "vertical_alignment": "V_ALIGN_TOP"}))
    return out


def _chr_brush_tint(brush, rgba):
    """Image.SetBrushTintColor(SpecifiedColor): the brush keeps everything but its tint."""
    t = "TintColor=(SpecifiedColor=(R=%g,G=%g,B=%g,A=%g)" % rgba
    return _chr_re.sub(r"TintColor=\(SpecifiedColor=\([^)]*\)", t, brush, count=1)


def _chr_rule_cust_button(r, inst, e, p):
    """W_CustomizationButton.Construct (W_CustomizationButton.txt, ubergraph blocks 1719 / 1743 / 701 / 746 / 981 / 1033 / 20 / 1038 / 234 / 367): Locked false ->
    no tooltip; CustomizationType == 3 (hair colour) -> CustomizationImage.SetColorAndOpacity(ColorA rgb, 1); Icon valid -> LoadAsset(Icon) -> SetBrushFromTexture(icon, False)
    + SetRenderScale(IconZoom), then CustomizationImage Visible(4) and LoadingThrobber Hidden(2); Icon_Mod: Collapsed unless the row is a UGC row (block 1743).
    ToggleSelectionState(True) (listing): CustomizationCheckbox checked + SelectionBorder.SetVisibility(4); the other buttons of the grid are unchecked / Hidden(2)."""
    row = inst.get("_row")
    if row is None:
        return p
    name = e["name"]
    if name == "CustomizationImage":
        zoom = _CHR_ICON_ZOOM.get(inst.get("_type"), 1.0)
        q = dict(p, visibility="SELF_HIT_TEST_INVISIBLE",
                 render_transform="(Translation=(X=0.000000,Y=0.000000),Scale=(X=%g,Y=%g),Shear=(X=0.000000,Y=0.000000),Angle=0.000000)" % (zoom, zoom))
        if row.get("Icon"):
            q["brush"] = swap_resource(p["brush"], row["Icon"])
        if inst.get("_type") == 3 and row.get("ColorA"):
            c = parse(row["ColorA"])
            q["color_and_opacity"] = "(R=%g,G=%g,B=%g,A=1)" % (c.get("R", 1), c.get("G", 1), c.get("B", 1))
        return q
    if name == "SelectionBorder" and inst.get("_selected"):
        return dict(p, visibility="SELF_HIT_TEST_INVISIBLE")
    if name == "CustomizationCheckbox":
        return dict(p, _checked=bool(inst.get("_selected")), _group=r.pfx + "custopts")
    return p


def _chr_rule_cat_button(r, inst, e, p):
    """W_CustomizationCategoryButton.Construct (W_CustomizationCategoryButton.txt, ubergraph blocks 1062 / 270 / 15 / 113 / 159): CreateNewButtonGenericTooltip(CustomizationCheckbox,
    CustomizationTitleText); LoadAsset(Icon) -> CustomizationImage.SetBrushFromTexture(icon, False), Visible(4), LoadingThrobber Hidden(2).
    ToggleSelectionState(On) (listing): checkbox Checked / Unchecked, CustomizationImage.SetBrushTintColor(On ? (0.162029, 0.775822, 1) : white), SelectionBorder Visible(4) / Hidden(2).
    Only Button_Head got ToggleSelectionState(True) in Construct (block 195-1493). The category an instance stands for = its CustomizationType (NewEnumeratorN -> byte)."""
    m = _chr_re.search(r"NewEnumerator(\d+)", inst.get("CustomizationType", ""))
    cat = _CHR_CAT_VALUE.get(int(m.group(1))) if m else None
    sel = cat == _CHR_FIRST_CATEGORY
    name = e["name"]
    if name == "CustomizationImage":
        icon = (inst.get("Icon") or "").strip('"')
        q = dict(p, visibility="SELF_HIT_TEST_INVISIBLE")
        if icon.startswith("/Game/"):
            q["brush"] = swap_resource(p["brush"], icon)
        if sel:
            q["brush"] = _chr_brush_tint(q["brush"], (0.162029, 0.775822, 1.0, 1.0))
        return q
    if name == "SelectionBorder" and sel:
        return dict(p, visibility="SELF_HIT_TEST_INVISIBLE")
    if name == "CustomizationCheckbox":
        return dict(p, _checked=sel, _group=r.pfx + "custcats")
    return p


INSTANCE_RULES["W_CustomizationButton"] = _chr_rule_cust_button
INSTANCE_RULES["W_CustomizationCategoryButton"] = _chr_rule_cat_button
RUNTIME_CHILDREN[("W_MainMenu_CustomizeCharacter", "UGrid_CategoryOptions")] = _chr_option_children
# CreateNewButtonGenericTooltip(CustomizationCheckbox, CustomizationTitleText, "", "", Self) in the category button's Construct (block 1062)
TIP_TARGETS["W_CustomizationCategoryButton"] = {"CustomizationCheckbox"}

# UpdateSelectedText(Category, "", "Head") (listing, called by Populate Customization Button Grid block 87): CategoryText.SetText(ToUpper("Head"));
# Populate block 2305 / 2350: Category == 1 (Head) -> HBox_SkinTone.SetVisibility(0 Visible) and SpinBox_SkinTone.SetValue(SkinTone).
# Button_RotateLeft / Right: Visible in the MainMenu level (ubergraph block 2469). checkbox_debug_characterweights stays Collapsed in a release build (block 2775).
RUNTIME_TEXT[("W_MainMenu_CustomizeCharacter", "CategoryText")] = _CHR_FIRST_CATEGORY_NAME.upper()
RUNTIME_VISIBILITY[("W_MainMenu_CustomizeCharacter", "HBox_SkinTone")] = "VISIBLE"
# W_Button_Mods is a W_MainMenuButton_Mods whose own class default ButtonText is menu_mods (W_MainMenuButton_Mods.defaults.t3d); the instance sets only LocalOnlyMods
RUNTIME_INST[("W_MainMenu_CustomizeCharacter", "W_Button_Mods")] = lambda r: {
    "ButtonText": default_value(_CHR_MS + "W_MainMenuButton_Mods", "ButtonText")}

# UGrid_Categories: its design-time children (the 15 W_CustomizationCategoryButton with Row / Column slots) ARE the content, nothing replaces them. Drawn through the agent
# copy's UGRID_STATIC hook (the shared generator draws only code-created children of a UniformGridPanel, so under it the category buttons stay undrawn).
globals().setdefault("UGRID_STATIC", set())
UGRID_STATIC.add(("W_MainMenu_CustomizeCharacter", "UGrid_Categories"))


# ================================================================================================ pop-ups the character-creation screen creates (W_MenuPopup_YesNo)
# Boards for these are built with the popup as the root widget and CHARACTER_STATE set (RUNTIME_TEXT is per widget, not per instance, so the entries exist only for
# those builds and do not change any other board that shows W_MenuPopup_YesNo).
_CHR_STATE = os.environ.get("CHARACTER_STATE", "")


def _chr_str(table, key):
    return loctable('LOCTABLE("/Game/StringTables/StringTable_%s.StringTable_%s", "%s")' % (table, table, key)) or ""


# state "popup_notice": W_Character_Trait_Selection.Construct (W_Character_Trait_Selection.txt, ubergraph blocks 3411 -> 3572 Delay(0.2) -> 450 / 550 / 651 -> 714):
#   Display_YesNo_Popup(newgame_charactersaves_title, newgame_charactersaves_note, men_understood, HideYes False, "", HideNo True,
#   InputDelay = SelectFloat(0, 10, HasMadeCharacterBefore) = 10 s for a player who never made a character (SettingsSave.HasCreatedACharacter false), AutomateClickDisable True).
# W_MenuPopup_YesNo.Construct (W_MenuPopup_YesNo.txt, ubergraph blocks 664 / 1067 / 1644 / 1134 / 1440 / 1899): TitleText = ToUpper(Text_Title), MainText = Text_Main;
#   InputDelay > 0 -> Button_Yes and Button_No SetIsEnabled(False), DelayTimeLeft = 10 (not a PIE world), CountdownInputDelay -> YesText = ToUpper(Format("({countdown}) {text}"));
#   HideNoButton -> Button_No Collapsed.
if _CHR_STATE == "popup_notice":
    RUNTIME_TEXT.update({("W_MenuPopup_YesNo", "TitleText"): _chr_str("Notices", "newgame_charactersaves_title").upper(),
                         ("W_MenuPopup_YesNo", "MainText"): _chr_str("Notices", "newgame_charactersaves_note"),
                         ("W_MenuPopup_YesNo", "YesText"): ("(10) " + _chr_str("MenuText", "men_understood")).upper(), ("W_MenuPopup_YesNo", "NoText"): ""})
    RUNTIME_VISIBILITY[("W_MenuPopup_YesNo", "Button_No")] = "COLLAPSED"
    RUNTIME_PROPS[("W_MenuPopup_YesNo", "Button_Yes")] = {"is_enabled": False}
    RUNTIME_PROPS[("W_MenuPopup_YesNo", "Button_No")] = {"is_enabled": False}

# state "popup_finish": W_Character_Trait_Selection.GetFinishPopupContent (W_Character_Trait_Selection.txt, function listing) as created by the Finish button
#   (ubergraph blocks 3627 -> 1921 -> 1296) with EnteredAmnesiaThreshold = False (class default): Title = menu_traitselect_popup_title, Content =
#   Format(newgame_finaltraitselect_note, PointsCount_Text.GetText = the unspent points, here job cost 10 + BonusPerkPoints 0), Yes = menu_popup_traitselect_confirm,
#   No = menu_popup_traitselect_cancel; DelayBeforeAllowingInput = SelectFloat(3, 0, EnteredAmnesiaThreshold) = 0, DelayYesButtonOnly = False: both buttons enabled.
if _CHR_STATE == "popup_finish":
    RUNTIME_TEXT.update({("W_MenuPopup_YesNo", "TitleText"): _chr_str("MenuText", "menu_traitselect_popup_title").upper(),
                         ("W_MenuPopup_YesNo", "MainText"): _chr_str("Notices", "newgame_finaltraitselect_note").replace(
                             "{0}", str(int((data_table("CDT_AllTraits").get("NoPhD") or {}).get("PointCost", 0) or 0) + _chr_bonus_points())),
                         ("W_MenuPopup_YesNo", "YesText"): _chr_str("MenuText", "menu_popup_traitselect_confirm").upper(),
                         ("W_MenuPopup_YesNo", "NoText"): _chr_str("MenuText", "menu_popup_traitselect_cancel").upper()})


# ================================================================================================ selection frames that follow a check box (pure CSS, no script)
# ToggleSelectionState(On) of W_CustomizationButton / W_CustomizationCategoryButton (listings, function ToggleSelectionState) sets the check box state and
# SelectionBorder.SetVisibility(On ? 4 SelfHitTestInvisible : 2 Hidden) together. The border is a later sibling of the check box in the widget's canvas, so a
# `label:has(> input:checked) ~ border` rule shows / hides it when the (radio) check box changes. The resting value stays inline.
_CHR_FOLLOW = {("W_CustomizationButton", "CustomizationCheckbox"): "SelectionBorder",
               ("W_CustomizationCategoryButton", "CustomizationCheckbox"): "SelectionBorder"}
_chr_prev_render = Renderer.render


def _chr_render(self, asset, e, place, fill=(False, False), depth=0, scale_to_height=False, bounded=(True, True)):
    out = _chr_prev_render(self, asset, e, place, fill, depth, scale_to_height, bounded)
    if not out:
        return out
    short = asset.rsplit("/", 1)[-1]
    if (short, e["name"]) in _CHR_FOLLOW:
        m = _chr_re.search(r'data-lb="([^"]+)"', out)
        if m:
            cid = m.group(1)
            self._chr_cb = {"asset": short, "cid": cid, "checked": bool(_chr_re.search(r'id="%s"[^>]*\schecked' % _chr_re.escape(cid), out))}
    else:
        cb = getattr(self, "_chr_cb", None)
        if cb and cb["asset"] == short and _CHR_FOLLOW.get((short, "CustomizationCheckbox")) == e["name"] and 'data-w="%s"' % e["name"] in out[:60 + len(e["name"])]:
            n = self.new_id("fb")
            sel = ":not(:checked)" if cb["checked"] else ":checked"
            self.rules.append('label:has(> #%s%s) ~ [data-fb="%s"]{visibility:%s !important}' % (cb["cid"], sel, n, "hidden" if cb["checked"] else "visible"))
            out = out.replace('data-w="%s"' % e["name"], 'data-w="%s" data-fb="%s"' % (e["name"], n), 1)
            self._chr_cb = None
    return out


Renderer.render = _chr_render


# ================================================================================================ row tooltips (W_GenericTooltip created directly by the rows)
# W_Character_Trait_PhDRow.Construct (W_Character_Trait_PhDRow.txt, ubergraph block 1847 -> 15): PopulateTooltipInfo(TraitSkillModification) fills TooltipString, then
# WidgetBlueprintLibrary.Create(W_GenericTooltip) with Text = TooltipString and SelectionCheckbox.SetToolTip(it).
# W_Character_Trait_SelectionRow.Construct (W_Character_Trait_SelectionRow.txt, block 1394 -> 1430 -> 15): Trait Description = TraitData.TraitDescription;
#   PopulateTooltipInfo(TraitSkillModification): SkillChangeList = for every map entry (map order) "+" + IntToString(value) + " " +
#   GetEnumeratorUserFriendlyName(ECharacterSkills, key) (the listing assigns SkillChangeList = that text in every pass, so only the LAST map entry remains); W_GenericTooltip.Text = Trait Description, Text_Additional = SkillChangeList;
#   TraitCheckbox.SetToolTip(it). Text_Negative stays empty until ToggleDisableTrait writes the blocking trait (not at rest).
# W_GenericTooltip.RefreshTooltip (W_GenericTooltip.txt): an empty text is collapsed.
_chr_prev_tooltip_texts = tooltip_texts


def tooltip_texts(asset, target, inst):
    short = asset.rsplit("/", 1)[-1]
    if short == "W_Character_Trait_PhDRow" and target == "SelectionCheckbox":
        if not inst.get("JobRow"):
            return ("", "", "")     # called without an instance (hit-test classification only)
        return (_chr_job_skills_text(inst["JobRow"]), "", "")
    if short == "W_Character_Trait_SelectionRow" and target == "TraitCheckbox":
        row = data_table("DT_Traits").get(inst.get("TraitRowName"))
        if row is None:
            return ("", "", "")
        assumptions.add("KismetNodeHelperLibrary::GetEnumeratorUserFriendlyName(ECharacterSkills, key) in the trait tooltips: taken as the enumerator name "
                        "(a C++ enum's DisplayName metadata is not cooked; names like FirstAid stay unspaced)")
        mods = list((row.get("TraitSkillModification") or {}).items())
        changes = "+%d %s" % (mods[-1][1], mods[-1][0]) if mods else ""     # the loop assigns SkillChangeList = this entry's text every pass: only the last entry stays
        return (_chr_text(row.get("TraitDescription")) or "", changes, "")
    return _chr_prev_tooltip_texts(asset, target, inst)


TIP_TARGETS["W_Character_Trait_PhDRow"] = {"SelectionCheckbox"}
TIP_TARGETS["W_Character_Trait_SelectionRow"] = {"TraitCheckbox"}


# Row elements the rows' code makes visible with SetVisibility(4 SelfHitTestInvisible) (PhDRow block 2214, SelectionRow block 1862, Select / checkbox events): drawn above
# their check box but not hit-testable, so the pointer reaches the check box (click = select, hover = tooltip). Agent copy only (RUNTIME_PASSIVE hook).
globals().setdefault("RUNTIME_PASSIVE", set())
for _chr_n in ("JobText", "PhDIcon", "CostCountText", "GlowImage"):
    RUNTIME_PASSIVE.add(("W_Character_Trait_PhDRow", _chr_n))
for _chr_n in ("TraitNameText", "TraitIcon", "PointCountText", "GlowImage"):
    RUNTIME_PASSIVE.add(("W_Character_Trait_SelectionRow", _chr_n))
