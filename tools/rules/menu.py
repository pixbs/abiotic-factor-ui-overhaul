# Rules of the agent `menu` (main menu system: /Game/Blueprints/Widgets/MenuSystem, Credits). Runs inside tools/build_design.py's namespace
# (see load_rule_files()); every key is (widget short name, element name) of widgets that only these screens use.
#
# State of a board = environment variable MENU_STATE (comma separated names). Without the variable the main menu master is in the state its Construct
# produces on a fresh session (splash showing); other states are named where they are defined below.
#
# Generator hooks used: SLOT_RULES, INHERIT_TREE.
import os as _os
import re as _re
import sys as _sys

_MENU = set(filter(None, _os.environ.get("MENU_STATE", "").split(",")))
globals().setdefault("SLOT_RULES", {})
globals().setdefault("INHERIT_TREE", {})

_MS = "/Game/Blueprints/Widgets/MenuSystem/"


def _txt(raw):
    """Value of a Text variable in the native export -> English string (None when not readable):
    LOCTABLE("<table>", "<key>") | INVTEXT("x") | NSLOCTEXT("ns", "key", "x")"""
    if raw is None:
        return None
    raw = raw.strip()
    if raw.startswith("LOCTABLE"):
        return loctable(raw)
    m = _re.match(r'INVTEXT\("(.*)"\)$', raw, _re.S)
    if m:
        return m.group(1).replace('\\"', '"').replace("\\n", "\n")
    m = _re.match(r'NSLOCTEXT\("[^"]*",\s*"[^"]*",\s*"(.*)"\)$', raw, _re.S)
    if m:
        return m.group(1).replace('\\"', '"').replace("\\n", "\n")
    return None


def _var(asset, inst, key):
    """Blueprint variable of a nested widget instance: the instance's own value, else the class default."""
    v = inst.get(key) if inst else None
    return v if v is not None else default_value(asset, key)


def _tex_path(raw):
    """"/Script/Engine.Texture2D'/Game/x.x'" -> "/Game/x.x" (None for None / empty)."""
    m = _re.search(r"'(/Game/[^']+)'", raw or "")
    return m.group(1) if m else None


def _col(raw):
    d = parse(raw) if raw else None
    return d if isinstance(d, dict) else None


def _colstr(c):
    return "(R=%.6f,G=%.6f,B=%.6f,A=%.6f)" % (c.get("R", 1), c.get("G", 1), c.get("B", 1), c.get("A", 1))


# ---------------------------------------------------------------- W_MainMenuButton / _Strict / _Mods / W_MenuTitleBig
# W_MainMenuButton.PreConstruct (ui_logic/cfg/Blueprints/Widgets/MenuSystem/W_MainMenuButton.txt, ubergraph blocks 15 / 368 / 102 / 199 / 557 / 283):
#   ButtonLabelText.SetText(ToUpper(ButtonText)); IconImage and ButtonLabelText .SetColorAndOpacity(DefaultTextColor);
#   HoverGlow.SetColorAndOpacity(HoverColor); ButtonLabelText.Slot.SetHorizontalAlignment(TextJustification);
#   Icon valid -> IconImage.SetBrushFromTexture(Icon, bMatchSize=False) + SetVisibility(3 HitTestInvisible), else SetVisibility(2 Hidden).
# W_MainMenuButton_Strict.PreConstruct (W_MainMenuButton_Strict.txt, blocks 54 / 377 / 141 / 283 / 326 / 566): the same, but the icon sits in
#   IconSizeBox: Icon valid -> IconSizeBox.SetVisibility(3), else SetVisibility(1 Collapsed).
# W_MainMenuButton_Mods.PreConstruct (W_MainMenuButton_Mods.txt, block 1437): calls the parent's PreConstruct (W_MainMenuButton_Strict_C.PreConstruct),
#   then ButtonLabelText.SetText(Format("{Text} ({Count})", Text = ButtonText, Count = CurrentModCount)) - NOT upper-cased.
# The variables are the instance's own (parent widget's .class.t3d) or the class defaults of the button's OWN class, then of its parents
# (_button_chain): W_MainMenuButton / _Strict: ButtonText = INVTEXT("{BUTTON_TEXT}"), DefaultTextColor, HoverColor, TextJustification = HAlign_Fill,
# Icon = None; W_MainMenuButton_Mods (W_MainMenuButton_Mods.defaults.t3d): ButtonText = LOCTABLE(StringTable_MenuText, "menu_mods"), Icon = T_icon_modio,
# CurrentModCount = 0.
_BTN = _MS + "W_MainMenuButton"
INHERIT_TREE[_MS + "W_MainMenuButton_Mods"] = _MS + "W_MainMenuButton_Strict"   # empty WidgetTree; its PreConstruct calls W_MainMenuButton_Strict_C.PreConstruct


