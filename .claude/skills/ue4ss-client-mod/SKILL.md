---
name: ue4ss-client-mod
description: What was learned writing a client-side UE4SS Lua mod for Abiotic Factor - engine calls that crash, threading, hooking widgets, keeping widget references. Use when writing or debugging Lua that touches the game's UI.
---
# UE4SS client mod

Learned in the ResearchDeposit mod: `C:\Users\hey\Claude Code\Abiotic Factor UI mod\ResearchDeposit\Scripts\main.lua`.

## Engine calls

| Finding | Consequence |
|---|---|
| UE4SS cannot build a row handle (`FGlobalItemRowHandle`, ...) | passing one to a game function crashes |
| Functions with big struct outputs (`FAbioticInventoryItem`) | calling them crashes |
| Indexing a game array past its length | UE4SS grows the array |
| Any call can throw on a destroyed object | wrap in `pcall`; check `IsValid()` |
| A lookup returns a new Lua object each time | compare widgets by address, not by Lua identity |

## Threading

| Finding | What worked |
|---|---|
| `ExecuteInGameThread` runs on whichever thread next enters the engine; a UI call from it (keyboard focus) deadlocked the game | run UI work from a hooked main-thread Blueprint event (`Abiotic_PlayerCharacter_C:ReceiveTick`), throttled |
| Key binds fire on a UE4SS thread | only set a flag; act on it in the tick |

## Hooks and widgets

| Finding | What worked |
|---|---|
| `RegisterHook` fails until the class is loaded | `LoadAsset`, then hook, retry; the player character exists only in a world |
| No way to subscribe to a button's click delegate | poll: pressed, then released while hovered |
| The game destroys widgets at any time | look them up fresh each use; keep no long-lived references |
| Level change destroys the whole UI | drop all state in `RegisterLoadMapPreHook`; resume in the post hook |
| The key-icon widget redraws from its key binding every frame | a fixed key picture needs a plain `Image` |
| Visibility values | 0 Visible, 1 Collapsed, 2 Hidden, 3 HitTestInvisible, 4 SelfHitTestInvisible |

## UIOverhaul mod (this repo)

| Item | Value |
|---|---|
| Game | `C:/Program Files (x86)/Steam/steamapps/common/AbioticFactor` (Steam app 427410), UE4SS 3.0.1 in `AbioticFactor/Binaries/Win64/ue4ss` |
| Lua source | `mod/UIOverhaul/Scripts`: `main.lua` (hooks, reload), `app.lua` (shows our screen), `engine.lua` (the only file calling UE4SS), `ui/layout.lua` (flex-style builder), `ui/tokens.lua` (board numbers), `components/`, `screens/`, `dev/` |
| Dev stub | `ue4ss/Mods/UIOverhaul/Scripts/main.lua` in the game: sets `UIO_DEV`, adds the repo to `package.path`, runs the repo's `main.lua` |
| Dev console | `tools/uio_cmd.sh reload`, `show`, `dump`, `lua <code>`: files in `mod/.dev`, polled on the character's tick, run on the game thread |
| Shaders | `mod/shaders/materials.py` builds UI materials by script in the Mod Editor (`/Game/Mods/UIOverhaul`, Custom HLSL nodes); `mod/shaders/pack.sh` cooks them with the Mod Editor's cook commandlet and converts them with `tools/retoc` into `Content/Paks/~mods/UIOverhaul_P.*` |
| Offline check | `lua tests/layout_smoke.lua` builds the screen against stand-in widgets |
| Test world | the user's save "Davi", single player; only the inventory is opened; the game is quit when a round of testing ends |

| Fact | Source |
|---|---|
| The screen is built from engine widgets in Lua (`StaticConstructObject`, outer = the inventory's `WidgetTree`) and added to `W_PlayerInventory_Main.InventoryCustomSwitcher`; a post-hook on `RefreshInventoryMode` makes it the active page in mode 0 | in game 2026-12-04 |
| A struct argument must be a Lua table; a struct object read from a property is refused ("StructData as userdata is not yet implemented") | `SetFont` |
| A table cannot carry an object field into `SetFont`; write the font into the new text block's `Font` property field by field, before Slate builds it | `FontObject`, `TypefaceFontName`, `Size` |
| `LoadAsset` takes the package path (`/Game/Mods/UIOverhaul/M_UIO_Box`), `StaticFindObject` the object path | material load |
| `FindFirstOf("W_PlayerInventory_Main_C")` returns the template inside `W_PlayerHUD_Main_C:WidgetTree` (no switcher); take the `FindAllOf` instance whose `InventoryCustomSwitcher` is valid | console `show` |
| `GetCachedGeometry` and `GetPaintSpaceGeometry` come back as empty tables (FGeometry has no reflected fields): positions cannot be read from Lua. `GetDesiredSize` works | probe 2026-12-04 |
| The Mod Editor cooks locally: `-run=cook -targetplatform=Windows -map=<package> -cooksinglepackagenorefs -OutputDir=<dir>` with `bShareMaterialShaderCode=False` puts the shader code inside the material; the game mounts the converted container from `~mods` | `mod/shaders/pack.sh`, game log |
| The game has no CommonUI; it has Enhanced Input and AutoSettings | `ui_logic/Mappings.usmap` |
| Measuring a screen: `tools/uio_probe.sh [board]` paints every named node of one tree depth in its own colour (console `probe`), captures the game window (`tools/uio_capture.ps1`, PrintWindow, lossless) and reads each rectangle (`tools/uio_measure.py`); `tools/uio_compare.py mod/.dev/measured.json mod/boards/<board>.json` lists the nodes that differ from the board | 103 of 114 nodes within 1 px on 2026-12-04 |
| `WidgetSwitcher.SetActiveWidgetIndex` is skipped when the index equals the one it remembers, which is stale after a page was removed: set 0 first | page not shown after a rebuild |
| An asset from the mod's pak loads with `AssetRegistryHelpers:GetAsset({ PackageName, AssetName })`; UE4SS `LoadAsset` needs the asset registry, which has no mod assets | `engine.object` |
| Vertex colour reaches a UI material differently from a plain brush (shown darker); colours go in as material parameters instead, and then match the plain path | header vs panel pixels |
| The user's Gamma video setting is 3.0 (`GameEngine.DisplayGamma`): Slate shows sRGB(linear ^ (2.2 / gamma)), so every UI colour, the game's too, is lighter than its default-gamma value. The probe compensates for it | pixel readings |
| Slate text is wider than the board's (Chrome): 1 to 6 %, up to 3.7 px on a 32 px title | compare report |
| Replacing the pak needs the game closed (`KismetSystemLibrary:QuitGame` from the console), `mod/shaders/pack.sh`, a relaunch and the menu clicks | 2026-12-04 |
| The game window comes forward with `SetForegroundWindow` after an Alt tap; the title screen, "Enter the Facility", "Load Game", a save, "Host Game" need clicks | launch 2026-12-04 |

## Safety

Game state changes only through the game's own requests (e.g. `Request_TryQuickMoveItem`), so the game or server validates them. The mod writes no save data and edits no item or world state.
