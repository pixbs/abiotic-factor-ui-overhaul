# Rules of agent `invmodes`: the other modes of the inventory screen and inventory-adjacent widgets.
# Runs inside the generator's namespace (build_design.load_rule_files). Keys are (widget short name, element) so nothing here touches other screens.
#
# --mode NAME (generator hooks: SCREEN_MODES, NAV_ACTIVE):
#   W_PlayerInventory_Main.RefreshInventoryMode (ui_logic/cfg/Blueprints/Widgets/Inventory/W_PlayerInventory_Main.txt, listing line 2400) is RUN by
#   tools/listing_exec.py for the chosen EInventoryMode value, and what it does to the widgets is written into the generator's tables.
#   Nothing about a mode is typed in here by hand: which switcher child is active, which element is shown / hidden, the repair / butcher theme
#   (SetUniqueInventoryTheme), the hotbar (ToggleHotbarVis), the nav bar tab (UncheckAllTabs) all come out of the listing.
import importlib.util as _ilu

INV_MAIN = "/Game/Blueprints/Widgets/Inventory/W_PlayerInventory_Main"
INV_MODE_NAMES = ("Default", "ContainerView", "RepairBenchView", "ChemistryBenchView", "ArmorStand", "Transmog", "Butchering", "Trading",
                  "UpgradeView", "Custom", "Journal", "HealthPanel", "SkillPanel", "Crafting")
_LEXEC = [None]


def _listing_exec():
    if _LEXEC[0] is None:
        spec = _ilu.spec_from_file_location("listing_exec", os.path.join(ROOT, "tools", "listing_exec.py"))
        mod = _ilu.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _LEXEC[0] = mod
    return _LEXEC[0]


# E_ContainerType (ui_logic/_legacy/.../Blueprints/Data/E_ContainerType.uasset, DisplayNameMap via kismet-analyzer to-json): 0 Normal, 1 WithdrawOnly, 2 DepositOnly
CONTAINER_TYPES = ("Normal", "WithdrawOnly", "DepositOnly")
# State of the world that RefreshInventoryMode reads and the files cannot give (a save game / the object the player uses). Each is an assumption:
#  * the inventory is open (OwningCharacter.IsInventoryOpen), the screen is being drawn;
#  * an ActiveContainer (an inventory component whose InventorySlotType is InventoryBackpack = EInventorySlotType byte 1, which is what block 2149 of
#    RefreshInventoryMode demands for the container view) exists exactly in the modes whose branch reads it (container / armor stand / transmog / upgrade);
#  * an ActiveTrader exists in the Trading mode.
MODES_WITH_CONTAINER = ("ContainerView", "ArmorStand", "Transmog", "UpgradeView")
# Functions of W_PlayerInventory_Main that RefreshInventoryMode calls and that are NOT run (their effect is not on this screen's pictures):
#  UpdateInventoryBlur: sets the blur strength from the player's setting;  DelayedFocusPlayerInventory: keyboard focus after a delay;
#  JournalEntriesViewed: tells the HUD about unread journal entries (empty list on a new character);  UncheckAllTabs: array loops over the nav tabs
#  (the checked tab it leaves is derived separately in _nav_tab_for_mode).
INV_SKIP = {("W_PlayerInventory_Main", "UpdateInventoryBlur"), ("W_PlayerInventory_Main", "DelayedFocusPlayerInventory"),
            ("W_PlayerInventory_Main", "JournalEntriesViewed"), ("W_PlayerInventory_Main", "UncheckAllTabs")}
# RefreshInventoryMode block 2398 (after RefreshContainerInfoAndGrid): binds TryCloseInventory to the container actor's ContainerDestroyed delegate. No picture.
INV_HALT = {("W_PlayerInventory_Main", "RefreshInventoryMode", 2398)}


