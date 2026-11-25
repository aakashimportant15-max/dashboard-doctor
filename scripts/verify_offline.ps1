# verify_offline.ps1 — offline proof battery (Windows PowerShell)
# Steps:
#   a. docker build of the app image
#   b. docker run with NO network: python scripts/run_cli.py data/sample/telco_churn.csv
#   c. offline test suite (AST scan + socket-blocked analyze)
#   d. compose services use no ports except 8501/8502 bound to 127.0.0.1
#   e. streamlit config: telemetry off (gatherUsageStats=false)
#   f. no data/real mount anywhere in Dockerfile or compose file
# Prints a PASS/FAIL table and exits non-zero if anything fails.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path | Split-Path -Parent
Set-Location $root

# prefer the project venv when present
$py = ".venv/Scripts/python.exe"
if (-not (Test-Path $py)) { $py = "python" }

$results = [System.Collections.Generic.List[object]]::new()
function Add-Result($name, $pass, $detail) {
    $script:results.Add([pscustomobject]@{ Check = $name; Result = $pass; Detail = $detail })
}

# a. docker build
docker build -t dashboard-doctor:latest . | Out-Null
Add-Result "a. docker build" ($LASTEXITCODE -eq 0) "image dashboard-doctor:latest"

# b. offline run with no network at all
docker run --rm --network none -v "${root}:/data:ro" dashboard-doctor:latest `
    python scripts/run_cli.py /data/data/sample/telco_churn.csv | Out-Null
Add-Result "b. CLI runs with --network none" ($LASTEXITCODE -eq 0) "exit $LASTEXITCODE"

# c. offline test suite
$env:PYTHONIOENCODING = "utf-8"
& $py -m pytest tests/test_offline.py -q | Out-Null
Add-Result "c. offline tests (AST + socket-block)" ($LASTEXITCODE -eq 0) "pytest tests/test_offline.py"

# d. compose ports: only 8501/8502, host loopback only
$compose = Get-Content docker-compose.yml -Raw
$portLines = ($compose -split "`n" | Select-String -Pattern '^\s*-\s*"(.*)"')
$portOk = $true
foreach ($line in $portLines) {
    $p = $line.Matches[0].Groups[1].Value
    if ($p -notmatch "^127\.0\.0\.1:850[12]:8501$") { $portOk = $false }
}
Add-Result "d. compose ports loopback-only 8501/8502" $portOk ($portLines.Matches.Groups.Value -join ", ")

# e. telemetry disabled
$sconf = Get-Content .streamlit/config.toml -Raw
Add-Result "e. telemetry off (gatherUsageStats=false)" ($sconf -match "gatherUsageStats\s*=\s*false") ".streamlit/config.toml"

# f. data/real never mounted or copied (comment mentions are fine — they
# document the policy; only COPY/MOUNT/volume lines matter)
$active = (Get-Content Dockerfile, docker-compose.yml | Where-Object { $_ -notmatch '^\s*#' }) -join "`n"
Add-Result "f. no data/real in Dockerfile/compose" (-not ($active -match "data/real")) "no data/real mount/copy"

Write-Host ""
Write-Host "=== Offline verification summary ==="
$fail = 0
foreach ($r in $results) {
    $tag = if ($r.Result) { "PASS" } else { "FAIL" }
    if (-not $r.Result) { $fail++ }
    Write-Host ("[{0}] {1}  ({2})" -f $tag, $r.Check, $r.Detail)
}
if ($fail -gt 0) { exit 1 } else { Write-Host "ALL OFFLINE CHECKS PASSED"; exit 0 }
