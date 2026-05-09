param(
    [string]$Python = "C:/ProgramData/anaconda3/envs/obj/python.exe"
)

$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$pythonRoot = Join-Path $repoRoot "python"
$binaryRoot = Join-Path $repoRoot "src-tauri/binaries"
$targetTriple = "x86_64-pc-windows-msvc"
$binaryName = "codex-provider-backend-$targetTriple"

New-Item -ItemType Directory -Force -Path $binaryRoot | Out-Null

& $Python -m pip install -r (Join-Path $pythonRoot "requirements-dev.txt")
if ($LASTEXITCODE -ne 0) {
    throw "Failed to install Python packaging dependencies."
}

Push-Location $pythonRoot
try {
    $dllArgs = @()
    $dllNames = @("sqlite3.dll", "libcrypto-3-x64.dll", "liblzma.dll", "LIBBZ2.dll")
    foreach ($dllName in $dllNames) {
        $dllPath = Join-Path (Split-Path $Python -Parent) "Library/bin/$dllName"
        if (Test-Path $dllPath) {
            $dllArgs += @("--add-binary", "$dllPath;.")
        }
    }

    & $Python -m PyInstaller `
        --noconfirm `
        --clean `
        --onefile `
        --name $binaryName `
        -p $pythonRoot `
        @dllArgs `
        (Join-Path $pythonRoot "backend_entry.py")
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed."
    }

    Copy-Item -Force `
        -Path (Join-Path $pythonRoot "dist/$binaryName.exe") `
        -Destination (Join-Path $binaryRoot "$binaryName.exe")
}
finally {
    Pop-Location
}

Write-Host "Python sidecar built: $(Join-Path $binaryRoot "$binaryName.exe")"
