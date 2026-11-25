# release.ps1 — full local release battery. NEVER pushes to a remote.
# Usage:  powershell -File scripts\release.ps1            # bump patch
#         powershell -File scripts\release.ps1 -Bump minor
# Steps (stops on first failure):
#   1. ruff + black checks
#   2. full pytest suite with coverage
#   3. benchmark suite
#   4. offline proof battery (verify_offline.ps1)
#   5. bump VERSION (defaults to patch), update [unreleased] -> [version]
#      date in CHANGELOG.md
#   6. docker build + tag dashboard-doctor:v<version> and :latest
#   7. git add VERSION CHANGELOG.md + commit + local tag v<version>

param(
    [ValidateSet("patch", "minor", "major", "none")]
    [string]$Bump = "patch"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path | Split-Path -Parent
Set-Location $root
$env:PYTHONIOENCODING = "utf-8"

# prefer the project venv when present
$py = ".venv/Scripts/python.exe"
$ruff = ".venv/Scripts/ruff.exe"
$black = ".venv/Scripts/black.exe"
if (-not (Test-Path $py)) { $py = "python"; $ruff = "ruff"; $black = "black" }

function Step($name, $sb) {
    Write-Host "==> $name"
    & $sb
    if ($LASTEXITCODE -ne 0) { throw "FAILED at step: $name (exit $LASTEXITCODE)" }
}

Step "ruff" { & $ruff check . }
Step "black" { & $black --check . }
Step "pytest (full)" { & $py -m pytest tests/ --cov=engine -q }
Step "benchmark" { & $py benchmarks/run_benchmark.py }
Step "offline battery" { powershell -ExecutionPolicy Bypass -File scripts/verify_offline.ps1 }

# version bump
if ($Bump -ne "none") {
    $version = (Get-Content VERSION -Raw).Trim()
    $parts = $version.Split(".")
    switch ($Bump) {
        "major" { $parts[0] = [int]$parts[0] + 1; $parts[1] = "0"; $parts[2] = "0" }
        "minor" { $parts[1] = [int]$parts[1] + 1; $parts[2] = "0" }
        "patch" { $parts[2] = [int]$parts[2] + 1 }
    }
    $new = $parts -join "."
    Set-Content VERSION "$new`n" -NoNewline
    $date = Get-Date -Format "yyyy-MM-dd"
    $changelog = Get-Content CHANGELOG.md -Raw
    $changelog = $changelog -replace "## \[unreleased\]", "## [$new] - $date"
    Set-Content CHANGELOG.md $changelog
    Write-Host "VERSION bumped: $version -> $new"
} else {
    $new = (Get-Content VERSION -Raw).Trim()
    Write-Host "VERSION unchanged: $new"
}

# docker build + tag
Step "docker build" { docker build -t dashboard-doctor:latest -t "dashboard-doctor:v$new" . }

# commit + local tag (NEVER push)
git add VERSION CHANGELOG.md
git commit -m "Release v$new"
git tag "v$new"
Write-Host "Release v$new committed and tagged locally (not pushed)."
