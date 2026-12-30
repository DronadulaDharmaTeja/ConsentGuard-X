$ErrorActionPreference = 'Stop'
Push-Location "$PSScriptRoot\.."
try {
    .\.venv\Scripts\python.exe -m pip check
    if ($LASTEXITCODE) { throw 'Python dependency conflict' }
    .\.venv\Scripts\python.exe -m pytest -q backend/tests/test_environment.py
    if ($LASTEXITCODE) { throw 'Python environment tests failed' }
    Set-Location frontend
    npm.cmd run build
    if ($LASTEXITCODE) { throw 'Frontend build failed' }
    node tests/smoke.mjs
    if ($LASTEXITCODE) { throw 'Frontend HTTP test failed' }
} finally {
    Pop-Location
}
