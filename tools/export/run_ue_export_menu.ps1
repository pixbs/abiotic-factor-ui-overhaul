# Runs ue_export_menu.py inside the official Abiotic Factor Mod Editor (headless, read-only): data tables / class defaults
# for the menu-system screens -> ui_logic/_data/ (only new files; existing ones are kept).
#   powershell -File tools\export\run_ue_export_menu.ps1
# The editor builds its command line without quoting, so the script it runs is copied to %TEMP% (no spaces in that path).
param([string]$Tables = "", [string]$Classes = "")

$here    = $PSScriptRoot
$project = Split-Path -Parent (Split-Path -Parent $here)
$editor  = "D:\Epic Games Launcher\AbioticFactorModEditkx2ug\AbioticFactor\Binaries\Win64\AbioticFactorEditorCooked-Win64-Test.exe"
$tmp     = Join-Path $env:TEMP "abf_menu_export"
New-Item -ItemType Directory -Force $tmp | Out-Null
Copy-Item (Join-Path $here "ue_export_menu.py") (Join-Path $tmp "ue_export_menu.py") -Force
$env:ABF_MENU_OUT     = Join-Path $project "ui_logic\_data"
$env:ABF_MENU_TABLES  = $Tables     # "Name=/Game/path;Name2=/Game/path2" additional data tables
$env:ABF_MENU_CLASSES = $Classes    # "Name=/Game/path.Class_C;..." additional blueprint classes
$p = Start-Process -FilePath $editor -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $tmp "editor_log.txt") -ArgumentList `
    "-run=pythonscript", "-script=$(Join-Path $tmp 'ue_export_menu.py')", "-unattended", "-nullrhi", "-nosplash", "-nosound", "-stdout"
$p.WaitForExit()
Get-Content (Join-Path $env:ABF_MENU_OUT "_result_menu.json")
