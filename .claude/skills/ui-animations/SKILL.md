---
name: ui-animations
description: Abiotic Factor UI animation data, how UMG/Slate 5.4.4 evaluates it, what triggers it, and what a client-side UE4SS mod can change. Use when reading, reproducing or modifying widget animations, code-driven motion, UI materials or Slate timings.
---
# UI animations

Full reference: `UI_ANIMATIONS.md`. Paths are relative to the repo root. Engine paths are under `engine_src/Engine/Source/Runtime/`. Nothing was measured in the running game.

## Data

| What | Count | Where |
|---|---|---|
| Widgets with UMG animations | 67 of 406 | `ui_anim/<widget path>.json`, `_index.json` |
| Animations / tracks / keys | 114 / 202 / 977 | same |
| Call sites (all resolved) | 232 | `ui_anim/_triggers.json` |
| Never referenced by blueprint code | 11 | `_triggers.json` `never_referenced` |
| Code-driven motion (Tick, timers, interpolation) | 114 listings | `ui_anim/_code_driven.json` |
| UI materials (9 time-driven) | 80 exported | `ui_anim/_materials/` |

Track kinds: RenderOpacity, RenderTransform, canvas-slot `LayoutData.Offsets`, colour, `Visibility`, ProgressBar `Percent`, `BlurStrength`. Unused by the game: event, audio, material-parameter tracks, weighted tangents, non-constant extrapolation.

## Tools

| Tool | Output |
|---|---|
| `tools/extract_animations.py --triggers` | `ui_anim/**.json`, `_index.json`, `_triggers.json` |
| `tools/anim/code_anim.py` | `_code_driven.json` |
| `tools/export/run_ue_export_materials.ps1`, `tools/anim/material_anim.py` | material graphs, `_summary.json` |
| `tools/anim/validate.py` | consistency report |
| `tools/anim_to_css.py <widget> <anim> [--speed s] [--reverse] [--check]` | exact CSS keyframes (max error 8.9e-8) |

## Engine semantics

| Topic | Finding | Source |
|---|---|---|
| T3D completeness | keys are reflected properties; omitted fields equal defaults (`()` = value 0, cubic, auto tangent) | `PropertyArray.cpp:852-898` |
| Time base | integer ticks at 60000/s; DisplayRate is editor-only | `UMGSequencePlayer.cpp:102` |
| Clock | Slate real delta: pause and time dilation do not affect it | `UMGSequenceTickManager.cpp:325` |
| Cubic key | Bezier with tangents in value per tick; equals `cubic-bezier(1/3, y1, 2/3, y2)` | `MovieSceneCurveChannelImpl.cpp:393-600` |
| Tangent modes | editor-only; runtime reads stored tangents | same, 997-1149 |
| Outside keys | constant (first / last key value) | same, 207-298 |
| Transform order | scale, shear, rotation, translation, about the pivot | `WidgetTransform.h:72-79` |
| After finish | properties keep the last value (KeepState) unless `bRestoreState` | `MovieSceneSection.cpp:322-332` |
| `StopAnimation` | snaps to frame-0 values | `UMGSequencePlayer.cpp:406-415` |
| `PlayAnimation` again | restarts from `StartAtTime` | `UserWidget.cpp:766-955` |
| `PlayAnimationForward/Reverse` | flips a running animation in place, else plays from the start / end | same, 800-842 |
| Binding | by `AnimationBindings.WidgetName` at play time; `ObjectBindings.BindingName` is an editor label and can be stale | `WidgetAnimationBinding.cpp` |
| Sharing | one animation object per widget class, one player per instance | `WidgetBlueprintGeneratedClass.cpp:293-306` |
| `TryPlayWidgetAnimation` (game helper) | endless loop with `bRestoreState = true`; stops when `Play` is false | `AbioticFunctionLibrary.txt` |

## Not animated by the engine

Button / CheckBox state changes, combo box and menu open, tooltip appearance, wheel scrolling (ScrollBox `bAnimateWheelScrolling=False`, ListView `bEnableScrollAnimation=False`): all instant. A wheel notch is 32 px x `WheelScrollMultiplier`.

## Other motion

| Kind | Finding |
|---|---|
| Blueprint Tick / timers | constants are bytecode literals, except named variables (`CurrentScrollSpeed`, `TimeToCraft`, `ColorTransitionSpeed`) |
| Frame-rate dependent | `W_CraftingRewardPopup` background: 1 degree per Tick |
| Materials | time = app time, not paused; flipbooks, panners and sines listed in `UI_ANIMATIONS.md` section 8 |
| Throbbers | pieces and period per widget in section 4 |

## What a client-side UE4SS mod can change

| Target | Possible | Note |
|---|---|---|
| Play, stop, pause, reverse, speed, loops, time | yes | `UFUNCTION`s on `UUserWidget` |
| Replace an animation by code | yes | stop it, then drive `SetRenderOpacity`, `SetRenderTransform`, slot offsets from Lua |
| Keys, tangents, length, bindings | by reflection | edit while not playing; affects every instance of the class |
| Section frame ranges | not alone | precompiled at cook; forcing a recompile is untested |
| Slate timings | console variables and per-widget properties only | tooltip delay has no setting |
| Material animation | parameters only | graph change needs a pak mod |
| Code-driven motion | hook the function, or overwrite the property each frame | |

All of these are client-local: no world or save data is touched. Some animations start from gameplay blueprints; hook the widget side only.

## Unknown

| Gap | Needs |
|---|---|
| Whether UE4SS Lua can write `TArray<FMovieSceneFloatValue>` elements | test in game |
| Section-range edits at runtime | test in game |
| Whether the 11 unreferenced animations play from C++ | game C++ |
| Key data of `TempeatureUI_Curve`, `Curve_BenchPress_XPCurve` | Mod Editor export |
