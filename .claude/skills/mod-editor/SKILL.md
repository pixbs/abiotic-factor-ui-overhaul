---
name: mod-editor
description: Building an official Abiotic Factor mod (mod.io) with own Blueprints and Widget Blueprints in the Mod Editor - project layout, entry points, scripting the editor, testing, upload. Use when creating or changing assets of the UIOverhaul mod project or driving the Mod Editor.
---
# Mod Editor

Editor: `D:\Epic Games Launcher\AbioticFactorModEditkx2ug\AbioticFactor\Binaries\Win64\AbioticFactorEditorCooked-Win64-Test.exe` (UE 5.4.4, cooked game content). Guides: https://mod.io/g/abiotic-factor/r

## Project

| Item | Value |
|---|---|
| Folder | `%USERPROFILE%\OneDrive\Documents\Abiotic Factor Mods\UIOverhaulf9WcN` (a UE plugin: `.uplugin`, empty `.abfmod`, `Content/`, `Config/Tags/`) |
| Content root | `/UIOverhaulf9WcN/` |
| Config asset | `AbioticModConfig` (`mod_prefix` = `UIO`, `local_only`, `load_after`) |
| Data rows | one `*ModRowAsset` per row under `DataTables/<table>/` (`row_name`, `row`, `override_existing_row`) |
| Entry | per player, see below: `DataTables/DT_SkillPerks/skillperk_UIOverhaul` > `DataTables/DT_BuffDebuff/Perk_UIOverhaul` > `Blueprints/BL_UIO` > `Blueprints/A_UIO` |
| Own widgets | `Widgets/W_UIO_Inventory` (our inventory screen), layout built by `widget()` in `mod_src/build.py`, logic in `mod_src/graphs/W_UIO_Inventory.json` |
| Build helper | `Dev/BP_UIO_BuildHelper` (build-time only, see Before upload) |

## What the tools can do

