$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Port = 8767
$BindAddress = "0.0.0.0"
$LocalUrl = "http://127.0.0.1:$Port"
$DataHome = Join-Path $env:LOCALAPPDATA "KADR"
$LogDir = Join-Path $DataHome "logs"
$LanIp = (
    Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object {
        $_.IPAddress -notlike "127.*" -and
        $_.IPAddress -notlike "169.254.*" -and
        $_.IPAddress -notlike "172.25.*" -and
        $_.IPAddress -notlike "172.19.*" -and
        $_.InterfaceAlias -notmatch "WSL|Loopback|neko"
    } |
    Select-Object -First 1
).IPAddress
if ($LanIp) {
    $OpenUrl = "http://${LanIp}:$Port"
} else {
    $OpenUrl = $LocalUrl
}

function Ensure-LoopbackProxyBypass {
    $key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings"
    $current = (Get-ItemProperty -Path $key -Name ProxyOverride -ErrorAction SilentlyContinue).ProxyOverride
    $items = @()
    if ($current) { $items += $current -split ";" }
    if ($items -notcontains "127.0.0.1") {
        $items += @("127.0.0.1", "localhost", "::1", "<local>")
        $new = (($items | Where-Object { $_ -and $_.Trim() } | ForEach-Object { $_.Trim() } | Select-Object -Unique) -join ";")
        Set-ItemProperty -Path $key -Name ProxyOverride -Value $new
        try {
            Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinInetRefresh {
  [DllImport("wininet.dll", SetLastError=true)]
  public static extern bool InternetSetOption(IntPtr hInternet, int dwOption, IntPtr lpBuffer, int dwBufferLength);
}
"@
            [WinInetRefresh]::InternetSetOption([IntPtr]::Zero, 39, [IntPtr]::Zero, 0) | Out-Null
            [WinInetRefresh]::InternetSetOption([IntPtr]::Zero, 37, [IntPtr]::Zero, 0) | Out-Null
        } catch {
            # Новый процесс браузера всё равно прочитает обновлённый список.
        }
    }
}

function Ensure-FirewallRule {
    $rule = Get-NetFirewallRule -DisplayName "KADR 8767" -ErrorAction SilentlyContinue
    if (-not $rule) {
        try {
            New-NetFirewallRule -DisplayName "KADR 8767" -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Private | Out-Null
        } catch {
            # Без правила Windows может разрешить только localhost.
        }
    }
}

Ensure-LoopbackProxyBypass
Ensure-FirewallRule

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

    Write-Host "Запускаю КАДР на $OpenUrl"
    Start-Process `
        -FilePath $Python `
        -ArgumentList @("-m", "sft_video_flow", "serve", "--host", "$BindAddress", "--port", "$Port") `
        -WorkingDirectory $Root `
        -WindowStyle Hidden `
        -RedirectStandardOutput $stdout `
        -RedirectStandardError $stderr | Out-Null
}

$ready = $false
for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri "$LocalUrl/api/health" -TimeoutSec 2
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

Write-Host "КАДР готов: $OpenUrl"
if ($LanIp -and $OpenUrl -ne $LocalUrl) {
    Write-Host "Локально: $LocalUrl"
}
Start-Process $OpenUrl
