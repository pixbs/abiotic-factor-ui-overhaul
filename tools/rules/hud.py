# Rules for the in-game HUD family (agent "hud"). Runs inside tools/build_design.py's namespace (load_rule_files).
# State drawn for every HUD board: the widget right after Construct for a freshly spawned, healthy, standing player (full health, empty hotbar
# and backpack, nothing equipped, no buffs, no tracked quest, no other players, no level loading, nothing pinned). Each rule cites its listing.
# Listings are read with the pseudo-code printer of this agent (blueprint listing -> statements); offsets are ubergraph offsets / function names.

# ------------------------------------------------------------------------------------------------------------------------------------
# W_PlayerHUD_Main  (ui_logic/cfg/Blueprints/Widgets/W_PlayerHUD_Main.txt)
# Construct (ubergraph 24569 -> 2546) waits for the controller's PlayerHUDRef, creates W_PlayerHUD_InteractionPrompt (AddToViewport -1, a
# separate widget, see its own board), binds the character's delegates and calls: SetParentageAndColorizeHUDElements(False), UpdateHealth,
# UpdateDBNOState, Update_DeadAlive, CheckEquippedGearEvents, ChangeFatigueIndicators, StatContainerRefreshed, UpdateBodyTemp, UpdateStamina,
# OnLevelLoadingUpdated(IsAnyLevelLoading), InitSeenUIPopups, OnWorldFlagUpdated_Event.
# What those calls leave on the elements of a healthy, rested player:
#   UpdateHealth (@24574): HeadIndicator = Hidden unless limb(3) health < total health (equal at full health -> definition's Hidden);
#       HealthBar.SetPercent(FMin(limb(3)%, total/max)) = 1.0 at full health (HealthBar percent in the definition is already 1.0? checked below);
#       CalculateHealthDirection(1.0) with LastHealthPercentage default 1.0 (W_PlayerHUD_Main.defaults.t3d) -> both arrow boxes Hidden (function block 21-111).
#   UpdateDBNOState (@24023): not DBNO -> DBNO_NoticeText / ProgressBar_BleedOut / DBNO_BleedoutText / DBNOKeybindScaleBox / DBNO_RespawnText Hidden (= definition).
#   ChangeFatigueIndicators (@13635): CurrentFatigue / MaxFatigue <= 0.75 -> EyeLid_Top / EyeLid_Bottom Hidden (= definition; fatigue 0 on a rested player).
#   UpdateStamina (@21903): StaminaBar / StaminaExertionBar = Hidden when CurrentStamina / MaxStamina is not < 1 (full stamina = definition's Hidden).
#   StatContainerRefreshed / UpdateBodyTemp (@23168 / @14975): call W_HUD_TemperatureBar.UpdateThreshold / Update Temperature Bar; with
#       UpdateWidgetVisibility=True (instance value) the bar stays at its Hidden definition unless |temperature - preferred| > 0.1 (state: equal).
#   OnLevelLoadingUpdated (@24028): DEBUG_LevelStream.SetVisibility(IsAnyLevelLoading ? SelfHitTestInvisible : Collapsed) -> Collapsed when no level streams.
#   DEBUG_NavMesh: set only by UpdateNavigationIndicator, whose 0.5 s timer is started in Construct (block 4020-4244) only when
#       AbioticFunctionLibrary::IsReleaseMode() is False. That function is native (body not in the listings) so the value in the shipped game is not
#       derivable: the "NAV" text is left undrawn (NOT in the game files: IsReleaseMode result). Reported.
RUNTIME_VISIBILITY[("W_PlayerHUD_Main", "DEBUG_LevelStream")] = "COLLAPSED"
RUNTIME_VISIBILITY[("W_PlayerHUD_Main", "DEBUG_NavMesh")] = "COLLAPSED"