def _button_chain(short):
    """Classes whose defaults apply to a button instance, most specific first (Mods -> Strict is the parent call in W_MainMenuButton_Mods.PreConstruct)."""
    return {"W_MainMenuButton": [_BTN], "W_MainMenuButton_Strict": [_MS + "W_MainMenuButton_Strict", _BTN],
            "W_MainMenuButton_Mods": [_MS + "W_MainMenuButton_Mods", _MS + "W_MainMenuButton_Strict", _BTN]}[short]


def _rule_main_button(short):
    def rule(r, inst, e, p):
        def get(k):
            if inst and k in inst:
                return inst[k]
            for cls_ in _button_chain(short):
                v = default_value(cls_, k)
                if v is not None:
                    return v
            return None
        name = e["name"]
        if name == "ButtonLabelText":
            text = _txt(get("ButtonText"))
            if text is not None:
                if short == "W_MainMenuButton_Mods":
                    text = "%s (%s)" % (text, int(float(get("CurrentModCount") or 0)))
                else:
                    text = text.upper()
                p = dict(p, text=text)
            col = _col(get("DefaultTextColor"))
            if col:
                p = dict(p, color_and_opacity="(SpecifiedColor=%s,ColorUseRule=UseColor_Specified)" % _colstr(col))
        elif name == "IconImage":
            col = _col(get("DefaultTextColor"))
            if col:
                p = dict(p, color_and_opacity=_colstr(col))
            icon = _tex_path(get("Icon"))
            if short == "W_MainMenuButton":
                if icon:
                    p = dict(p, brush=swap_resource(p["brush"], icon), visibility="HIT_TEST_INVISIBLE")
                else:
                    p = dict(p, visibility="HIDDEN")
            elif icon:
                p = dict(p, brush=swap_resource(p["brush"], icon))
        elif name == "IconSizeBox":
            p = dict(p, visibility="HIT_TEST_INVISIBLE" if _tex_path(get("Icon")) else "COLLAPSED")
        elif name == "HoverGlow":
            col = _col(get("HoverColor"))
            if col:
                p = dict(p, color_and_opacity=_colstr(col))
        return p
    return rule


def _slot_main_button(short):
    def rule(r, inst, e, s):
        # ButtonLabelText.Slot (ButtonSlot).SetHorizontalAlignment(TextJustification); EHorizontalAlignment: HAlign_Fill / Left / Center / Right.
        # The default is the button class's OWN class default (same chain as _rule_main_button), not always W_MainMenuButton's.
        own = next((v for v in (default_value(c, "TextJustification") for c in _button_chain(short)) if v is not None), None)
        just = (inst.get("TextJustification") or own or "HAlign_Fill").strip()
        s["horizontal_alignment"] = {"HAlign_Fill": "H_ALIGN_FILL", "HAlign_Left": "H_ALIGN_LEFT", "HAlign_Center": "H_ALIGN_CENTER",
                                     "HAlign_Right": "H_ALIGN_RIGHT"}.get(just, "H_ALIGN_FILL")
        return s
    return rule


for _s in ("W_MainMenuButton", "W_MainMenuButton_Strict", "W_MainMenuButton_Mods"):
    INSTANCE_RULES[_s] = _rule_main_button(_s)
    SLOT_RULES[(_s, "ButtonLabelText")] = _slot_main_button(_s)


# W_MenuTitleBig.PreConstruct (W_MenuTitleBig.txt block 10): BigTitle.SetText(ToUpper(TitleText))
def _rule_title_big(r, inst, e, p):
    if e["name"] == "BigTitle":
        t = _txt(_var(_MS + "W_MenuTitleBig", inst, "TitleText"))
        if t is not None:
            p = dict(p, text=t.upper())
    return p


INSTANCE_RULES["W_MenuTitleBig"] = _rule_title_big

