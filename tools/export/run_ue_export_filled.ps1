# Agent `filled`: exports extra data tables / class defaults through the Mod Editor into a PRIVATE folder (so other agents' _result.json
# in ui_logic\_data is not overwritten); new files are then copied (never replacing) into ui_logic\_data by copy_new.py.
#   powershell -File tools\export\run_ue_export_filled.ps1 -Tables "Name=/Game/path;..." -Classes "Name=/Game/path.Class_C;..."
param([string]$Tables = "", [string]$Classes = "")
$here    = $PSScriptRoot
$project = Split-Path -Parent (Split-Path -Parent $here)
$editor  = "D:\Epic Games Launcher\AbioticFactorModEditkx2ug\AbioticFactor\Binaries\Win64\AbioticFactorEditorCooked-Win64-Test.exe"
$tmp     = Join-Path $env:TEMP "abf_filled_export"
New-Item -ItemType Directory -Force $tmp | Out-Null
Copy-Item (Join-Path $here "ue_export_filled.py") (Join-Path $tmp "ue_export_filled.py") -Force
$env:ABF_SKILLS_OUT     = Join-Path $tmp "out"
$env:ABF_SKILLS_TABLES  = $Tables
$env:ABF_SKILLS_CLASSES = $Classes
$p = Start-Process -FilePath $editor -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $tmp "editor_log.txt") -ArgumentList `
    "-run=pythonscript", "-script=$(Join-Path $tmp 'ue_export_filled.py')", "-unattended", "-nullrhi", "-nosplash", "-nosound", "-stdout"
$p.WaitForExit()
Get-Content (Join-Path $env:ABF_SKILLS_OUT "_result.json")
