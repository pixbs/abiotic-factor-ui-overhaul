# Runs ue_export_invmodes.py inside the official Abiotic Factor Mod Editor (headless, read-only) and writes the data
# tables / class defaults the Skills tab needs into ui_logic/_data/ (same way tools/dump_widgets.ps1 exports the widgets).
#   powershell -File tools\export\run_ue_export_invmodes.ps1
#
# NOTE: the editor builds its command line without quoting, so the script it runs must be on a path WITHOUT spaces:
# the script is copied to %TEMP% first.
param([string]$Tables = "", [string]$Classes = "")

$here    = $PSScriptRoot
$project = Split-Path -Parent (Split-Path -Parent $here)
$editor  = "D:\Epic Games Launcher\AbioticFactorModEditkx2ug\AbioticFactor\Binaries\Win64\AbioticFactorEditorCooked-Win64-Test.exe"
$tmp     = Join-Path $env:TEMP "abf_invmodes_export"
New-Item -ItemType Directory -Force $tmp | Out-Null
Copy-Item (Join-Path $here "ue_export_invmodes.py") (Join-Path $tmp "ue_export_invmodes.py") -Force
$env:ABF_SKILLS_OUT     = Join-Path $project "ui_logic\_data"
$env:ABF_INVMODES_TABLES  = $Tables     # "Name=/Game/path;Name2=/Game/path2" additional data tables
$env:ABF_INVMODES_CLASSES = $Classes    # "Name=/Game/path.Class_C;..." additional blueprint classes (class default objects)
$p = Start-Process -FilePath $editor -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $tmp "editor_log.txt") -ArgumentList `
    "-run=pythonscript", "-script=$(Join-Path $tmp 'ue_export_invmodes.py')", "-unattended", "-nullrhi", "-nosplash", "-nosound", "-stdout"
$p.WaitForExit()
Get-Content (Join-Path $env:ABF_SKILLS_OUT "_result_invmodes.json")
