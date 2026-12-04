# UI animations of Abiotic Factor: inventory, engine rules, triggers, what a mod can change

Engine 5.4.4, game 1.5. Every statement below has one of three tags:

- **[source]** verified in the engine source under `engine_src/Engine/Source/Runtime/`. Paths below are relative to that folder unless they start with `engine_src/`.
- **[data]** read from the game's own files: `ui_source/*.t3d`, the logic listings `ui_logic/cfg/*.txt`, the shipped config in `ui_anim/_config/`, or the material exports in `ui_anim/_materials/`.
- **[unknown]** could not be determined. The exact missing source is named.

Nothing here was measured in the running game.

## 1. What exists (counts) [data]

| Kind | Count | Where |
|---|---|---|
| Widget blueprints with UMG animations | 67 (of 406) | `ui_anim/<widget path>.json`, `ui_anim/_index.json` |
| UMG widget animations (`UWidgetAnimation`) | 114 | same |
| Tracks / keys | 202 / 977 | same |
| Track kinds | RenderOpacity 78, RenderTransform 78, canvas-slot `LayoutData.Offsets` 27, colour 12 (`ColorAndOpacity` 8, `BackgroundColor` 3, `FillColorAndOpacity` 1), `Visibility` 5 (byte), ProgressBar `Percent` 1, BackgroundBlur `BlurStrength` 1 | |
| Tracks the game does **not** use | No event, audio, material-parameter, root/master, sub-sequence or spawn tracks. No weighted tangents, no non-constant extrapolation, no ease-in/out durations. Every key is `RCTM_Auto`. Interpolation: 921 cubic, 44 constant, 3 linear keys. | `tools/_agent_animation/validate.py` |
| Animation call sites in blueprint code | 232, all resolved to an animation (0 unresolved). 44 of them are in a different blueprint than the animation's owner. | `ui_anim/_triggers.json`, `"triggers"` in each widget JSON |
| Animations played by some listing | 103 | |
| Animations never referenced by any listing | 11. 4 of them have no tracks at all: HealthPanel `FlashCondition`/`FlashEssentials`, ItemSlot `ScaleDown`, TextChatLine `PopIn`. | `_triggers.json` → `never_referenced` |
| Code-driven animation (Tick, interpolation, timers, delays) | 114 widget listings. 17 interpolation sites, 239 timer/delay sites, 53 sites reached per frame. | `ui_anim/_code_driven.json` (section 7) |
| UI materials (brushes and code) | 58 referenced, 80 exported with their parents and functions. 9 are time-driven. | `ui_anim/_materials/` (section 8) |

## 2. Regenerating the data

```
PY=C:\Users\hey\AppData\Local\Programs\Python\Python313\python.exe
PY -I tools/extract_animations.py --triggers        # ui_anim/**.json, _index.json, _triggers.json
PY -I tools/_agent_animation/code_anim.py           # ui_anim/_code_driven.json
PY -I tools/_agent_animation/collect_materials.py   # ui_anim/_materials/_list.txt
powershell -File tools\_agent_animation\run_ue_export_materials.ps1   # Mod Editor, headless, read-only -> ui_anim/_materials/**.t3d
PY -I tools/_agent_animation/material_anim.py [name]  # ui_anim/_materials/_summary.json
PY -I tools/_agent_animation/validate.py            # consistency report (classes, modes, bindings)
PY -I tools/_agent_animation/make_tables.py > x.md  # the tables in section 6
PY -I tools/anim_to_css.py <widget> <anim> [--speed s] [--reverse] [--check]   # section 10
```

Inputs are `ui_source/**/*.class.t3d` (2 are UTF-16), `ui_logic/cfg/**/*.txt` and the Mod Editor (materials only). Game config was extracted with `tools/pak_extract.py` into `ui_anim/_config/`.

**Is the T3D complete for animations? Yes.** [source + data]
- The key data is written as reflected properties, not as a binary blob. For example `FloatCurve=(Times=(...),Values=(...))` in `W_HealthEntry.class.t3d:128`.
- The Mod Editor is the cooked editor (`AbioticFactorEditorCooked`), so this is the shipped, cooked data.
- Omitted fields equal their defaults:
  - Struct elements of arrays are diffed against the struct's constructor (`CoreUObject/Private/UObject/PropertyArray.cpp` `FArrayProperty::ExportTextInnerItem`, lines 852-898). So `()` means Value 0, `RCIM_Cubic`, `RCTM_Auto`, tangents 0, weights 0, `RCTWM_WeightedNone` (`MovieScene/Public/Channels/MovieSceneFloatChannel.h:47-49`, `MovieSceneCurveChannelCommon.h` `FMovieSceneTangentData()`).
  - Every other property is diffed against the class default object:
    - TickResolution = `FFrameRate()` = 60000/1 (`Core/Public/Misc/FrameRate.h:26-28`).
    - Channel extrapolation = `RCCE_Constant` (`MovieSceneFloatChannel.h:122-126`).
    - SectionRange = `TRange<FFrameNumber>(0)` = [0,0] (`MovieScene/Private/MovieSceneSection.cpp:41`, `Core/Public/Math/Range.h:68`). This applies to 3 sections.
    - Easing durations = 0 (`MovieSceneSection.h:110-115`).
- I hand-checked the parser against the raw T3D for three animations:
  - `W_HealthEntry.ShowDescription`
  - `W_Inventory_NavBar.LArrow_Bloom`
  - `W_Inventory_EquipSlots.WeightDroop_T0..T3` (UTF-16 file, including a non-zero auto tangent of 0.000444/tick)

**Binding names.** [source] At runtime the animation binds by `AnimationBindings` (GUID → `WidgetName` / `SlotWidgetName` / `bIsRootWidget`). `FWidgetAnimationBinding::FindRuntimeObject` finds the widget by name in the WidgetTree; if `SlotWidgetName` is set it uses that widget's `Slot` (`UMG/Private/Animation/WidgetAnimationBinding.cpp`). `ObjectBindings.BindingName` is an editor label that can be stale. In `ShowDescription` the label says `StatusNameText_1` but the runtime binding is `DescText`. The JSON keeps both and the tables use the runtime one.

## 3. Engine semantics of a widget animation [source]

### 3.1 Time base
- Key times are integer frames at the movie scene's TickResolution. Every game animation uses 60000 ticks/s.
- DisplayRate is editor-only snapping: 20 fps in 106 animations, 12 fps or 20000/1000 in the rest. It has no runtime effect. `UUMGSequencePlayer::Tick` advances `TimeCursorPosition += DeltaTime * PlaybackSpeed * TickResolution` (`UMG/Private/Animation/UMGSequencePlayer.cpp:102`).
- Seconds = frame / 60000. The JSON gives `frame`, `seconds` and `display_frame` for every key.
- Length = `DiscreteSize(PlaybackRange)` ticks (`InitSequencePlayer`, line 60). For example `Inclusive:0:Exclusive:21001` is 21001 ticks, 0.350017 s.
- The last evaluated time when finishing forward is `LastValidFrame = Duration-1 + 0.99999994` (line 125/153).
- `EvaluationType` is `WithSubFrames` (constructor, `MovieScene/Private/MovieScene.cpp:65`). No animation overrides it. Evaluation uses fractional frames.
- **Clock:** `UUMGSequenceTickManager::TickWidgetAnimations(DeltaSeconds)` is bound to `FSlateApplication::OnPreTick` (`UMG/Private/Animation/UMGSequenceTickManager.cpp:325`). It is Slate's real delta time, not world time, so game pause and time dilation do not slow widget animations.
- An animation is ticked only while its widget is constructed, visible and painted. A widget that stops ticking has its animations disabled (same file, lines 152-206).

### 3.2 How a channel's value is computed
Source: `MovieScene/Private/Channels/MovieSceneCurveChannelImpl.cpp` `GetInterpolationForTime` (393-600) and `MovieSceneInterpolation.cpp`.

- **0 keys:** the channel has a value only if `bHasDefaultValue`. No game channel has one. A channel without data is not imported at all (e.g. `UMovieScene2DTransformSection::ImportEntityImpl`), so that component of the property keeps the widget's own value.
- **1 key:** constant.
- **Before the first / after the last key:** pre/post extrapolation. All channels use `RCCE_Constant`, i.e. the first/last key value (`EvaluateExtrapolation`, 207-298). Linear/cycle/oscillate are implemented but unused.
- **Between keys k1 → k2**, decided by `k1.InterpMode`:
  - **Constant:** v1 until k2's frame.
  - **Linear:** `v1 + (v2-v1)·α`, α = (t-t1)/(t2-t1).
    - Exception: if k2 is Cubic, the segment is evaluated as cubic. This is CVar `Sequencer.LinearCubicInterpolation` = 1 (lines 13-18, 565-568).
  - **Cubic:** Bezier with P0=v1, P1=v1+Leave1·Δ/3, P2=v2−Arrive2·Δ/3, P3=v2.
    - Δ is in ticks, so tangents are stored as value per tick. The JSON also gives per second.
    - α is linear in time, then `BezierInterp` (`Engine/Public/Curves/CurveEvaluation.h:26`).
    - Weighted tangents (`RCTWM_Weighted*`) use `FWeightedCubicInterpolation`, which solves the cubic for time. The game uses none.
- **Tangent modes (Auto / SmartAuto / User / Break)** only tell the editor how to recompute tangents (`AutoSetTangents`, 997-1149). Runtime evaluation reads the stored tangent values. They are only recomputed on edit or when loading pre-`ModifyLinearKeysForOldInterp` data (`MovieSceneFloatChannel.cpp:234-263`).
  - In the editor, Auto with `Sequencer.AutoTangentNew` = 2 means:
    - first and last keys are flat;
    - a middle key gets a tangent only if it lies between its neighbours, clamped so there is no overshoot;
    - otherwise the key is flat.
  - This is why most game curves are smooth ease-in/ease-out with flat ends.
- **Byte channels** (`Visibility`): the value of the last key at or before t, i.e. a step (`MovieSceneByteChannel.cpp:47-62`).
- **Section range:** a section contributes only while the current frame lies in its `SectionRange`.
  - The query time is the current frame, not the swept range (`MovieScene/Public/Evaluation/MovieScenePlayback.h:106-118` `GetEvaluationFieldTime`; `MovieSceneSequenceUpdaters.cpp:282-289`).
  - After the section ends, the property keeps the value from the last *rendered* frame inside the section, because completion is KeepState (see 3.4). That last value depends on the frame rate when a section ends before the animation does.
  - Example: `ShowDescription`'s opacity section ends at frame 20738 while the animation runs to 21001. The final opacity is the value at the last frame ≤ 20738, slightly below 1 unless a frame lands exactly on 20738.
- **Easing:** section ease-in/out weights apply only when their duration > 0 (`UMovieSceneSection::EvaluateEasing`, `MovieSceneSection.cpp:787`). All game sections have 0, including the 5 that set `bManualEaseOut=True` without a duration. All sections blend `Absolute` with weight 1, so the property value is the channel value.