def _nav_tab_for_mode(L, ex, mode_index):
    """The nav tab UncheckAllTabs leaves active for an InventoryMode: the SwitchValue in its listing maps the mode byte to W_Inventory_NavBar.<Tab>
    or to a null object (no tab)."""
    fn = L.parse_listing(INV_MAIN)["UncheckAllTabs"]

    def find(n):
        if n.op == "EX_SwitchValue" and n.kids and n.kids[0].op == "EX_LocalVariable" and any(
                c.op == "case" and c.kids and c.kids[0].op == "EX_ByteConst" for c in n.kids[1:]):   # the switch over the mode byte
            return n
        for k in n.kids:
            r = find(k)
            if r is not None:
                return r
        return None
    sw = next((r for r in (find(fn["nodes"][o]) for o in fn["order"]) if r is not None), None)
    local = {L.name_in(sw.kids[0].rest): mode_index, "Temp_object_Variable": None, "Temp_object_Variable_1": None, "Temp_object_Variable_2": None}
    w = ex.ev(INV_MAIN, sw, local)
    return w.name if isinstance(w, L.W) else ""


def _short(asset):
    return asset.rsplit("/", 1)[-1]


def apply_listing_effects(ex):
    """Writes what a listing run did to widgets into the generator's tables. Returns lines describing it."""
    L = _listing_exec()
    out = []
    for (asset, elem), v in sorted(ex.vis.items()):
        RUNTIME_VISIBILITY[(_short(asset), elem)] = v
        out.append("%s.%s visibility %s" % (_short(asset), elem, v))
    for (asset, sw), child in sorted(ex.active.items()):
        names = [k["name"] for k in load(asset)["kids"].get(sw, [])]
        SWITCH_INDEX[sw] = names.index(child)
        out.append("%s active child %s (index %d)" % (sw, child, SWITCH_INDEX[sw]))
    for (asset, elem), props in sorted(ex.props.items()):
        key, el = (_short(asset), elem), load(asset)["by_name"][elem]
        if "brush_texture" in props and props["brush_texture"][0] == "object":
            _k, pkg, obj = props["brush_texture"]
            RUNTIME_PROPS.setdefault(key, {})["brush"] = swap_resource(el["props"]["brush"], "%s.%s" % (pkg, obj))
            out.append("%s.%s picture %s" % (key[0], elem, obj))
        if "style" in props and isinstance(props["style"], str):      # Button.SetStyle(<style variable>): the variable's class default text
            RUNTIME_PROPS.setdefault(key, {})["widget_style"] = props["style"]
            out.append("%s.%s style" % (key[0], elem))
        if "background_color" in props:
            c = props["background_color"]
            RUNTIME_PROPS.setdefault(key, {})["background_color"] = "(R=%g,G=%g,B=%g,A=%g)" % (c["R"], c["G"], c["B"], c["A"])
            out.append("%s.%s background colour" % (key[0], elem))
        if "text" in props and props["text"][0] == "format":     # Format(<string table text>, [{argument name, value}...])
            _k, pat, fargs = props["text"]
            text = loctable('LOCTABLE("%s", "%s")' % (pat[1], pat[2])) if pat[0] == "text" and pat[2] else None
            if text is not None:
                for a in fargs:
                    val = a["ArgumentValueInt"] if int(a["ArgumentValueType"]) == 0 else a["ArgumentValue"]
                    text = text.replace("{%s}" % a["ArgumentName"], str(val))
                RUNTIME_TEXT[key] = text
                out.append("%s.%s text %r" % (key[0], elem, text))
        if "text" in props and props["text"][0] == "text" and props["text"][2]:
            _k, table, tkey = props["text"]
            text = loctable('LOCTABLE("%s", "%s")' % (table, tkey))
            if text is not None:
                RUNTIME_TEXT[key] = text
                out.append("%s.%s text %r" % (key[0], elem, text))
        if "color_and_opacity" in props:
            c = props["color_and_opacity"]
            fmt = lambda d: "(R=%g,G=%g,B=%g,A=%g)" % (d["R"], d["G"], d["B"], d["A"])
            if el["class"] == "TextBlock":   # FSlateColor: ColorUseRule byte 0 = UseColor_Specified (ESlateColorStylingMode)
                RUNTIME_PROPS.setdefault(key, {})["color_and_opacity"] = "(SpecifiedColor=%s,ColorUseRule=UseColor_Specified)" % fmt(c["SpecifiedColor"])
            else:
                RUNTIME_PROPS.setdefault(key, {})["color_and_opacity"] = fmt(c)
            out.append("%s.%s colour" % (key[0], elem))
    return out


