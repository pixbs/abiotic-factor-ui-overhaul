# Rules of agent `filled`: filled-in (save-game) states of the inventory screens. Runs inside the generator's namespace (load_rule_files).
#
# The principle: a sample-state file (tools/sample_state.json, chosen with `--state`) says WHAT the save game holds; the game's own widget code
# (listings in ui_logic/cfg, cited at every rule) says HOW each value is drawn. Nothing in this file is looked up from a screenshot.
# Generator hooks used: STATE_HOOKS, SLOT_ITEMS, GRID_ITEMS, ITEM_ELEMENT_RULES, Renderer.item, --state.
import math as _math

_FILLED_CORE = all(_n in globals() for _n in ("STATE_HOOKS", "SLOT_ITEMS", "GRID_ITEMS", "ITEM_ELEMENT_RULES"))

W_BACKPACK = "/Game/Blueprints/Widgets/Inventory/W_Inventory_PlayerBackpack"
W_CONTAINER = "/Game/Blueprints/Widgets/Inventory/W_Inventory_Container"
W_EQUIP = "/Game/Blueprints/Widgets/Inventory/W_Inventory_EquipSlots"
W_HOTBAR = "/Game/Blueprints/Widgets/W_PlayerHUD_Hotbar"
W_INV_MAIN = "/Game/Blueprints/Widgets/Inventory/W_PlayerInventory_Main"
INV_STR = '/Game/StringTables/StringTable_Inventory.StringTable_Inventory'
_TEX = "/Script/Engine.Texture2D'%s'"


def _short_name(asset):
    return asset.rsplit("/", 1)[-1]


def _color(c):
    return "(R=%g,G=%g,B=%g,A=%g)" % (c["R"], c["G"], c["B"], c["A"])


def _text_of(v):
    """NSLOCTEXT("table", "key", "English") / LOCTABLE("table", "key") of an item table cell -> text."""
    m = re.search(r'NSLOCTEXT\("[^"]*",\s*"[^"]*",\s*"((?:[^"\\]|\\.)*)"\)', v or "")
    if m:
        return m.group(1).replace("\\'", "'").replace('\\"', '"')
    return loctable(v) or (v or "")


# ---------------------------------------------------------------- items
def make_item(entry, slot_type, hide_weight_bg=False, selected=False, **extra):
    """What W_InventoryItemSlot.UpdateSlot_UI is given for one inventory slot: the row handle (ItemInSlot) and ItemChangeableStats.
    `entry` = {"item": <row of ItemTable_Global>, "stack", "durability" (CurrentItemDurability / MaxItemDurability), "liquid", "liquid_level"}."""
    if not entry:
        return None
    row = data_table("ItemTable_Global").get(entry["item"])
    if row is None:
        raise SystemExit("sample state: unknown item row %r (not in ItemTable_Global)" % entry["item"])
    liquid = parse(row["LiquidData"]) if row.get("LiquidData") else {}
    liquid = liquid if isinstance(liquid, dict) else {}
    it = {"row": entry["item"], "data": row, "name": _text_of(row.get("ItemName")), "icon": row.get("InventoryIcon"),
          "stack": int(entry.get("stack", 1)),
          # ItemTable_Global.json lists only values that differ from the struct default; a missing CanLoseDurability is the default (True):
          # spear / hammer / chef hat have no entry and show a bar in the screenshots, items with an explicit False (screwdriver) do not.
          "can_lose_durability": row.get("CanLoseDurability", True) is not False,
          "durability": entry.get("durability"),
          "max_liquid": float(liquid.get("MaxLiquid", 0) or 0), "allowed_liquids": liquid.get("AllowedLiquids") or [],
          "liquid": entry.get("liquid"), "liquid_level": entry.get("liquid_level", 0),
          "weight": float(row.get("Weight", 0) or 0), "slot_type": slot_type, "hide_weight_bg": hide_weight_bg, "selected": selected}
    it.update(extra)
    return it


def _state_hotbar_entry(index):
    for e in STATE.get("hotbar", []):
        if e["slot"] == index:
            return e
    return None


def _equipment(slot_type):
    return STATE.get("equipment", {}).get(slot_type)


def _backpack_row():
    e = _equipment("EquipmentSlot_Backpack")
    return data_table("ItemTable_Global")[e["item"]] if e else None


def _bool_inst(inst, key, asset=SLOT_ASSET):
    return (inst.get(key) or default_value(asset, key)) == "True"


def _slot_items_equip(r, inst):
    st = inst.get("SlotType", "").strip('"')
    return make_item(_equipment(st), "equipment", hide_weight_bg=_bool_inst(inst, "HideWeightBackground"))


