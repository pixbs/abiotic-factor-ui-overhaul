# Runs ue_render_item.py inside the official Abiotic Factor Mod Editor (hidden, read-only): renders an item's crafting preview
# at -Scale x the game's render target -> extracted/Renders/item_<Row>_x<Scale>.png (transparent) and _trim.png (cropped).
#   powershell -File tools\export\run_ue_render_item.ps1 [-Row shiv] [-Scale 4] [-Yaw 0]
# The editor builds its command line without quoting, so the script it runs is copied to %TEMP% (no spaces in that path).
param([string]$Row = "shiv", [int]$Scale = 4, [double]$Yaw = 0)

$here    = $PSScriptRoot
$project = Split-Path -Parent (Split-Path -Parent $here)
$editor  = "D:\Epic Games Launcher\AbioticFactorModEditkx2ug\AbioticFactor\Binaries\Win64\AbioticFactorEditorCooked-Win64-Test.exe"
$tmp     = Join-Path $env:TEMP "abf_item_render"
$out     = Join-Path $project "extracted\Renders"
New-Item -ItemType Directory -Force $tmp, $out | Out-Null
Copy-Item (Join-Path $here "ue_render_item.py") (Join-Path $tmp "ue_render_item.py") -Force
$env:ABF_ITEM_OUT   = $tmp
$env:ABF_ITEM_ROW   = $Row
$env:ABF_ITEM_SCALE = $Scale
$env:ABF_ITEM_YAW   = $Yaw
$p = Start-Process -FilePath $editor -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $tmp "editor_log.txt") -ArgumentList `
    "-run=pythonscript", "-script=$(Join-Path $tmp 'ue_render_item.py')", "-unattended", "-AllowCommandletRendering", "-nosplash", "-nosound", "-stdout"
$p.WaitForExit()
Get-Content (Join-Path $tmp "_result_item.json")
# the capture writes inverted alpha (M_3D_ItemDisplay_RT reads it with OneMinus)
$raw = Join-Path $tmp "item_${Row}_x${Scale}_raw.png"
$png = Join-Path $out "item_${Row}_x$Scale.png"
magick $raw -channel A -negate +channel $png
magick $png -trim +repage (Join-Path $out "item_${Row}_x${Scale}_trim.png")
