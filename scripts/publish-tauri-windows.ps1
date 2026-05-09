param(
    [string]$Python = "C:/ProgramData/anaconda3/envs/obj/python.exe"
)

$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$artifactRoot = Join-Path $repoRoot "artifacts/tauri-windows"
$releaseRoot = Join-Path $repoRoot "src-tauri/target/release"

Push-Location $repoRoot
try {
    npm install
    if ($LASTEXITCODE -ne 0) {
        throw "npm install failed."
    }

    npm run tauri:ui:build
    if ($LASTEXITCODE -ne 0) {
        throw "React build failed."
    }

    & (Join-Path $PSScriptRoot "build-python-sidecar.ps1") -Python $Python

    npm run tauri:build -- --bundles nsis
    if ($LASTEXITCODE -ne 0) {
        throw "Tauri NSIS build failed."
    }

    New-Item -ItemType Directory -Force -Path $artifactRoot | Out-Null
    $portableExe = Join-Path $releaseRoot "codex-provider-sync.exe"
    if (Test-Path $portableExe) {
        Copy-Item -Force $portableExe (Join-Path $artifactRoot "CodexProviderSync-portable.exe")
    }

    $nsisDir = Join-Path $releaseRoot "bundle/nsis"
    if (Test-Path $nsisDir) {
        Copy-Item -Force (Join-Path $nsisDir "*.exe") $artifactRoot
    }
}
finally {
    Pop-Location
}

Write-Host "Windows artifacts copied to: $artifactRoot"