# ---------------------------------------------------------------- W_MainMenu_Master
# Construct (W_MainMenu_Master.txt, ubergraph block 5127 = a Sequence; its branches run in this order: console splash text, session invite,
# tutorial check (block 5970), splash check (block 5315), customization actor wait, InitPS5):
#   block 5970: Abiotic_GameInstance.HasPlayedTutorial false -> MainMenuWidgetSwitcher.SetActiveWidget(W_SettingsPage_FirstTime) (index 7), true -> W_MainMenu_Initial (index 0);
#   block 5315: IsLoggedIn AND HasSeenSplashThisSession -> SplashCanvas Hidden, switcher = W_MainMenu_Initial, CheckNotices, CheckCrossplay, SetupPlayerName,
#               SplashBGCover.SetVisibility(4), CheckModAllowState;  otherwise (block 5803) HasSeenSplashThisSession = true and PulsePressAnything starts.
#   Class defaults (ui_logic/_data/Abiotic_GameInstance.defaults.t3d): HasPlayedTutorial = False, HasSeenSplashThisSession = False, bCanUseMods = False,
#   HasLoggedIn = False.  => a fresh session: the splash stays up and the switcher stands on W_SettingsPage_FirstTime (index 7), covered by the splash.
# State "menu" = the splash has been dismissed (SplashKeyDown -> FadeOutSplash -> OnOnlineLoginComplete, ubergraph block 379: SplashCanvas.SetVisibility(2 Hidden)).
#   The page is then the one the switcher shows: choose it with --switch MainMenuWidgetSwitcher=N (0 Initial, 1 CustomizeCharacter, 2 Play, 3 SettingsMenu,
#   4 ServerBrowser, 5 ContinueGame, 6 HostGame, 7 SettingsPage_FirstTime, 8 DemoNotice, 9 BetaNotice, 10 Mods, 11 Mods_Browse, 12 Mods_Installed, 13 LocalMods).
if "menu" in _MENU:
    RUNTIME_VISIBILITY[("W_MainMenu_Master", "SplashCanvas")] = "HIDDEN"
else:
    SWITCH_INDEX.setdefault("MainMenuWidgetSwitcher", 7)   # fresh session: HasPlayedTutorial = False -> W_SettingsPage_FirstTime under the splash
# PlayerName: SetupPlayerName (W_MainMenu_Master.txt, block 2158) shows it only when IsBuildType(2) or IsBuildType(3); EBuildType is not in
# Mappings.usmap, a normal PC build is assumed -> stays Collapsed as in the definition.
# Splash_PressAnything: InitPS5 collapses it only for IsBuildType(1) (console) -> visible.  Splash_Loading: shown only after SplashKeyDown on IsBuildType(3|5).
# Splash_PS5_* texts: collapsed in the definition, nothing shows them on a PC build.

# ---------------------------------------------------------------- W_MainMenu_Initial
# Construct (W_MainMenu_Initial.txt, ubergraph block 1806, a Sequence): VersionText = Format("V. {1}", GameInstance.PlayerVersionString);
#   W_MainMenuButton_ReportBug.SetVisibility(0) only when IsTRMode(); W_DebugGameEntitlements.SetVisibility(4) only when not IsReleaseMode();
#   on a console build Quit / Feedback change (IsConsoleBuild); Image_EnterArrow.SetVisibility(4) only when JustEndedTutorial;
#   CreateNewButtonGenericTooltip on the six social buttons and Feedback / ReportBug (TIP_TARGETS below, block 2147).
#   PC release build, class defaults: ReportBug stays Collapsed, DebugGameEntitlements Collapsed, EnterArrow Hidden, Quit / Feedback as defined.
#   W_MainMenuButton_Mods stays Collapsed unless W_MainMenu_Master.CheckModAllowState finds bCanUseMods (class default False).
TIP_TARGETS["W_MainMenu_Initial"] = {"Button_Discord", "Button_Reddit", "Button_Twitter", "Button_TikTok", "Button_Youtube", "Button_Instagram",
                                     "W_MainMenuButton_Feedback"}


RUNTIME_TEXT[("W_MainMenu_Initial", "VersionText")] = "V. " + (class_default("Abiotic_GameInstance", "PlayerVersionString") or "").strip('"')

# ---------------------------------------------------------------- W_MainMenu_ContinueGame (world select), state "no saved worlds"
# Construct (W_MainMenu_ContinueGame.txt, ubergraph block 12235): IsBuildType(1) false (normal PC build, see above) -> WorldCountText.SetVisibility(2 Hidden).
# W_WorldSelectMenu (W_WorldSelectMenu.txt): Construct -> Entries(true) after 0.2 s = "Add or Refresh World Save Entries": WorldListView.BP_SetListItems(
#   SortWorldEntries(GetWorldEntries('Worlds'))) and SetSelectedIndex(0); one W_WorldSelect_Entry per saved world (OnListItemObjectSet), so with no saved world
#   the list is empty, nothing is selected, HostPanel (shown by SelectNewWorldEntry block 15, HostPanel.SetVisibility(0)) stays Hidden and W_MainMenuButton_Host stays
#   disabled (bIsEnabled=False in the definition; enabled by SelectNewWorldEntry). WorldEntryItem.GetWorldEntries is native: that it returns nothing without
#   saves is an assumption (listed in the board notes).
RUNTIME_VISIBILITY[("W_MainMenu_ContinueGame", "WorldCountText")] = "HIDDEN"

