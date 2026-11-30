# Construit le logiciel de bureau pour Windows : dist\DocPME\DocPME.exe
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

Push-Location frontend; npm ci --no-audit --no-fund; npm run build; Pop-Location

if (-not (Test-Path desktop\.venv)) { py -3.12 -m venv desktop\.venv }
desktop\.venv\Scripts\python -m pip install -q -r desktop\requirements.txt pillow
desktop\.venv\Scripts\python -m PyInstaller --noconfirm --clean --distpath dist --workpath build desktop\DocPME.spec
Write-Host "OK : dist\DocPME\DocPME.exe"
