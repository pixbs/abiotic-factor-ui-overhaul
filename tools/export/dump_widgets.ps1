# Re-creates the UI reference data from the official Abiotic Factor Mod Editor:
#   ui_source/    Unreal's own complete text export of every widget blueprint (the source of truth)
#   ui_layouts/   the same layouts as JSON (easier to read by scripts) + UI_MAP.md
#   extracted/    PNG of every texture the UI refers to
# Read-only on the game and the editor. Run again after a game / Mod Editor update.
#
#   powershell -File tools\export\dump_widgets.ps1                 # everything
#   powershell -File tools\export\dump_widgets.ps1 "W_Inventory"   # only assets whose path matches the regex
param([string]$Filter = "")

$tools   = Split-Path -Parent $PSScriptRoot
$project = Split-Path -Parent $tools
$editor  = "D:\Epic Games Launcher\AbioticFactorModEditkx2ug\AbioticFactor\Binaries\Win64\AbioticFactorEditorCooked-Win64-Test.exe"
$python  = "C:\Users\hey\AppData\Local\Programs\Python\Python313\python.exe"

$env:ABF_DUMP_OUT    = Join-Path $project "ui_layouts"
$env:ABF_EXPORT_OUT  = Join-Path $project "ui_source"
$env:ABF_DUMP_FILTER = $Filter

# The editor runs headless (no window), executes a script with its built-in Python, and exits.
foreach ($script in "ue_export_widgets.py", "ue_dump_widgets.py") {
    & $editor -run=pythonscript "-script=$(Join-Path $PSScriptRoot $script)" -unattended -nullrhi -nosplash -nosound -stdout | Out-Null
}
foreach ($dir in $env:ABF_DUMP_OUT, $env:ABF_EXPORT_OUT) {
    if (Test-Path (Join-Path $dir "_error.txt")) { Get-Content (Join-Path $dir "_error.txt"); exit 1 }
}
if ($Filter -eq "") {
    & $python -I (Join-Path $tools "build_ui_map.py")
    & $python -I (Join-Path $tools "build_ui_refs.py")
}