def _nsloctext(text):
    """NSLOCTEXT("ns", "key", "English text") as exported in a data table -> the English text."""
    m = re.match(r'NSLOCTEXT\("[^"]*",\s*"[^"]*",\s*"((?:[^"\\]|\\.)*)"\)$', text or "")
    return m.group(1) if m else None


TRADER = "/Game/Blueprints/Widgets/Trading/W_TraderScreen"


def panel_state(name):
    """What the panel widgets of a mode show right after the code in RefreshInventoryMode has set them up with NO particular object behind them.
    Each rule cites the listing it is read from; what depends on the particular container / save game is left undrawn or at the definition's value."""
    out = []
    if name == "ContainerView":
        # W_Inventory_Container ubergraph 3118-3303 (RefreshContainerInfoAndGrid): ContainerNameText.SetText(ToUpper(MainInventoryComponent.DisplayName)),
        # the icon is loaded from MainInventoryComponent.DisplayIcon into the material of `Icon` (OnLoaded: Icon Visible, BackupIcon Hidden), and
        # Button_EditContainerName is Visible only when MainInventoryComponent.CustomDisplayName (and the platform allows UGC), else Hidden (blocks 2589 / 305).
        # All of them are properties of the particular container's inventory component (not in any exported file): left undrawn.
        RUNTIME_TEXT[("W_Inventory_Container", "ContainerNameText")] = ""
        RUNTIME_VISIBILITY[("W_Inventory_Container", "BackupIcon")] = "HIDDEN"
        RUNTIME_VISIBILITY[("W_Inventory_Container", "Button_EditContainerName")] = "HIDDEN"
        out.append("container name / icon / rename button undrawn (per-container data)")
    elif name == "ArmorStand":
        # W_Inventory_ArmorStand `Setup Armor Stand Slots` (blocks 1527-1948): GetDynamicProperty(owner's changeable data, key 7) -> Value (0 when the
        # property is not stored: a fresh stand), PoseRows = GetAllArmorStandPoseRowHandles (the rows of DT_ArmorStandPose in table order),
        # CurrentPoseName_Text.SetText(PoseRows[Value].Pose_Name). ASSUMED (native functions): a missing property leaves Value = 0, the handles come
        # in table order. DT_ArmorStandPose exported with tools/export/run_ue_export_invmodes.ps1.
        rows = list(data_table("DT_ArmorStandPose").values())
        pose = _nsloctext(rows[0].get("Pose_Name")) if rows else None
        if pose:
            RUNTIME_TEXT[("W_Inventory_ArmorStand", "CurrentPoseName_Text")] = pose
            assumptions.add("ArmorStand: GetDynamicProperty (native) leaves Value 0 when the property is missing; GetAllArmorStandPoseRowHandles (native) returns the rows of DT_ArmorStandPose in table order")
            out.append("pose name %r" % pose)
    elif name == "Trading":
        # W_TraderScreen.Construct -> SetTradeItemCount(1) -> EligibleToTrade + UpdateButtonVisuals (W_TraderScreen.txt ubergraph 7977 / 7997) is RUN: no item is
        # selected (SelectedItem null), so CanTrade is false: the buy button gets the Disallowed style / colours and its text "BUY (1x)", the count arrows their
        # disabled colour. RefreshTradeScreen (ubergraph 3550) then ClearChildren()s the ShopGridPanel (placeholder entries removed) and fills it, sets the
        # title name and the trader picture from the ActiveTrader's NPC rows: the trader is world data (not drawn).
        L = _listing_exec()
        ex = L.Exec(load, {"W_TraderScreen.SelectedItem": None}, default_value, soft=False)
        ex.run(TRADER, "Construct")
        out += apply_listing_effects(ex)
        RUNTIME_TEXT[("W_TraderScreen", "TitleWith_Trading")] = ""
        out.append("trader name / picture / stock undrawn (NPC data)")
    elif name == "UpgradeView":
        # W_Inventory_UpgradeBench RefreshItemUpgradeSlot (ubergraph): UGrid_Enhancements.ClearChildren() removes the four placeholder entries; with the
        # item slot empty the inventory is not full -> block 3591 / 3637: SelectedUpgrade = None, OnUpgradeSelectionChanged(-1); that function has no
        # entry at index -1 -> block 964: Button_UpgradeItem.SetIsEnabled(false).
        RUNTIME_PROPS[("W_Inventory_UpgradeBench", "Button_UpgradeItem")] = {"is_enabled": False}
        out.append("upgrade button disabled (no item in the slot)")
    return out


