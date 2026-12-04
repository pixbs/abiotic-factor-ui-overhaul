---
name: ui-runtime-state
description: How to find what Abiotic Factor's blueprint code changes on a widget after creating it (visibility, text, icons, colours, created children) by tracing Kismet listings. Use when a screen differs from its static definition or a widget is filled by code.
---
# UI runtime state

The `.class.t3d` is the design-time tree. The screen the player sees is that tree after `PreConstruct`, `Construct` and later events. Paths are relative to the repo root.

## Reading a listing (`ui_logic/cfg/<path>.txt`)

| Item | Meaning |
|---|---|
| `FunctionExport` | one function |
| `ExecuteUbergraph_<Widget>` | the event graph as numbered blocks; events jump into it at an offset |
| `EX_InstanceVariable [Name]` | an element or variable of the widget |
| `SetVisibility` + `EX_ByteConst` | 0 Visible, 1 Collapsed, 2 Hidden, 3 HitTestInvisible, 4 SelfHitTestInvisible |
| Calls worth searching | `SetVisibility`, `SetText`, `SetBrushFromTexture`, `SetColorAndOpacity`, `SetPercent`, `SetRenderScale`, `SetActiveWidgetIndex`, `SetCheckedState` |

## Tracing a widget

1. `tools/lint_unconsumed.py <parent path>`: properties the JSON dump lacks.
2. Read `PreConstruct`, `Construct` and every function they call.
3. Follow each value back: instance variable (parent's `.class.t3d`), class default (`.defaults.t3d`), enum, string table, data table.
4. Record the rule with file and block number.

## Tools

| Tool | Use |
|---|---|
| `tools/listing/pseudo.py`, `pc.py`, `listing_flow.py`, `decompile.py` | print a function as pseudo-code |
| `tools/listing_exec.py` | run a listing with given inputs; stops at a value not given |
| `tools/usmap_enum.py <Enum>` | C++ enum values (`EInventoryMode`, `EBuffSeverity`, ...) |

## Patterns found

| Pattern | Example |
|---|---|
| Nested widget draws from variables set on its instance in the parent | `Icon_Texture`, `SlotTheme`, `Keybind`, `EmptySlotIcon`, `ShowProgressBar` |
| Element `Hidden` in the definition, shown by code on an instance flag | `W_HealthEntry` `StatProgressBar` |
| Code adds N widgets of class X to a panel; they get class defaults + engine slot defaults | inventory grids, Skills rows |
| A default map in the class default object fixes the order of what code builds | `CharacterSkills` in `Abiotic_CharacterProgressionComponent` |
| A mode enum drives visibility | `ToggleHotbarVis(EInventoryMode)` hides the hotbar outside the backpack |
| Exclusive tabs are unchecked and recoloured by code | `W_PlayerInventory_Main.UncheckAllTabs` |
| Theme colour chosen by enum | `W_InventoryItemSlot.SetNewBackgroundColorFromTheme` (`EPaintColor`) |
| Scale set in code | empty item slot icon `SetRenderScale(0.8, 0.8)` |
| Key picture | instance `Keybind` row -> action in `DefaultInput.ini` -> `KeyIconSets` in `DefaultGame.ini` |
| Hover done by a widget animation | `W_HealthEntry.ShowDescription`, nav arrows `*_Bloom` |
| Button never shown | `Button_StoreAll` ends `Collapsed` for every container type |

## State

| Derivable | Not derivable (ask the user for a screenshot or the state) |
|---|---|
| What `Construct` produces with empty data and class defaults: empty inventory, healthy character, no recipe selected | Save-game state: revealed sectors, quests, date, known recipes, XP, buffs, item counts |

Sample state for filled screens: `tools/sample_state.json`.

## Mistakes

| Symptom | Cause |
|---|---|
| Placeholder text / icons in nested widgets | its `PreConstruct` / `Construct` not read |
| Active tab wrong after switching | switcher index changed, tab recolour code not applied |
| Hotbar on every tab | mode function not read |
| Fill bars missing | definition visibility trusted over code |
| Indexed array variables missing (`Name(n)=...`) | instance-variable parser skipped them |
| Native function result needed | body unreadable: state it as an assumption, never invent it |
