$ErrorActionPreference = 'Stop'
Push-Location "$PSScriptRoot\.."
try {
    if (!(Test-Path .\.venv\Scripts\python.exe)) {
        python -m venv .venv
        if ($LASTEXITCODE) { throw 'Virtual environment creation failed' }
    }
    .\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt -c backend/windows-arm64.lock
    if ($LASTEXITCODE) { throw 'Python installation failed' }
    npm.cmd --prefix frontend ci
    if ($LASTEXITCODE) { throw 'npm installation failed' }
    & "$PSScriptRoot\verify.ps1"
} finally {
    Pop-Location
}
