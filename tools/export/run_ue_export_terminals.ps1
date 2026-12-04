# terminals agent: runs ue_export_terminals.py inside the Mod Editor (headless, read-only) and writes extra data tables / class
# defaults into ui_logic/_data/ (own temp dir and own result file, so parallel agents do not overwrite each other's log).
#   powershell -File tools\export\run_ue_export_terminals.ps1 -Tables "Name=/Game/path;..." -Classes "Name=/Game/path.Class_C;..."
param([string]$Tables = "", [string]$Classes = "", [string]$Objects = "", [string]$Structs = "")

$here    = $PSScriptRoot
$project = Split-Path -Parent (Split-Path -Parent $here)
$editor  = "D:\Epic Games Launcher\AbioticFactorModEditkx2ug\AbioticFactor\Binaries\Win64\AbioticFactorEditorCooked-Win64-Test.exe"
$tmp     = Join-Path $env:TEMP "abf_terminals_export"
New-Item -ItemType Directory -Force $tmp | Out-Null
Copy-Item (Join-Path $here "ue_export_terminals.py") (Join-Path $tmp "ue_export_terminals.py") -Force
$env:ABF_SKILLS_OUT     = Join-Path $project "ui_logic\_data"
$env:ABF_SKILLS_TABLES  = $Tables
$env:ABF_SKILLS_CLASSES = $Classes
$env:ABF_TERMINALS_OBJECTS = $Objects
$env:ABF_TERMINALS_STRUCTS = $Structs
$p = Start-Process -FilePath $editor -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $tmp "editor_log.txt") -ArgumentList `
    "-run=pythonscript", "-script=$(Join-Path $tmp 'ue_export_terminals.py')", "-unattended", "-nullrhi", "-nosplash", "-nosound", "-stdout"
$p.WaitForExit()
Get-Content (Join-Path $env:ABF_SKILLS_OUT "_result_terminals.json")