def inventory_mode(mode):
    """Screen state of W_PlayerInventory_Main for EInventoryMode `mode` (see the header of this file). `Mode:Variant` picks a variant of the mode:
    ContainerView:<E_ContainerType name>."""
    global NAV_ACTIVE
    L = _listing_exec()
    name, _sep, variant = mode.partition(":")
    modes = usmap_enum("EInventoryMode")
    if name not in modes[:-1]:
        raise SystemExit("unknown EInventoryMode %r; values: %s" % (name, ", ".join(modes[:-1])))
    idx = modes.index(name)
    R = L.Ref
    facts = {"W_PlayerInventory_Main.OwningCharacter": R("OwningCharacter"), "OwningCharacter.IsInventoryOpen": True,
             "OwningCharacter.MyPlayerController": R("PlayerController"),
             "W_PlayerInventory_Main.ActiveContainer": R("ActiveContainer") if name in MODES_WITH_CONTAINER else None,
             "ActiveContainer.InventorySlotType": 1,
             "W_PlayerInventory_Main.ActiveTrader": R("ActiveTrader") if name == "Trading" else None}
    skip, descend = set(INV_SKIP), set()
    if name == "ContainerView":
        # The container widget's own refresh (W_Inventory_Container.txt: SetInventoryReference, RefreshContainerInfoAndGrid -> ubergraph 7556) is run
        # with the inventory component of the container. Only its ContainerType is a fact here; DisplayName, DisplayIcon, CustomDisplayName,
        # HasSlotRequirementOverrides, the owner actor (TrashCanCheck) and the slot count belong to the particular container (not known: left
        # undrawn / at the definition's value, listed in `unresolved`).
        ctype = CONTAINER_TYPES.index(variant or "Normal")
        facts.update({"W_Inventory_Container.W_InventoryGrid.MainInventoryComponent": R("MainInventoryComponent"), "MainInventoryComponent.ContainerType": ctype})
        descend |= {("W_Inventory_Container", "SetInventoryReference"), ("W_Inventory_Container", "RefreshContainerInfoAndGrid")}
        skip |= {("W_Inventory_Container", "TrashCanCheck"), ("W_Inventory_Container", "UpdateContainerStatusIcons")}
    ex = L.Exec(load, facts, default_value, descend=descend, skip=skip, halt=INV_HALT)
    ex.run(INV_MAIN, "RefreshInventoryMode", vars={"InventoryMode": idx})
    final = ex.vars[(INV_MAIN, "InventoryMode")]
    NAV_ACTIVE = _nav_tab_for_mode(L, ex, final)
    PROMPT_BAR_ON[0] = True   # the prompt bar under the backpack grid has its entries in every mode of the inventory screen
    lines = apply_listing_effects(ex) + panel_state(name)
    if os.environ.get("INVMODES_DEBUG"):
        print("  trace:", ex.trace)
        print("  calls not run:", ["%s.%s" % ((c[0][1] if isinstance(c[0], tuple) else c[0]), c[1]) for c in ex.calls])
        print("  unresolved:", ex.unresolved)
    return "InventoryMode %s (%d), nav tab %r; %s" % (modes[final], final, NAV_ACTIVE, "; ".join(lines))


_modes = globals().get("SCREEN_MODES")
if _modes is not None:   # the core of this generator knows --mode
    _modes[INV_MAIN] = inventory_mode


# Derived widget blueprints (no tree of their own). W_TransmogItemSlot_C: SuperIndex of ui_logic/_legacy/.../W_TransmogItemSlot.uasset -> import
# W_InventoryItemSlot_C (kismet-analyzer --ue-version VER_UE5_4 to-json). Its class defaults differ from the parent's in SlotTheme=White,
# Hidden=False, AllowClickEmptyToHide=True (ui_source/.../W_TransmogItemSlot.defaults.t3d).
_parents = globals().get("WIDGET_PARENTS")
if _parents is not None:
    _parents["/Game/Blueprints/Widgets/Inventory/W_TransmogItemSlot"] = "/Game/Blueprints/Widgets/Inventory/W_InventoryItemSlot"