# ---------------------------------------------------------------- W_ServerBrowser
# Construct (W_ServerBrowser.txt, ubergraph block 17175): W_MainMenuButton_LANSwitch.ChangeLabelText(Format("Switch to {0}", "LAN"), False) -> label
#   upper-cased "SWITCH TO LAN" (ChangeLabelText: ButtonLabelText.SetText(ToUpper(Select(ReturnToOriginal, New, Original))));
#   W_MainMenuButton_DirectConnect.SetVisibility(4 SelfHitTestInvisible) (shown).
# State "browser_nosessions" = a search that has finished with 0 results. W_MainMenu_Play.Button_ServerBrowser pressed -> SetActiveWidget(W_ServerBrowser) +
#   RefreshSessionList (W_ServerBrowser.txt): ServerInfoBox.SetVisibility(2), ToggleRefreshButtons(False), ToggleSearchStatus(True, "Searching Internet", True);
#   the FindSessions OnSuccess handlers (OnSuccess_06683391..., OnSuccess_0ECF2DE6..., same tail) with no result:
#   ServerCount_Text.SetText(Format("{0} FOUND", 0)) + SetVisibility(4); ToggleRefreshButtons(True); ToggleSearchStatus(True, "No sessions found!", False).
#   ToggleSearchStatus (block 10 / 330): SearchText.SetText(ToUpper(Text)), SearchText = Select(ShowText, 4, 2), LoadingRunner = Select(ShowThrobber, 4, 2).
if "browser_nosessions" in _MENU:
    RUNTIME_TEXT[("W_ServerBrowser", "SearchText")] = (loctable('LOCTABLE("/Game/StringTables/StringTable_MenuText.StringTable_MenuText", "menu_nosessions")') or "").upper()
    RUNTIME_TEXT[("W_ServerBrowser", "ServerCount_Text")] = (loctable('LOCTABLE("/Game/StringTables/StringTable_MenuText.StringTable_MenuText", "menu_browser_foundcount")') or "").replace("{0}", "0")
    RUNTIME_VISIBILITY[("W_ServerBrowser", "ServerCount_Text")] = "SELF_HIT_TEST_INVISIBLE"
    RUNTIME_VISIBILITY[("W_ServerBrowser", "LoadingRunner")] = "HIDDEN"
# the LAN switch label: written into the instance's ButtonText (read by the W_MainMenuButton rule)
RUNTIME_INST[("W_ServerBrowser", "W_MainMenuButton_LANSwitch")] = lambda r: {"ButtonText": 'INVTEXT("%s")' % (loctable(
    'LOCTABLE("/Game/StringTables/StringTable_MenuText.StringTable_MenuText", "menu_browser_switch_to")') or "").replace("{0}", loctable(
    'LOCTABLE("/Game/StringTables/StringTable_MenuText.StringTable_MenuText", "menu_LAN")') or "")}
RUNTIME_VISIBILITY[("W_ServerBrowser", "W_MainMenuButton_DirectConnect")] = "SELF_HIT_TEST_INVISIBLE"   # Construct block 17175 (see above)

# ---------------------------------------------------------------- popups (full-screen widgets that Abiotic_GameInstance.Display_*_Popup creates)
# Each popup is created with WidgetBlueprintLibrary.Create, the caller's texts are written with SetTextPropertyByName and it is added to the viewport
# (ui_logic/cfg/Blueprints/Meta/Abiotic_GameInstance.txt, functions Display_YesNo_Popup / Display_Notice_Popup / Display_SingleTextInput_Popup /
# Display_DirectConnect_Popup / Display_PlayerReport_Popup ...). The class defaults of every Text_* variable are empty (<widget>.defaults.t3d).
# A board shows the popup as created by the caller named in its state; the same widget looks different with other texts.
_MT = 'LOCTABLE("/Game/StringTables/StringTable_MenuText.StringTable_MenuText", "%s")'


def _mt(key):
    return loctable(_MT % key) or ""


# state "popup_yesno": W_MainMenu_Initial quit button: Display_YesNo_Popup(menu_quitgame, menu_quit_subtext, menu_quit, False, menu_stay, False, 0, True)
#   (W_MainMenu_Initial.txt ubergraph, call after the quit button event; argument order Title, Main, Yes, HideYes, No, HideNo, InputDelay, AutomateClickDisable
#   from the Create + SetXPropertyByName sequence of Display_YesNo_Popup).
# W_MenuPopup_YesNo.Construct (W_MenuPopup_YesNo.txt, ubergraph block 664): YesText / NoText / TitleText = ToUpper(Text_Yes / Text_No / Text_Title),
#   MainText = Text_Main; InputDelay 0 -> the buttons stay enabled; HideYesButton / HideNoButton False -> both visible.
if "popup_yesno" in _MENU:
    RUNTIME_TEXT.update({("W_MenuPopup_YesNo", "TitleText"): _mt("menu_quitgame").upper(), ("W_MenuPopup_YesNo", "MainText"): _mt("menu_quit_subtext"),
                         ("W_MenuPopup_YesNo", "YesText"): _mt("menu_quit").upper(), ("W_MenuPopup_YesNo", "NoText"): _mt("menu_stay").upper()})

