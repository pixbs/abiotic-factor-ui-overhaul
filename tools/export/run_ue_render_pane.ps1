# Runs ue_render_pane.py inside the official Abiotic Factor Mod Editor (hidden, read-only): renders the inventory character pane
# at -Scale x the game's render target -> extracted/Renders/player_pane_x<Scale>.png (transparent) and _trim.png (cropped).
#   powershell -File tools\export\run_ue_render_pane.ps1 [-Scale 4] [-Anim /Game/...] [-Time 0] [-Source SCS_BASE_COLOR -Out <png>] [-ShowOff AmbientOcclusion]
# -Source: another capture source, written to -Out as captured (to check one layer of the shading). -ShowOff: show flags turned off.
# The editor builds its command line without quoting, so the script it runs is copied to %TEMP% (no spaces in that path).
param([int]$Scale = 4, [string]$Anim = "", [double]$Time = 0, [string]$Source = "", [string]$Out = "", [string]$ShowOff = "")

$here    = $PSScriptRoot
$project = Split-Path -Parent (Split-Path -Parent $here)
$editor  = "D:\Epic Games Launcher\AbioticFactorModEditkx2ug\AbioticFactor\Binaries\Win64\AbioticFactorEditorCooked-Win64-Test.exe"
$tmp     = Join-Path $env:TEMP "abf_pane_render"
$renders = Join-Path $project "extracted\Renders"
New-Item -ItemType Directory -Force $tmp, $renders | Out-Null
Copy-Item (Join-Path $here "ue_render_pane.py") (Join-Path $tmp "ue_render_pane.py") -Force
$env:ABF_PANE_OUT   = $tmp
$env:ABF_PANE_SCALE = $Scale
$env:ABF_PANE_ANIM  = $Anim   # empty = the script's default (setting "" removes the variable)
$env:ABF_PANE_TIME  = $Time
$env:ABF_PANE_SOURCE = $Source
$env:ABF_PANE_SHOW_OFF = $ShowOff
$p = Start-Process -FilePath $editor -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $tmp "editor_log.txt") -ArgumentList `
    "-run=pythonscript", "-script=$(Join-Path $tmp 'ue_render_pane.py')", "-unattended", "-AllowCommandletRendering", "-nosplash", "-nosound", "-stdout"
$p.WaitForExit()
Get-Content (Join-Path $tmp "_result_pane.json")
if ($Source) { Copy-Item (Join-Path $tmp "player_pane_x${Scale}_raw.png") $Out; exit }
# the capture writes inverted alpha (InventoryCharacterPane_Mat reads it with OneMinus)
$raw = Join-Path $tmp "player_pane_x${Scale}_raw.png"
$png = Join-Path $renders "player_pane_x$Scale.png"
magick $raw -channel A -negate +channel $png
magick $png -trim +repage (Join-Path $renders "player_pane_x${Scale}_trim.png")