def _slot_items_hotbar(r, inst):
    idx = int(inst.get("SlotIndex", 0))
    # W_PlayerHUD_Hotbar.UpdateHotbar (W_PlayerHUD_Hotbar.txt, ubergraph block 306-990): HotbarSlots[i].UpdateSlot_UI(CharacterHotbarInventory.CurrentInventory[i],
    #   stats, Selected = (hotbar inventory == CurrentHotbarSlotSelected.Inventory and i == CurrentHotbarSlotSelected.Index), ...)
    return make_item(_state_hotbar_entry(idx), "hotbar", hide_weight_bg=_bool_inst(inst, "HideWeightBackground"),
                     selected=STATE.get("hotbar_selected") == idx)


def _grid_backpack(r):
    # W_InventoryGrid.RefreshGrid (W_InventoryGrid.txt ubergraph, block 2050 on): one slot per entry of MainInventoryComponent.CurrentInventory. The backpack grid's
    # component is CharacterInventory, whose length is the equipped backpack's EquipmentData.ContainerCapacity (backpack_security: 21).
    slots = STATE["backpack"]["slots"]
    row = _backpack_row()
    cap = int(parse(row["EquipmentData"])["ContainerCapacity"]) if row else 0
    if len(slots) != cap:
        raise SystemExit("sample state: backpack has %d slots, the equipped backpack holds %d" % (len(slots), cap))
    return [make_item(e, "backpack") for e in slots]


def _grid_container(r):
    return [make_item(e, "container") for e in STATE["container"]["slots"]]


# ---------------------------------------------------------------- what the slot code does with the item (W_InventoryItemSlot.txt)
def _icon_rule(r, it, e, p):
    # UpdateSlot_UI (ubergraph block 3503 / 3599): Icon.GetDynamicMaterial().SetTextureParameterValue("IconImage", <InventoryIcon of the row>);
    # Icon.SetVisibility(4); Icon.SetRenderScale(1,1); Icon.SetColorAndOpacity(white) (block 1464 / 3963).
    # The Icon brush is the material M_IconImage (ui_source/_materials_M_IconImage.t3d): with its static switch "Blueprint" off (the default) the
    # output is IconImage.rgb x Color(white) with IconImage.a as opacity, i.e. the picture itself.
    bar = _bars_visible(it)
    # block 4131-4457: Icon.SetRenderTranslation((bar visible) ? (-1, -2.15) : (-1, 0))
    rt = "(Translation=(X=-1.000000,Y=%f),Scale=(X=1.000000,Y=1.000000),Shear=(X=0.000000,Y=0.000000),Angle=0.000000)" % (-2.15 if bar else 0.0)
    return dict(p, brush=swap_resource(p["brush"], it["icon"]), visibility="SELF_HIT_TEST_INVISIBLE",
                color_and_opacity=it.get("icon_tint") or "(R=1.000000,G=1.000000,B=1.000000,A=1.000000)", render_transform=rt)


def _durability_shown(it):
    # ToggleDurabilityBar(Show = LastItemCanLoseDurability and not RepresentationOnly): the bar is Collapsed when Current/Max >= 1 (ToggleDurabilityBar block 19-135)
    return not it.get("representation_only") and it["can_lose_durability"] and it["durability"] is not None and it["durability"] < 1


def _liquid_shown(it):
    # ToggleLiquidFillBar(Show = AllowedLiquids not empty or CookableData.StartingPortions > 1) (ubergraph block 2148-2349); portions need a cooking state: not drawn
    return not it.get("representation_only") and bool(it["allowed_liquids"])


def _bars_visible(it):
    return _durability_shown(it) or _liquid_shown(it)


def _stack_rule(r, it, e, p):
    # ubergraph block 2719-2943: CurrentStack > 1 -> StackText.SetVisibility(4) + SetText(CurrentStack); else Hidden(2)
    if it.get("recipe_need") is not None:
        # Update Recipe Item Count In Slot (W_InventoryItemSlot.txt): StackText.SetVisibility(4), text "{ItemCount} / {AmountNeeded}" ("*" above 999)
        have = it["recipe_have"]
        return dict(p, text="%s / %d" % ("*" if have > 999 else have, it["recipe_need"]), visibility="SELF_HIT_TEST_INVISIBLE")
    if it["stack"] > 1:
        return dict(p, text=str(it["stack"]), visibility="SELF_HIT_TEST_INVISIBLE")
    return dict(p, visibility="HIDDEN")


def _durability_rule(r, it, e, p):
    if _durability_shown(it):
        return dict(p, visibility="SELF_HIT_TEST_INVISIBLE", percent=float(it["durability"]))
    return dict(p, visibility="COLLAPSED")


def _liquid_colors():
    return {m.group(1): {"R": float(m.group(2)), "G": float(m.group(3)), "B": float(m.group(4)), "A": float(m.group(5))} for m in re.finditer(
        r"\((\w+), \(R=([\d.]+),G=([\d.]+),B=([\d.]+),A=([\d.]+)\)\)", default_value(SLOT_ASSET, "LiquidFillColors") or "")}


