<#
.SYNOPSIS
    Read-only environment diagnostic script for Android app development on Windows.
#>
[CmdletBinding()]
param(
    [string]$ProjectDir = (Get-Location).Path
)

$ErrorActionPreference = "SilentlyContinue"

function Report-Tool {
    param(
        [string]$Name,
        [string]$CommandName,
        [string[]]$VersionArgs
    )
    $cmd = Get-Command $CommandName
    if ($null -eq $cmd) {
        Write-Output "[MISSING] $Name ($CommandName not found in PATH)"
        return
    }
    Write-Output "[OK] $Name -> $($cmd.Source)"
    if ($VersionArgs -and $VersionArgs.Count -gt 0) {
        $out = & $CommandName @VersionArgs 2>&1 | Select-Object -First 2
        foreach ($line in $out) {
            Write-Output "     $line"
        }
    }
}

Write-Output "=== Android Development Environment Check ==="
Write-Output "[INFO] ProjectDir: $ProjectDir"
Write-Output "[INFO] JAVA_HOME: $env:JAVA_HOME"
Write-Output "[INFO] ANDROID_HOME: $env:ANDROID_HOME"
Write-Output "[INFO] ANDROID_SDK_ROOT: $env:ANDROID_SDK_ROOT"
Write-Output ""

Report-Tool -Name "Java" -CommandName "java" -VersionArgs @("-version")
Report-Tool -Name "ADB" -CommandName "adb" -VersionArgs @("version")
Report-Tool -Name "Emulator" -CommandName "emulator" -VersionArgs @("-version")
Report-Tool -Name "Flutter" -CommandName "flutter" -VersionArgs @("--version")

Write-Output ""
Write-Output "=== Project Detection ==="
$hasGradle = (Test-Path (Join-Path $ProjectDir "gradlew.bat"))
$hasPubspec = (Test-Path (Join-Path $ProjectDir "pubspec.yaml"))
Write-Output "[INFO] gradlew.bat present: $hasGradle"
Write-Output "[INFO] pubspec.yaml present: $hasPubspec"

$adbCmd = Get-Command "adb"
if ($null -ne $adbCmd) {
    Write-Output ""
    Write-Output "=== Connected Devices ==="
    & adb devices -l 2>&1 | ForEach-Object { Write-Output $_ }
}
