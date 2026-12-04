---
name: ui-layout-rules
description: How Unreal UMG/Slate 5.4.4 lays out and paints widgets, each rule verified in engine source, with its CSS equivalent. Use when reproducing, measuring or changing widget layout, brushes, fonts or colours.
---
# UI layout rules

The game files say what to draw; the engine decides how. Sources are under `engine_src/Engine/Source/Runtime/` (see `ui-sources`).

## Panels

| Unreal | Behaviour / CSS | Source |
|---|---|---|
| CanvasPanel | children absolute; `isolation: isolate` keeps Z order inside | |
| Canvas slot, point anchor | `left/top = anchor% + offset - alignment*size`; size = Right/Bottom | `SConstraintCanvas.cpp` `ArrangeLayeredChildren` |
| Canvas slot, stretched anchor | offsets are margins | same |
| Canvas slot `auto_size` | content size; `translate(-alignment%)` | same |
| Canvas desired size | max over non-collapsed children of size, plus `abs(offset)` only when the anchor is 0 or 1 on that axis; hidden children count | same, `ComputeDesiredSize` |
| Horizontal / Vertical / ScrollBox | flex; `Fill` = `flex: <v> 1 0`, `Automatic` = `flex: 0 0 auto`; padding added to both | `LayoutUtils.h` `ArrangeChildrenInStack` |
| Any box slot | padding is outside the child: cell with padding, child aligned inside; negative padding = negative margin | |
| Alignment | Fill = allotted - padding; Left/Right clamp to the cell; Center offset = `(allotted - size) / 2 + pre - post`; aligned child = min(desired, allotted) | `LayoutUtils.h` `AlignChild` |
| Overlay, Border, Button, SizeBox, WidgetSwitcher | one-cell grid, tracks `minmax(0,1fr)`, children stacked, cell `position: relative` | |
| Overlay desired size | max of (child + slot padding) | `SOverlay.cpp` `ComputeDesiredSize` |
| Border padding | same value as its slot's padding: apply once | `Border.cpp:103`, `BorderSlot.cpp:54` |
| Border `DesiredSizeScale` | (child + padding) x scale | `SBorder::ComputeDesiredSize` |
| UniformGridPanel | cell = allotted / columns; desired = columns x (largest child + padding); columns = max Column + 1; empty grid has no desired size | `SUniformGridPanel.cpp` |
| ScaleBox | `ScaleToFit` = min(areaW/childW, areaH/childH); `ScaleToFitY` height only; scales only when its size is dictated | `SScaleBox.cpp:171-196` |
| WidgetSwitcher | shows only the active child (default index 0) | |
| Visibility | `Collapsed` takes no space; `Hidden` keeps it | |
| Desired size | fixed size when the child is aligned; minimum only when the parent grows with content; ignored when the parent's size is dictated | |

## Widgets

| Unreal | Behaviour / CSS | Source |
|---|---|---|
| Font `Size` | `px = Size * 96 / 72` | `FontCacheFreeType.cpp` `ComputeFontPixelSize` |
| Line height | FreeType `face->height`, rounded to a pixel | `GetScaledHeight`; `SlateFontRenderer.cpp` `GetMaxHeight` |
| Text wrap | width = min(`WrapTextAt`, allotted); `WrapTextAt` alone wraps | `SlateTextBlockLayout.cpp:392-403` |
| Image | desired size = brush `ImageSize` | `SImage.cpp` |
| Button | content padding = style Normal/Pressed padding + slot padding; states switch instantly | `SButton.cpp` `GetCombinedPadding` |
| Button without content | takes its Normal brush size, also when hidden | `SButton.cpp:544` |
| CheckBox, type `CheckBox` | background picture over state picture, then padded content, in a row | `SCheckBox.cpp` `BuildCheckBox` |
| CheckBox, type `ToggleButton` | state picture as border x `BorderBackgroundColor`; desired = content + style `Padding` | same |
| ProgressBar | desired = `MarqueeImage.ImageSize`; fill drawn over the whole bar, clipped to the fraction; direction `BarFillType` | `SProgressBar.cpp` |
| ComboBoxString | padding = `ContentPadding` + `NormalPadding`; arrow = `DownArrowImage` | `SComboButton`, `SButton` |
| EditableTextBox | `BackgroundImage*` x `BackgroundColor`; hint text at alpha 0.35 | `SEditableTextBox.cpp`; `SlateEditableTextLayout.cpp` `OnPaint` |
| Disabled widget | alpha x 0.45; subtree not hit-tested | `SlateElementPixelShader.usf`; `HittestGrid.cpp:214-224` |
| Tooltip (game viewport) | cursor + (12, 12), no fade, 0.05 s motionless gate | `STooltipPresenter.cpp:31-57`; `SlateUser.cpp:1197` |

## Brushes and colour

| Unreal | Behaviour / CSS | Source |
|---|---|---|
| Colour | tint converted linear -> sRGB; tint x texture multiplied in linear space (CSS multiply in sRGB is close, not identical) | `ElementBatcher.h` `PackVertexColor`; `SlateElementPixelShader.usf` |
| `Image` | stretched | |
| `Box` / `Border` | 9-slice; margin on screen = **texture pixels x Margin**, not `ImageSize`; `Border` leaves the centre empty | `ElementBatcher.cpp` `AddBoxElements` |
| `Box`, margins overlap (L+R >= 1 or T+B >= 1) | engine still draws all 9 pieces; CSS `border-image` drops edges and centre: emit 3x3 pieces | `ElementBatcher.cpp:824-898` |
| `RoundedBox` | radii TL, TR, BR, BL; outline inside; texture is multiplied, not ignored | `SlateShaderCommon.ush` `GetRoundedBoxElementColorInternal` |
| Outline + `bUseBrushTransparency` | outline keeps its colour; only alpha = tint alpha | `DrawElementTypes.cpp` |
| White engine texture (`WhiteSquareTexture`, `T_EV_BlankWhite_01`) or no resource | plain colour quad; `ResourceObject` wins over `ResourceName` | `SlateRHIResourceManager.cpp:649-690` |
| Material brush | not reproducible in CSS; graph exportable (see `ui-sources`) | |

## Mistakes

| Symptom | Cause |
|---|---|
| Hotbar / tabs collapsed to one slot | parent's `min-width: 0` undid a desired-size minimum |
| Buttons 3 px tall | ScaleBox scaled without a dictated size |
| Oversized icon over the header | aligned child not clamped to its cell |
| Drop area solid colour | 9-slice mask shorthand ignored; slice rounded to 0 (use longhand, >= 1 px) |
| Pictures lost in health bar | "RoundedBox ignores its texture" generalised from the white-square case without reading the shader |
| Rows 82 px apart, real 80 | Border padding and its slot padding both applied |
| Frames showed corners only | overlapping Box margins through `border-image` |
| Gap under a grid | empty UniformGridPanel given a size |
| Frames missing | negative Z order fell behind the page background |
| Outlines invisible | t3d boolean `"False"` is a truthy string |
| Text over an image vanished | stacked cell without `position: relative` |

## Unverified

Border brush edge tiling; ProgressBar `BorderPadding`; `ScaleToFill`; canvas size around an auto-sized child of unknown size; text metrics differ from Unreal by a pixel or two.