# W_HUD_AmmoCounter (ui_logic/cfg/Blueprints/Widgets/W_HUD_AmmoCounter.txt): Tick toggles a bool and calls UpdateAmmo on every second tick
# (ubergraph 29 -> 10). UpdateAmmo (blocks 106-360, 979-1031): the held item must exist, be valid, IsWeapon and WeaponData.RequireAmmo, otherwise
# VisCanvas.SetVisibility(Collapsed(1)) when it is visible. Nothing in hand -> collapsed.
RUNTIME_VISIBILITY[("W_HUD_AmmoCounter", "VisCanvas")] = "COLLAPSED"


# ------------------------------------------------------------------------------------------------------------------------------------
# Helpers (HUD family)
# NESTED_PROPS: generator table (created here when absent).
NESTED_PROPS = globals().setdefault("NESTED_PROPS", {})
def _hud_tex_path(value):
    """'"/Script/Engine.Texture2D\'/Game/X/y.y\'"' -> '/Game/X/y.y' (a texture reference as the native export writes it)."""
    m = re.search(r"'(/[^']+)'", value or "")
    return m.group(1) if m else None


def _hud_iv(inst, asset, name):
    """Blueprint variable of a widget instance: the instance's own value (parent's native export), else the class default."""
    v = (inst or {}).get(name)
    return v if v is not None else default_value(asset, name)


def _hud_set_tint(brush, c):
    """Brush text with its TintColor replaced by the linear colour c (SetBrush on a copy of the Background, W_HUD_ItemPickupNotify)."""
    new = "TintColor=(SpecifiedColor=(R=%g,G=%g,B=%g,A=%g),ColorUseRule=UseColor_Specified)" % (c["R"], c["G"], c["B"], c["A"])
    return re.sub(r"TintColor=\(SpecifiedColor=\([^)]*\),ColorUseRule=UseColor_Specified\)", new, brush, count=1)


# W_HUD_GadgetBar PreConstruct (ui_logic/cfg/Blueprints/Widgets/HUD/W_HUD_GadgetBar.txt, ubergraph 166 / 217 / 222 / 227):
#   GadgetIcon.SetBrushFromTexture(Icon, False); GadgetProgressBar_Extra.SetFillColorAndOpacity(ExtraBarColor);
#   ValueText / GadgetProgressBar_Extra / GadgetProgressBar_Batt .SetVisibility(ShowValueText / ShowExtraBar / ShowBatteryBar ? SelfHitTestInvisible(4) : Collapsed(1)).
# Variables: the instance's (W_PlayerHUD_Main.class.t3d, e.g. W_HUD_GadgetBar_Stamina) or the class defaults (W_HUD_GadgetBar.defaults.t3d).
_HUD_GADGET_BAR = "/Game/Blueprints/Widgets/HUD/W_HUD_GadgetBar"


def _rule_hud_gadget_bar(r, inst, e, p):
    g = lambda n: _hud_iv(inst, _HUD_GADGET_BAR, n)
    vis = lambda flag: "SELF_HIT_TEST_INVISIBLE" if str(flag) == "True" else "COLLAPSED"
    n = e["name"]
    if n == "GadgetIcon" and _hud_tex_path(g("Icon")):
        p = dict(p, brush=swap_resource(p["brush"], _hud_tex_path(g("Icon"))))
    elif n == "GadgetProgressBar_Extra":
        p = dict(p, visibility=vis(g("ShowExtraBar")), fill_color_and_opacity=g("ExtraBarColor") or p.get("fill_color_and_opacity"))
    elif n == "GadgetProgressBar_Batt":
        p = dict(p, visibility=vis(g("ShowBatteryBar")))
    elif n == "ValueText":
        p = dict(p, visibility=vis(g("ShowValueText")))
    return p


INSTANCE_RULES["W_HUD_GadgetBar"] = _rule_hud_gadget_bar

# W_HUD_PlayerConditionBar PreConstruct (HUD/W_HUD_PlayerConditionBar.txt, ubergraph 368): ConditionIcon.SetBrushFromTexture(ConditionImage, False).
_HUD_CONDITION_BAR = "/Game/Blueprints/Widgets/HUD/W_HUD_PlayerConditionBar"