# state "popup_notice": Display_Notice_Popup with empty variables (class defaults); every caller passes a data-table row (error message) or a Format result.
# W_MenuPopup_Notice.Construct (W_MenuPopup_Notice.txt, block 29 / 347 / 304): MainText = Text_Main, TitleText = ToUpper(Text_Title), DetailedText = Text_Detailed;
#   ErrorCode empty -> CodeText.SetVisibility(1 Collapsed) (block 304).
if "popup_notice" in _MENU:
    RUNTIME_TEXT.update({("W_MenuPopup_Notice", n): "" for n in ("TitleText", "MainText", "DetailedText")})
    RUNTIME_VISIBILITY[("W_MenuPopup_Notice", "CodeText")] = "COLLAPSED"

# state "popup_textinput": W_ServerBrowser, joining a passworded server: Display_SingleTextInput_Popup(menu_enterpassword_hinttext, "", menu_join_enterpassword,
#   menu_join_passwordrequired, True, True, 30) (W_ServerBrowser.txt, ubergraph call at listing line 260; arguments hint, default, main, title, allow special
#   characters, is password, character limit).
# W_MenuPopup_TextInputBox.Construct (W_MenuPopup_TextInputBox.txt, block 428): EditableTextInput.SetIsPassword(Is Password); Button_ShowPassword = Select(Is Password,
#   False: 1 Collapsed, True: 0 Visible); MainText = Text_Main; TitleText = ToUpper(Text_Title); SetHintText(Text_InputHint); SetText(Text_InputDefault).
if "popup_textinput" in _MENU:
    RUNTIME_TEXT.update({("W_MenuPopup_TextInputBox", "TitleText"): _mt("menu_join_passwordrequired").upper(),
                         ("W_MenuPopup_TextInputBox", "MainText"): _mt("menu_join_enterpassword")})
    RUNTIME_PROPS[("W_MenuPopup_TextInputBox", "EditableTextInput")] = {"hint_text": _mt("menu_enterpassword_hinttext")}
    RUNTIME_VISIBILITY[("W_MenuPopup_TextInputBox", "Button_ShowPassword")] = "VISIBLE"

# state "popup_dual": W_MenuPopup_DualTextInputBox has no logic listing in ui_logic/cfg (the file was not produced), its Construct is unknown: the definition is drawn
#   as it is (placeholder texts of the editor).

# state "popup_directconnect": W_MenuPopup_DirectConnect.Construct (W_MenuPopup_DirectConnect.txt, ubergraph block 524): generic tooltips on Button_IP / Button_JoinCode,
#   TextInput_Password.SetIsPassword(True), Button_ShowPassword.SetVisibility(0), WidgetSwitcher_ConnectType.SetActiveWidget(ConnectType_JoinCode) (index 0), IsJoinCode = True.
TIP_TARGETS["W_MenuPopup_DirectConnect"] = {"Button_IP", "Button_JoinCode"}
RUNTIME_VISIBILITY[("W_MenuPopup_DirectConnect", "Button_ShowPassword")] = "VISIBLE"

# state "popup_report": Abiotic_GameInstance.Display_PlayerReport_Popup: Text_Main = menu_admin_reportreason, Text_Title = menu_admin_report (fixed).
# W_Menu_ReportPlayer.Construct (W_Menu_ReportPlayer.txt, block 241): MainText = Text_Main, TitleText = ToUpper(Text_Title), hint = Text_InputHint, text = Text_InputDefault
#   (class defaults: hint "Type here...", default empty).
if "popup_report" in _MENU:
    RUNTIME_TEXT.update({("W_Menu_ReportPlayer", "TitleText"): _mt("menu_admin_report").upper(), ("W_Menu_ReportPlayer", "MainText"): _mt("menu_admin_reportreason")})
    RUNTIME_PROPS[("W_Menu_ReportPlayer", "EditableTextInput")] = {"hint_text": "Type here..."}   # Text_InputHint default NSLOCTEXT("", "E789278643A53F064EB677848ED14CA9", "Type here...")