# ---------------------------------------------------------------- button prompt bar (W_ButtonPromptHelperBar, "Quick-Transfer / Item Options / Drop Item")
# The bar's entries are created by code. W_ButtonPromptHelperBar.Construct (ui_logic/cfg/.../W_ButtonPromptHelperBar.txt, ubergraph 15-868, guarded by
# RanConstruct) walks `ActionPromptsToDisplay` (class default of the bar, ui_source/.../W_ButtonPromptHelperBar.defaults.t3d lines 295-297: text key +
# input rows) and for each creates a W_ButtonPromptHelper_Entry (TextToDisplay, Inputs), adds it to HorizontalBox_77 and, from the second one on, gives its
# slot Padding (Left 10, Top 0, Right 0, Bottom 6.5). W_ButtonPromptHelper_Entry.Construct (W_ButtonPromptHelper_Entry.txt: ClearChildren, AddKeybinds,
# AddText): for every input i: from i = 1 on a W_ButtonPromptHelper_TextLine with Text "+" (the literal in AddKeybinds, offset 309), then a W_Keybind with
# Keybind = Inputs[i] and RenderScale 1.4; afterwards a W_ButtonPromptHelper_TextLine with Text = TextToDisplay.
# The entries are only drawn when PROMPT_BAR_ON[0] is set (the modes of this file set it): drawing them in the plain backpack tab changes that
# tab, which this task must not do (the main session can enable it there by setting the flag).
PROMPT_BAR_ON = [False]
PBAR, PENTRY, PTEXT, PKEYBIND = ("/Game/Blueprints/Widgets/Inventory/W_ButtonPromptHelperBar", "/Game/Blueprints/Widgets/Inventory/W_ButtonPromptHelper_Entry",
                                 "/Game/Blueprints/Widgets/Inventory/W_ButtonPromptHelper_TextLine", "/Game/Blueprints/Widgets/W_Keybind")


def _instance_array(owner, element, prop):
    """Items of an array variable set on a nested widget instance in its owner's native export (`<prop>(n)=<value>` lines of the element's block)."""
    path = os.path.join(SRC, owner[len("/Game/"):].replace("/", os.sep) + ".class.t3d")
    items, inside = {}, False
    for line in read_text(path).splitlines():
        s = line.strip()
        m = re.match(r'Begin Object (?:Class=\S+ )?Name="([^"]+)"', s)
        if m:
            inside = m.group(1) == element
        elif inside:
            m = re.match(r"%s\((\d+)\)=(.*)$" % re.escape(prop), s)
            if m:
                items[int(m.group(1))] = m.group(2).strip()
    return [items[i] for i in sorted(items)]


def _prompt_bar_entries(r):
    if not PROMPT_BAR_ON[0]:
        return []
    assumptions.add("Prompt bar key pictures: the game's key -> picture table (StyledKeyLabel.GetIcon, native) is not readable; LeftShift / LeftMouseButton / "
                    "RightMouseButton are taken as Keyboard_Black_Shift / _Mouse_Left / _Mouse_Right (file names in the pak; matches preview/real_bp.webp)")
    # ActionPromptsToDisplay is set on the bar instance in W_Inventory_PlayerBackpack.class.t3d (the only widget that places the bar; lines 295-297)
    out = []
    for i, raw in enumerate(_instance_array("/Game/Blueprints/Widgets/Inventory/W_Inventory_PlayerBackpack", "W_ButtonPromptHelperBar", "ActionPromptsToDisplay")):
        text = loctable(re.search(r"DisplayTextToUser_\w+=(LOCTABLE\([^)]*\))", raw).group(1)) or ""
        rows = re.findall(r'RowName="([^"]*)"', raw)
        slot = {"padding": "(Left=10.000000,Top=0.000000,Right=0.000000,Bottom=6.500000)"} if i > 0 else {}
        out.append(created_widget(PENTRY, "PromptEntry_%d" % i, inst={"TextToDisplay": text, "Inputs": rows}, slot=slot))
    return out