### 3.3 Applying the value
- **RenderTransform** (`FWidgetTransform`):
  - Order: Scale, then Shear, then Rotation (Angle, degrees), then Translation (`UMG/Public/Slate/WidgetTransform.h:72-79`).
  - Shear = tan(angle) per axis, clamped to ±89° (`Core/Public/Math/TransformCalculus2D.h:217-237`).
  - Applied about `RenderTransformPivot`.
- **RenderOpacity** multiplies the widget's opacity.
- **`LayoutData.Offsets`** writes the canvas slot's (Left, Top, Right, Bottom). Only the keyed components change (`UMG/Private/Animation/MovieSceneMarginPropertySystem.cpp`).
- **Colour tracks** set linear `FLinearColor` / `FSlateColor` components R, G, B, A.

### 3.4 Completion mode: what stays after the animation
- Every section is `ProjectDefault` (section constructors, e.g. `MovieSceneTracks/Private/Sections/MovieSceneFloatSection.cpp:23-28`; no `EvalOptions` in any export).
- `ProjectDefault` resolves to `UMovieSceneSequence::DefaultCompletionMode` (`MovieSceneSection.cpp:322-332`). That is a `UPROPERTY(config)` (`MovieSceneSequence.h:363-364`).
  - Neither the game's config (`ui_anim/_config/DefaultEngine.ini`) nor the shipped `BaseEngine.ini` has a `[/Script/UMG.WidgetAnimation]` or `[/Script/MovieScene.MovieSceneSequence]` section. Only LevelSequence and TemplateSequence get `RestoreState`, at BaseEngine.ini:3067-3070.
  - The constructors (`UMovieSceneSequence`, `UWidgetAnimation`) do not set it, and UObject memory is zero-filled (`CoreUObject/Private/UObject/UObjectGlobals.cpp:3541`).
  - So it is enum value 0 = **KeepState** (`MovieScene/Public/Evaluation/MovieSceneCompletionMode.h`).
- **Result:** when an animation finishes or a section is left, animated properties keep their last value, unless the caller passed `bRestoreState = true` (3.5).

### 3.5 Playback functions (`UMG/Private/UserWidget.cpp` 766-955, `UMGSequencePlayer.cpp`)

| Function | Behaviour |
|---|---|
| `PlayAnimation(Anim, StartAtTime=0, NumLoops=1, PlayMode=Forward, Speed=1, bRestoreState=false)` | Reuses the widget's player for that animation if one exists and is not stopping, else creates one (`GetOrAddSequencePlayer`). So calling it again restarts from `StartAtTime`. Start cursor = `StartAtTime·TickRes`, or for Reverse `LastValidFrame − StartAtTime·TickRes`, clamped to [0, LastValidFrame] (`PlayInternal` 258-269). Speed is taken as `abs()` (253). Broadcasts `OnAnimationStarted`. |
| `PlayAnimationTimeRange(…, EndAtTime …)` | Same, but completes when the cursor crosses `EndAtTime` on the last loop (110-118, 172-178). |
| `PlayAnimationForward(Anim, Speed, bRestore)` | If the animation is playing in reverse, flips direction and keeps the current time and the old speed. Otherwise `PlayAnimation(Anim, 0, 1, Forward, Speed)`, i.e. from the start (800-820). |
| `PlayAnimationReverse` | Mirror image: from the end if not playing (822-842). |
| `ReverseAnimation` | Flips direction only if playing (`Reverse()` 357-363). |
| `StopAnimation` / `StopAllAnimations` | Evaluates the animation **at its start frame**, with status Stopped, "for legacy reasons" (406-415). It then finishes the instance and restores pre-animated values only if `bRestoreState`. Fires `OnAnimationFinished`. **A stopped animation leaves its properties at the frame-0 values**, not where it was. |
| `PauseAnimation` | Keeps the time, evaluates once with status Stopped, no finished event; returns the time (332-355). |
| `SetPlaybackSpeed` | Assigned as given, not `abs` (475-478). A negative value runs time backwards through the same bound checks. |
| `SetNumLoopsToPlay` | Doubled for PingPong (463-473). |
| Loops | `NumLoopsToPlay = 0` means endless (`bCompleted = NumLoopsToPlay != 0 && …`, line 121). Forward/Reverse wrap around. PingPong flips direction at each end, and one "loop" = one forward + one backward pass (`NumLoopsToPlay = 2·N`, 272-276). |
| Finish | Forward ends at `LastValidFrame`, Reverse at 0. The final values are evaluated there, then `HandleLatentStop` → `QueueFinalUpdate` (finish) → restore if `bRestoreState` → `OnAnimationFinished` / `BindToAnimationFinished` delegates (424-460). |
| `bRestoreState = true` | Global pre-animated-state capture (246-249). On stop or finish, every animated property is put back to its value before the animation. The game uses it in 23 call sites, including the library helper `TryPlayWidgetAnimation`. |
| Async control flow | CVar `UMG.AsyncAnimationControlFlow` = true (21-26). Play/Stop issued during an evaluation are queued as latent actions and run after the current flush, normally in the same frame. |

### 3.6 Instances share the animation object
`UWidgetBlueprintGeneratedClass::BindAnimationsStatic` stores the class's `UWidgetAnimation` object in each instance's variable (`UMG/Private/WidgetBlueprintGeneratedClass.cpp:293-306`). The variable is named after the MovieScene, e.g. `ShowDescription`. All instances of a widget class share one animation asset; each instance only has its own player.

## 4. Built-in Slate / UMG widget timing [source]
Researched by a sub-agent from the same `engine_src` checkout. I re-checked the key lines: `SlateUser.cpp:1197`, `STooltipPresenter.cpp:33-45`, `SlateCoreClasses.cpp:16-19`, `SlateApplication.cpp:816`.

- **Clock for Slate animations:**
  - `FCurveSequence` time is `FSlateApplication::GetCurrentTime()`, which is wall clock, set once per Slate tick (`Slate/Private/Framework/Application/SlateApplication.cpp:1559-1569`).
  - Slate's delta is clamped to ≤ 0.125 s (`MaxQuantumBeforeClamp`).
- **`ECurveEaseFunction`** (`SlateCore/Private/Animation/CurveHandle.cpp` `ApplyEasing` 45-116):

  | Function | Formula |
  |---|---|
  | Linear | `t` |
  | QuadIn | `t²` |
  | QuadOut | `−t(t−2)` |
  | QuadInOut | piecewise |
  | CubicIn | `t³` |
  | CubicOut | `(t−1)³+1` |
  | CubicInOut | piecewise |

  - Looping uses `Fmod(t, total)`. `Reverse()` keeps the current fraction (`CurveSequence.cpp` 100-116, 199-205).
- **Tooltips (in game):**
  - `SGameLayerManager::OnVisualizeTooltip` shows the tooltip in its own layer with no fade (`Engine/Private/Slate/SGameLayerManager.cpp:426-430`, layer `Tooltip = 400`).
  - The only delay is a 0.05 s "cursor motionless" gate (`Slate/Private/Framework/Application/SlateUser.cpp:1197-1198`); any mouse move resets it (CVar `Slate.CursorSignificantMoveDetectionThreshold` = 0).
  - Position is cursor + (12, 12), fitted into the viewport vertically, re-arranged every frame (`Slate/Private/Widgets/LayerManager/STooltipPresenter.cpp:31-57`).
  - The 0.15 s summon delay and the 0.1 s fade/slide (`Slate.TooltipSummonDelay`, `Slate.TooltipIntroDuration`) apply only to OS-window tooltips, which the game viewport does not use.
- **Combo box / menus:**
  - Open and close are instant. The game viewport uses `UseCurrentWindow` popups (`Engine/Private/GameViewportClient.cpp:3408-3412` via `git show`).
  - The 0.15 s CubicOut menu "morph" in `MenuStack.cpp` is gated by `bMenuAnimationsEnabled`, initialised false (`SlateApplication.cpp:816`) and never enabled.
  - `SComboBox` only plays sounds.
- **Scrolling:**
  - A wheel notch = `Slate.GlobalScrollAmount` = 32 px × `WheelScrollMultiplier` (`SlateCore/Private/SlateCoreClasses.cpp:16-19`).
  - With the game's ScrollBox defaults (`bAnimateWheelScrolling=False`, `ui_source/_engine_defaults/ScrollBox.t3d`) it is an instant jump.
  - With animation on: `FInterpTo(current, target, dt, 15)` on the 0-1 fraction (`Slate/Private/Widgets/Layout/SScrollBox.cpp:663`). `ScrollWidgetIntoView` with AnimateScroll uses the same.
  - ListView/TileView: `bEnableScrollAnimation=False` in the game defaults, so instant; when on, FInterpTo speed 12 (`STableViewBase.cpp:293-304`).
  - Inertia (touch / right-drag only): `v -= (2v + 100·sign v)·dt` (`Framework/Layout/InertialScrollManager.cpp`).
  - Overscroll: logarithmic, returning at 1500 px/s (`Overscroll.cpp`). The wheel never overscrolls.
  - Scrollbar thumb: no fade on desktop (`SScrollBar.cpp:270-293`, `bHideWhenNotInUse` = `PLATFORM_UI_HAS_MOBILE_SCROLLBARS` = 0).
- **Throbbers:**
  - `SCircularThrobber`: N pieces on a circle.
    - Phase = 2π·frac(t / Period); piece i at angle 2πi/N + phase.
    - Piece scale = (i+1)/N, scaled about its top-left.
    - Position = Off + Off·(sin a, cos a), so angle 0 is at the bottom and pieces move counter-clockwise on screen.
    - Linear and looping (`Slate/Private/Widgets/Images/SThrobber.cpp` 192-237).
  - Game instances [data]:

    | Widget | Pieces | Period |
    |---|---|---|
    | W_AutosaveNotification | 8 | 1 s |
    | W_WorldSelectMenu | 8 | 1 s |
    | W_MenuPopup_ModsRequired | 8 | 1 s |
    | W_Mods_ListEntry | 6 | 0.75 s |
    | text-input popups (DualTextInput / TextInput / ReportPlayer / ServerAdmin) | default 6 | 2 s |
    | W_Inventory_HealthPanel `MedicalUseThrobber` | 6 | 1.329586 s |
    | W_CustomizationButton / CategoryButton | 3 | 0.75 s |
    | W_Character_Trait_Selection | 6 | 0.75 s |

- **ProgressBar marquee:** offset = frac(time), 1 s period, scrolling `ImageSize.X` px/s (`SProgressBar.cpp:474-486, 541`). [data] No game ProgressBar sets `bIsMarquee`.
- **Caret blink:**
  - Hard on/off with a 1 s period: `round(0.5+0.5·cos(2πt))²`.
  - Solid for 0.1 s after any input.
  - Width `clamp(0.08·font height, 1, 2)` (`Slate/Private/Widgets/Text/SlateEditableTextTypes.cpp:106-148`, `Framework/Text/TextEditHelper.h`).
