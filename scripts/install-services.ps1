$ErrorActionPreference = 'Stop'
Push-Location "$PSScriptRoot\.."
try {
    New-Item -ItemType Directory -Force .local | Out-Null
    if (!(Test-Path '.local/node_modules/@embedded-postgres/windows-x64/native/bin/postgres.exe')) {
        Copy-Item scripts/postgres/package*.json .local/
        npm.cmd ci --prefix .local --ignore-scripts --cpu=x64
        if ($LASTEXITCODE) { throw 'PostgreSQL installation failed' }
    }
    if (!(Test-Path '.local/redis/Redis-8.12.2-Windows-x64-msys2/redis-server.exe')) {
        Invoke-WebRequest -UseBasicParsing 'https://github.com/redis-windows/redis-windows/releases/download/8.12.2/Redis-8.12.2-Windows-x64-msys2.zip' -OutFile .local/redis.zip
        if ((Get-FileHash .local/redis.zip).Hash -ne '885bbe7c561448d65b7330a74b173a215a9003ef6299eaf765d6e0f9f775c16a') {
            throw 'Redis checksum mismatch'
        }
        Expand-Archive .local/redis.zip .local/redis
    }
} finally {
    Pop-Location
}