def _fill_rule(r, it, e, p):
    # ToggleLiquidFillBar block 74-623: FillLevel.SetVisibility(4); SetPercent(LiquidLevel / MaxLiquid); SetFillColorAndOpacity(LiquidFillColors[CurrentLiquid])
    if not _liquid_shown(it):
        return dict(p, visibility="COLLAPSED")
    color = _liquid_colors().get(it["liquid"])
    q = dict(p, visibility="SELF_HIT_TEST_INVISIBLE", percent=min(1.0, it["liquid_level"] / it["max_liquid"]) if it["max_liquid"] else 0.0)
    if color:
        q["fill_color_and_opacity"] = _color(color)
    return q


def item_total_weight(it):
    """AbioticFunctionLibrary.Calculate Item Weight (ui_logic/cfg/Blueprints/Libraries/AbioticFunctionLibrary.txt, function listing): ItemDefaultWeight x
    sandbox ItemWeightMultiplier (not in the files: 1.0, the default, assumed) x CurrentStack, x 0.75 (HotbarWeightMultiplier) when InventorySlotType == 0 (hotbar).
    The liquid part (weightless liquids, LiquidWeightMultiplier) is not added."""
    w = it["weight"] * max(it["stack"], 1)
    return w * 0.75 if it["slot_type"] == "hotbar" else w


def _weight_bg_rule(r, it, e, p):
    # RefreshWeightIndicator (W_InventoryItemSlot.txt, function listing): WeightBG is Visible unless RepresentationOnly / PinnedRecipeItemPresent / HideWeightBackground;
    # a = FMin(NormalizeToRange(TotalWeight, MinWeightShown, MaxWeightShown), MaxWeightShown); opacity = a * 0.25; colour = LinearColorLerp((0.53,0.97,1), (1,0.36,0.12), a)
    if it["hide_weight_bg"] or it.get("representation_only"):
        return dict(p, visibility="HIDDEN")
    lo = float(default_value(SLOT_ASSET, "MinWeightShown")); hi = float(default_value(SLOT_ASSET, "MaxWeightShown"))
    a = min((item_total_weight(it) - lo) / (hi - lo), hi)
    c0, c1 = (0.530209, 0.970136, 1.0), (1.0, 0.362058, 0.119992)
    col = {k: max(0.0, min(1.0, c0[i] + (c1[i] - c0[i]) * a)) for i, k in enumerate("RGB")}
    col["A"] = 1.0
    return dict(p, visibility="VISIBLE", render_opacity=max(0.0, a * 0.25), color_and_opacity=_color(col))


def _bg_rule(r, it, e, p):
    # W_RecipeBookEntryButton.OnListItemObjectSet (ubergraph block 2217): W_InventorySlot.BG.SetVisibility(Collapsed) - the tile's check box is the background
    return dict(p, visibility="COLLAPSED") if it.get("hide_bg") else p


def _selection_rule(r, it, e, p):
    # UpdateSlot_UI block 6207-6312: Selected -> SelectionBorder.SetVisibility(4)
    return dict(p, visibility="SELF_HIT_TEST_INVISIBLE") if it["selected"] else p


# ---------------------------------------------------------------- weight and money texts of the backpack header
def _weights():
    hot = sum(item_total_weight(make_item(e, "hotbar")) for e in STATE.get("hotbar", []))
    row = _backpack_row()
    reduction = float(parse(row["EquipmentData"]).get("ContainerWeightReduction", 0)) if row else 0.0
    # ASSUMPTION (C++ Abiotic_InventoryComponent.CurrentTotalInventoryWeight is not readable): the sum of Calculate Item Weight over the slots, the backpack
    # inventory reduced by the backpack's EquipmentData.ContainerWeightReduction.
    bag = sum(item_total_weight(make_item(e, "backpack")) for e in STATE["backpack"]["slots"] if e) * (1.0 - reduction)
    return hot + bag


def _weight_color(pct):
    # W_InventoryWeight.UpdateWeightBar (W_InventoryWeight.txt): SelectColor chain: < 0.75 blue, < 0.95 yellow, < 1 light red, >= 1 red
    if pct >= 1:
        return {"R": 1.0, "G": 0.0, "B": 0.0, "A": 1.0}
    if pct >= 0.95:
        return {"R": 1.0, "G": 0.192708, "B": 0.192708, "A": 1.0}
    if pct >= 0.75:
        return {"R": 1.0, "G": 0.786505, "B": 0.125, "A": 1.0}
    return {"R": 0.165132, "G": 0.558341, "B": 0.921582, "A": 1.0}