# state "popup_limited": W_MenuPopup_LimitedPrivileges.Construct (W_MenuPopup_LimitedPrivileges.txt, block 1381) -> Title / Main / Yes / No from the caller; ShowHidePrivilegesLost
#   (same file): NoOnlinePlay shown when not bCanPlayOnline, NoCommunication when not bCanCommunicate, NoCrossplay when not bCanCrossplay (Abiotic_GameInstance class defaults:
#   bCanPlayOnline False, bCanCommunicate True, bCanCrossplay False). The caller's texts (Abiotic_GameInstance.OnOnlinePrivilegesLimited) are not drawn here.
RUNTIME_VISIBILITY[("W_MenuPopup_LimitedPrivileges", "NoOnlinePlay")] = "VISIBLE" if class_default("Abiotic_GameInstance", "bCanPlayOnline") != "True" else "COLLAPSED"
RUNTIME_VISIBILITY[("W_MenuPopup_LimitedPrivileges", "NoCommunication")] = "VISIBLE" if class_default("Abiotic_GameInstance", "bCanCommunicate") != "True" else "COLLAPSED"
RUNTIME_VISIBILITY[("W_MenuPopup_LimitedPrivileges", "NoCrossplay")] = "VISIBLE" if class_default("Abiotic_GameInstance", "bCanCrossplay") != "True" else "COLLAPSED"

# state "popup_wait": W_PopupPleaseWait.Construct (W_PopupPleaseWait.txt, ubergraph block 91): TitleText.SetText(ToUpper(Text_Title)); the class default of Text_Title is empty
#   (the callers in W_MainMenu_ContinueGame / HostGame / ServerBrowser pass their own title); AnimateSprite then runs on a 0.3 s timer (not emulated).
if "popup_wait" in _MENU:
    RUNTIME_TEXT[("W_PopupPleaseWait", "TitleText")] = ""

# ---------------------------------------------------------------- W_HostGameSetup (new world page), PC build, class defaults
# Construct (W_HostGameSetup.txt, ubergraph block 3719, a Sequence): Button_ModsSettings.SetVisibility(1 Collapsed) unless bCanUseMods AND GetAllowMods() == 2 (AllowMods);
#   Abiotic_GameInstance class default bCanUseMods = False -> Collapsed.  MP_HBox_LAN.SetVisibility(1) only on a console build -> stays visible.
#   TextInput_ServerName.SetText(player name) is the platform user name (AdvancedSessions GetPlayerName): runtime data, left empty.
#   SetupDifficultyButtons (after Delay 0) fills SettingRow_Difficulty / SettingRow_Hardcore (/ _LocalOnlyMods) with controls built from DT_SandboxOptions
#   rows (StyledComboBoxSetting / DefaultCheckBoxSetting): the controls are not drawn here; the rows' labels come from the instance's Label.
RUNTIME_VISIBILITY[("W_HostGameSetup", "Button_ModsSettings")] = "COLLAPSED"


def _resolved_label(name):
    def f(r):
        raw = instance_values(_MS + "W_HostGameSetup").get(name, {}).get("Label")
        t = _txt(raw)
        return {"Label": t} if t is not None else {}
    return f


for _n in ("SettingRow_Difficulty", "SettingRow_Hardcore", "SettingRow_LocalOnlyMods"):
    RUNTIME_INST[("W_HostGameSetup", _n)] = _resolved_label(_n)

# ---------------------------------------------------------------- W_Credits_Main (main menu credits), state "just after Construct, scroll offset 0"
# Construct (ui_logic/cfg/Blueprints/Widgets/Credits/W_Credits_Main.txt, ubergraph blocks 2840 / 3523 / 3357 / 3039 / 1294 ...): Scrollbox_Credits.ClearChildren();
#   GameplayMode False (class default; the pause menu opens it with True) -> WidgetSwitcher_0.SetActiveWidget(MenuButtons), MainBorder.SetVisibility(0), FadeIn (MainBorder opacity 0 -> 1,
#   end value 1 = the definition) and after FadeIn + 2 s `Scroll = true` (Tick scrolls: offset 0 here).
#   Then for every row of DT_GameCredits in table order (GameCreditHandleFunctionLibrary.GetAllGameCreditRowHandles; export tools/export/run_ue_export_menu.ps1):
#     - a row whose name contains "PRINCIPIUM" is skipped unless SandboxOption GameDifficulty >= 3 (block 1164; default DT_SandboxOptions GameDifficulty = 1);
#     - bIsCategoryHeader -> W_Credits_CategoryTitle (Text = Subject, Subtext = Title), padding Left 64 (block 1858);
#     - else OptionalImage valid -> W_Credits_GenericEntry (Name = Subject, Title = Title, ImageToShow = the texture), padding Left 64 (block 2397);
#     - else W_Credits_GenericEntry (Name = Subject, Title = Title, SmallText = name contains "MESSAGE_"), padding Left 64 (block 366).
#   All added with AddChild to Scrollbox_Credits and SetPadding(Left 64) (UserWidget padding).
_CR = "/Game/Blueprints/Widgets/Credits/"
RUNTIME_VISIBILITY[("W_Credits_Main", "MainBorder")] = "VISIBLE"
for _n in ("W_Credits_CategoryTitle", "W_Credits_GenericEntry", "W_Credits_GenericEntry_68"):
    RUNTIME_VISIBILITY[("W_Credits_Main", _n)] = "COLLAPSED"     # the editor placeholders: ClearChildren removes them