- **No time behaviour:** `SButton` and `SCheckBox` switch state brushes and padding instantly, with sounds on hover / press / toggle (`SButton.cpp:126-130, 183-201, 424-487`). The same holds for `SBackgroundBlur`, `SWidgetSwitcher`, `SSpinBox`, `SSlider`, and text selection.
- **RetainerBox:** renders when `GFrameCounter % PhaseCount == Phase`. The defaults mean every frame (`UMG/Private/Slate/SRetainerWidget.cpp:405-458`).
- **Possible engine bug, not verified at runtime:** the sub-agent flagged `STableViewBase.cpp:814` (`Clamp(...)*NumItems`). I have not traced it.

## 5. How triggers were resolved (`tools/_agent_animation/triggers.py`) [data]

1. Every listing in `ui_logic/cfg/**` that calls a UMG animation function is parsed into functions, blocks and an expression tree from the indentation. The functions are those in §3.5, plus `IsAnimationPlaying`, `GetAnimationCurrentTime`, `WidgetAnimation.GetEndTime`, `UWidgetAnimationPlayCallbackProxy::CreatePlayAnimationProxyObject`, and the game helper `AbioticFunctionLibrary.TryPlayWidgetAnimation`.
   - `TryPlayWidgetAnimation(Play, Animation, PlayMode, WorldContext)`: if `Play` and the animation is not playing, it calls `PlayAnimation(Animation, 0, 0 = endless, PlayMode, 1, bRestoreState = true)`. If `!Play` and the animation is playing, it calls `StopAnimation`. Source: `Blueprints/Libraries/AbioticFunctionLibrary.txt`, `FunctionExport TryPlayWidgetAnimation`.
2. Arguments are named from the engine signatures. PlayMode bytes are 0 Forward, 1 Reverse, 2 PingPong (`UMG/Public/Animation/UMGSequencePlayMode.h`). Local variables are resolved to the nearest preceding assignment in the same block, so for example the hover start time renders as `SelectFloat(GetAnimationCurrentTime(ShowDescription), 0, IsAnimationPlaying(ShowDescription))`.
3. Entry points:
   - Event stubs jump into `ExecuteUbergraph_*` at an offset.
   - `(Latent)` successors are Delay resume points, labelled "(after latent Delay)".
   - Bound component events are named from `ComponentDelegateBindings` in the class T3D, e.g. `Button_0.OnUnhovered`.
   - Callers inside the same blueprint are followed up to the root event.
   - Code that kismet-analyzer prints inline in another block is mapped back to its statement offset.
4. Animation owner:
   - the calling widget, if it owns an animation with that variable name;
   - else the class of the context variable, from its WidgetTree element or a cast `import /Game/...`;
   - else the unique owner of that name.
   - `Select` nodes and `ForEach` over a literal `MakeArray` of animations are expanded into one site per animation. `W_Research_Microscope.ChangeSlide` reverses the mode through a select.
5. **Results:** 232 sites, 0 unresolved, 103 animations played, 11 never referenced (§1).
   - [unknown] Whether those 11 are played from native C++. The game's C++ module bodies are not readable. `ui_logic/Mappings.usmap` has signatures only.
   - Where an argument is a runtime value (speed `1 / InteractionDuration`, start time computed from the current time), the JSON gives the expression, not a number.

## 6. All widget animations by screen [data]
"What it does" is generated from the keys: values per channel with their time span. `[Constant]` / `[Linear]` / `[step]` mark non-cubic keys; everything else is cubic with auto tangents. "Triggered by" gives:
- direction;
- speed (×), loops (∞ = 0 = endless), start time, `restore` (bRestoreState);
- the root event(s) of the listing that plays it;
- "(from X)" when the call is in another blueprint.

The full detail is in the JSON: every key, its tangents, the raw T3D strings, and all call sites with block offsets.

### Blueprints/Widgets

| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |
|---|---|---|---|---|
| W_AutosaveNotification | ShowAutoSave | 2.75 s | **W_AutosaveNotification_C_17** opacity: 1 → 0 → 1 (0-2.75 s)<br>**CircularThrobber_105** opacity: 1 → 0 (0-1.25 s)<br>**HorizontalBox_21** visibility: HitTestInvisible → Collapsed (0-2.75 s) [step]<br>**Image_59** opacity: 0 → 1 (0-1.25 s) | Forward ← OnAutosave_Event (from W_PlayerHUD_Main) |
| W_CookingPrompt | PotSteam | 2.15 s | **Steam3** slot offsets: Top -64.525 → -134.949 (1.25-2.15 s)<br>**Bubble2** slot offsets: Top 147.808 → 20.41 (0.35-1.2 s)<br>**Bubble2** opacity: 0 → 1 → 0 (0-1.2 s)<br>**Steam3** opacity: 0 → 1 → 0 (0-2.15 s)<br>**Steam3** transform: Angle 106 → 143 (1.25-2.15 s)<br>**Bubble1** opacity: 0 → 1 → 0 (0-0.75 s)<br>**Steam1** opacity: 0 → 1 → 0 (0-1 s)<br>**Steam1** transform: Angle 0 → 35 (0-1 s)<br>**Bubble3** opacity: 0 → 1 → 0 (0-1.7 s)<br>**Steam1** slot offsets: Top -93.489 → -183.801 (0-1 s)<br>**Steam2** opacity: 0 → 1 → 0 (0-1.5 s)<br>**Steam2** transform: Angle -170 → -180 (0.5-1.5 s)<br>**Steam2** slot offsets: Top -79.165 → -165.652 (0.5-1.5 s)<br>**Bubble3** slot offsets: Top 159.999 → 11.083 (0-1.7 s)<br>**Bubble1** slot offsets: Top 181.674 → 16.696 (0-0.75 s) | Forward restore ← OnSoupDisplayUpdated<br>Stop ← OnSoupDisplayUpdated |
| W_CookingPrompt | SoupFloatyBits | 3 s | **CookingSlot1** transform: Angle -2 → -1 → -3 → 2 (0-3 s)<br>**CookingSlot2** slot offsets: Left 21.273 → 24.545 → 17.524 → 23.94 (0-3 s); Top 107.273 → 117.632 → 116.995 (0-3 s)<br>**CookingSlot3** transform: Angle -2 → 0 → 4 (0-3 s)<br>**CookingSlot2** transform: Angle 3 → 0 → -2 (0-3 s)<br>**Overlay_0** transform: Angle -1 → 1 → -1 (0-3 s)<br>**CookingSlot3** slot offsets: Left 118.364 → 115.818 → 111.188 → 122.438 (0-3 s); Top 106.545 → 100.527 → 106.972 → 107.925 (0-3 s)<br>**CookingSlot1** slot offsets: Left 71.455 → 58.893 → 79.637 → 82.699 (0-3 s); Top 13.091 → 19.97 → 12.533 → 18.773 (0-3 s) | PingPong loops ∞ ← Construct |
| W_HUD_AmmoCounter | RotateReloadIcon | 2 s | **ReloadIcon** transform: Angle 0 → 180 → 360 (0-2 s) [Linear] | Forward loops ∞ ← ToggleReloading<br>Stop ← ToggleReloading |
| W_HUD_BuffIcon | AppearBump | 7 s | **Image_Icon** slot offsets: Left -149 → 10 → 0 (0-0.55 s)<br>**TextName** opacity: 0 → 1 → 0 (0.4-7 s)<br>**CountText** slot offsets: Left -102.4 → 56.8 → 46.8 (0-0.55 s)<br>**TextDesc** opacity: 0 → 1 → 0 (0.4-7 s)<br>**BuffBG** slot offsets: Left -158 → 1.434 → -8.8 (0-0.55 s) | Forward ← OnLoaded_981F94BB41F2AE3ABEBFE987F9FF1AB3<br>Reverse start 6.5 ← PlayRemoveAnim |
| W_HUD_BuffIcon | StackBump | 0.3 s | **Image_Icon** slot offsets: Left 0 → 10 → 0 (0-0.3 s)<br>**BuffBG** slot offsets: Left -8.8 → 1.434 → -8.8 (0-0.3 s)<br>**CountText** slot offsets: Left 46.8 → 56.8 → 46.8 (0-0.3 s) | PingPong loops 2 ← ModifyStack |
| W_HUD_ItemPickupErrorNotify | FadeOut | 1 s | **CanvasPanel_0** opacity: 1 → 0 (0-1 s) | Forward ← Construct (after latent Delay), ResetPopup (after latent Delay)<br>Stop ← ResetPopup |
| W_HUD_ItemPickupErrorNotify | Popin | 0.7 s | **CanvasPanel_0** transform: Translation.X 512 → -20 → 0 → -20 → 0 → -20 → 0 (0-0.7 s); Translation.Y 0 (0-0.3 s) | Forward ×1.5 start SelectFloat(0.2, 0, AnimateFaster) ← Construct, ResetPopup |
| W_HUD_ItemPickupNotify | FadeOut | 1 s | **SizeBox_0** opacity: 1 → 0 (0-1 s) | Forward ← Construct (after latent Delay) |
| W_HUD_ItemPickupNotify | Popin | 0.6 s | **SizeBox_0** transform: Translation.X 512 → -20 → 0 (0-0.6 s); Translation.Y 0; Angle 0; Scale.X 1; Scale.Y 1; Shear.X 0; Shear.Y 0 | Forward ×3 ← Construct |
| W_HUD_NewRecipeNotify | FadeOut | 0.5 s | **CanvasPanel_0** opacity: 1 → 0 (0-0.5 s)<br>**MainPanel** slot offsets: Bottom 96 → 0 (0-0.5 s) | Forward ← Journal Stop Notify, OnLoaded_8362351B4DFE72A2774BAAA81638F23B (after latent Delay) |
| W_HUD_NewRecipeNotify | Popin | 0.6 s | **CanvasPanel_0** transform: Translation.X 512 → -20 → 0 (0-0.6 s); Translation.Y 0 (0-0.6 s) | Forward ← OnLoaded_8362351B4DFE72A2774BAAA81638F23B |
| W_HUD_NewRecipeNotify | Pulse | 1 s | **RecipeTitleText** opacity: 1 → 0.5 (0-1 s) | PingPong ×2 loops ∞ ← Construct (after latent Delay) |
| W_HUD_SkillUp | Fadeout | 1 s | **MainCanvas** opacity: 1 → 0 (0-1 s) | Forward ← NewSkillUp (after latent Delay)<br>Stop ← NewSkillUp |
| W_HUD_SkillUp | Popin | 0.6 s | **VerticalBox_198** opacity: 0 → 1 (0-0.6 s)<br>**HorizontalBox_0** opacity: 0 → 1 (0-0.35 s)<br>**HorizontalBox_2** opacity: 0 → 1 (0-0.6 s)<br>**Image_0** opacity: 0 → 1 (0-0.1 s)<br>**Image_0** transform: Scale.X 2 → 1 (0-0.15 s); Scale.Y 2 → 1 (0-0.15 s)<br>**Image_0** slot offsets: Top 200 → -8 → 0 (0-0.6 s)<br>**HorizontalBox_0** slot offsets: Top 100 → 56 → 64 (0-0.6 s) | Forward ← NewSkillUp<br>Stop ← NewSkillUp |
| W_HUD_SuddenDeathTimer | PulseTimer | 0.75 s | **SecondsToDeath_Text** colour: R 1 (0-0.75 s); G 0.716 → 0.333 (0-0.75 s); B 0.716 → 0.333 (0-0.75 s); A 1 (0-0.75 s) | PingPong ← Construct |
| W_HUD_TemperatureBar | FadeOut | 3 s | **W_HUD_TemperatureBar_C_137** opacity: 1 → 0 (0-3 s) | Forward ← KeepWidgetVisible (after latent Delay)<br>Stop ← Update Temperature Bar |
| W_HUD_TemperatureBar | PopIn | 0.35 s | **W_HUD_TemperatureBar_C_141** opacity: 0 → 1 (0-0.15 s)<br>**CanvasPanel_63** transform: Scale.X 1 → 1.25 → 1 (0-0.35 s); Scale.Y 1 → 1.25 → 1 (0-0.35 s) | Forward ← Update Temperature Bar |
| W_Inventory_HealthPanel | FlashCondition | 5 s | (no tracks) | never played by any listing |
| W_Inventory_HealthPanel | FlashEssentials | 5 s | (no tracks) | never played by any listing |
| W_Keybind | ButtonHoldProgressFill | 1 s | **ProgressBar_182** Percent: 0 → 1 (0-1 s) | Forward ×Divide_DoubleDouble(1, local:K2Node_CustomEvent_InteractionDuration) start local:K2Node_CustomEvent_StartTime restore ← PlayHoldProgressAnimation<br>Stop ← StopHoldProgressAnimation |
| W_Keybind | HoldAnimation | 2.5 s | **HoldImage** transform: Translation.X 6.5 (0-2.5 s); Translation.Y -18 → -21 → -18 (0-2.5 s) | Forward loops ∞ ← Construct, OnInputTypeChanged, OnMappingsChanged …<br>Stop ← Construct, OnInputTypeChanged, OnMappingsChanged … |
| W_PlayerHUD_Main | CutsceneFadeHUD | 1.25 s | **W_PlayerHUD_Main_C_4** opacity: 1 → 0 (0-1.25 s) | Forward ×0.5 ← EndCredits_FadeToBlack (from Abiotic_PlayerController)<br>Reverse ×2 ← InpActEvt_EscapeMenu_K2Node_InputActionEvent_23 (from Abiotic_PlayerController) |
| W_PlayerHUD_Main | DurabilityWarning | 1.25 s | **W_HUD_DurabilityWarning** opacity: 0 → 1 → 0 (0-1.25 s) | Forward start computed ← ShowLowWeaponDurability |
| W_PlayerHUD_Main | FadeFromBlack | 1 s | **FadeInWidget** visibility: SelfHitTestInvisible → Collapsed (0-1 s) [step]<br>**FadeInWidget** opacity: 1 → 0 (0-1 s) | never played by any listing |
| W_PlayerHUD_Main | FadeInDream | 1 s | **SleepMinigameDream** opacity: 0 → 1 (0-1 s) | Forward ← ToggleSleepMinigame<br>Reverse ← ToggleSleepMinigame |
| W_PlayerHUD_Main | FadeInJournalIcon | 1 s | **JournalPrompt** opacity: 0 → 1 (0-1 s)<br>**Journal_Icon** opacity: 0 → 1 (0-1 s) | PingPong loops ∞ ← Journal Update Notify Icon Status<br>Stop ← Journal Update Notify Icon Status |
| W_PlayerHUD_Main | FadeInRadio | 0.25 s | **W_RadioNotification** slot offsets: Left 50 → -300 (0-0.25 s)<br>**W_RadioNotification** visibility: Collapsed → SelfHitTestInvisible (0-0.05 s) [step] | Forward ← ToggleRadioVisuals<br>Reverse ← ToggleRadioVisuals |
| W_PlayerHUD_Main | FlashJumpCDText | 1 s | **JumpCDIcon** opacity: 1 → 0.5 → 1 → 0.5 → 1 (0-1 s)<br>**JumpCDText** opacity: 1 → 0.5 → 1 → 0.5 → 1 (0-1 s) | Forward loops 3 ← Toggle_JumpCooldown<br>Stop ← Toggle_JumpCooldown |
| W_PlayerHUD_Main | OverlayRedDamagePulse | 0.5 s | **DamageFlashWidget** opacity: 0 → 0.45 → 0 (0-0.5 s)<br>**DamageFlashWidget** visibility: SelfHitTestInvisible → Collapsed (0-0.5 s) [step] | Forward start computed restore ← ProcessDamage (from Abiotic_PlayerCharacter) |
| W_PlayerHUD_Main | PulseBedWidget | 1 s | **W_HUD_SleepingPlayers** opacity: 1 → 0.35 → 1 (0-1 s) | Forward loops ∞ restore ← OnSleepingPlayersUpdated_Event<br>Stop ← OnSleepingPlayersUpdated_Event |
| W_PlayerHUD_Main | PulseBrokenText | 1 s | **DebugBrokenText** opacity: 1 → 0.2 → 1 → 0.5 → 1 (0-1 s) | Forward restore ← FlashDurabilityText |
| W_PlayerHUD_Main | PulseStaminaBar | 0.7 s | **StaminaExertionBar** colour: R 0.445 → 1 → 0.445 (0-0.7 s); G 0.947 → 0.105 → 0.947 (0-0.7 s); B 1 → 0.105 → 1 (0-0.7 s); A 1 (0-0.7 s)<br>**StaminaBar** FillColorAndOpacity: R 0.445 → 1 → 0.445 (0-0.7 s); G 0.947 → 0.105 → 0.947 (0-0.7 s); B 1 → 0.105 → 1 (0-0.7 s); A 1 (0-0.7 s)<br>**StaminaBar** transform: Scale.X 1 → 1.2 → 1 (0-0.7 s); Scale.Y 1 → 1.4 → 1 (0-0.7 s) | PingPong start 0.25 restore ← FlashStaminaBar |
| W_PlayerHUD_WarningMessage | FadeOut | 2 s | **MessageText** opacity: 1 → 0 (0-2 s)<br>**Image_0** opacity: 1 → 0 (0-2 s) | Forward ← Construct (after latent Delay) |
| W_PlayerHUD_WarningMessage | PopIn | 0.4 s | **MessageText** opacity: 0 → 1 (0-0.2 s)<br>**MessageText** slot offsets: Left 2 → -2 → 4 → -2 → 0 (0-0.4 s)<br>**Image_0** opacity: 1 (0-0.4 s) | Forward ← Construct |
| W_PlayerSkill_Pip | Expand | 0.3 s | **PerkIcon** transform: Translation.X 0 (0-0.3 s); Translation.Y 2.5 → 0 (0-0.3 s); Scale.X 0.7 (0-0.3 s); Scale.Y 1.5 → 1.25 (0-0.3 s)<br>**CanvasPanel_0** transform: Scale.X 1 (0-0.3 s); Scale.Y 1 → 1.2 (0-0.3 s) | Forward ← HoverButton.OnHovered<br>Reverse ×1.2 restore ← HoverButton.OnUnhovered |
| W_RecipeFilterTab | Start_Glow | 1 s | **NewItem_Icon** opacity: 0 → 1 (0-1 s) | PingPong loops ∞ ← CheckBox.OnCheckStateChanged<br>Stop ← CheckBox.OnCheckStateChanged |
| W_SkillXPGain | FadeInXP | 1 s | **VBox_SkillXP** opacity: 0 → 1 (0-0.5 s) | Reverse start GetAnimationCurrentTime(FadeInXP) ← ShowSkillXPGain (after latent Delay)<br>Forward start GetAnimationCurrentTime(FadeInXP) ← ShowSkillXPGain |

### Blueprints/Widgets/Credits

| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |
|---|---|---|---|---|
| W_Credits_Main | FadeIn | 5 s | **MainBorder** opacity: 0 → 1 (0-5 s) | Forward ← Construct |
| W_Credits_Main | FadeOut | 4 s | **MainBorder** opacity: 1 → 0 (0-4 s)<br>**Scrollbox_Credits** opacity: 1 → 0 (0-2 s) | Forward ← Gameplay_ExitCredits, Tick (after latent Delay) |

### Blueprints/Widgets/HUD

| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |
|---|---|---|---|---|
| W_HUD_ContinenceMinigame | Paused | 0.3 s | **Arrow** colour: R 1 (0-0.3 s); G 1 → 0 → 1 (0-0.3 s); B 1 → 0 → 1 (0-0.3 s); A 1 (0-0.3 s) | Forward ← InpActEvt_ContinenceMinigame_K2Node_InputActionEvent_1 (from Abiotic_PlayerController) |
| W_HUD_ContinenceMinigame | PulseIndicator | 0.25 s | **Arrow** transform: Scale.X 1 → 1.2 → 1 (0-0.25 s); Scale.Y 1 → 1.2 → 1 (0-0.25 s) | Forward ← InpActEvt_ContinenceMinigame_K2Node_InputActionEvent_1 (from Abiotic_PlayerController) |
| W_HUD_ContinenceMinigame | PulsePooBar | 0.35 s | **ContinenceBar** transform: Translation.X 0 → 9 → 0 (0-0.35 s); Translation.Y 0 (0-0.35 s); Scale.X 1 → 1.05 → 1 (0-0.2 s); Scale.Y 1 → 1.1 → 1 (0-0.2 s) | Forward ← InpActEvt_ContinenceMinigame_K2Node_InputActionEvent_1 (from Abiotic_PlayerController) |
| W_HUD_DangerousActPrompt | FadeOut | 0.25 s | **CanvasPanel_148** transform: Scale.X 1 → 1.1 → 0 (0-0.25 s); Scale.Y 1 → 0 (0-0.25 s)<br>**CanvasPanel_148** opacity: 1 → 0 (0-0.25 s) | Forward ← Construct |
| W_HUD_DangerousActPrompt | HintPopIn | 0.25 s | **CanvasPanel_148** transform: Translation.Y 300 → 0 → -20 → 0 (0-0.25 s) | Forward ← Construct |
| W_HUD_GadgetBar | PulseRed | 0.5 s | **W_HUD_GadgetBar_C_145** colour: R 1 (0-0.5 s); G 1 → 0 (0-0.5 s); B 1 → 0 (0-0.5 s); A 1 (0-0.5 s) | Forward loops ∞ restore ← ReceiveTick (from Gear_Jetpack_BP)<br>Forward loops ∞ restore ← ReceiveTick (from Gear_Jumppack)<br>Forward loops ∞ restore ← Local_ViewWatch (from Gear_Watch_ParentBP)<br>Forward loops ∞ restore ← ReceiveTick (from Weapon_Gun_Flamethrower)<br>Forward loops ∞ restore ← ReceiveTick (from Item_Offhand_MageGlove)<br>Forward loops ∞ restore ← ReceiveTick (from ChairPawn_PowerChair)<br>Forward loops ∞ restore ← UpdateBatteryLevel<br>Forward loops ∞ restore ← CheckForGarbageHUD, Construct, OnOwnerInventoryUpdated (from W_HUD_GadgetBar_Companion)<br>PingPong loops ∞ restore ← Timer_Tick_OxygenBar (from W_PlayerHUD_Main)<br>Stop ← ReceiveTick (from Gear_Jetpack_BP)<br>Stop ← ReceiveTick (from Gear_Jumppack)<br>Stop ← Local_ViewWatch (from Gear_Watch_ParentBP)<br>Stop ← ReceiveTick (from Weapon_Gun_Flamethrower)<br>Stop ← ReceiveTick (from Item_Offhand_MageGlove)<br>Stop ← ReceiveTick (from ChairPawn_PowerChair)<br>Stop ← UpdateBatteryLevel<br>Stop ← CheckForGarbageHUD, Construct, OnOwnerInventoryUpdated (from W_HUD_GadgetBar_Companion)<br>Stop ← OnBuffsUpdated (from W_PlayerHUD_Main)<br>Stop ← Timer_Tick_OxygenBar (from W_PlayerHUD_Main) |
| W_HUD_Location | SwipeNFade | 9.05 s | **LocationText** opacity: 0 → 1 → 0 (0-9 s)<br>**LocationText** slot offsets: Right 0.1 → 700 (0-0.8 s) | Forward ← DisplayNewLocation (from W_PlayerHUD_Main) |
| W_HUD_PinnedJournalEntry | PopIn | 0.7 s | **JournalTitle** transform: Translation.X -300 → 50 → 0 (0-0.7 s); Translation.Y 0 (0-0.7 s); Scale.X 2 → 1.2 → 1 (0-0.7 s); Scale.Y 2 → 1.2 → 1 (0-0.7 s) | Forward ← Construct |
| W_HUD_PlayerConditionBar | FadeOut | 5 s | **W_HUD_PlayerConditionBar_C_3** opacity: 1 → 0 (0-5 s) | Forward restore ← ShowConditionBar |
| W_HUD_QuestObjective_Entry | PopIn | 0.7 s | **QuestTitle** transform: Translation.X 750 → 50 → 0 (0-0.7 s); Translation.Y 1200 → 0 (0-0.7 s); Scale.X 2 → 1.2 → 1 (0-0.7 s); Scale.Y 2 → 1.2 → 1 (0-0.7 s)<br>**Image_76** opacity: 0 → 1 (0-0.7 s) | Forward ← Construct |
| W_HUD_SubQuestObjective_Entry | StrikeoutText | 0.35 s | **CompletedLine** transform: Scale.X 0 → 1 (0-0.35 s); Scale.Y 1 (0-0.35 s) | Forward ← CheckCompletion, Construct |
| W_HUD_TutorialHint | FadeOut | 1 s | **SizeBox_0** opacity: 1 → 0 (0-1 s) | Forward ← Construct (after latent Delay) |
| W_HUD_TutorialHint | HintPopIn | 0.5 s | **SizeBox_0** transform: Translation.X 0 (0-0.5 s); Translation.Y 420 → 34 → 62 (0-0.5 s) | Forward ← Construct |
| W_HUD_WeightliftingMinigame | Paused | 0.3 s | **Arrow** colour: R 1 (0-0.3 s); G 1 → 0 → 1 (0-0.3 s); B 1 → 0 → 1 (0-0.3 s); A 1 (0-0.3 s) | Forward ← InpActEvt_ContinenceMinigame_K2Node_InputActionEvent_0 |
| W_HUD_WeightliftingMinigame | PulseIndicator | 0.25 s | **Arrow** transform: Scale.X 1 → 1.2 → 1 (0-0.25 s); Scale.Y 1 → 1.2 → 1 (0-0.25 s) | Forward ← InpActEvt_ContinenceMinigame_K2Node_InputActionEvent_0 |
| W_Waypoint_Generic | Pulse | 2 s | **WaypointProgressBar** transform: Scale.X 1 → 1.2 → 1 → 1.2 → 1 → 1.2 → 1 (0-2 s); Scale.Y 1 → 1.2 → 1 → 1.2 → 1 → 1.2 → 1 (0-2 s)<br>**WaypointIcon** transform: Scale.X 1 → 1.2 → 1 → 1.2 → 1 → 1.2 → 1 (0-2 s); Scale.Y 1 → 1.2 → 1 → 1.2 → 1 → 1.2 → 1 (0-2 s) | Forward loops ∞ ← PlayDBNOPulseAnim (after latent Delay)<br>Forward loops ∞ ← Construct<br>Stop ← PlayDBNOPulseAnim |
| W_Waypoint_Generic | Pulse_DBNO | 1.2 s | **WaypointProgressBar** transform: Scale.X 1 → 3 → 1 → 3 → 1 (0-1.2 s); Scale.Y 1 → 3 → 1 → 3 → 1 (0-1.2 s)<br>**WaypointIcon** transform: Scale.X 1 → 3 → 1 → 3 → 1 (0-1.2 s); Scale.Y 1 → 3 → 1 → 3 → 1 (0-1.2 s) | Forward loops 3 ← PlayDBNOPulseAnim<br>Stop ← PlayDBNOPulseAnim (after latent Delay) |
| W_Waypoint_ParentBP | Expand | 1 s | **WaypoointIcon** transform: Scale.X 0.8 → 1 (0.25-0.75 s); Scale.Y 0.8 → 1 (0.25-0.75 s)<br>**WaypointText** opacity: 0 → 1 (0.25-0.75 s)<br>**CanvasPanel_0** opacity: 0.25 → 1 (0.25-0.75 s) | Reverse ← UpdatePosition<br>Forward ← UpdatePosition |
| W_Waypoint_ParentBP | FadeIn | 2.05 s | **CanvasPanel_0** opacity: 0.18 → 1 (0.5-1.5 s) | never played by any listing |

### Blueprints/Widgets/Inventory

| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |
|---|---|---|---|---|
| W_CraftingRewardPopup | Popup | 0.45 s | **CanvasPanel_58** transform: Scale.X 0 → 1 (0-0.45 s); Scale.Y 0 → 1 (0-0.45 s)<br>**TitleMain_1** transform: Translation.X -500 → 0 (0-0.45 s); Translation.Y 0 (0-0.45 s)<br>**Image_1** transform: Translation.X -300 → 0 (0-0.45 s); Translation.Y 0 | Forward ← ShowCraftReward<br>Reverse ← AnimationStage2 |
| W_HealthEntry | ShowDescription | 0.35 s | **DescText** slot offsets: Top 23.148 → 56 (0-0.35 s)<br>**DescText** opacity: 0 → 1 (0-0.346 s)<br>**Spacer_203** slot offsets: Bottom 77 → 130 (0-0.35 s) | Forward ×1.5 start computed ← Button_0.OnHovered<br>Reverse ×2 start computed ← Button_0.OnUnhovered |
| W_InventoryItemSlot | BounceOutline | 0.5 s | **EdgeGlow** transform: Scale.X 1 → 1.1 → 1 (0-0.5 s); Scale.Y 1 → 1.1 → 1 (0-0.5 s)<br>**EdgeGlow** opacity: 0 → 1 → 0 (0-0.5 s) | PingPong loops ∞ ← Toggle Bounce Outline<br>Stop ← Toggle Bounce Outline |
| W_InventoryItemSlot | PulseUpgradeArrow | 2 s | **Icon_UpgradeAvailable** colour: R 0 → 0.063 → 0 (0-2 s); G 0.105 → 0.162 → 0.105 (0-2 s); B 1 (0-2 s); A 1 (0-2 s)<br>**Icon_UpgradeAvailable** transform: Scale.X 1 → 1.025 → 1 (0-2 s); Scale.Y 1 → 1.025 → 1 (0-2 s) | Forward loops ∞ ← UpdateSlot_UI<br>Stop ← UpdateSlot_UI |
| W_InventoryItemSlot | Recharge | 0.75 s | **RechargeIcon** opacity: 0 → 1 → 0 (0-0.75 s) | Forward restore ← TryPerformRechargeAnim |
| W_InventoryItemSlot | ScaleDown | 5 s | (no tracks) | never played by any listing |
| W_InventoryItemSlot | ScaleUp | 0.5 s | **BG** transform: Scale.X 1 → 1.2 → 1.1 (0-0.5 s); Scale.Y 1 → 1.2 → 1.1 (0-0.5 s) | never played by any listing |
| W_InventoryItemSlot_Tooltip | PulseRadiation | 1 s | **RadiationIcon_1** opacity: 1 → 0.3 → 1 (0-1 s) | PingPong loops ∞ ← RefreshTooltipInformation |
| W_InventoryWeight | FadeOut | 3 s | **MainCanvas** opacity: 1 → 0 (0-3 s) | Forward ×SelectFloat(4, 1, RapidFade) ← BeginFadeUI (after latent Delay), RapidFadeUI (after latent Delay)<br>Stop ← RapidFadeUI, UpdateWeightBar<br>SetCurrentTime ← RapidFadeUI, UpdateWeightBar<br>SetPlaybackSpeed ← RapidFadeUI, UpdateWeightBar |
| W_InventoryWeight | PopNJiggle | 0.25 s | **MainCanvas** transform: Scale.X 1 → 1.1 (0-0.25 s); Scale.Y 1 → 1.1 (0-0.25 s) | never played by any listing |
| W_Inventory_CraftingArea | BounceCraftButton | 0.3 s | **Button_CraftItem** transform: Translation.X 0 (0-0.3 s); Translation.Y 0 → -5 → 0 (0-0.3 s)<br>**ProgressBar_Crafitng** transform: Translation.X 0 (0-0.15 s); Translation.Y 0 → -5 → 0 (0-0.3 s) | Forward restore ← CraftQueueCountUpdate_Event |
| W_Inventory_CraftingArea | PulseBenchUpgradesButton | 1 s | **Button_Upgrades** opacity: 1 → 0.8 → 1 (0-1 s)<br>**TakeAll_Text** colour: R 1 (0-1 s); G 1 (0-1 s); B 1 (0-1 s); A 1 (0-1 s) | PingPong ×0.75 loops ∞ ← Refresh Bench Upgrade State |
| W_Inventory_EquipSlots | WeightDroop_T0 | 1 s | **Armor_Text** transform: Translation.X 0; Translation.Y 0<br>**Armor_BG** transform: Translation.X 0; Translation.Y 0<br>**Weight_HookChain** transform: Translation.X 0; Translation.Y 0 | Forward ← UpdateArmorWeightValue<br>Stop ← UpdateArmorWeightValue |
| W_Inventory_EquipSlots | WeightDroop_T1 | 1 s | **Armor_Text** transform: Translation.X 0; Translation.Y 0 → 24 → 28 (0-1 s)<br>**Armor_BG** transform: Translation.X 0; Translation.Y 0 → 24 → 28 (0-1 s)<br>**Weight_HookChain** transform: Translation.X 0; Translation.Y 0 → 24 → 28 (0-1 s) | Forward ← UpdateArmorWeightValue<br>Stop ← UpdateArmorWeightValue |
| W_Inventory_EquipSlots | WeightDroop_T2 | 1 s | **Armor_BG** transform: Translation.Y 0 → 35 → 38 (0-1 s)<br>**Armor_Text** transform: Translation.Y 0 → 35 → 38 (0-1 s)<br>**Weight_HookChain** transform: Translation.Y 0 → 35 → 38 (0-1 s) | Forward ← UpdateArmorWeightValue<br>Stop ← UpdateArmorWeightValue |
| W_Inventory_EquipSlots | WeightDroop_T3 | 1 s | **Armor_BG** transform: Translation.Y 0 → 40 → 45 (0-1 s)<br>**Weight_HookChain** transform: Translation.Y 0 → 40 → 45 (0-1 s)<br>**Armor_Text** transform: Translation.Y 0 → 40 → 45 (0-1 s) | Forward ← UpdateArmorWeightValue<br>Stop ← UpdateArmorWeightValue |
| W_Inventory_NavBar | Journal_Notify_Bloom | 1 s | **NotifyIcon_Journal** opacity: 0 → 1 (0-1 s) | PingPong loops ∞ ← Refresh All Panels, Tab_Backpack, Tab_Crafting … (from W_PlayerInventory_Main)<br>Stop ← Refresh All Panels, Tab_Backpack, Tab_Crafting … (from W_PlayerInventory_Main) |
| W_Inventory_NavBar | LArrow_Bloom | 0.25 s | **Button_LeftArrow** transform: Scale.X 1 → 1.2 (0-0.25 s); Scale.Y 1 → 1.2 (0-0.25 s) | Forward ×2 ← Button_LeftArrow.OnHovered<br>Reverse ×2 ← Button_LeftArrow.OnClicked, Button_LeftArrow.OnHovered, Button_LeftArrow.OnUnhovered … |
| W_Inventory_NavBar | RArrow_Bloom | 0.25 s | **Button_RightArrow** transform: Scale.X 1 → 1.2 (0-0.25 s); Scale.Y 1 → 1.2 (0-0.25 s) | Reverse ×2 ← Button_RightArrow.OnUnhovered<br>Forward ×2 ← Button_RightArrow.OnHovered |
| W_Inventory_UpgradeBench | Anim_EnhanceItem | 1 s | **EnhanceSpinner** transform: Angle 0 → 90 → 180 (0-1 s); Scale.X 0.01 → 1.25 → 0.5 (0-0.9 s); Scale.Y 0.01 → 1.25 → 0.5 (0-0.9 s)<br>**EnhanceSpinner** opacity: 0 → 1 → 0 (0-0.95 s) | Forward ← Button_UpgradeItem.OnClicked |
| W_PlayerInventory_Main | NewItemBlurOverlayFadeIn | 0.25 s | **NewItemBlockerBlur** BlurStrength: 0 → 18 (0-0.25 s) | Forward ← OnMouseButtonDown<br>Reverse ← OnMouseButtonDown |
| W_Research_Microscope | ChangeSlide | 0.4 s | **ColorSwapper** slot offsets: Left -210 → -256.909 → -119.278 → -210 (0-0.4 s) | switch(local:Right; false=>1 / true=>0 / default=>local:K2Node_Select_Default) ×3 ← Button_LeftLens.OnClicked, Button_RightLens.OnClicked, SetupNewMicroscopeMinigame |
| W_Research_RecipeGuesser | BrainPop | 0.35 s | **Button_Research** transform: Translation.X 0 (0-0.35 s); Translation.Y 0 (0-0.35 s); Scale.X 1 → 1.2 → 1 (0-0.35 s); Scale.Y 1 → 1.2 → 1 (0-0.35 s)<br>**Button_Research** BackgroundColor: R 0.117; G 0.407; B 1; A 1 | Forward ← SetupNewMinigame, SlotHasReset |
| W_Research_RecipeGuesser | BrainWiggle | 0.35 s | **Button_Research** transform: Translation.X 1 → 26 → -29 → 13 → 2 → 15 → -17 → 0 (0-0.35 s); Translation.Y 0 (0-0.35 s); Scale.X 1; Scale.Y 1<br>**Button_Research** BackgroundColor: R 0.117 → 1 → 0.117 (0-0.35 s); G 0.407 → 0 → 0.407 (0-0.35 s); B 1 → 0 → 1 (0-0.35 s); A 1 (0-0.35 s) | Forward restore ← BndEvt__W_Research_RecipeGuesser_Button_Research_K2Node_ComponentBoundEvent_0_OnButtonClickedEvent__DelegateSignature (after latent Delay) |
| W_Research_RecipeGuesser | ThinkAnim | 1 s | **Button_Research** transform: Translation.X 0 (0-1 s); Translation.Y 0 → -239 (0-1 s); Scale.X 1 → 1.1 → 1.075 → 1.2 → 1.6 (0-1 s); Scale.Y 1 → 1.1 → 1.075 → 1.2 → 1.6 (0-1 s)<br>**Button_Research** BackgroundColor: R 0.15 → 0.262 → 0 (0-1 s); G 0.445 → 1 (0-1 s); B 1 → 0.965 → 0.88 (0-1 s); A 1 (0-1 s) | Forward ×1.25 restore ← Button_Research.OnClicked<br>Stop ← BndEvt__W_Research_RecipeGuesser_Button_Research_K2Node_ComponentBoundEvent_0_OnButtonClickedEvent__DelegateSignature (after latent Delay) |