def _apply_state(state):
    assumptions.add("Calculate Item Weight: sandbox ItemWeightMultiplier = 1 (default, not in the files); liquid weight not added")
    assumptions.add("CurrentTotalInventoryWeight (C++): sum of item weights, backpack part x (1 - ContainerWeightReduction)")
    assumptions.add("GetInventoryWeightPercent (C++): (hotbar + backpack weight) / MaxInventoryWeight")
    assumptions.add("ArmorDefenseValue (C++): sum of EquipmentData.ArmorBonus of the equipped items")
    # slots placed in layouts: equipment slots (W_Inventory_EquipSlots, EquipSlot_Backpack in the backpack header), hotbar slots
    for asset, fn in ((W_EQUIP, _slot_items_equip), (W_BACKPACK, _slot_items_equip), (W_HOTBAR, _slot_items_hotbar)):
        for name, el in load(asset)["by_name"].items():
            if el["class_path"].startswith(SLOT_ASSET + "."):
                SLOT_ITEMS[(_short_name(asset), name)] = fn
    GRID_ITEMS[(_short_name(W_BACKPACK), "W_BackpackGrid")] = _grid_backpack
    GRID_ITEMS[(_short_name(W_CONTAINER), "W_InventoryGrid")] = _grid_container
    # --- backpack header
    brow = _backpack_row()
    # RefreshEquipmentSlots (W_PlayerInventory_Main.txt, ubergraph block 5496 / 5394 / 1808): BackpackName = ItemName of the backpack item (else "Pockets");
    #   W_Inventory_PlayerBackpack.InventoryBackpackText.SetText(TextToUpper(BackpackName))
    name = _text_of(brow["ItemName"]) if brow else loctable('LOCTABLE("%s", "pockets")' % INV_STR)
    RUNTIME_TEXT[(_short_name(W_BACKPACK), "InventoryBackpackText")] = name.upper()
    # UpdateMoneyCount (W_Inventory_PlayerBackpack.txt): MoneyText.SetText(Format(inventory_moneycount, {0} = Money))
    RUNTIME_TEXT[(_short_name(W_BACKPACK), "MoneyText")] = loctable('LOCTABLE("%s", "inventory_moneycount")' % INV_STR).replace("{0}", str(state["player"]["money"]))
    # UpdateWeight (ubergraph block 631-1758): WeightNumberText.SetText(Format("{0} / {1}", FFloor(hotbar + backpack weight), FFloor(MaxInventoryWeight)))
    total, mx = _weights(), float(state["max_inventory_weight"])
    pct = total / mx
    RUNTIME_TEXT[(_short_name(W_BACKPACK), "WeightNumberText")] = "%d / %d" % (_math.floor(total), _math.floor(mx))
    col = _weight_color(pct)
    RUNTIME_PROPS[(_short_name(W_BACKPACK), "WeightNumberText")] = {"color_and_opacity": "(SpecifiedColor=%s,ColorUseRule=UseColor_Specified)" % _color(col)}
    # UpdateWeightBar (W_InventoryWeight.txt): WeightBar.SetPercent(FMin(p, 1)), SetFillColorAndOpacity(colour); WeightIcon colour and picture by p
    RUNTIME_PROPS[("W_InventoryWeight", "WeightBar")] = {"percent": min(pct, 1.0), "fill_color_and_opacity": _color(col)}
    # WeightIcon.SetBrushFromTexture(p < 0.75 ? icon_backpack_inverse : p < 0.95 ? icon_heavy1 : p < 1 ? icon_heavy2 : icon_weight, bMatchSize = False)
    icon = ("/Game/Textures/GUI/icon_backpack_inverse.icon_backpack_inverse" if pct < 0.75 else "/Game/Textures/GUI/Icons/icon_heavy1.icon_heavy1" if pct < 0.95
            else "/Game/Textures/GUI/Icons/icon_heavy2.icon_heavy2" if pct < 1 else "/Game/Textures/GUI/icon_weight.icon_weight")
    RUNTIME_PROPS[("W_InventoryWeight", "WeightIcon")] = {"color_and_opacity": _color(col),
                                                         "brush": swap_resource(load("/Game/Blueprints/Widgets/Inventory/W_InventoryWeight")["by_name"]["WeightIcon"]["props"]["brush"], icon)}
    # --- the hotbar (W_PlayerHUD_Hotbar.txt Local_FannyPack_EnableSlots: the two extra slots are SetVisibility(4) when FannyPackEnabled)
    if state.get("hotbar_fanny_pack_slots"):
        for n in ("HotbarSlot_FannyPack1", "HotbarSlot_FannyPack2"):
            RUNTIME_VISIBILITY[("W_PlayerHUD_Hotbar", n)] = "SELF_HIT_TEST_INVISIBLE"
    # UpdateHotbar (ubergraph block 1243-1389): CurrentItem.SetText(GetItemFullName(selected slot item)), else "Unarmed" (hotbar_unarmed)
    sel = _state_hotbar_entry(state.get("hotbar_selected"))
    if sel:
        RUNTIME_TEXT[("W_PlayerHUD_Hotbar", "CurrentItem")] = make_item(sel, "hotbar")["name"]
    # --- equipment panel
    RUNTIME_TEXT[("W_Inventory_EquipSlots", "PlayerNameText")] = state["player"]["name"]
    if state["player"].get("phd"):
        RUNTIME_TEXT[("W_Inventory_EquipSlots", "PhDText")] = _text_of(data_table("DT_PhDs")[state["player"]["phd"]]["TraitName"])
    armor = sum(float(parse(data_table("ItemTable_Global")[e["item"]]["EquipmentData"]).get("ArmorBonus", 0)) for e in state.get("equipment", {}).values()
                if "EquipmentData" in data_table("ItemTable_Global")[e["item"]])
    RUNTIME_TEXT[("W_Inventory_EquipSlots", "Armor_Text")] = str(int(armor))
    # --- container header: ContainerNameText.SetText(TextToUpper(MainInventoryComponent.DisplayName)) (W_Inventory_Container.txt ubergraph block 3154-3235)
    if state.get("container", {}).get("display_name"):
        RUNTIME_TEXT[(_short_name(W_CONTAINER), "ContainerNameText")] = state["container"]["display_name"].upper()


