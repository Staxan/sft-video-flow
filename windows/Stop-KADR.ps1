$ErrorActionPreference = "Stop"
$Port = 8767
$listeners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if (-not $listeners) {
    Write-Host "КАДР не запущен."
    exit 0
}

$stopped = 0
foreach ($listener in $listeners) {
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)" -ErrorAction SilentlyContinue
    if ($proc -and $proc.CommandLine -match "sft_video_flow\s+serve" -and $proc.CommandLine -match "--port\s+$Port") {
        Stop-Process -Id $listener.OwningProcess -Force
        $stopped++
    }
}

if ($stopped -gt 0) {
    Write-Host "КАДР остановлен."
} else {
    Write-Host "Порт $Port занят другим процессом. Остановка отменена."
    exit 1
}