def _rule_hud_condition_bar(r, inst, e, p):
    if e["name"] == "ConditionIcon" and _hud_tex_path(_hud_iv(inst, _HUD_CONDITION_BAR, "ConditionImage")):
        p = dict(p, brush=swap_resource(p["brush"], _hud_tex_path(_hud_iv(inst, _HUD_CONDITION_BAR, "ConditionImage"))))
    return p


INSTANCE_RULES["W_HUD_PlayerConditionBar"] = _rule_hud_condition_bar

# W_HUD_ItemPickupNotify Construct (ui_logic/cfg/Blueprints/Widgets/W_HUD_ItemPickupNotify.txt, ubergraph 528 -> 879 / 1385 / 1756 / 1836), class defaults
# ItemName = "" , Count = 1 (W_HUD_ItemPickupNotify.defaults.t3d): ItemText.SetText(Format(ItemName, CookedState=CookedText)) = "";
# ItemCountText.SetText(Count >= 0 ? "+{1}" : ToText(Count)) = "+1"; Border_0 brush TintColor = (Count >= 0) ? (0, 0.008023, 0.015996, 0.682353)
# : (0.068478, 0.01096, 0.01096, 0.682353) (the red one is the negative-count variant). The pop-in / fade-out animations are not played.
_HUD_PICKUP = "/Game/Blueprints/Widgets/W_HUD_ItemPickupNotify"


def _rule_hud_pickup_notify(r, inst, e, p):
    count = int(float(_hud_iv(inst, _HUD_PICKUP, "Count") or 0))
    if e["name"] == "ItemText":
        p = dict(p, text=(_hud_iv(inst, _HUD_PICKUP, "ItemName") or "").strip().strip('"'))
    elif e["name"] == "ItemCountText":
        p = dict(p, text=("+%d" % count) if count >= 0 else str(count))
    elif e["name"] == "Border_0":
        p = dict(p, background=_hud_set_tint(p["background"], {"R": 0.0, "G": 0.008023, "B": 0.015996, "A": 0.682353} if count >= 0
                                             else {"R": 0.068478, "G": 0.01096, "B": 0.01096, "A": 0.682353}))
    return p


INSTANCE_RULES["W_HUD_ItemPickupNotify"] = _rule_hud_pickup_notify

# W_HUD_ItemPickupErrorNotify Construct (ubergraph 509 -> 644): WarningText.SetText(Text); class default Text = "" (defaults.t3d).
RUNTIME_TEXT[("W_HUD_ItemPickupErrorNotify", "WarningText")] = ""

# W_CookingPrompt Construct (ui_logic/cfg/Blueprints/Widgets/W_CookingPrompt.txt, ubergraph 447: offsets 447 / 507 / 567):
#   CookingSlot1.BG / CookingSlot2.BG / CookingSlot3.BG .SetVisibility(Collapsed(1)); SoupFloatyBits animation plays (looping, not emulated).
for _n in ("CookingSlot1", "CookingSlot2", "CookingSlot3"):
    NESTED_PROPS[("W_CookingPrompt", _n, "BG")] = {"visibility": "COLLAPSED"}

# W_HUD_DangerousActPrompt Construct (HUD/W_HUD_DangerousActPrompt.txt, ubergraph 30, class defaults InteractA=False, DangerousActType=NewEnumerator0,
# WillKillPlayer=False): W_Keybind.Keybind = InteractA ? InteractA : Fire row (here Fire); Message_Text = switch(DangerousActType) case 0 =
# StringTable_Interactions "interact_warning_ingestion"; SickIcon.SetBrushFromTexture(switch case 0 = icon_sick) (WillKillPlayer would use icon_sadskull).
RUNTIME_TEXT[("W_HUD_DangerousActPrompt", "Message_Text")] = loctable(
    'LOCTABLE("/Game/StringTables/StringTable_Interactions.StringTable_Interactions", "interact_warning_ingestion")') or "{WARNING}"
RUNTIME_INST[("W_HUD_DangerousActPrompt", "W_Keybind")] = lambda r: {"Keybind": '(RowName="Fire")'}


