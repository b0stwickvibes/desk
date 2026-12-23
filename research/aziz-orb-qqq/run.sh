#!/bin/sh
# One command reproduces every number: sh run.sh
# Uses the cached bars; fetches them (read-only, market data only) if they are absent.
set -eu
cd "$(dirname "$0")"
PY="${PY:-python3}"
export PYTHONDONTWRITEBYTECODE=1
mkdir -p output
[ -f data/qqq_1min_rth.csv.gz ] || "$PY" fetch.py
if command -v shasum >/dev/null 2>&1; then SUM="shasum -a 256"; else SUM="sha256sum"; fi
$SUM -c data.sha256 || echo "WARNING: bars differ from the pull the results were computed on"
"$PY" test_rules.py
"$PY" coverage.py > output/coverage.txt
"$PY" backtest.py replication > output/replication.txt
"$PY" verify.py trades_replication.csv >> output/replication.txt
"$PY" backtest.py verdict > output/verdict.txt
"$PY" verify.py trades_all.csv >> output/verdict.txt
"$PY" sensitivity_zero_slip.py > output/sensitivity_zero_slip.txt  # added after the verdict
cat output/coverage.txt output/replication.txt output/verdict.txt output/sensitivity_zero_slip.txt