def _prompt_entry_children(r):
    inputs, text = r.inst.get("Inputs") or [], r.inst.get("TextToDisplay") or ""
    out = []
    for i, row in enumerate(inputs):
        if i > 0:
            out.append(created_widget(PTEXT, "Plus_%d" % i, inst={"Text": "+"}))
        out.append(created_widget(PKEYBIND, "Key_%d" % i, inst={"Keybind": '(RowName="%s")' % row},
                                  props={"render_transform": "(Scale=(X=1.400000,Y=1.400000))"}))
    out.append(created_widget(PTEXT, "Label", inst={"Text": text}))
    return out


def _rule_prompt_textline(r, inst, e, p):
    # W_ButtonPromptHelper_TextLine.PreConstruct (ubergraph 10): TextBlock_71.SetText(Text)
    if e["name"] == "TextBlock_71" and inst.get("Text") is not None:
        p = dict(p, text=inst["Text"])
    return p


RUNTIME_CHILDREN[("W_ButtonPromptHelperBar", "HorizontalBox_77")] = _prompt_bar_entries
RUNTIME_CHILDREN[("W_ButtonPromptHelper_Entry", "HorizontalBox")] = _prompt_entry_children
INSTANCE_RULES["W_ButtonPromptHelper_TextLine"] = _rule_prompt_textline
# The key -> picture table of the game (StyledKeyLabel.GetIcon, native) is not readable. The pak has Keyboard_Black_Shift / _Mouse_Left / _Mouse_Right
# next to the letter keys the generator already maps by name; ASSUMED here for the three keys of this bar (the real screenshot preview/real_bp.webp shows
# a Shift key cap and mouse pictures in this bar).
_kin = globals().get("KEY_ICON_NAMES")
if _kin is not None:
    _kin.update({"LeftShift": "Shift", "LeftMouseButton": "Mouse_Left", "RightMouseButton": "Mouse_Right"})


# ---------------------------------------------------------------- popups that need an item or an event (each is a --mode of its own widget)
CTX_MENU = "/Game/Blueprints/Widgets/Inventory/W_Inventory_ItemContextMenu"
SPLIT_MENU = "/Game/Blueprints/Widgets/Inventory/W_SplitStackMenu"
REWARD_POPUP = "/Game/Blueprints/Widgets/Inventory/W_CraftingRewardPopup"
PROMPT_BAR = "/Game/Blueprints/Widgets/Inventory/W_ButtonPromptHelperBar"


def context_menu_specimen(mode):
    """W_Inventory_ItemContextMenu: which entries exist depends entirely on the item (InitializeContextMenu, ubergraph / function listing
    W_Inventory_ItemContextMenu.txt line 1123): VerticalBox_126 is shown by it (SetVisibility(4), ubergraph 454) and then each of Take / PrimaryUse / SplitStack /
    UnloadMagazine / PourOut / Favorite / ApplyCoating / Rename / Repair / Recharge is Visible or Collapsed by a property of the item or the slot; Drop keeps its
    definition value (Visible). With no item nothing opens this menu, so this is a SPECIMEN: the box shown and every entry visible, in the order of the
    definition. The two texts code writes into the Take / Use entries are the first ones listed in InitializeContextMenu: itemmenu_take, itemmenu_consume."""
    entries = ("Button_Take", "Button_PrimaryUse", "Button_SplitStack", "Button_UnloadMagazine", "Button_PourOut", "Button_Favorite", "Button_ApplyCoating",
               "Button_Rename", "Button_Drop", "Button_Repair", "Button_Recharge")
    RUNTIME_VISIBILITY[("W_Inventory_ItemContextMenu", "VerticalBox_126")] = "SELF_HIT_TEST_INVISIBLE"
    for n in entries:
        RUNTIME_VISIBILITY[("W_Inventory_ItemContextMenu", n)] = "VISIBLE"
    for elem, key in (("TakeText", "itemmenu_take"), ("PrimaryUseText", "itemmenu_consume")):
        RUNTIME_TEXT[("W_Inventory_ItemContextMenu", elem)] = loctable('LOCTABLE("/Game/StringTables/StringTable_Inventory.StringTable_Inventory", "%s")' % key) or ""
    return "specimen: menu box shown, all 11 entries visible; Take = %r, Use = %r" % (
        RUNTIME_TEXT[("W_Inventory_ItemContextMenu", "TakeText")], RUNTIME_TEXT[("W_Inventory_ItemContextMenu", "PrimaryUseText")])


