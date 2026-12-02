param([Parameter(ValueFromRemainingArguments=$true)][string[]]$InstallerArgs)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if ($InstallerArgs -contains '--plan') {
    Write-Output 'Plan: download verified uv, install user-level Python 3.12, then install openpilot and Bun.'
    exit 0
}
if (($InstallerArgs -contains '--help') -or ($InstallerArgs -contains '-h')) {
    Write-Output 'Usage: install.cmd [--profile PROFILE] [--plan] [--yes] [--no-command] [--wheelhouse PATH]'
    exit 0
}
if ($InstallerArgs | Where-Object { $_ -eq '--wheelhouse' -or $_ -like '--wheelhouse=*' }) {
    throw 'Offline installation requires Python 3.12.'
}
$arch = $env:PROCESSOR_ARCHITECTURE
if ($env:PROCESSOR_ARCHITEW6432) { $arch = $env:PROCESSOR_ARCHITEW6432 }
switch ($arch) {
    'AMD64' { $asset = 'uv-x86_64-pc-windows-msvc'; $hash = '12c4aa5774d2924cbc8b9b7a6b351951f9dfc5d7f11995742ed558434114bd1d' }
    'ARM64' { $asset = 'uv-aarch64-pc-windows-msvc'; $hash = '7c824762c7e6b38f30b3284876b58aa891373e67b759f9b70e0dfc2b4d2e2765' }
    default { throw "No verified Python bootstrap for $arch." }
}
$tmp = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    Write-Output 'Installing Python 3.12 with a verified uv release...'
    $archive = Join-Path $tmp 'uv.zip'
    Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/astral-sh/uv/releases/download/0.13.12/$asset.zip" -OutFile $archive
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $hash) { throw 'uv checksum mismatch.' }
    Expand-Archive -LiteralPath $archive -DestinationPath $tmp
    $uv = @(Get-ChildItem -LiteralPath $tmp -Filter 'uv.exe' -Recurse -File)
    if ($uv.Count -ne 1) { throw 'Unexpected uv archive contents.' }
    $env:UV_PYTHON_INSTALL_BIN = 'false'
    $env:UV_PYTHON_NO_REGISTRY = '1'
    & $uv[0].FullName --no-config python install 3.12
    if ($LASTEXITCODE -ne 0) { throw 'Python installation failed.' }
    $python = (& $uv[0].FullName --no-config python find --managed-python --system 3.12)
    if ($LASTEXITCODE -ne 0 -or -not $python) { throw 'Python installation not found.' }
    & $python -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))'
    if ($LASTEXITCODE -ne 0) { throw 'Python version verification failed.' }
    $cache = Join-Path $root '.openpilot-python-path'
    if (Test-Path -LiteralPath $cache) {
        $item = Get-Item -LiteralPath $cache -Force
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Unexpected Python path cache.' }
    }
    [IO.File]::WriteAllText($cache, $python + [Environment]::NewLine, (New-Object System.Text.UTF8Encoding($false)))
} finally {
    Remove-Item -LiteralPath $tmp -Recurse -Force
}
& $python (Join-Path $root 'scripts\source_launcher.py') install @InstallerArgs
exit $LASTEXITCODE
