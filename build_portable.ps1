$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Push-Location $ProjectDir
try {
    python -m PyInstaller --noconfirm --clean --distpath build/backend --workpath build/pyinstaller trend-radar-backend.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }

    Push-Location (Join-Path $ProjectDir "desktop")
    try {
        npm.cmd run portable
        if ($LASTEXITCODE -ne 0) { throw "Electron portable build failed" }
    }
    finally { Pop-Location }
}
finally { Pop-Location }