| Task | How |
|---|---|
| Create a mod | Mod Browser (ITEMS, template, name, Create); `UGCTemplateSubsystem.create_ugc_from_template` is exposed to Python, not tried |
| Create assets, set class defaults, rows, delete, save | Python in the running editor: type `py "<script path without spaces>"` in the `Cmd` box |
| Widget tree (panels, widgets, slots, properties) | Python, tested headless: start the editor with `-ini:Editor:[/Script/UMGEditor.UMGEditorProjectSettings]:bUseWidgetTemplateSelector=False,[/Script/UMGEditor.UMGEditorProjectSettings]:DefaultRootWidget=/Script/UMG.CanvasPanel` so `WidgetBlueprintFactory` makes a root; then `find_object(None, "<bp path>:WidgetTree.CanvasPanel_0")`, `new_object(<widget class>, tree, name)`, `add_child_to_canvas` / `add_child`, slot setters, `compile_blueprint`. `RootWidget` and `bIsVariable` are not settable |
| Blueprint graph nodes, pins, variables, event and function overrides | no Python API in 5.4.4 (tested: `EdGraph.Nodes` protected, K2 nodes expose nothing; Epic's `BlueprintGraphEditor` is 5.8, `add_member_variable` 5.5). GUI, or generated T3D text pasted into the graph |
| Blueprint as text file | no: `kismet-analyzer to-json` gives graph nodes of an uncooked Blueprint as `RawExport` blobs |
| Audit, upload | exposed to Python (`AbioticModCreateUploadWidget.audit_assets`, `ModioSubsystem.k2_submit_new_source_file_for_mod`), not tried |
| Game Blueprint source | compiled classes only: subclass (`WidgetBlueprintFactory.parent_class`) and override; no graphs to copy |
| Test | open `/Game/Maps/Facility`, Play |
| Validate | test tube menu > Audit mod assets |
| Run in the real game | test tube menu > Manage Mod > Create New Mod (listing 6571287 "UI Overhaul (MVP test)", private) > version, platform, Upload Mod; mod.io cloud-cooks it; subscribe; enable the mod for the world in game |

## Editor MCP (`abiotic-mod-editor`)

`D:\abf-mod-editor-mcp`, commit `ef62a52` (source reviewed), registered user-scope with Python 3.13 (`python` on PATH is a broken 3.12). Its hook in `Documents\UnrealEngine\Python` turns on remote Python execution at editor start.

| Fact | Consequence |
|---|---|
| `run_python`, `run_python_file`, `list_mods`, `editor_screenshot`, `inspect_blueprint` take no input | use these by default |
| Click-based tools (`open_mod`, `editor_click`, `build_graph` paste, `discover_pins`, `add_variable`, `override_function`, audit, Play start) need Windows display scaling at 100% | at 150% `open_mod` missed Browse; at 100% `open_mod`, `discover_pins`, `build_graph` and Play all worked |
| No MCP tools in a session that started before the install | call the server over stdio (JSON-RPC `tools/call`) with Python 3.13 |
| Clicks are sent without checking the editor is in front | a click can land on another window; only use them with the editor in the foreground |
| A minimised editor window is invisible to the MCP | restore it first |

## Build script

`mod_src/build.py` builds every script-buildable asset; it is the text source for them.

| Run | How |
|---|---|
| Real (mod open in the editor) | `py "<repo>/mod_src/build.py"` in the `Cmd` box, or the editor MCP `run_python_file` |
| Dry run (headless, in memory) | `UIO_DRY_ROOT=/Game/__uio_dry`, editor exe with `-run=pythonscript -script=<copy without spaces in path> -unattended -nullrhi`; from Git Bash add `MSYS_NO_PATHCONV=1`; `unreal.log` lines are not printed, check objects with `find_object` |

Headless runs cannot open the mod: `-plugin=` and `UGCSubsystem.add_ugc_from_path` do not mount it.

## Design board to widget layout

| Step | Tool | Output |
|---|---|---|
| 1 | `tools/board_measure.py <board.dc.html> <measured.json> [render.png]` renders the board in headless Chrome at its preview size, running the board's own script, and measures every element | boxes, colours, fonts, texts, icon blob ids |
| 2 | `tools/board_to_layout.py <measured.json> mod_src/layouts/inventory.json [assets.json]` keeps panels, slots, texts, icons, key hints and drops the board's sample item content | the layout the build script reads |
| 3 | `widget()` in `mod_src/build.py` creates one widget per item at its board position in the 1920x1080 canvas, in a `Group_<name>` canvas per screen part | `W_UIO_Inventory` |

| Fact | Source |
|---|---|
| Board files come from the design artifact (`read_file` with `paths`); its content frame cannot be read from a browser | sandboxed cross-origin frame |
| Headless Chrome's viewport is smaller than `--window-size`; the tool gives the board a fixed-size root instead | first run measured 1904x985 |
| Fonts must be loaded explicitly before measuring (`document.fonts.load`) | `document.fonts.ready` resolved with the faces still unloaded |
| Asset ids in a board (`/_blob/<id>`) are per upload, not content hashes; `list_assets` gives each id's sha256 | md5 of the same file did not match |
| Board corners (`px-N`, stepped pixel corners) are built as rounded boxes of radius N | approximation, not the board's exact shape |
| An icon's game texture: `list_assets` sha256 of its blob id = sha256 of a file under `extracted/` | all 10 icons of the Backpack board matched |
| Not built yet: key hints, live values (texts hold the board's sample values), equipment and container slots (empty frames) | |

## Per-player entry

`mod_src/build.py` builds the assets, `mod_src/graphs/*.json` are the graphs in the MCP's `build_graph` format (`spec_file`, `paste`, `compile`, `save`; `clear` to replace).

| Step | What | Source |
|---|---|---|
| 1 | `skillperk_UIOverhaul` (level 0, Crafting) gives every player the hidden trait `UIO_Perk_UIOverhaul`; perks are re-applied from the table on every load | `Abiotic_CharacterProgressionComponent.ApplySkillPerksAfterLoad`, `Server_CheckForSkillPerks`; trait seen on the character in Play |
| 2 | The trait's buff object `BL_UIO` runs `Server_OnBuffApply(Character)` on the server and spawns `A_UIO` (owner and instigator = the character) unless its inherited `LinkedActor` is already valid | `BuffDebuffObject` events; Play: one `A_UIO` per character |
| 3 | `A_UIO` (replicates, always relevant) on `ReceiveBeginPlay`: instigator `IsLocallyControlled`, then waits (0.5 s `Delay` loop) until the character's `InventoryReference` is valid | Play as listen server: the host's actor ran; on the client the host's `A_UIO` arrived with its instigator and did nothing |
| 4 | It creates `W_UIO_Inventory` and adds it to `InventoryReference.InventoryCustomSwitcher` (the game's screen switcher: `InventoryMain`, `CustomInventorySlot`, then ours) | Play: switcher children `InventoryMain, CustomInventorySlot, W_UIO_Inventory_C_0` |
| 5 | `W_UIO_Inventory` on `Construct` binds `InventoryModeRefreshed` of the inventory; on mode `Default` (0) it calls `SetActiveWidget(self)` | Play: Default > ours active; Crafting, Health > `InventoryMain`; back to Backpack > ours; close and reopen > ours |
| 6 | Item slots are game widgets placed by `GAME_SLOTS` in `mod_src/build.py`; `Construct` gives `Grid_Backpack` the character's `CharacterInventory`, calls `RefreshGrid`, and binds `InventoryUpdated` of `CharacterInventory` (> `RefreshGrid`) and `CharacterHotbarInventory` (> `Hotbar.UpdateHotbar`) | Play: 12 slots with the character's item in the grid, 8 hotbar slots |

| Fact | Source |
|---|---|
| A trait does not spawn its `BuffLogic_Actor` | tried in Play: trait applied, no actor; no base-game trait row uses one |
| The game's own per-client HUD hook for buff actors: `Broadcast_OnBuffBeginPlay` > `Instigator` cast > `GetLocalPlayerHUD` | `BuffActor_GeigerCounter` ubergraph, block 3466 |
| Row names get the mod prefix: `<prefix>_<row_name>` | `get_all_buff_debuff_row_names` in Play |
| The live inventory is `Abiotic_PlayerCharacter.InventoryReference` = `PlayerHUDRef.W_PlayerInventory_Main`; `ToggleInventory(ForceClose, InventoryMode, benches, container, focus)` opens it | `CreateInventoryWidget`, `ToggleInventory` listings |
| Open the inventory in Play from Python: `character.call_method("ToggleInventory", args=(False, unreal.InventoryMode.cast(0), [], None, False))` | Play 2026-12-04 |
| The game has its own slot for custom inventory screens: `InventoryCustomSwitcher` + `CustomInventorySlot` (NamedSlot), used by dresser, beacon, teleporter, sign | listings referencing `CustomInventorySlot` |
| A Message Log window in front makes a probe paste refuse | close it (`close_editor_window`) before `discover_pins` / `build_graph` |
| `RefreshInventoryMode` sets the switcher first (`InventoryMain`, or `CustomInventorySlot` for mode 10 Custom, and clears the custom slot otherwise) and fires `InventoryModeRefreshed(InventoryMode)` afterwards | execution-flow trace of `W_PlayerInventory_Main.RefreshInventoryMode` (pushes 878, 849, then branches at 469) |
| Bind to a game event dispatcher: `raw` kind `K2Node_AddDelegate` with `DelegateReference=(MemberParent="/Script/CoreUObject.Class'<class path>'",MemberName="<dispatcher>")`, plus a `custom_event` with the same parameters linked to its `Delegate` pin | `discover_pins`, compiled graph |
| `build_graph` works on a Widget Blueprint's event graph | `W_UIO_Inventory` |
| Tabs in Play from Python: `inventory.call_method("Tab_Crafting", args=(True,))` | Play 2026-12-04 |
| Inherited variables in a graph spec take no `owner` | `build_graph` compile error otherwise |
| Create Widget node: `raw` kind `/Script/UMGEditor.K2Node_CreateWidget` with a `Class` pin | T3D export of a hand-made node |
| `W_InventoryGrid` needs `MainInventoryComponent` and `RefreshGrid()`; it creates one `W_InventoryItemSlot` per `CurrentInventory` entry, `MaxColumns` per row; its owner refreshes it on the component's `InventoryUpdated` | `W_InventoryGrid` ubergraph blocks 114-4202; `W_Inventory_PlayerBackpack.SetInventoryReference`, `InventoryUpdated` |
| `W_PlayerHUD_Hotbar` sets itself up from `GetPlayerCharacter().CharacterHotbarInventory`; the character calls `UpdateHotbar` only on the HUD's and the game inventory's instance | `W_PlayerHUD_Hotbar` ubergraph block 698; `Abiotic_PlayerCharacter` calls |
| Game slot size: desired 87.43 x 84, grid pitch 93.43 x 90 (redesign board: 90, pitch 96) | `get_desired_size` in Play |
| A widget placed in the tree by script is a graph variable under its name (`var_get` without `owner`) | `Grid_Backpack`, `Hotbar` |
| Scripted mouse input (`editor_drag`, `editor_click`) does not drive the Play window: no hover, no drag, on the game's own screen either; `get_cached_geometry` reads zero over remote execution | Play 2026-12-04 |
| A child Widget Blueprint with its own tree is drawn instead of the parent's; inherited widget variables are filled by element name | `UWidgetBlueprintGeneratedClass::FindWidgetTreeOwningClass`, `InitializeWidgetStatic` (5.4.4) |
| `WidgetBlueprintFactory` with `parent_class` = a game widget still makes the canvas root | trial child of `W_InventoryItemSlot` |
| Such a child fails to compile when an element named like an inherited variable has `bIsVariable` true ("Tried to create a property Icon ... already exists"); `Image`, `ProgressBar` default to true, `TextBlock`, `Border`, panels to false | `WidgetBlueprintCompiler.cpp` variable creation; trial 2026-12-04 |
| `bIsVariable` is not reachable from Python (not an editor property; `SystemLibrary.set_bool_property_by_name` not exposed; console `set` no effect); `Dev/BP_UIO_BuildHelper` clears it: `get_default_object(<helper class>).call_method("SetBool", args=(widget, "bIsVariable", False))` | trial child then compiled clean |
| In Play the child's inherited variables point at its own elements of the same name, an element left out is `None`, animations are inherited; the game's `UpdateSlot_UI` called on the child changed its `Icon` and `BG` | Play 2026-12-04, trial with `BG`, `Icon`, `StackText` |
| An engine function marked `BlueprintInternalUseOnly` is refused as a `call` node; a `raw` node of kind `K2Node_CallDataTableFunction` with the same `FunctionReference` pastes and compiles | `K2Node_CallFunction::CanPasteHere` checks only the base class; `BP_UIO_BuildHelper` |
| A Blueprint that fails to compile makes Play end right after it starts | trial 2026-12-04 |
| Character creation in Play: `CloseInitialPopup`, `CompleteTraitSelection` on `W_Character_Trait_Selection_C` work for the host; the client window ignored script calls, clicks and Enter | Play sessions 2026-12-04 |

Not verified: a joining client's own character getting the trait and widget (its character creation could not be automated); drag and drop, tooltips and context menus of the game slots inside our screen (scripted mouse input does not reach Play).

## Before upload

| Check | How |
|---|---|
| Every element of every child widget (`W_UIO_*` with a game parent): "Is Variable" unticked when it is named like an inherited variable | open each in the Designer and look at the checkbox per element; a wrong one fails the compile |
| `Dev/` is not in the upload | delete `Dev/BP_UIO_BuildHelper` (the build script recreates it; its graph is `mod_src/graphs/BP_UIO_BuildHelper.json`) |
| Nothing fails to compile | test tube menu > Audit mod assets |

## Mistakes

| Symptom | Cause | Fix |
|---|---|---|
| Entity Director template never spawns its Blueprint | `Config/Tags/*.ini` keeps the placeholder tag `ClassManager.EntityDirector.NAME_PREFIX` | write the real tag in the ini, restart the editor |
| Mod content missing in a headless run (`-run=pythonscript`) | commandlets skip UGC mounting | use the running editor |
| Template NPC appears | director spawns `SpawnRow` | `CanSpawn` returns false; `SpawnRow` and `RequiredWorldFlag` = None; delete the NPC assets and row |
| Full-screen widget blocks clicks | root is `Visible` | `Not Hit-Testable (Self & All Children)` |
| A second editor starts | launching the exe again | bring the existing window forward instead |
| Menus and tool windows are blank grey | the editor repaints them only while the mouse moves over them | move the mouse over the menu or window; maximise the editor |
| Uploaded private mod not found by the in-game search (name or ID) | hidden listings are returned only to their owner or subscribers | subscribe on mod.io with the account the game uses, after the cloud cook succeeded |
| Class-default dropdowns ignore clicks | row-handle pickers | set by Python: `get_default_object(generated_class)`, properties by Blueprint name (`RequiredWorldFlag`) |

## Other entry points

A `DT_ClassManager` row (Entity Director template) runs on the host or server only: `Abiotic_AIDirector` waits for a valid GameMode (ubergraph block 15) before adding the components, and the component does not replicate. Worked in the real game for the host (1.5, 2026-12-04); removed from the mod.

Still open: a `local_only` mod running Blueprint logic; which Blueprint nodes the upload filter rejects (`ABF.BlueprintFilter.DumpClass`; `build_graph` reports `blocked_by_upload_filter`).
