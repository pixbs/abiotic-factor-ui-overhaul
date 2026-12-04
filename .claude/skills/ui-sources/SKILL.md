---
name: ui-sources
description: Where Abiotic Factor's UI data lives and which tool extracts each kind. Use when locating a widget, property, texture, string, enum, data table, config value or engine rule.
---
# UI sources

Game 1.5, engine 5.4.4. Paths are relative to the repo root. Mod Editor: `D:\Epic Games Launcher\AbioticFactorModEditkx2ug`.

## Layers

| Data | Location | Made with |
|---|---|---|
| Widget definitions (406) | `ui_source/<path>.class.t3d` | `tools/export/dump_widgets.ps1` (Mod Editor, headless) |
| Blueprint variable defaults | `ui_source/<path>.defaults.t3d` | same |
| Engine defaults (62 classes) | `ui_source/_engine_defaults/<Class>.t3d` | same |
| Layout pre-parsed, **curated subset** | `ui_layouts/<path>.json` | same |
| Widget index and nesting | `UI_MAP.md` | `tools/build_ui_map.py` |
| Asset references | `ui_source/_references.json` | `tools/build_ui_refs.py` |
| Game textures | `extracted/**.png` | `tools/extract_textures.py` |
| Engine Slate pictures | `extracted/_slate/<ResourceName sub-path>` | `tools/pak_extract.py` |
| Fonts | `fonts/*.ufont` | |
| Blueprint logic (3,495 assets, 1,526 with code) | `ui_logic/cfg/<path>.txt` | `retoc to-legacy`, then `kismet-analyzer gen-cfg -m Mappings.usmap` |
| Type mappings | `ui_logic/Mappings.usmap` | UE4SS `DumpUSMAP()` (Ctrl+Numpad 6 in game) |
| String tables | `ui_logic/_strings/**/StringTables/<table>.uexp` | `retoc to-legacy -f "Content/StringTables/"` |
| Data tables, class defaults of actors/components | `ui_logic/_data/` | `tools/export/run_ue_export_*.ps1` (Mod Editor, headless) |
| Config ini | `ui_logic/config/`, `ui_anim/_config/` | `tools/pak_extract.py` |
| Materials | `ui_anim/_materials/**.t3d` | `tools/export/run_ue_export_materials.ps1` |
| Animations | `ui_anim/` | see `ui-animations` |
| Engine source | `engine_src/` (sparse clone, tag `5.4.4-release`; shaders in `_shaders/`) | files outside the sparse set: `git show 5.4.4-release:<path>` |
| Real screenshots | `preview/real_*.webp` | supplied by the user |

## Lookup order for a value

1. Element block in `.class.t3d` (non-default properties, incl. variables set on nested widgets).
2. Widget defaults, then engine defaults. An absent property has the default.
3. Style struct: one brush per state; picture named by `ResourceObject` (game texture) or `ResourceName` (engine file).
4. Logic listing: search the element or variable name (see `ui-runtime-state`).
5. Enums: C++ via `tools/usmap_enum.py <Enum>`; blueprint via `kismet-analyzer to-json`.

## Reading a `.class.t3d`

| Item | Meaning |
|---|---|
| `Begin Object ... Name="X"` | one element; first pass declares objects, second pass (same names) holds values |
| `Slot="...Slot_0'"` | the slot object's own block has the layout values |
| `LayoutData=(Offsets=...)` | (Left, Top, Right, Bottom); with point anchors = X, Y, W, H |
| Colours | linear, not sRGB |
| `Animations(...)`, `Bindings(...)`, `ComponentDelegateBindings(...)` | near the end of the class block |
| Text | `INVTEXT(...)`, `NSLOCTEXT(...)` or `LOCTABLE("<table>", "<key>")` |

## Mistakes

| Symptom | Cause | Fix |
|---|---|---|
| Property missing (`DesiredSizeScale`, `Icon_Texture`, `RootWidget`, `NamedSlotBindings`, per-instance variables) | `ui_layouts/*.json` is a subset | `tools/lint_unconsumed.py <path>`; read the `.t3d` |
| Values present but never read | some `.t3d` are UTF-16 | detect the encoding |
| Field "false" in a data table | Mod Editor JSON omits values equal to the struct default | dump struct defaults too |
| Data table unreadable | `retoc` / `kismet-analyzer` give raw base64 (no schema in usmap) | export through the Mod Editor |
| Mod Editor script not run | `-script=` path contains spaces | copy the script to `%TEMP%` |
| Wrong enum label | read by eye from usmap bytes | `tools/usmap_enum.py` |
| Engine picture not found | `pak_extract.py` writes flat files | move to the `ResourceName` sub-path |
| `/Game/...` argument mangled | Git Bash path conversion | `MSYS_NO_PATHCONV=1` |
| Widget with 0 elements | child blueprint: draws its parent's tree; child defaults win | `UI_MAP.md` words it as "creates <parent>" |
| Wrong key picture | file name guessed | `KeyIconSets` in `DefaultGame.ini`; action from `DefaultInput.ini` |
| In-world screen wrong size | not 1920x1080 | WidgetComponent `DrawSize` of the actor |
| Screenshot shows what no export has | screenshot may be a newer build | ask the user for the game version |

## Not readable

Game C++ bodies (usmap has signatures only): `EBuildType` / `IsBuildType`, `IsReleaseMode`, `IsFeatureEnabled`, AutoSettings plugin, `StyledKeyLabel.GetIcon`, `GetSkillPerksAtLevel`, `GetAll*RowHandles` order, `AbioticVisibilityWidget`, mod.io widgets.
