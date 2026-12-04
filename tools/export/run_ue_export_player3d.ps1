# Runs ue_export_player3d.py inside the official Abiotic Factor Mod Editor (hidden, read-only): player parts with the
# animation, their textures and materials, the pane camera and light -> extracted/Player3D/ (see the script's docstring).
#   powershell -File tools\export\run_ue_export_player3d.ps1 [-Anim /Game/...] [-Time 0]
# The editor builds its command line without quoting, so the script it runs is copied to %TEMP% (no spaces in that path).
param([string]$Anim = "", [double]$Time = 0)

$here    = $PSScriptRoot
$project = Split-Path -Parent (Split-Path -Parent $here)
$editor  = "D:\Epic Games Launcher\AbioticFactorModEditkx2ug\AbioticFactor\Binaries\Win64\AbioticFactorEditorCooked-Win64-Test.exe"
$tmp     = Join-Path $env:TEMP "abf_player3d_export"
$out     = Join-Path $project "extracted\Player3D"
New-Item -ItemType Directory -Force $tmp, $out | Out-Null
Copy-Item (Join-Path $here "ue_export_player3d.py") (Join-Path $tmp "ue_export_player3d.py") -Force
$env:ABF_P3D_OUT  = $out
$env:ABF_P3D_ANIM = $Anim   # empty = the script's default (setting "" removes the variable)
$env:ABF_P3D_TIME = $Time
$p = Start-Process -FilePath $editor -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $tmp "editor_log.txt") -ArgumentList `
    "-run=pythonscript", "-script=$(Join-Path $tmp 'ue_export_player3d.py')", "-unattended", "-AllowCommandletRendering", "-nosplash", "-nosound", "-stdout"
$p.WaitForExit()
$r = Get-Content (Join-Path $out "scene.json") -Raw | ConvertFrom-Json
$r.log; if ($r.error) { $r.error; exit 1 }