if _FILLED_CORE:
    STATE_HOOKS.append(_apply_state)
    for _el, _fn in (("Icon", _icon_rule), ("StackText", _stack_rule), ("ProgressBar_DurabilityBar", _durability_rule), ("ProgressBar_FillLevel", _fill_rule),
                     ("WeightBG", _weight_bg_rule), ("SelectionBorder", _selection_rule), ("BG", _bg_rule)):
        ITEM_ELEMENT_RULES[("W_InventoryItemSlot", _el)] = _fn


# ---------------------------------------------------------------- crafting tab (W_Inventory_CraftingArea)
CRAFT = "/Game/Blueprints/Widgets/Inventory/W_Inventory_CraftingArea"
ENTRY = "/Game/Blueprints/Widgets/W_RecipeBookEntryButton"


def _craft():
    return STATE.get("crafting", {})


def _item_name_of(row_name):
    return _text_of(data_table("ItemTable_Global")[row_name]["ItemName"])


def _recipe_entry(name):
    """What UpdateRecipeArray (W_Inventory_CraftingArea.txt, ubergraph block 2348-3041) puts into a CraftingEntryItem: RecipeRow, CountToCreate, RecipeItemName,
    ItemToCreate, BenchesRequired, Category, RecipeItems. The states bResearched / bBenchAvailable / bNeverCrafted come from the C++ UpdateCraftingEntryStates
    (ASSUMED: researched = the recipe is in the player's unlocked list, bench available = every required bench is in range, never crafted = not crafted before)."""
    rec = data_table("DT_Recipes")[name]
    item = row_name(rec["ItemToCreate"])
    benches = [row_name(b) for b in (rec.get("BenchesRequired") or [])]
    benches = [b for b in benches if b]
    st = _craft()
    return {"recipe": name, "rec": rec, "item": item, "count": int(rec.get("CountToCreate", 1) or 1), "name": _item_name_of(item),
            "researched": name in st.get("known_recipes", []), "bench_available": all(b in st.get("benches_in_range", []) for b in benches),
            "never_crafted": name not in st.get("crafted_before", []), "selected": name == st.get("selected_recipe")}


def _list_entries(r):
    # RefreshRecipeList (ubergraph block 1693-1809): GetAllRecipeRowNames -> SortCraftedItemArrayAlphabetically (sorted by "<ItemName text><RecipeRow>" with
    # SortStringArray) -> UpdateRecipeArray -> FilterCraftingEntries -> OutFilteredEntries ++ OutFilteredBenchEntries (Array_Append, block 3109) -> BP_SetListItems.
    # ASSUMED (C++ FilterCraftingEntries): the General tab keeps every known recipe; those whose bench is not in range are the "bench entries", listed after the rest.
    names = [n for n in data_table("DT_Recipes") if n in _craft().get("known_recipes", [])]
    entries = sorted((_recipe_entry(n) for n in names), key=lambda e: (e["name"] + e["recipe"]).casefold())
    return [e for e in entries if e["bench_available"]] + [e for e in entries if not e["bench_available"]]


def _entry_slot_item(r, inst):
    rec = r.rec
    # OnListItemObjectSet (W_RecipeBookEntryButton.txt, ubergraph block 1610-2217): W_InventorySlot.UpdateSlot_UI({ItemDataTable = ItemToCreate}, {CurrentStack = CountToCreate});
    # the instance has RepresentationOnly = True (ui_source/.../W_RecipeBookEntryButton.class.t3d)
    return make_item({"item": rec["item"], "stack": rec["count"]}, "recipe", representation_only=True, hide_bg=True)


