# ─────────────────────────────────────────────────────────────────────────────
# MODULE  : scripts/setup/managed_python.ps1
# PURPOSE : Windows twin of managed_python.py. Provides a private Python 3.12 when
#           the computer has none, so "Install Elefante.bat" does not stop at
#           "Python is required". PowerShell ships with Windows; no Python needed.
# ROLE    : Called by Install Elefante.bat. Prints ONE line on stdout: the path of
#           a working Python 3.11-3.13. Everything else goes to stderr.
# SAFETY  : The uv archive must match the SHA-256 pinned below or nothing in it is
#           run. Files go under -PrivateRoot only; nothing is installed system-wide.
# KEEP IN SYNC: the hashes below must equal the Windows entries in managed_python.py
#           (tests/test_managed_python.py fails when they differ).
# ─────────────────────────────────────────────────────────────────────────────
param(
    [Parameter(Mandatory = $true)][string]$PrivateRoot
)
$ErrorActionPreference = 'Stop'

$UvVersion = '0.11.7'
$PythonVersion = '3.12'
$Archives = @{
    'x86_64'  = @{ Name = 'uv-x86_64-pc-windows-msvc.zip';  Sha256 = 'fe0c7815acf4fc45f8a5eff58ed3cf7ae2e15c3cf1dceadbd10c816ec1690cc1' }
    'aarch64' = @{ Name = 'uv-aarch64-pc-windows-msvc.zip'; Sha256 = '1387e1c94e15196351196b79fce4c1e6f4b30f19cdaaf9ff85fbd6b046018aa2' }
}

function Fail([string]$Message) {
    [Console]::Error.WriteLine("[ERROR] $Message")
    exit 1
}

try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $isArm = ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') -or ($env:PROCESSOR_ARCHITEW6432 -eq 'ARM64')
    $entry = $Archives[$(if ($isArm) { 'aarch64' } else { 'x86_64' })]

    New-Item -ItemType Directory -Force -Path $PrivateRoot | Out-Null
    $scratch = Join-Path $PrivateRoot ('tmp-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $scratch | Out-Null
    try {
        $zip = Join-Path $scratch $entry.Name
        Invoke-WebRequest -UseBasicParsing -OutFile $zip `
            -Uri "https://github.com/astral-sh/uv/releases/download/$UvVersion/$($entry.Name)"

        $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash.ToLowerInvariant()
        if ($actual -ne $entry.Sha256) {
            Fail "Checksum mismatch for $($entry.Name); refusing to run it. expected $($entry.Sha256), got $actual"
        }

        $uvDir = Join-Path $scratch 'uv'
        Expand-Archive -LiteralPath $zip -DestinationPath $uvDir -Force
        $uv = Get-ChildItem -Path $uvDir -Recurse -Filter 'uv.exe' | Select-Object -First 1
        if (-not $uv) { Fail 'uv.exe not found in the downloaded archive' }

        $env:UV_PYTHON_INSTALL_DIR = Join-Path $PrivateRoot 'python'
        $env:UV_NO_CONFIG = '1'
        $env:UV_CACHE_DIR = Join-Path $scratch 'cache'

        # uv prints progress on stdout; keep stdout clean so the caller reads only the Python path.
        & $uv.FullName python install $PythonVersion --no-bin | ForEach-Object { [Console]::Error.WriteLine($_) }
        if ($LASTEXITCODE -ne 0) { Fail 'uv could not install Python' }

        $python = (& $uv.FullName python find $PythonVersion --managed-python | Select-Object -Last 1)
        if (-not $python) { Fail 'The private Python could not be located' }
        & $python -c "import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] < (3,14) else 1)"
        if ($LASTEXITCODE -ne 0) { Fail 'The private Python did not start; nothing was changed' }

        Write-Output ([string]$python).Trim()
    }
    finally {
        Remove-Item -Recurse -Force -LiteralPath $scratch -ErrorAction SilentlyContinue
    }
}
catch {
    Fail $_.Exception.Message
}
