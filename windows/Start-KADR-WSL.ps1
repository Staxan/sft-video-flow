$ErrorActionPreference = "Stop"

$Distro = "Ubuntu-24.04"
$Port = 8766
$LoopbackUrl = "http://127.0.0.1:$Port/"
$HealthUrl = "http://127.0.0.1:$Port/api/health"

function Get-WslIp {
    try {
        $raw = & wsl.exe -d $Distro -- hostname -I 2>$null
        if (-not $raw) { return $null }
        foreach ($token in ($raw -split "\s+")) {
            if ($token -match "^(\d{1,3}\.){3}\d{1,3}$" -and $token -notlike "127.*") {
                return $token
            }
        }
    } catch {
        return $null
    }
    return $null
}

function Ensure-ProxyBypass {
    $key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings"
    $current = (Get-ItemProperty -Path $key -Name ProxyOverride -ErrorAction SilentlyContinue).ProxyOverride
    $items = @()
    if ($current) { $items += $current -split ";" }
    $needed = @("127.0.0.1", "localhost", "::1", "<local>")
    $changed = $false
    foreach ($entry in $needed) {
        if ($items -notcontains $entry) {
            $items += $entry
            $changed = $true
        }
    }
    if ($changed) {
        $new = (($items | Where-Object { $_ -and $_.Trim() } | ForEach-Object { $_.Trim() } | Select-Object -Unique) -join ";")
        Set-ItemProperty -Path $key -Name ProxyOverride -Value $new
        try {
            Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinInetRefreshKadr {
  [DllImport("wininet.dll", SetLastError=true)]
  public static extern bool InternetSetOption(IntPtr hInternet, int dwOption, IntPtr lpBuffer, int dwBufferLength);
}
"@
            [WinInetRefreshKadr]::InternetSetOption([IntPtr]::Zero, 39, [IntPtr]::Zero, 0) | Out-Null
            [WinInetRefreshKadr]::InternetSetOption([IntPtr]::Zero, 37, [IntPtr]::Zero, 0) | Out-Null
        } catch {
            # A fresh browser process reads the updated list anyway.
        }
    }
}

function Test-Url($url) {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 3
        return ($response.StatusCode -eq 200)
    } catch {
        return $false
    }
}

if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    Write-Host "WSL не найден."
    exit 1
}

& wsl.exe -d $Distro -- bash -lc "systemctl --user start kadr.service" 2>$null | Out-Null

$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    if (Test-Url $HealthUrl) { $ready = $true; break }
    Start-Sleep -Seconds 1
}

if (-not $ready) {
    Write-Host "КАДР не ответил на порту $Port."
    Write-Host "Проверь WSL-сервис: wsl.exe -d $Distro -- systemctl --user status kadr.service"
    exit 1
}

Ensure-ProxyBypass

$target = $null
if (Test-Url $LoopbackUrl) {
    $target = $LoopbackUrl
} else {
    $wslIp = Get-WslIp
    if ($wslIp) {
        $ipUrl = "http://${wslIp}:$Port/"
        if (Test-Url $ipUrl) {
            $target = $ipUrl
            $key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings"
            $current = (Get-ItemProperty -Path $key -Name ProxyOverride -ErrorAction SilentlyContinue).ProxyOverride
            $items = @()
            if ($current) { $items += $current -split ";" }
            if ($items -notcontains $wslIp) {
                $items += $wslIp
                $new = (($items | Where-Object { $_ -and $_.Trim() } | ForEach-Object { $_.Trim() } | Select-Object -Unique) -join ";")
                Set-ItemProperty -Path $key -Name ProxyOverride -Value $new
            }
        }
    }
}

if (-not $target) {
    Write-Host "Сервер отвечает, но интерфейс недоступен из Windows."
    Write-Host "Проверь WSL: wsl.exe -d $Distro -- systemctl --user status kadr.service"
    exit 1
}

Write-Host "КАДР готов: $target"
Start-Process $target
exit 0
