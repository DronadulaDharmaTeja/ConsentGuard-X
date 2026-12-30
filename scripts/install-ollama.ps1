# Pinned Windows ARM64 distribution. No system-wide installer.
$ErrorActionPreference = 'Stop'
Push-Location "$PSScriptRoot\.."
try {
    New-Item -ItemType Directory -Force .local | Out-Null
    $archive = '.local\ollama-arm64.zip'
    $sha = 'fe1fd4d173883f2f4cc2dee2b33df05412afdc7ca4635690a3048aaa67687984'
    if (!(Test-Path $archive) -or (Get-FileHash $archive).Hash -ne $sha) {
        curl.exe -fsSL --retry 3 -o $archive https://github.com/ollama/ollama/releases/download/v0.40.26/ollama-windows-arm64.zip
        if ($LASTEXITCODE) { throw 'Ollama download failed' }
    }
    if ((Get-FileHash $archive).Hash -ne $sha) { throw 'Ollama checksum mismatch' }
    Expand-Archive $archive .local/ollama -Force
} finally {
    Pop-Location
}
