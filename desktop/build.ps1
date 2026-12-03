# Builds the desktop app for Windows: dist\Sourcia\Sourcia.exe and dist\Sourcia-Windows.zip
#
# Signing (optional): with a code signing certificate, Windows no longer warns at the first launch.
#   SOURCIA_SIGN_CERT      path of the certificate (.pfx)
#   SOURCIA_SIGN_PASSWORD  its password
# signtool comes with the Windows SDK. Without a certificate the app is built unsigned.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

Push-Location frontend; npm ci --no-audit --no-fund; npm run build; Pop-Location

# Python environment (requires uv: https://docs.astral.sh/uv/)
uv sync --frozen
uv run --frozen pyinstaller --noconfirm --clean --distpath dist --workpath build desktop\Sourcia.spec

if ($env:SOURCIA_SIGN_CERT) {
    $signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1
    if (-not $signtool) { throw "signtool.exe not found: install the Windows SDK to sign the app." }
    & $signtool.FullName sign /f $env:SOURCIA_SIGN_CERT /p $env:SOURCIA_SIGN_PASSWORD /fd SHA256 `
        /tr http://timestamp.digicert.com /td SHA256 dist\Sourcia\Sourcia.exe
    if ($LASTEXITCODE -ne 0) { throw "Signing failed." }
    Write-Host "Signed: dist\Sourcia\Sourcia.exe"
}

Compress-Archive -Force -Path dist\Sourcia -DestinationPath dist\Sourcia-Windows.zip
Write-Host "Done: dist\Sourcia\Sourcia.exe and dist\Sourcia-Windows.zip (to upload in the company console)"
