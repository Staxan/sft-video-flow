$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Port = 8767
$Url = "http://localhost:$Port"
$DataHome = Join-Path $env:LOCALAPPDATA "KADR"
$LogDir = Join-Path $DataHome "logs"

if (-not (Test-Path $Python)) {
    Write-Host "Окружение не найдено. Запускаю подготовку..."
    & (Join-Path $PSScriptRoot "Setup-KADR.bat")
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $Python)) {
        throw "Не удалось подготовить Python-окружение."
    }
}

New-Item -ItemType Directory -Force -Path $DataHome | Out-Null
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if (-not $listener) {
    $env:SFT_VIDEO_FLOW_HOME = $DataHome
    $stdout = Join-Path $LogDir "server.out.log"
    $stderr = Join-Path $LogDir "server.err.log"

    Write-Host "Запускаю КАДР на $Url"
    Start-Process `
        -FilePath $Python `
        -ArgumentList @("-m", "sft_video_flow", "serve", "--host", "127.0.0.1", "--port", "$Port") `
        -WorkingDirectory $Root `
        -WindowStyle Hidden `
        -RedirectStandardOutput $stdout `
        -RedirectStandardError $stderr | Out-Null
}

$ready = $false
for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri "$Url/api/health" -TimeoutSec 2
        if ($response.StatusCode -eq 200) {
            $ready = $true
            break
        }
    } catch {
        # Сервер ещё запускается.
    }
}

if (-not $ready) {
    $hint = Join-Path $LogDir "server.err.log"
    throw "КАДР не ответил за 20 секунд. Проверьте лог: $hint"
}

Write-Host "КАДР готов: $Url"
Start-Process $Url
