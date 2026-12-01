# Builds the desktop app for Windows: dist\Sourcia\Sourcia.exe
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

Push-Location frontend; npm ci --no-audit --no-fund; npm run build; Pop-Location

# Python environment (requires uv: https://docs.astral.sh/uv/)
uv sync --frozen
uv run --frozen pyinstaller --noconfirm --clean --distpath dist --workpath build desktop\Sourcia.spec
Write-Host "Done: dist\Sourcia\Sourcia.exe"