_DANGER = "/Game/Blueprints/Widgets/HUD/W_HUD_DangerousActPrompt"
RUNTIME_PROPS[("W_HUD_DangerousActPrompt", "SickIcon")] = {
    "brush": swap_resource(load(_DANGER)["by_name"]["SickIcon"]["props"]["brush"], "/Game/Textures/GUI/icon_sick.icon_sick")}

# Wristwatch font: /Game/Blueprints/Widgets/Fonts/digital_font (Font asset, 4 typefaces). Its .uexp lists the typefaces in the order
# Digtial-7, Digital-7-italics, Digital-7-mono, Digital-7-mono-italics, each pointing at the FontFace import in the same order
# (digital-7, digital-7__italic_, digital-7__mono_, digital-7__mono_italic_; ui_logic/_legacy/.../Fonts/digital_font.uexp / .uasset name + import tables).
FONT_FILES[("digital_font", "Digtial-7")] = ("digital-7.ufont", "ABF Digital-7", 400, "normal")
FONT_FILES[("digital_font", "Digital-7-italics")] = ("digital-7__italic_.ufont", "ABF Digital-7", 400, "italic")
FONT_FILES[("digital_font", "Digital-7-mono")] = ("digital-7__mono_.ufont", "ABF Digital-7 Mono", 400, "normal")
FONT_FILES[("digital_font", "Digital-7-mono-italics")] = ("digital-7__mono_italic_.ufont", "ABF Digital-7 Mono", 400, "italic")

# UMG_RadialMenu PreConstruct / Construct (ui_logic/cfg/GenericRadialMenus/UMG/UMG_RadialMenu.txt, ubergraph 1773 / 903 -> offset 1061):
#   RadialBackground.SetBrushFromMaterial(dynaMat) - the ring is the material M_RadialMenu (Segments = 6, ring colours from the class defaults); the white square of
#   the definition's brush is only the editor placeholder and is replaced at once. Materials are not drawable here (guide: "Brush with a material: not drawn"),
#   so the ring is left undrawn.
RUNTIME_VISIBILITY[("UMG_RadialMenu", "RadialBackground")] = "COLLAPSED"

# W_HUD_NewRecipeNotify (ui_logic/cfg/Blueprints/Widgets/W_HUD_NewRecipeNotify.txt). Construct (ubergraph 2298 -> 1234 / 2079) loads the background picture
# chosen by NotifyAppearance (class default NewEnumerator0 -> case 0 = /Game/Textures/GUI/HUD/UI_ItemNotify_BG_Gradient_02); when it has loaded
# (OnLoaded_8362351B..., blocks 666 -> 764 -> 810): UnlockBGImage.SetBrushFromTexture(it) and then UnlockBGImage.SetColorAndOpacity(BackgroundColor),
# RecipeTitleText colour = TitleTextColor, RecipeText colour = TextColor, SetRecipeName (RecipeText.SetText(RecipeName); Keybind row invalid -> Keybind_Recipe
# Collapsed, function SetRecipeName), RecipeTitleText.SetText(TitleText). All variables are the class defaults (W_HUD_NewRecipeNotify.defaults.t3d).
# Icon.SetBrushFromMaterial(M_IconImage) is a material (not drawable; the element is Hidden in the definition and stays so).
_HUD_NEWRECIPE = "/Game/Blueprints/Widgets/W_HUD_NewRecipeNotify"


def _rule_hud_new_recipe(r, inst, e, p):
    g = lambda n: _hud_iv(inst, _HUD_NEWRECIPE, n)
    slate = lambda c: "(SpecifiedColor=%s,ColorUseRule=UseColor_Specified)" % c
    n = e["name"]
    if n == "UnlockBGImage":
        p = dict(p, brush=swap_resource(p["brush"], "/Game/Textures/GUI/HUD/UI_ItemNotify_BG_Gradient_02.UI_ItemNotify_BG_Gradient_02"),
                 color_and_opacity=g("BackgroundColor"))
    elif n == "RecipeTitleText":
        p = dict(p, text=loctable(g("TitleText")) or p.get("text"), color_and_opacity=slate(g("TitleTextColor")))
    elif n == "RecipeText":
        p = dict(p, text=(g("RecipeName") or "").strip().strip('"'), color_and_opacity=slate(g("TextColor")))
    elif n == "Keybind_Recipe":
        p = dict(p, visibility="COLLAPSED" if not re.search(r'RowName="[^"]+"', g("Keybind") or "") else p.get("visibility"))
    return p