def _checkbox_rule(r, rec, e, p):
    # CheckHighlightColor / OnListItemObjectSet (block 619-1161): SetCheckboxBackgroundColor(bResearched ? (bBenchAvailable ? DefaultBG : DisabledRed_BG) : SchematicBGColor)
    # -> RecipeCheckbox.WidgetStyle.BorderBackgroundColor
    dv = lambda k: parse(default_value(ENTRY, k))
    col = dv("DefaultBG") if rec["bench_available"] else dv("DisabledRed_BG")
    if not rec["researched"]:
        col = dv("SchematicBGColor")
    ws = p.get("widget_style", "()")
    new = "BorderBackgroundColor=(SpecifiedColor=%s,ColorUseRule=UseColor_Specified)" % _color(col)
    if "BorderBackgroundColor=" in ws:
        ws = re.sub(r"BorderBackgroundColor=\(SpecifiedColor=\([^)]*\),ColorUseRule=\w+\)", new, ws, count=1)
    else:
        ws = ws[:-1] + "," + new + ")"
    return dict(p, widget_style=ws)


def _never_crafted_rule(r, rec, e, p):
    # CheckNeverCraftedState (W_RecipeBookEntryButton.txt): Icon_NeverCrafted is shown when bResearched and bNeverCrafted
    return dict(p, visibility="VISIBLE") if rec["researched"] and rec["never_crafted"] else p


def _craft_counts():
    """Items the player carries (DoesInventoryContainItem looks in the player's inventories): hotbar and backpack stacks of the sample state."""
    have = {}
    for e in list(STATE.get("hotbar", [])) + [x for x in STATE["backpack"]["slots"] if x]:
        have[e["item"]] = have.get(e["item"], 0) + int(e.get("stack", 1))
    return have


def _required_item(index):
    def fn(r, inst):
        sel = _craft().get("selected_recipe")
        if not sel:
            return None
        items = data_table("DT_Recipes")[sel]["RecipeItems"]
        if index >= len(items):
            return None
        m = re.search(r'Table=(\w+),RowName="([^"]*)"\),Count=(\d+)', items[index])
        table, row, need = m.group(1), m.group(2), int(m.group(3))
        if table != "GlobalItem":
            raise SystemExit("sample state: recipe ingredient from %s (substitute groups) is not handled" % table)
        have = _craft_counts().get(row, 0)
        # CheckAvailableRecipeItems (AbioticFunctionLibrary.txt) -> ItemSlot.UpdateSlot_UI(...); Update Recipe Item Count In Slot(found, count found, needed):
        #   missing -> BG and Icon coloured RedBG_Color, UnavailableItem = true
        extra = {"recipe_have": have, "recipe_need": need}
        if have < need:
            extra["bg_color"] = parse(default_value(SLOT_ASSET, "RedBG_Color"))
            extra["icon_tint"] = default_value(SLOT_ASSET, "RedBG_Color")
        return make_item({"item": row, "stack": need}, "recipe", hide_weight_bg=True, **extra)
    return fn


def _required_children(r):
    # CurrentRecipeGrid: RequiredItem_1..4 are placed in the definition; the grid draws them (see UniformGridPanel rule): created copies carry the same slot
    kids = load(CRAFT)["kids"].get("CurrentRecipeGrid", [])
    return [created_widget(SLOT_ASSET, k["name"], inst={}, props={"visibility": "SELF_HIT_TEST_INVISIBLE"}, slot=k["slot"]) for k in kids if k["name"].startswith("RequiredItem_")]


def _apply_crafting(state):
    st = state.get("crafting")
    if not st:
        return
    assumptions.add("UpdateCraftingEntryStates / FilterCraftingEntries (C++): known recipes are the researched list; bench entries (bench not in range) are listed after the others")
    LIST_ENTRIES[("W_Inventory_CraftingArea", "RecipeEntryGrid_1")] = _list_entries
    SLOT_ITEMS[("W_RecipeBookEntryButton", "W_InventorySlot")] = _entry_slot_item
    REC_ELEMENT_RULES[("W_RecipeBookEntryButton", "RecipeCheckbox")] = _checkbox_rule
    REC_ELEMENT_RULES[("W_RecipeBookEntryButton", "Icon_NeverCrafted")] = _never_crafted_rule
    # the recipe list shown instead of the empty-list message / old scroll box: RefreshRecipeList (block 2026) activates RecipeList_Grid when entries exist
    SWITCH_INDEX["WidgetSwitcher_EmptyList"] = 0
    if st.get("selected_recipe"):
        rec = _recipe_entry(st["selected_recipe"])
        # UpdateCurrentlySelectedItemInfo (block 618-854): SetRecipeItemName(ItemName, CountToCreate) -> CurrentItemName_text "{itemname} (x{count})" for count > 1;
        # CurrentItemDescription_text.SetText(ItemDescription); CurrentItemFlavor_text collapsed
        row = data_table("ItemTable_Global")[rec["item"]]
        RUNTIME_TEXT[("W_Inventory_CraftingArea", "CurrentItemName_text")] = "%s (x%d)" % (rec["name"], rec["count"]) if rec["count"] > 1 else rec["name"]
        RUNTIME_TEXT[("W_Inventory_CraftingArea", "CurrentItemDescription_text")] = _text_of(row.get("ItemDescription"))
        # UpdateSelectedRecipeItem (block 2411-2753): the buttons and the ingredient grid are shown (the 3D preview is a render target: not drawable)
        for n in ("CraftingImage3D", "CurrentRecipeGrid"):
            RUNTIME_VISIBILITY[("W_Inventory_CraftingArea", n)] = "SELF_HIT_TEST_INVISIBLE"
        for n in ("Button_CraftItem", "Button_ShareRecipe", "Checkbox_AddToFavorites", "Button_PinRecipe", "Button_CraftQueue_Left", "Button_CraftQueue_Right",
                  "Button_CraftQueue_LeftMin", "Button_CraftQueue_RightMax"):
            RUNTIME_VISIBILITY[("W_Inventory_CraftingArea", n)] = "VISIBLE"
        for n in ("CurrentItemDescription_text", "CurrentItemName_text"):
            RUNTIME_VISIBILITY.pop(("W_Inventory_CraftingArea", n), None)
        RUNTIME_CHILDREN[("W_Inventory_CraftingArea", "CurrentRecipeGrid")] = _required_children
        for i in range(4):
            SLOT_ITEMS[("W_Inventory_CraftingArea", "RequiredItem_%d" % (i + 1))] = _required_item(i)


