[CmdletBinding()]
param(
    [string]$InstallDir
)

$ErrorActionPreference = 'Stop'
if (!$InstallDir) {
    # Try the bundled script's directory, then Inno Setup's uninstall record.
    $uninstall = 'Microsoft\Windows\CurrentVersion\Uninstall\{E6B5D7C1-A2B3-4C5D-8E9F-1234567890FF}_is1'
    $candidates = @($PSScriptRoot)
    foreach ($base in @('HKLM:\SOFTWARE\WOW6432Node', 'HKLM:\SOFTWARE')) {
        $candidates += Get-ItemPropertyValue -LiteralPath "$base\$uninstall" -Name InstallLocation -ErrorAction SilentlyContinue
    }
    $candidates += 'C:\LaosanApps\fuckseats'
    $InstallDir = $candidates | Where-Object {
        $_ -and (Test-Path -LiteralPath (Join-Path $_ 'FuckSeats.exe') -PathType Leaf)
    } | Select-Object -First 1
    if (!$InstallDir) { throw 'Cannot locate FuckSeats.exe. Specify the installation folder with -InstallDir.' }
}
$root = [IO.Path]::GetFullPath($InstallDir)
$exe = Join-Path $root 'FuckSeats.exe'
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) {
    throw "FuckSeats.exe not found in: $root"
}

# Only stop this installation, never an unrelated application or another copy.
Get-Process -Name FuckSeats -ErrorAction SilentlyContinue | ForEach-Object {
    if ($_.Path -and [string]::Equals($_.Path, $exe, [StringComparison]::OrdinalIgnoreCase)) {
        Stop-Process -Id $_.Id
        if (!$_.WaitForExit(10000)) { throw 'Please exit FuckSeats and run this script again.' }
    }
}

$count = 0
$backupRoot = Join-Path $root ('repair-backups\' + [guid]::NewGuid().ToString('N'))
$files = @()
foreach ($layout in @('_internal\django', 'django')) {
    $tags = Join-Path $root "$layout\contrib\admin\templatetags"
    $source = Join-Path $tags 'admin_filters.py'
    # This retired module is the specific source of the EMPTY_VALUE_STRING error.
    # Leave unknown files and all databases/plugins untouched.
    if (!(Test-Path -LiteralPath $source -PathType Leaf)) { continue }
    if ((Get-Content -LiteralPath $source -Raw) -notmatch 'from\s+django\.contrib\.admin\.options\s+import\s+EMPTY_VALUE_STRING') {
        continue
    }
    $files += $source
    $legacyBytecode = Join-Path $tags 'admin_filters.pyc'
    if (Test-Path -LiteralPath $legacyBytecode -PathType Leaf) { $files += $legacyBytecode }
    $cache = Join-Path $tags '__pycache__'
    if (Test-Path -LiteralPath $cache -PathType Container) {
        $files += @(Get-ChildItem -LiteralPath $cache -Filter 'admin_filters.*.pyc' -File | ForEach-Object { $_.FullName })
    }
}

# New installers ship adjacent .pyc files. Retired .py files take precedence
# during imports; back them up only when the replacement bytecode is present.
foreach ($layout in @('_internal\seats', 'seats', '_internal\config', 'config')) {
    $package = Join-Path $root $layout
    if (!(Test-Path -LiteralPath $package -PathType Container)) { continue }
    foreach ($source in @(Get-ChildItem -LiteralPath $package -Filter '*.py' -File -Recurse)) {
        if (!(Test-Path -LiteralPath ($source.FullName + 'c') -PathType Leaf)) { continue }
        $files += $source.FullName
        $cache = Join-Path $source.DirectoryName '__pycache__'
        if (Test-Path -LiteralPath $cache -PathType Container) {
            $files += @(Get-ChildItem -LiteralPath $cache -Filter ($source.BaseName + '.*.pyc') -File | ForEach-Object { $_.FullName })
        }
    }
}
foreach ($file in @($files | Sort-Object -Unique)) {
    $relative = $file.Substring($root.TrimEnd('\').Length).TrimStart('\')
    $backup = Join-Path $backupRoot $relative
    New-Item -ItemType Directory -Path (Split-Path $backup -Parent) -Force | Out-Null
    Move-Item -LiteralPath $file -Destination $backup
    $count++
}
if ($count -gt 0) {
    Write-Host "Repaired $count stale runtime files. Backup: $backupRoot"
    Write-Host 'You can now start FuckSeats. Your databases and plugins were not modified.'
} else {
    Write-Host 'No matching stale runtime files found. If the error persists, reinstall the latest installer.'
}