### Blueprints/Widgets/Journal

| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |
|---|---|---|---|---|
| W_Compendium_Entry | AnimateUnreadFlicker | 0.5 s | **Icon_UnreadCompendiumEntries** opacity: 0.25 → 1 (0-0.5 s) | PingPong endless, restore state (helper) ← BP_OnItemSelectionChanged<br>PingPong endless, restore state (helper) ← OnListItemObjectSet |
| W_Compendium_Index_Button | AnimateUnreadFlicker | 0.752 s | **Icon_UnreadCompendiumEntries** opacity: 0.1 → 1 (0-0.752 s) | PingPong endless, restore state (helper) ← UpdateUnreadIconVisual |
| W_Player_Emails_Main | LoadAttachment | 0.583 s | **ImageRevealCanvas** slot offsets: Bottom 0 → 46 → 107 → 181 → 261 → 348 → 405 → 430 (0-0.583 s) [Constant] | Forward ×0.4 ← CloseAttachmentButton.OnClicked, Construct |
| W_Player_JournalSectorTab | Unread_Page_Bloom | 1 s | **Icon_UnreadJournalPage** opacity: 0.1 → 1 (0-1 s) | PingPong loops ∞ restore ← StartHighlightUnreadIconPage<br>Stop ← Check Current Viewed Page |
| W_Player_Journal_Main | AnimateBackArrow | 0.335 s | **BackButton** slot offsets: Left 136 → 47.714 (0-0.335 s); Right 0 → 88.286 (0-0.335 s) | Forward ← BackButton.OnCheckStateChanged, Button_Compendium.OnClicked, EscapeInputActivated … |
| W_Player_Journal_Main | AnimateUnreadFlicker | 0.747 s | **Icon_UnreadCompendiumEntries** opacity: 0.1 → 1 (0-0.747 s) | PingPong endless, restore state (helper) ← RefreshJournal |
| W_Player_Journal_MapCard | HoverExpand | 0.25 s | **CanvasPanel_81** transform: Scale.X 1 → 1.1 (0-0.25 s); Scale.Y 1 → 1.1 (0-0.25 s) | Forward ← CardButton.OnHovered<br>Reverse ← CardButton.OnUnhovered |
| W_SubQuestEntryLine | StrikeoutText | 0.35 s | **CompletedLine** transform: Scale.X 0 → 1 (0-0.35 s); Scale.Y 1 (0-0.35 s) | never played by any listing |

### Blueprints/Widgets/MenuSystem

| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |
|---|---|---|---|---|
| W_BetaNotice | EnterButtonActivate | 0.35 s | **Button_Enter** transform: Scale.X 1 → 1.2 → 1 (0-0.35 s); Scale.Y 1 → 1.2 → 1 (0-0.35 s) | Forward ← CheckBox_Agree.OnCheckStateChanged |
| W_DemoNotice | EnterButtonActivate | 0.35 s | **Button_Enter** transform: Scale.X 1 → 1.2 → 1 (0-0.35 s); Scale.Y 1 → 1.2 → 1 (0-0.35 s) | never played by any listing |
| W_MainMenuButton | HoverPop | 0.15 s | **IconImage** transform: Translation.X 0 → -9 → 0 (0-0.15 s); Translation.Y 0 (0-0.15 s) | Forward ← AbioticButton.OnHovered |
| W_MainMenuButton_Strict | HoverPop | 0.15 s | **IconImage** transform: Translation.X 0 → -9 → 0 (0-0.15 s); Translation.Y 0 (0-0.15 s) | Forward ← AbioticButton.OnHovered |
| W_MainMenu_Initial | BounceEnterArrow | 1 s | **Image_EnterArrow** transform: Translation.X 0 → -13 → 0 (0-1 s); Translation.Y 0 → -16 → 0 (0-1 s) | PingPong loops ∞ ← Construct<br>Stop ← W_MainMenuButton_Play.ButtonPressed |
| W_MainMenu_Initial | DriftGlow | 10 s | **HoverGlow** transform: Translation.X -100 → 75 → -100 (0-10 s); Translation.Y 0 (0-10 s) | Forward ×0.5 loops ∞ ← Construct |
| W_MainMenu_Master | FadeSplash | 0.75 s | **Splash_ABFLogo** opacity: 1 → 0 (0-0.5 s)<br>**SplashImage_ScaleBox** transform: Scale.X 1 → 3.5 (0-0.75 s); Scale.Y 1 → 3.5 (0-0.75 s)<br>**Splash_Loading** visibility: Collapsed<br>**SplashBGCover** opacity: 1 → 0 (0-0.1 s)<br>**Splash_Image** opacity: 1 → 0 (0-0.75 s)<br>**Splash_PressAnything** opacity: 1 → 0 (0-0.25 s) | Forward ← OnOnlineLoginComplete, OnOnlineLoginComplete (after latent Delay)<br>Forward ← ConfirmOfflinePS5_Yes |
| W_MainMenu_Master | PulsePressAnything | 1 s | **Splash_PressAnything** opacity: 1 → 0.25 → 1 (0-1 s) | PingPong ×0.5 loops ∞ ← Construct<br>Stop ← ConfirmOfflinePS5_Yes<br>Stop ← OnKeyDown, On_SplashBGCover_MouseButtonDown_0, SplashKeyDownPS5 … |
| W_MenuPopup_DirectConnect | WiggleErrorText | 0.4 s | **ErrorText** transform: Translation.X 0 → 10 → 1 → 7 → -2 → 0 (0-0.4 s); Translation.Y 0 (0-0.4 s) | Forward ← DisplayErrorText |
| W_MenuPopup_DualTextInputBox | WiggleErrorText | 0.4 s | **ErrorText** transform: Translation.X 0 → 10 → 1 → 7 → -2 → 0 (0-0.4 s); Translation.Y 0 (0-0.4 s) | never played by any listing |
| W_MenuPopup_TextInputBox | WiggleErrorText | 0.4 s | **ErrorText** transform: Translation.X 0 → 10 → 1 → 7 → -2 → 0 (0-0.4 s); Translation.Y 0 (0-0.4 s) | Forward ← EditableTextInput.OnTextChanged |
| W_Menu_ReportPlayer | WiggleErrorText | 0.4 s | **ErrorText** transform: Translation.X 0 → 10 → 1 → 7 → -2 → 0 (0-0.4 s); Translation.Y 0 (0-0.4 s) | Forward ← EditableTextInput.OnTextChanged |
| W_ServerBrowser | PopJoinButton | 0.4 s | **W_MainMenuButton_Join** transform: Translation.X 0 → 67 → 0 (0-0.4 s); Translation.Y 0 (0-0.4 s); Angle 0; Scale.X 1 → 1.25 → 1 (0-0.4 s); Scale.Y 1 → 1.25 → 1 (0-0.4 s); Shear.X 0; Shear.Y 0 | Forward ← ListView_169.BP_OnItemClicked |
| W_WorldSelectMenu | HostPanelPopIn | 0.25 s | **HostPanel** transform: Translation.X -335 → 0 (0-0.25 s); Translation.Y 0 (0-0.25 s)<br>**HostPanel** opacity: 0 → 0.25 → 1 (0-0.25 s) | Forward ← WorldListView.BP_OnItemSelectionChanged |

