# UI-overhaul-mod

UI overhaul mod for Abiotic Factor (UE 5.4.4): a UE4SS Lua mod (`mod/UIOverhaul`) that shows its own screens, built from scratch, in place of the game's, plus a pak of UI shaders. The Mod Editor is used only to build and cook those shaders.

## Standing rules

- **UI only**: the mod changes UI. Its only gameplay data is the hidden trait that loads it; disabling the mod must leave nothing behind.
- **Never guess**: every value comes from game data, a logic listing or engine source. If a source is missing, ask the user for it.
- **Fix the principle**: correct the rule that produced a wrong result, not the result.
- **Bare-bones answers**: a few lines, no report-style output.

## Writing rules (every file in this repo)

- **Concise**: state a fact once, in the one file it belongs to; link instead of repeating.
- **No fluff**: no intros, recaps, changelogs, status notes or restated requests.
- **Structured**: tables and short lists over prose; one topic per file.
- **Consistent**: reuse existing names, headings and table layouts; follow the nearest existing file.
- **Minimal**: add a file, section or comment only when it is needed now.
