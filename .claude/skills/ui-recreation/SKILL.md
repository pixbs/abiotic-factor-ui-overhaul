---
name: ui-recreation
description: Generating an exact HTML re-creation of an Abiotic Factor screen from game data, checking it against real screenshots, and publishing it to the design canvas. Use when building, comparing, regression-testing or publishing a screen board.
---
# UI re-creation

Screens are generated from game data, not drawn. A wrong render means a wrong or missing rule: find the property or code that causes it (`ui-sources`, `ui-layout-rules`, `ui-runtime-state`). Paths are relative to the repo root. `PY` = `C:\Users\hey\AppData\Local\Programs\Python\Python313\python.exe -I`.

## Generate

`PY tools/build_design.py <widget asset> <out>.dc.html [assets.json] [options]`

| Option | Effect |
|---|---|
| `--local DIR` | copies pictures to `DIR/a/`, writes `DIR/index.html`; no upload needed |
| `--switch NAME=N` | active child of a WidgetSwitcher (`WS_Primary`: 0 backpack, 1 health, 2 crafting, 3 journal, 4 skills) |
| `--panes NAME` | all panels in one board, switched by the nav tabs |
| `--mode EInventoryMode[:variant]` | inventory mode |
| `--state FILE` | sample save state (`tools/sample_state.json`) |
| `--size WxH`, `--place L,T,W,H` | board size (in-world screens), placement |

| Part | Location |
|---|---|
| Engine-wide rules | `tools/build_design.py` |
| Per-screen rules | `tools/rules/<family>.py`, keyed by (widget, element); some pick a state by env var (`MENU_STATE`, `MISC_STATE`, `CHARACTER_STATE`, `TERMINALS_STATE`) |
| Assumptions and undrawable parts of a build | `<out>.dc.html.needed.json` |
| Asset table (local path -> uploaded id) | `tools/design_assets.json`; filled by `tools/record_uploads.py` |

## Check

| Step | How |
|---|---|
| Preview | server `ui-preview` (port 8765, serves `preview/`); `http://localhost:8765/<dir>/index.html?v=<new number>` |
| Compare with the game | `preview/cmp.html?tab=<tab>&mode=real\|gen\|mix\|diff&x=&y=` at viewport 800x450, 1:1 |
| Measure | scan pixels (`realPixels()`), compare `[data-w]` rectangles; not by eye |
| Regression after a core change | `PY tools/regress_boards.py [group] [--board NAME] [--record]` (154 boards); reference = `tools/regress_ref/build_design.py`; output in `preview/_regress/` |

Real screenshots exist only for the five inventory tabs (`preview/real_{bp,health,crafting,journal,skills}.webp`). `real20.webp` is ~1% larger and shifted: measure against `real17.webp`.

## Interaction (CSS only)

| Behaviour | How |
|---|---|
| Check boxes, exclusive tabs | `<label>` + hidden checkbox / radio; `:checked`, `:hover`, `:active` pick the state picture |
| Hover animations | animation end values on `:hover`; exact curves from `tools/anim_to_css.py` (not wired into the generator) |
| Tooltips | the game's `W_GenericTooltip`, CSS anchor positioning (Chrome 125+) |

## Publish (design canvas artifact `1c096489-1958-40b3-bcf3-8e04bb80fe60`)

1. Build with an asset table; upload `pending` files with `upload_asset` (10 per call; `.ufont` named `.ttf`; exact file-name case).
2. `PY tools/record_uploads.py <out>.dc.html.needed.json [--table T]`; rebuild until `0 still to upload`.
3. Publish `project/<Board>.dc.html`; add the board to `project/canvas.json` (`boards` + `order`) from the live version.
4. With several writers: board files in batches of ~12, then `edit_version` on `canvas.json`. A board the user edited is not overwritten: publish beside it.

## Parallel agents

What worked: one rule file, asset table, canvas row and private generator copy per agent; core changes merged afterwards, then the regression run.

## Mistakes

| Symptom | Cause |
|---|---|
| Fix not visible | browser cache: change `?v=` |
| "Lines in headers", "title too big" | judged from a magnified or downscaled view |
| False seams | `transform: scale` magnifier |
| Merge diff is the whole file | CRLF written; the generator is LF |
| Script regex broken | shell heredoc mangled backslashes: write script files instead |
| Drafts stale after a merge | boards built with private generator copies |
| Elements unselectable on the canvas | layout-only boxes need `pointer-events: none` |

## Not drawn

Material brushes (item icons, 3D character), ListView / RichTextBlock / Slider content, item tooltips, mod.io widgets, save-game state. Panels look lighter in game: they sit on the blurred world.