def credits_children(r):
    rows = data_table("DT_GameCredits")
    opt = data_table("DT_SandboxOptions").get("GameDifficulty", {})
    difficulty = int(opt.get("DefaultValue") or 0)
    out = []
    for n, (name, row) in enumerate(rows.items()):
        if "PRINCIPIUM" in name and difficulty < 3:
            continue
        pad = {"padding": "(Left=64.000000,Top=0.000000,Right=0.000000,Bottom=0.000000)"}
        if row.get("bIsCategoryHeader"):
            out.append(created_widget(_CR + "W_Credits_CategoryTitle", "Credit_%d" % n, inst={"Text": row.get("Subject", ""), "Subtext": row.get("Title", "")}, props=pad))
        else:
            inst = {"Name": row.get("Subject", ""), "Title": row.get("Title", "")}
            if row.get("OptionalImage"):
                inst["ImageToShow"] = row["OptionalImage"]
            elif "MESSAGE_" in name:
                inst["SmallText"] = "True"
            out.append(created_widget(_CR + "W_Credits_GenericEntry", "Credit_%d" % n, inst=inst, props=pad))
    return out


RUNTIME_CHILDREN[("W_Credits_Main", "Scrollbox_Credits")] = credits_children


# W_Credits_CategoryTitle.Construct (W_Credits_CategoryTitle.txt, blocks 54 / 185 / 59): Cat_Title.SetText(Text), visible (4) when Text is not empty;
#   Cat_Subtitle.SetText(Subtext), visible (4) when Subtext is not empty (both Collapsed in the definition).
def _rule_credits_category(r, inst, e, p):
    if e["name"] == "Cat_Title" and inst.get("Text"):
        p = dict(p, text=inst["Text"], visibility="SELF_HIT_TEST_INVISIBLE")
    elif e["name"] == "Cat_Subtitle" and inst.get("Subtext"):
        p = dict(p, text=inst["Subtext"], visibility="SELF_HIT_TEST_INVISIBLE")
    return p


# W_Credits_GenericEntry.Construct (W_Credits_GenericEntry.txt, a Sequence run in this order: image block 30 / 69, title block 192 / 264 / 423, name block 435 / 634 / 449,
#   small text block 755 / 765): ImageToShow valid -> Image.SetBrushFromTexture(ImageToShow, bMatchSize = True) (brush size = picture size) + Image and ImageSpacer visible (4);
#   Title not empty -> TitleText.SetText(Title), UniformGridPanel_157 and TitleText visible (4), else SingleName = True;
#   SingleName -> NameText_Centered.SetText(Name), visible (4), BottomSpacer.SetSize(1, 2); else NameText.SetText(Name), visible (4).
#   SmallText (row name contains "MESSAGE_"; no such row in DT_GameCredits) is not drawn.
def _rule_credits_entry(r, inst, e, p):
    n = e["name"]
    if n in ("Image", "ImageSpacer") and inst.get("ImageToShow"):
        p = dict(p, visibility="SELF_HIT_TEST_INVISIBLE")
        if n == "Image":
            tex = inst["ImageToShow"]
            local = texture_path("/Script/Engine.Texture2D'%s'" % tex)
            if local:
                w, h = png_size(local)
                brush = swap_resource(p["brush"], tex)
                brush = _re.sub(r"ImageSize=\(X=[-\d.]+,Y=[-\d.]+\)", "ImageSize=(X=%d.000000,Y=%d.000000)" % (w, h), brush)
                p = dict(p, brush=brush)
    elif n in ("UniformGridPanel_157", "TitleText") and inst.get("Title"):
        p = dict(p, visibility="SELF_HIT_TEST_INVISIBLE")
        if n == "TitleText":
            p = dict(p, text=inst["Title"])
    elif n == "NameText_Centered" and not inst.get("Title"):
        p = dict(p, text=inst.get("Name", ""), visibility="SELF_HIT_TEST_INVISIBLE")
    elif n == "NameText" and inst.get("Title"):
        p = dict(p, text=inst.get("Name", ""), visibility="SELF_HIT_TEST_INVISIBLE")
    elif n == "BottomSpacer" and not inst.get("Title"):
        p = dict(p, size="(X=1.0,Y=2.0)")
    return p


INSTANCE_RULES["W_Credits_CategoryTitle"] = _rule_credits_category
INSTANCE_RULES["W_Credits_GenericEntry"] = _rule_credits_entry

