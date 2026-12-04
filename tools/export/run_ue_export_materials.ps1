# Runs ue_export_materials.py inside the official Abiotic Factor Mod Editor (headless, read-only) and writes the T3D export
# of every UI material (list: ui_anim\_materials\_list.txt, made by collect_materials.py) into ui_anim\_materials\.
#   powershell -File tools\export\run_ue_export_materials.ps1
# The editor builds its command line without quoting, so the script it runs is copied to %TEMP% (no spaces in that path).
$here    = $PSScriptRoot
$project = Split-Path -Parent (Split-Path -Parent $here)
$editor  = "D:\Epic Games Launcher\AbioticFactorModEditkx2ug\AbioticFactor\Binaries\Win64\AbioticFactorEditorCooked-Win64-Test.exe"
$tmp     = Join-Path $env:TEMP "abf_anim_mat_export"
New-Item -ItemType Directory -Force $tmp | Out-Null
Copy-Item (Join-Path $here "ue_export_materials.py") (Join-Path $tmp "ue_export_materials.py") -Force
$env:ABF_MAT_OUT  = Join-Path $project "ui_anim\_materials"
$env:ABF_MAT_LIST = Join-Path $project "ui_anim\_materials\_list.txt"
$p = Start-Process -FilePath $editor -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $tmp "editor_log.txt") -ArgumentList `
    "-run=pythonscript", "-script=$(Join-Path $tmp 'ue_export_materials.py')", "-unattended", "-nullrhi", "-nosplash", "-nosound", "-stdout"
$p.WaitForExit()
Get-Content (Join-Path $env:ABF_MAT_OUT "_result.json")