def split_stack_shown(mode):
    """W_SplitStackMenu after ToggleSplitStack(True, slot) + RefreshSplitStack (W_SplitStackMenu.txt ubergraph 2456-3007): the menu Visible, the item slot
    HitTestInvisible; on mouse + keyboard the three key hints and the spin box are Collapsed (IsUsingGamepad false: blocks 2893-3007, as defined).
    SplitAmount = "<split value> / <stack>" (Update Split Count) and the slot's item belong to the stack being split: undrawn."""
    RUNTIME_TEXT[("W_SplitStackMenu", "SplitAmount")] = ""
    RUNTIME_VISIBILITY[("W_SplitStackMenu", "W_InventoryItemSlot")] = "HIT_TEST_INVISIBLE"
    return "shown, no item: amount text and slot content undrawn; the slider (Slider class) is not drawable by the generator"


def reward_popup_shown(mode):
    """W_CraftingRewardPopup after ShowCraftReward (W_CraftingRewardPopup.txt ubergraph 781-944): SetVisibility(Visible), TitleMain_1.SetText(<crafted item name>)
    and the `Popup` animation. The name belongs to the crafted item: undrawn; the animation (MovieScene) is not emulated."""
    RUNTIME_TEXT[("W_CraftingRewardPopup", "TitleMain_1")] = ""
    return "shown, item name undrawn"


def prompt_bar_default(mode):
    PROMPT_BAR_ON[0] = True
    return "entries created by Construct (ActionPromptsToDisplay of the bar instance in W_Inventory_PlayerBackpack)"


for _asset, _fn in ((CTX_MENU, context_menu_specimen), (SPLIT_MENU, split_stack_shown), (REWARD_POPUP, reward_popup_shown), (PROMPT_BAR, prompt_bar_default)):
    if _modes is not None:
        _modes[_asset] = _fn


# ---------------------------------------------------------------- item tooltip of an empty gear slot (W_InventoryItemSlot_Tooltip)
TOOLTIP = "/Game/Blueprints/Widgets/Inventory/W_InventoryItemSlot_Tooltip"


def tooltip_empty_slot(mode):
    """W_InventoryItemSlot.ToggleItemTooltip, empty slot with HasEmptySlotTooltip (W_InventoryItemSlot.txt ToggleItemTooltip blocks 2688-3596): creates
    W_InventoryItemSlot_Tooltip with ItemData = a struct whose ItemName is the slot's EmptySlotTooltipText (everything else zero), TooltipState 1,
    InvSlotType = the slot's, then RefreshTooltipInformation + AddToViewport. `mode` = the string-table key of EmptySlotTooltipText (e.g. equipslot_head,
    set on the gear slots of W_Inventory_ArmorStand.class.t3d / W_Inventory_Transmog.class.t3d).
    Drawn: ItemName_Text = that text (RefreshTooltipInformation block 1948 formats the item name), Tooltip_Border visible (UpdateExternalValues block 15:
    SetVisibility(3)). Everything else keeps the definition (collapsed): with zero ItemData the weight is 0 (Weight_Text.SetVisibility(1), blocks 20670 / 22157)
    and the data-driven lines are false. NOT RUN (native functions of the game module, bodies not readable): ItemFunctionLibrary.GetItemTypeText (EquipSlotText,
    block 10845) and CharacterItemWeightModifiers; the line format of block 1948 beyond the name is not traced."""
    text = loctable('LOCTABLE("/Game/StringTables/StringTable_Inventory.StringTable_Inventory", "%s")' % mode)
    if text is None:
        raise SystemExit("string table entry %s not found" % mode)
    RUNTIME_TEXT[("W_InventoryItemSlot_Tooltip", "ItemName_Text")] = text
    RUNTIME_VISIBILITY[("W_InventoryItemSlot_Tooltip", "Tooltip_Border")] = "HIT_TEST_INVISIBLE"
    return "empty slot tooltip %r (name line only)" % text


if _modes is not None:
    _modes[TOOLTIP] = tooltip_empty_slot