### Blueprints/Widgets/OperatingSystem

| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |
|---|---|---|---|---|
| W_OperatingSystem_Main | PopupAttachment | 1.5 s | **AttachmentImage** opacity: 0 → 1 (0-0.75 s) [Constant]<br>**ImageLoadCanvas** slot offsets: Bottom 36.667 → 136.667 → 229.667 → 337.667 → 435.667 → 475.667 (0.75-1.5 s) [Constant]<br>**ImagePopupCanvas** transform: Translation.X -83 → -59 → 10 → 0 (0-0.75 s) [Constant]; Translation.Y 189 → 95 → 30 → 0 (0-0.75 s) [Constant]; Scale.X 0.01 → 0.069 → 0.33 → 0.66 → 1 (0-0.75 s) [Constant]; Scale.Y 0.01 → 0.069 → 0.33 → 0.66 → 1 (0-0.75 s) [Constant] | Forward ×0.6 ← Button_ExitImage.OnClicked |

### Blueprints/Widgets/TextChat

| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |
|---|---|---|---|---|
| W_TextChatLine | FadeOut | 5 s | **HBoxMain** opacity: 1 → 0 (0-5 s) | Forward ← Construct (after latent Delay), RestartFadeOut (after latent Delay)<br>Stop ← ParentChatBoxStateChange |
| W_TextChatLine | PopIn | 5 s | (no tracks) | never played by any listing |

### Blueprints/Widgets/Trading

| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |
|---|---|---|---|---|
| W_TraderScreen | FadeTraderImage | 0.5 s | **TraderImage** opacity: 0 → 1 (0-0.5 s) | Forward ← OnLoaded_A879F6B84A42ACCEA6FFB59AEEF5EE61 |

### Blueprints/Widgets/TraitSelect

| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |
|---|---|---|---|---|
| W_Character_Job_Selection | PopStartingPoints | 0.3 s | **CurrentJobTitle_Text** opacity: 0 → 1 (0-0.3 s)<br>**Image_JobIcon** opacity: 0 → 1 (0-0.3 s)<br>**CurrentJobSkillsText** opacity: 0 → 1 (0-0.3 s)<br>**JobBanner** opacity: 0 → 1 (0-0.3 s)<br>**BG1_3** colour: R 0.005 → 0.172 → 0.006 (0-0.3 s); G 0.021 → 0.028 → 0.021 (0-0.3 s); B 0.02 → 0.028 → 0.02 (0-0.3 s); A 1 (0-0.3 s)<br>**StartingPointsCountText** transform: Translation.X 0 → -14 → 0 (0-0.3 s); Translation.Y 0 (0-0.15 s); Scale.X 1 → 1.35 → 1 (0-0.3 s); Scale.Y 1 → 1.35 → 1 (0-0.3 s)<br>**CurrentJobDescText** opacity: 0 → 1 (0-0.3 s) | Forward ← UpdateSelectedJobInfo |

### Blueprints/Widgets/Tutorial

| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |
|---|---|---|---|---|
| W_UIPopup_Generic | Bounce | 1 s | **Image_298** opacity: 0.01 → 0.1 → 0.01 (0-1 s)<br>**AlignmentArrow** transform: Translation.X 5 → -5 → 5 (0-1 s); Translation.Y 0 (0-1 s) | Forward loops ∞ ← Construct |

### GenericRadialMenus/UMG

| Widget | Animation | Length | What it does (keys, from data) | Triggered by (listing) |
|---|---|---|---|---|
| UMG_BasicRadialIcon | Grow | 0.5 s | **Icon** transform: Scale.X 1 → 1.1 → 1 (0-0.5 s); Scale.Y 1 → 1.1 → 1 (0-0.5 s) | Forward ← OnHighlight |
| UMG_BasicRadialIcon | Shake | 0.5 s | **Icon** transform: Translation.X 0 → -8 → 0 → 8 → 0 (0-0.5 s); Translation.Y 0 → -8 → 0 → 8 → 0 (0-0.5 s); Angle 0 → -5 → 5 → 0 (0-0.5 s) | Forward ← OnHighlight |

## 7. Animation done in blueprint code [data]
From `ui_anim/_code_driven.json`. Each entry has the listing, block, offset and rendered arguments. "dt" is the widget Tick's `InDeltaTime`, which is the Slate frame delta.

| Widget | What moves | How (listing) | Speed / constants |
|---|---|---|---|
| W_Credits_Main | credits scroll | Tick: `Scrollbox_Credits.SetScrollOffset(GetScrollOffset() + dt·CurrentScrollSpeed)`; a 3 s `Delay` gates part of Tick | `CurrentScrollSpeed` variable (class default / code) |
| W_HUD_ContinenceMinigame | bar fill | Tick: `CurrentContinencePercent = FInterpTo(Current, Target, dt, 2)` → `ContinenceBar.SetPercent` | interp speed 2 /s. Arrow = `Lerp(Slider_L, Slider_R, SliderAlpha)` in `UpdateSliderAlpha` |
| W_HUD_WeightliftingMinigame | bar fill, arrow | Tick: `LevelBar_Fill.SetPercent(FInterpTo_Constant(Percent, PercentageGoal, dt, 0.2))`; `Arrow.SetRenderTransform(Lerp(Slider_L, Slider_R, SliderAlpha))` | constant rate 0.2 /s |
| W_Inventory_HealthPanel | sun-disc icons rotate | Tick: `SunDiskIcon` angle += dt·(−10); `SunDiskIcon_Rot` angle += dt·25 | −10 °/s and +25 °/s |
| W_CraftingRewardPopup | background spins | Tick: `BG` angle += 1 per Tick | **1° per frame, so the speed depends on the frame rate** |
| W_Inventory_CraftingArea | craft progress | Tick: `ProgressBar_Crafitng.Percent += dt / TimeToCraft` | duration `TimeToCraft` |
| UMG_BasicRadialIcon | highlight colour fade | Tick: `alpha ± dt / Settings.ColorTransitionSpeed`, clamped 0..1; `CurrentColor = LinearColorLerp(Unhighlight, Highlight, alpha)` | linear over `ColorTransitionSpeed` s |
| W_MenuPopup_ModsRequired | list auto-scroll | Tick: `SetScrollOffset(FInterpTo(offset, clamp(Target, 0, end), dt, 15))` | speed 15 |
| W_Player_JournalSectorTab | icon dim | Tick: `IconImage.SetRenderOpacity(1 or 0.75)` | instant |
| W_HUD_DamageIndicator, W_SubtitleEntry_Parent | direction arrows | Tick: angle from player yaw (+180; subtitles snapped to 90°) | follows the camera |
| W_PlayerHUD_Main | waypoints | `Tick_ProcessWaypoints`: canvas-slot `SetPosition(ProjectWorldToScreenClamped)` | follows the world |
| W_MainMenu_CustomizeCharacter | preview character turns | looping 0.02 s timers `RotateLeft/Right/Initial`; `RInterpTo(rot, InitialRotation, 0.02, 10)` | rotates the menu preview actor (main menu only) |
| W_PopupPleaseWait | running pixel scientist | looping 0.3 s timer `AnimateSprite`: `RunningGuy.SetBrushFromTexture(PixelScientist_Run1..4)` by `Frame` 0..3 | 4 frames, 0.3 s each |
| W_Waypoint_Generic / ParentBP | progress / visibility | looping timers `UpdateProgressBar` 0.9 s, `ComputeVisibility` 0.25 s | |
| W_PlayerHUD_Main | HUD state | looping timers: `CheckCrouchingStealthState` 0.225 s, `UpdateNavigationIndicator` 0.5 s, `Timer_Tick_OxygenBar` 0.5 s (drives `W_HUD_GadgetBar.PulseRed` PingPong) | |
| W_MenuPopup_YesNo, W_MenuPopup_LimitedPrivileges, W_TutorialPopup_SidePanel | countdowns | looping 1 s timers | |
| W_BetaWatermark | | looping 8 s timer `SomeTimer` | |
| many (cursors, item context menu, player list, wristwatch, cooking prompt, sudden-death timer …) | throttled refresh | `Delay` 0.1-3 s inside Tick (a Delay node is ignored while already pending, so Tick work runs at most once per delay) | see JSON |

[data] Three `CurveFloat` assets map values to positions: `TempeatureUI_Curve` (TemperatureBar, Wristwatch) and `Curve_BenchPress_XPCurve` (Weightlifting). They take a value, not time, so they are not animations. [unknown] Their key data was not exported; it can be exported with the Mod Editor the same way as the materials.

## 8. Non-UMG animation: materials, flipbooks, throbbers [data + source]

- **Material time** in UI is `GameTime = FApp::GetCurrentTime() − GStartTime`, passed by `FSlateRHIRenderer::DrawWindows` (`SlateRHIRenderer/Private/SlateRHIRenderer.cpp:1930-1932`). Game pause does not stop it. The source for this and the following:
  - `Time` node: `Engine/Private/Materials/MaterialExpressions.cpp` `UMaterialExpressionTime::Compile`, read via `git show 5.4.4-release:...`.
  - Sine: `sin(x·2π/Period)` when `Period > 0` (default Period 1).
  - Panner: `UV + time·Speed`.
  - Divide default `ConstB = 2`.
- **Time-driven UI materials** (graphs in `ui_anim/_materials/**.t3d`, summary in `_summary.json`):

