# Runs ue_export_settings.py inside the official Abiotic Factor Mod Editor (headless, read-only).
#   powershell -File tools\export\run_ue_export_settings.ps1 -Tables "Name=/Game/path;..." -Classes "Name=/Game/path.Class_C;..."
# Output goes to ui_logic\_data\ (new files only; the script never touches files it does not name).
# NOTE: the editor builds its command line without quoting, so the script must be on a path WITHOUT spaces:
# it is copied to %TEMP% first (own sub-folder, so it cannot collide with the other agents' exports).
param([string]$Tables = "", [string]$Classes = "", [string]$Structs = "")

$here    = $PSScriptRoot
$project = Split-Path -Parent (Split-Path -Parent $here)
$editor  = "D:\Epic Games Launcher\AbioticFactorModEditkx2ug\AbioticFactor\Binaries\Win64\AbioticFactorEditorCooked-Win64-Test.exe"
$tmp     = Join-Path $env:TEMP "abf_settings_export"
New-Item -ItemType Directory -Force $tmp | Out-Null
Copy-Item (Join-Path $here "ue_export_settings.py") (Join-Path $tmp "ue_export_settings.py") -Force
$env:ABF_SET_OUT     = Join-Path $project "ui_logic\_data"
$env:ABF_SET_TABLES  = $Tables
$env:ABF_SET_CLASSES = $Classes
$env:ABF_SET_STRUCTS  = $Structs
$p = Start-Process -FilePath $editor -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $tmp "editor_log.txt") -ArgumentList `
    "-run=pythonscript", "-script=$(Join-Path $tmp 'ue_export_settings.py')", "-unattended", "-nullrhi", "-nosplash", "-nosound", "-stdout"
$p.WaitForExit()
Get-Content (Join-Path $env:ABF_SET_OUT "_result_settings.json")