if _FILLED_CORE:
    STATE_HOOKS.append(_apply_crafting)


# ---------------------------------------------------------------- journal (W_Player_Journal_Main)
JOURNAL = "/Game/Blueprints/Widgets/Journal/W_Player_Journal_Main"
QUEST_ENTRY = "/Game/Blueprints/Widgets/Journal/W_QuestEntry"


def _quest_entries(r):
    """HandleQuests (W_Player_Journal_Main.txt, listing function HandleQuests): FindAllActiveQuests -> SortQuestsByDisplayPriority -> one QuestEntryItem per quest
    (AddItem). ASSUMED (both are C++): a quest is active when its StartWorldFlag is set and its CompletionWorldFlag is not; the order is DisplayOrderPriority
    ascending (rows without one first), then table order."""
    st = STATE["journal"]
    flags = set(st["world_flags"])
    quests = data_table("DT_Quests")
    lines = {}
    for ln, row in data_table("DT_QuestLines").items():
        for q in row.get("Quests", []):
            lines.setdefault(row_name(q), ln)
    active = []
    for i, (qn, q) in enumerate(quests.items()):
        start, done = row_name(q.get("StartWorldFlag")), row_name(q.get("CompletionWorldFlag"))
        if start in flags and done not in flags:
            active.append((int(q.get("DisplayOrderPriority", 0) or 0), i, qn, q))
    active.sort()
    return [{"quest": qn, "row": q, "line": lines.get(qn), "index": n, "selected": lines.get(qn) == st.get("tracked_quest_line")}
            for n, (_p, _i, qn, q) in enumerate(active)]


def _quest_text(key):
    def fn(r, rec, e, p):
        # SetTextFromQuest (W_QuestEntry.txt): Quest_text.SetText(QuestText), Quest_description.SetText(QuestDescription)
        return dict(p, text=_text_of(rec["row"][key]))
    return fn


def _quest_border(r, rec, e, p):
    # UpdateSelection / SetSelectionDisplay (W_QuestEntry.txt): the entry of the tracked quest line shows SelectionBorder (SetVisibility(0)), the others hide it
    return dict(p, visibility="VISIBLE") if rec["selected"] else p


def _quest_separator(r, rec, e, p):
    # block 319-826: the first list item hides HorizontalSeparator (2), all others show it (0)
    return dict(p, visibility="HIDDEN" if rec["index"] == 0 else "VISIBLE")


def _apply_journal(state):
    st = state.get("journal")
    if not st:
        return
    assumptions.add("FindAllActiveQuests / SortQuestsByDisplayPriority (C++): active = StartWorldFlag set and CompletionWorldFlag not set; sorted by DisplayOrderPriority")
    LIST_ENTRIES[("W_Player_Journal_Main", "QuestsListView")] = _quest_entries
    REC_ELEMENT_RULES[("W_QuestEntry", "Quest_text")] = _quest_text("QuestText")
    REC_ELEMENT_RULES[("W_QuestEntry", "Quest_description")] = _quest_text("QuestDescription")
    REC_ELEMENT_RULES[("W_QuestEntry", "SelectionBorder")] = _quest_border
    REC_ELEMENT_RULES[("W_QuestEntry", "HorizontalSeparator")] = _quest_separator
    # SetNewActiveJournalWidget(Widget, BackButtonGoToWidget) (W_Player_Journal_Main.txt): BackButton is SetVisibility(0) when the back target is valid. Every Open* function
    # passes W_Compendium_Index (or JournalMapCanvas for the index itself); only the map page (null target) hides it. Pages are chosen with --switch JournalWidgetSwitcher=N.
    if SWITCH_INDEX.get("JournalWidgetSwitcher", 0) >= 2:
        RUNTIME_VISIBILITY[("W_Player_Journal_Main", "BackButton")] = "VISIBLE"
    # Update Date / TimeChanged_Event format the world time into these two texts (the formatting is not traced: the state holds the displayed strings)
    if st.get("date_text"):
        RUNTIME_TEXT[("W_Player_Journal_Main", "Text_Date")] = st["date_text"]
    if st.get("clock_text"):
        RUNTIME_TEXT[("W_Player_Journal_Main", "Text_Clock")] = st["clock_text"]


