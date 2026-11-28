# Windows one-time setup. Usage (PowerShell):  .\setup.ps1 -Voice -Name YourName
param([switch]$Voice, [string]$Name = "")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu -r requirements.txt
.\.venv\Scripts\python.exe -m pip install "huggingface_hub>=0.23"
$a = @()
if ($Voice) { $a += "--voice" }
if ($Name) { $a += @("--name", $Name) }
.\.venv\Scripts\python.exe setup_local.py @a
Write-Host "Next time: cd $PSScriptRoot; .\.venv\Scripts\activate; python -m companion --config config.toml"
