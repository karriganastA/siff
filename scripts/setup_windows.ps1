# Windows environment setup for SIFF ticket grabbing (run in elevated PowerShell).
# Installs: platform-tools(adb), Node.js, Appium, uiautomator2 driver.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1

Write-Host "==== [1/5] Check winget ====" -ForegroundColor Cyan
$hasWinget = $null -ne (Get-Command winget -ErrorAction SilentlyContinue)
if (-not $hasWinget) { Write-Warning "winget not found. Install some tools manually (see notes at end)." }

Write-Host "==== [2/5] Android platform-tools (adb) ====" -ForegroundColor Cyan
if ($null -eq (Get-Command adb -ErrorAction SilentlyContinue)) {
  if ($hasWinget) { winget install --id Google.PlatformTools -e --accept-source-agreements --accept-package-agreements }
  else { Write-Warning "Download platform-tools: https://developer.android.com/tools/releases/platform-tools and add to PATH" }
} else { Write-Host ("adb found: " + (adb version | Select-Object -First 1)) }

Write-Host "==== [3/5] Node.js ====" -ForegroundColor Cyan
if ($null -eq (Get-Command node -ErrorAction SilentlyContinue)) {
  if ($hasWinget) { winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements }
  else { Write-Warning "Install Node.js LTS from https://nodejs.org" }
} else { Write-Host ("node found: " + (node --version)) }

Write-Host "==== [4/5] Appium + UiAutomator2 driver ====" -ForegroundColor Cyan
if ($null -eq (Get-Command appium -ErrorAction SilentlyContinue)) {
  npm install -g appium
} else { Write-Host ("appium found: " + (appium --version)) }
appium driver install uiautomator2 2>$null
appium driver list --installed

Write-Host "==== [5/5] Python deps ====" -ForegroundColor Cyan
if ($null -ne (Get-Command python -ErrorAction SilentlyContinue)) {
  python -m pip install -r requirements.txt
} else { Write-Warning "Python not found. Install Python 3.10+ then: pip install -r requirements.txt" }

Write-Host ""
Write-Host "Done. Next:" -ForegroundColor Green
Write-Host "  1) Start your Android emulator (MuMu/LDPlayer/Nox) and login Taopiaopiao."
Write-Host "  2) Run: powershell -File scripts\connect_emulator.ps1   (connect adb)"
Write-Host "  3) Start server in a new window:  appium   (or: appium --address 0.0.0.0 for WSL2 access)"
Write-Host "  4) cp config.example.yaml config.yaml  &&  edit it"
Write-Host "  5) python src\inspect_ui.py --config config.yaml   (calibrate selectors)"
Write-Host "  6) python src\grab.py --config config.yaml --dry-run   (rehearse)"