| Material | Used by | Animation (from the graph) |
|---|---|---|
| `M_icon_selected_glow` | recipe book entries, trait rows, world/background select entries, trader items, upgrade entries, research slot | Emissive = Opacity = `icon_selected.a · (1 + (1 − sin(Time/2)))·0.5 + rain_drop_gradient(UV panned by Panner SpeedX −0.5 /s through LinearGradient) · 0.5`. Sine Period 0 means raw radians, so the pulse period is 4π ≈ 12.57 s. Divide B is the default 2. ConstantBiasScale defaults are Bias 1, Scale 0.5. |
| `M_hud_bleeding_animated_light` | W_PlayerHUD_Main | FlipBook 4×4 (Constant 4). Phase = Time·`AnimationSpeed` 0.9, because static switch `AnimateOff` defaults to False and selects input B; the FlipBook applies frac, so 16 frames per 1.11 s. The "Pulse" branch (`sin`, `PulseOpacity`) is not connected to any output. Opacity = flipbook texture alpha. |
| `M_UI_TestTube_Animated` | W_MainMenu_Initial | FlipBook `Rows`/`Columns` 12×12. Phase = frac(Time·`AnimationSpeed` 0.11), so 144 frames per 9.09 s. |
| `M_UI_PixelScientist_Run` | main menu, credits, server browser, mods, direct connect | FlipBook `Rows`/`Columns` 2×2. The phase input is unconnected, so the function's own `Time` applies (frac): 4 frames per second. |
| `M_ItemUpgrade_BG` | W_Inventory_UpgradeBench | Emissive = `T_ItemUpgrade_BG + T_ItemUpgrade_BG_Em · sin(t·2π/3) · 0.075`, where t = Time with `bOverride_Period` Period 5. Sine has Period 3; Multiply ConstB 0.075. |
| `DreamCamera_Mat` | W_PlayerHUD_Main (sleep dream) | Panner + Sine + Time (see export) |
| `M_UI_Preloader` (mod.io) | mod.io dialogs | Rotator on Time (spinner) |
| `M_RadialMenu` / `MF_RadialMenuMasks` | radial menus | Rotator/Fmod on parameters; segment index set by code (`SetScalarParameterValue Index/Segments/Deadzone`), not by time |

  - The FlipBook function: `_Engine/Functions/Engine_MaterialFunctions02/Texturing/FlipBook.t3d`. Its "Animation Phase" input defaults to its preview, `Time`, and a frac is applied.
  - Every other UI material has no time node. Runtime parameter writes from code are almost all `SetTextureParameterValue` (icons).
  - [unknown] Exact frame-index formulas for every graph are in the exports but were not hand-decoded beyond the table.
- **Throbbers:** §4. **Sprite flipbook done in code:** W_PopupPleaseWait (§7).
- **Level sequences:** only world systems use them (`Abiotic_AIDirector`, `FacilityQuaker`, `Abiotic_Survival_GameState`), not UI.
- **Widget components** (UI drawn in the world): player character, computer terminal, wristwatch, alarm clock (`GetUserWidgetObject`). Their widgets' animations are the same UMG animations listed above.

## 9. What a client-side UE4SS Lua mod can change

The mod may only touch client UI objects. Some animations are started by gameplay blueprints (jetpack, jump pack, flamethrower, mage glove, power chair and watch `ReceiveTick` → `W_HUD_GadgetBar.PulseRed`; `Abiotic_PlayerCharacter.ProcessDamage` → `OverlayRedDamagePulse`). Hook those only on the widget side.

| Kind | Can the mod change it? | Basis [source] |
|---|---|---|
| Play / stop / pause / reverse / speed / loops / jump to time of any widget animation | **Yes.** `PlayAnimation`, `PlayAnimationTimeRange`, `PlayAnimationForward`/`Reverse`, `StopAnimation`, `StopAllAnimations`, `PauseAnimation`, `ReverseAnimation`, `SetPlaybackSpeed`, `SetNumLoopsToPlay`, `SetAnimationCurrentTime`, `IsAnimationPlaying`, `GetAnimationCurrentTime`, `BindToAnimationStarted/Finished/Event` are all `UFUNCTION(BlueprintCallable)` on `UUserWidget` (`UMG/Public/Blueprint/UserWidget.h`), callable through reflection. | e.g. hook `W_HealthEntry_C:BndEvt__…OnButtonHoverEvent…` with `RegisterHook`, then call `SetPlaybackSpeed` / `StopAnimation`, or play another animation. |
| Replace an animation by code | **Yes.** `SetRenderOpacity`, `SetRenderTransform*`, `SetRenderScale`, slot `SetOffsets`/`SetPosition`, `SetColorAndOpacity` are UFUNCTIONs. A mod can stop the game's animation (StopAnimation snaps to frame 0) and drive properties itself from a Lua tick. | |
| Edit keyframes / values / tangents / interpolation of a cooked `UWidgetAnimation` | **Engine side: yes, by reflection**, with one caveat. | See the four points below the table. |
| Rebind an animation to another widget | Engine side: yes. `UWidgetAnimation::AnimationBindings` is a `UPROPERTY()` (`WidgetAnimation.h:134-135`) and is resolved by name at play time (`LocateBoundObjects` → `FindRuntimeObject`). | |
| Change length | Engine side: yes. `UMovieScene::PlaybackRange` (UPROPERTY) is read into `Duration` when a player is created (`InitSequencePlayer`). Players are created per play when no active player exists. | |
| Change which frames a section covers (`SectionRange`) | **Not by itself.** Which sections are active in which frame range is precompiled at cook (`UMovieSceneCompiledData` EntityComponentField). It is loaded at `PostLoad` (`MovieSceneSequence.cpp:95-113`) and is only recompiled when the sequence is volatile or its compiled signature is invalid (`FCompiledDataVolatilityManager::Construct`, `MovieSceneCompiledVolatilityManager.cpp:36-57`). Setting `SequenceFlags` to Volatile plus a new `Signature` should trigger `ConditionalRecompile` on the next play. [unknown] Untested; it needs a runtime test in the game. | |
| Completion mode (keep / restore) | Per call: yes (`bRestoreState` argument). Per section: `EvalOptions` is a UPROPERTY, read at entity import. | `MovieSceneSection.cpp:322-332` |
| Slate built-in timings | Only through console variables: `Slate.GlobalScrollAmount`, `Slate.CursorSignificantMoveDetectionThreshold`, `UMG.AsyncAnimationControlFlow`, `Sequencer.*`. `UKismetSystemLibrary::ExecuteConsoleCommand` is a UFUNCTION. Per-widget: ScrollBox `bAnimateWheelScrolling` / `WheelScrollMultiplier`, ListView `bEnableScrollAnimation`, throbber `Period`/`NumberOfPieces` (UPROPERTY / setters). Tooltip delay and fade have no setting (§4). | |
| Material animation (time-driven) | Parameters only. A mod can create or get a dynamic material on the brush and set scalar/vector parameters such as `AnimationSpeed`, `PulseOpacity`, `Rows`/`Columns`. Changing the graph needs a new cooked material, i.e. a pak mod, not Lua. | |
| Code-driven animation (§7) | Override the hooked BP function or event, or overwrite the property after it each frame. The game's constants (e.g. FInterpTo speed 2) are literals in bytecode and not variables, except where §7 names a variable (`CurrentScrollSpeed`, `TimeToCraft`, `ColorTransitionSpeed`). | |

Details for editing keyframes:
- The whole chain is reflected: `UWidgetAnimation.MovieScene` → `UMovieScene.ObjectBindings[].Tracks[]` → track `Sections[]` → `FloatCurve` / `Translation[2]` / `Scale[2]` / … → `FMovieSceneFloatChannel.Times` (`TArray<FFrameNumber>`) and `.Values` (`TArray<FMovieSceneFloatValue>`). Every link is a `UPROPERTY()` (`UMG/Public/Animation/WidgetAnimation.h:130-131`; `MovieScene/Public/MovieScene.h:1254-1267`; `MovieSceneBinding.h:171-172`; `MovieSceneFloatChannel.h:309-335`). The T3D export proves they are reflected.
- Evaluation reads the channel through a pointer at entity import (`ImportEntityImpl`). The float evaluator caches one interpolation per frame range (`MovieSceneTracks/Private/Systems/FloatChannelEvaluatorSystem.cpp:62-64`). So **edit while the animation is not playing**; the next play imports fresh entities.
- Because the animation object is shared by every instance of the widget class (§3.6), an edit affects them all.
- [unknown] Whether UE4SS's Lua can write elements of `TArray<FMovieSceneFloatValue>` (a struct with a nested struct) cannot be determined from the engine source. It needs the UE4SS version in use, or a test.

The mod must never change the world or save files. None of the above does: widget animations, Slate CVars and UI material parameters are client-local.

## 10. Proof that the data suffices: exact CSS (`tools/anim_to_css.py`)
- **One channel = one CSS keyframe set.** Each channel becomes one registered `@property` (`<number>`) plus its own `@keyframes`, so channels keep their own key times and easing. Rules per bound element then compose the real properties.
- **Cubic segments are exact.** A segment is exactly `cubic-bezier(1/3, y1, 2/3, y2)` with y1 = (P1−P0)/(P3−P0) and y2 = (P2−P0)/(P3−P0), because UE's α is linear in time.
  - Segments with equal end values are split by de Casteljau. Section-range cuts are split the same way.
- **The other key types:**
  - Constant keys → `steps(1, jump-end)`; Linear → `linear`.
  - Transform → `translate() rotate() skew() scale()`, which is the same order as `ToSlateRenderTransform`.
  - Colours → `color(srgb-linear …)`.
  - Reverse → `animation-direction: reverse`.
- **Self-check (`--check`):** compares the simulated CSS keyframes with a Python port of the engine evaluator (§3.2). Over all 110 animations that have tracks, the max error is 8.9e-8. Example: `PY -I tools/anim_to_css.py /Game/Blueprints/Widgets/Inventory/W_HealthEntry ShowDescription --speed 1.5 --check` (hover = Forward ×1.5, unhover = Reverse ×2 from the mirrored time, per §6).
- **Limits:**
  - Margin and visibility tracks are emitted as variables; mapping offsets to CSS needs the generator's anchor rule.
  - The "hold after section end" uses the exact boundary value, while the engine holds the last rendered frame (§3.2).
  - Before a late-starting section the CSS uses `var(--<channel>-base)`, which the caller must set to the widget's own value.

## 11. Gaps

| Gap | Missing source |
|---|---|
| Whether the 11 unreferenced animations are played from native code | game C++ (`AbioticFactor` module) bodies; only signatures are in `ui_logic/Mappings.usmap` |
| Runtime values of computed arguments (speeds from `InteractionDuration`, start times) and of `CurrentScrollSpeed`, `TimeToCraft`, `ColorTransitionSpeed`, `Slider_L/R` | class defaults (`.defaults.t3d`) and the gameplay state at runtime |
| Final value of a section that ends before its animation ends (frame-rate dependent) | not a data gap: engine behaviour; needs a frame-time trace in game to observe |
| Section-range edits at runtime and UE4SS struct-array writes | runtime test in the game with UE4SS |
| Key data of the two `CurveFloat` value maps | Mod Editor export of `/Game/Blueprints/Curves/TempeatureUI_Curve`, `Curve_BenchPress_XPCurve` |
| `STableViewBase.cpp:814` scroll-offset expression | trace or test of ListView scrolling |
| Whether game C++ overrides any `Slate.*` / `UMG.*` / `Sequencer.*` CVar at runtime | game C++; the shipped ini files set none |