INSTANCE_RULES["W_HUD_NewRecipeNotify"] = _rule_hud_new_recipe

# W_HUD_SuddenDeathTimer Construct (ubergraph 723 -> 473 -> 326): SuddenDeath_Description.SetText(ToUpper(Debuff Description)); class default "" -> empty.
# SecondsToDeath_Bar colour: Map_Find(BuffColorOverrides, BuffIDTag) - the default BuffIDTag "" is not in the map, so the definition colour stays.
# The timer text / bar are only written by UpdateSuddenDeathValues while the buff exists (GetBuffExpireTime): no buff -> definition values stay.
RUNTIME_TEXT[("W_HUD_SuddenDeathTimer", "SuddenDeath_Description")] = ""

# W_HUD_WeightliftingMinigame Construct (HUD/W_HUD_WeightliftingMinigame.txt, ubergraph 1723 -> 1824): LevelBar_Fill.SetPercent(MapRangeClamped(CurrentXP,
# LastLevelXP, NextLevelXP, 0, 1)) of the player's skill `Skill` (class default Strength). A fresh character (level 0, XP 0) has CurrentXP = LastLevelXP.
RUNTIME_PROPS[("W_HUD_WeightliftingMinigame", "LevelBar_Fill")] = {"percent": 0.0}
try:
    assumptions.add("CharacterProgressionComponent::GetCurrentSkillLevel (native): fresh character has CurrentXP == LastLevelXP, so MapRangeClamped = 0 (W_HUD_WeightliftingMinigame LevelBar_Fill)")
except NameError:
    pass

# W_RespawnOptions.SetupRespawnButtons (ui_logic/cfg/Blueprints/Widgets/HUD/W_RespawnOptions.txt, ubergraph 2273) + SetTerminalRespawnID (function listing), state
# "player just died, never slept in a bed, never checked in": 
#   Abiotic_PlayerState.HasBedSpawn = False (ui_logic/_data/Abiotic_PlayerState.defaults.t3d:8) -> Button_BedRespawn.SetIsEnabled(False) and Bed_Flavor_Text =
#     StringTable_HUD "hud_respawn_bed_notavailable" (blocks 182 -> 1034);
#   controller TerminalRespawnID = None -> Button_SectorEntrance.SetIsEnabled(False) and PunchCardLocationText = "hud_respawn_checkin_none" (SetTerminalRespawnID block 29 -> 916);
#   game state bHardcoreMode false -> ModeSwitcher.SetActiveWidget(NormalMode) (the first child, block 2000).
#   NOT derivable: Button_VignetteRespawn (needs the level row of ActiveLevelFXName: EntranceTeleporter) - drawn as defined; the FName default of TerminalRespawnID is
#   taken as None (Abiotic_PlayerController class defaults not exported).
RUNTIME_PROPS[("W_RespawnOptions", "Button_BedRespawn")] = {"is_enabled": False}
RUNTIME_PROPS[("W_RespawnOptions", "Button_SectorEntrance")] = {"is_enabled": False}
RUNTIME_TEXT[("W_RespawnOptions", "Bed_Flavor_Text")] = loctable(
    'LOCTABLE("/Game/StringTables/StringTable_HUD.StringTable_HUD", "hud_respawn_bed_notavailable")') or ""
RUNTIME_TEXT[("W_RespawnOptions", "PunchCardLocationText")] = loctable(
    'LOCTABLE("/Game/StringTables/StringTable_HUD.StringTable_HUD", "hud_respawn_checkin_none")') or ""
try:
    assumptions.add("Abiotic_PlayerController.TerminalRespawnID (class defaults not exported): taken as None (FName default) for W_RespawnOptions")
except NameError:
    pass
