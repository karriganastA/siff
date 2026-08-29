# Detect and connect to common Android emulator adb ports on Windows.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\connect_emulator.ps1

if ($null -eq (Get-Command adb -ErrorAction SilentlyContinue)) {
  Write-Error "adb not found. Run scripts\setup_windows.ps1 first."
  exit 1
}

# MuMu(new)16384 /(old)7555, LDPlayer 5555/5554, Nox 62001, MEmu 21503, BlueStacks 5555
$ports = @(16384, 7555, 5555, 5554, 62001, 21503, 62025)
Write-Host "Trying common emulator ports on 127.0.0.1 ..." -ForegroundColor Cyan
foreach ($p in $ports) {
  $r = adb connect "127.0.0.1:$p" 2>$null
  if ($r -match "connected") { Write-Host ("  connected -> 127.0.0.1:" + $p) -ForegroundColor Green }
}

Write-Host ""
Write-Host "Connected devices:" -ForegroundColor Cyan
adb devices -l

Write-Host ""
Write-Host "Tip: copy the udid (e.g. 127.0.0.1:16384 or emulator-5554) into config.yaml -> appium.udid" -ForegroundColor Yellow
