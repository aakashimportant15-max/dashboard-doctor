#!/usr/bin/env bash
# verify_offline.sh — offline proof battery (Linux/macOS), same steps as
# scripts/verify_offline.ps1. Exits non-zero if anything fails.
set -u
cd "$(dirname "$0")/.."
root="$(pwd)"
# Git Bash mangles container paths like /data/... into Windows paths; disable
# auto-conversion and build the volume arg as a Windows-style path instead.
if command -v cygpath >/dev/null 2>&1; then
  export MSYS2_ARG_CONV_EXCL="*"
  win_root="$(cygpath -m "$root")"
else
  win_root="$root"
fi

results=()
add_result() { results+=("$1|$2|$3"); }

# a. docker build
if docker build -t dashboard-doctor:latest . >/dev/null 2>&1; then
  add_result "a. docker build" "PASS" "image dashboard-doctor:latest"
else
  add_result "a. docker build" "FAIL" "docker build failed"
fi

# b. offline run with no network at all
if docker run --rm --network none -v "${win_root}:/data:ro" dashboard-doctor:latest \
     python scripts/run_cli.py /data/data/sample/telco_churn.csv >/dev/null 2>&1; then
  add_result "b. CLI runs with --network none" "PASS" "exit 0"
else
  add_result "b. CLI runs with --network none" "FAIL" "non-zero exit"
fi

# c. offline test suite (AST scan + socket-blocked analyze)
if python -m pytest tests/test_offline.py -q >/dev/null 2>&1; then
  add_result "c. offline tests (AST + socket-block)" "PASS" "pytest tests/test_offline.py"
else
  add_result "c. offline tests (AST + socket-block)" "FAIL" "pytest failed"
fi

# d. compose ports: only 8501/8502, host loopback only
port_ok="PASS"
ports="$(grep -E '^\s*-\s*"' docker-compose.yml | sed -E 's/.*"([^"]+)".*/\1/')"
for p in $ports; do
  case "$p" in
    127.0.0.1:8501:8501|127.0.0.1:8502:8501) ;;
    *) port_ok="FAIL" ;;
  esac
done
add_result "d. compose ports loopback-only 8501/8502" "$port_ok" "$(echo "$ports" | tr '\n' ' ')"

# e. telemetry disabled
if grep -Eq 'gatherUsageStats\s*=\s*false' .streamlit/config.toml; then
  add_result "e. telemetry off" "PASS" "gatherUsageStats=false"
else
  add_result "e. telemetry off" "FAIL" "not found in config.toml"
fi

# f. data/real never mounted or copied (comment mentions are fine — they
# document the policy; only COPY/MOUNT/volume lines matter)
if grep -vE '^[[:space:]]*#' Dockerfile docker-compose.yml | grep -E 'data/real' >/dev/null 2>&1; then
  add_result "f. no data/real in Dockerfile/compose" "FAIL" "found active data/real reference"
else
  add_result "f. no data/real in Dockerfile/compose" "PASS" "no data/real mount/copy"
fi

echo ""
echo "=== Offline verification summary ==="
fail=0
for r in "${results[@]}"; do
  IFS='|' read -r name status detail <<< "$r"
  if [ "$status" = "FAIL" ]; then fail=$((fail+1)); fi
  printf '[%s] %s  (%s)\n' "$status" "$name" "$detail"
done
if [ "$fail" -gt 0 ]; then exit 1; fi
echo "ALL OFFLINE CHECKS PASSED"