if _FILLED_CORE:
    STATE_HOOKS.append(_apply_journal)


SECTOR_TAB = "/Game/Blueprints/Widgets/Journal/W_Player_JournalSectorTab"
QUESTION_MARK = "/Game/Textures/GUI/SectorIcons/icon_questionmark_medium.icon_questionmark_medium"


def _sector_tab_rule(r, inst, e, p):
    """W_Player_JournalSectorTab.RefreshTabState (W_Player_JournalSectorTab.txt, ubergraph block 358-1124), non-demo build, CurrentNumberOfEntries = 0:
    - WorldFlagToShowAsUnknown set in the definition: the tab is SetVisibility(Hidden) unless that world flag is set (or it has journal entries);
    - otherwise it is Visible; its icon is Icon_Texture when WorldFlagToRevealIcon is not set in the definition or the flag is set, else icon_questionmark_medium."""
    flags = set(STATE["journal"]["world_flags"])
    unknown_row, reveal_row = row_name(inst.get("WorldFlagToShowAsUnknown")), row_name(inst.get("WorldFlagToRevealIcon"))
    root = load(SECTOR_TAB)["roots"][0]
    shown = not unknown_row or unknown_row in flags
    if e["name"] == root and not shown:
        return dict(p, visibility="HIDDEN")
    if e["name"] == "IconImage" and reveal_row and reveal_row not in flags:
        r.sector_icon = QUESTION_MARK
    return p


def _apply_sector_tabs(state):
    if state.get("journal"):
        INSTANCE_RULES["W_Player_JournalSectorTab"] = _sector_tab_rule


if _FILLED_CORE:
    STATE_HOOKS.append(_apply_sector_tabs)


COMP_INDEX = "/Game/Blueprints/Widgets/Journal/W_Compendium_Index"
COMP_INDEX_BUTTON = "/Game/Blueprints/Widgets/Journal/W_Compendium_Index_Button"


def _index_buttons(r):
    # W_Compendium_Index places its ten W_Compendium_Index_Button in the UniformGridPanel itself (not created by code): the generic UniformGridPanel rule only draws
    # code-added children, so the placed ones are handed over as if added (same slot, instance variables from the native export)
    iv = instance_values(COMP_INDEX)
    out = []
    for k in load(COMP_INDEX)["kids"].get("UniformGridPanel_0", []):
        if k["class_path"].startswith(COMP_INDEX_BUTTON + "."):
            out.append(created_widget(COMP_INDEX_BUTTON, k["name"], inst=iv.get(k["name"], {}), props={"visibility": k["props"].get("visibility", "VISIBLE")}, slot=k["slot"]))
    return out


def _apply_index(state):
    if state.get("journal"):
        RUNTIME_CHILDREN[("W_Compendium_Index", "UniformGridPanel_0")] = _index_buttons


if _FILLED_CORE:
    STATE_HOOKS.append(_apply_index)


def _index_button_rule(r, inst, e, p):
    """W_Compendium_Index_Button.PreConstruct (W_Compendium_Index_Button.txt, ubergraph block 10-892): Button.WidgetStyle.Normal / Hovered / Pressed = MakeBrushFromTexture(Icon)
    tinted (0.799 grey, white, 0.245 grey) -> Button.SetStyle; TextBelow.SetText(ButtonText)."""
    if e["name"] == "TextBelow" and inst.get("ButtonText"):
        return dict(p, text=loctable(inst["ButtonText"]) or p.get("text"))
    if e["name"] == "Button" and inst.get("Icon"):
        local = texture_path(inst["Icon"].strip('"'))
        if not local:
            return p
        w, h = png_size(local)

        def brush(g):
            return ("(DrawAs=Image,ImageSize=(X=%d,Y=%d),TintColor=(SpecifiedColor=(R=%g,G=%g,B=%g,A=1),ColorUseRule=UseColor_Specified),ResourceObject=%s)"
                    % (w, h, g, g, g, inst["Icon"]))
        pad = "(Left=0,Top=0,Right=0,Bottom=0)"
        return dict(p, widget_style="(Normal=%s,Hovered=%s,Pressed=%s,NormalPadding=%s,PressedPadding=%s)" % (brush(0.799103), brush(1.0), brush(0.244792), pad, pad))
    return p


def _apply_index_button(state):
    if state.get("journal"):
        INSTANCE_RULES["W_Compendium_Index_Button"] = _index_button_rule


if _FILLED_CORE:
    STATE_HOOKS.append(_apply_index_button)