# ---------------------------------------------------------------- W_MenuPopup_TeleporterInput (state "popup_teleporter")
# Construct (W_MenuPopup_TeleporterInput.txt, ubergraph blocks 1173 / 91 ...): one W_TeleporterTag_Option per row of DT_TeleporterTags in table order
#   (TeleporterTagHandleFunctionLibrary.GetAllTeleporterTagRowHandles + GetTeleporterTagRow; export tools/export/run_ue_export_menu.ps1), Name = row Text, Index = loop counter,
#   AddChild to Scrollbox_Options, SetPadding(Top 5); then UpdateText(CurrentIndex = 0): the option at CurrentIndex becomes LastSelectedWidget and is disabled (SetIsEnabled(false)),
#   TextBox_Line.SetText(ToUpper(ItemFunctionLibrary.GetTeleporterIdentifier(CurrentIndex))) = identifier of the teleporter in the world: runtime data, left empty.
# W_TeleporterTag_Option.Construct (W_TeleporterTag_Option.txt, block 10): TextName.SetText(Format("{num} - {name}", num = Index, name = Name)).
def teleporter_options(r):
    out = []
    for n, (name, row) in enumerate(data_table("DT_TeleporterTags").items()):
        props = {"padding": "(Left=0.000000,Top=5.000000,Right=0.000000,Bottom=0.000000)"}
        if n == int(default_value(_MS + "W_MenuPopup_TeleporterInput", "CurrentIndex") or 0):
            props["is_enabled"] = False
        out.append(created_widget(_MS + "W_TeleporterTag_Option", "Tag_%d" % n, inst={"Name": _txt(row.get("Text")) or "", "Index": str(n)}, props=props))
    return out


RUNTIME_CHILDREN[("W_MenuPopup_TeleporterInput", "Scrollbox_Options")] = teleporter_options


def _rule_teleporter_option(r, inst, e, p):
    if e["name"] == "TextName":
        p = dict(p, text="%s - %s" % (inst.get("Index", "0"), inst.get("Name", "")))
    return p


INSTANCE_RULES["W_TeleporterTag_Option"] = _rule_teleporter_option

# ---------------------------------------------------------------- W_EscapeMenu_Main (pause menu), state "solo game, normal level, paused"
# Construct (W_EscapeMenu_Main.txt, ubergraph block 7826, a Sequence): W_MainMenuButton_ReportBug.SetVisibility(0) only when IsTRMode() (false -> Collapsed);
#   SetupPlayerName (PlayerName stays Collapsed, as in W_MainMenu_Master); on a console build Button_CopyText / LeaveFeedback collapse (PC: stay);
#   TextInput_Password.SetText(GameState.SessionShortCode) (AbioticGameState defaults are not exported: left empty);
#   RefreshEscapeMenu (block 10364): GamePausedText = Select(IsGamePaused, "menu_warninggamenotpaused", "menu_gamepaused") -> a solo game is paused -> "GAME IS PAUSED";
#   Respawn collapses when GameState.bHardcoreMode (assumed False);
#   current level not 'V_Intro' (block 8210 -> 8715): W_MainMenuButton_Respawn.SetVisibility(0), IsInTutorial = false (tutorial level: Respawn / PlayerManagement / Invite / ResetVOIP hidden);
#   IsStandalone() (solo) or LAN session -> W_MainMenuButton_Invite and GameJoinCode stay Collapsed (block 7856; an online session shows them).
RUNTIME_VISIBILITY[("W_EscapeMenu_Main", "W_MainMenuButton_Respawn")] = "VISIBLE"
RUNTIME_TEXT[("W_EscapeMenu_Main", "TextInput_Password")] = ""

# ---------------------------------------------------------------- mod load-order lists (Mods/W_EnabledModsList and its two child blueprints)
# W_EnabledModsList_LocalOnly / _HostSettingsPage have an empty WidgetTree and draw their parent's tree: W_EnabledModsList_LocalOnly.txt Construct calls W_EnabledModsList_C.Construct
# (parent call) and its PreConstruct calls UserWidget.PreConstruct then W_SaveButton.SetVisibility(1 Collapsed) (ubergraph block 145); the host-settings child has no PreConstruct.
# The two ListViews (ModOrderList, DisabledModList) are filled by RefreshList from AbioticModListLibrary.BuildLocalOnlyModLists(Items): the installed mods = runtime data, so empty here;
# LoadingOverlay stays Collapsed until RefreshModList calls ToggleLoadingScreen(true) (called by the screen that opens the list: not traced).
_MODS = _MS + "Mods/"
INHERIT_TREE[_MODS + "W_EnabledModsList_LocalOnly"] = _MODS + "W_EnabledModsList"
INHERIT_TREE[_MODS + "W_EnabledModsList_HostSettingsPage"] = _MODS + "W_EnabledModsList"
RUNTIME_VISIBILITY[("W_EnabledModsList_LocalOnly", "W_SaveButton")] = "COLLAPSED"
