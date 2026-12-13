$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$distDir = Join-Path $repoRoot "dist\NotchFlow"
if (-not (Test-Path (Join-Path $distDir "NotchFlow.exe"))) {
    throw "Build not found at $distDir. Run build_app.bat first."
}

# Stop existing instances before overwriting files
Get-Process -Name "NotchFlow" -ErrorAction SilentlyContinue | Stop-Process -Force
Get-Process -Name "pythonw" -ErrorAction SilentlyContinue | Where-Object {
    try { $_.Path -like "*NotchFlow*" } catch { $false }
} | Stop-Process -Force
Start-Sleep -Milliseconds 400

$installDir = Join-Path $env:LOCALAPPDATA "Programs\NotchFlow"
if (Test-Path $installDir) {
    Remove-Item -Recurse -Force $installDir
}
New-Item -ItemType Directory -Force -Path $installDir | Out-Null
Copy-Item -Recurse -Force (Join-Path $distDir "*") $installDir

$exePath = Join-Path $installDir "NotchFlow.exe"
$iconPath = Join-Path $installDir "_internal\assets\notchflow.ico"
if (-not (Test-Path $iconPath)) {
    $iconPath = $exePath
}

$wsh = New-Object -ComObject WScript.Shell

$startMenuLnk = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\NotchFlow.lnk"
$sc1 = $wsh.CreateShortcut($startMenuLnk)
$sc1.TargetPath = $exePath
$sc1.WorkingDirectory = $installDir
$sc1.IconLocation = $iconPath
$sc1.Description = "NotchFlow - Dynamic Island & Mac Notch for Windows"
$sc1.Save()

$desktopLnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "NotchFlow.lnk"
$sc2 = $wsh.CreateShortcut($desktopLnk)
$sc2.TargetPath = $exePath
$sc2.WorkingDirectory = $installDir
$sc2.IconLocation = $iconPath
$sc2.Description = "NotchFlow - Dynamic Island & Mac Notch for Windows"
$sc2.Save()

Write-Host "Installed to: $exePath"
Write-Host "Start Menu shortcut: $startMenuLnk"
Write-Host "Desktop shortcut: $desktopLnk"
