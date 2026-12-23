#!/bin/sh
# Data lives in V470_RUN (a private folder you own); code runs from the repo. Keys come from the environment.
set -eu
R="${V470_RUN:?set V470_RUN to a private work folder you own}"
{ [ -d "$R" ] && [ -O "$R" ]; } || { echo "V470_RUN must be an existing folder that you own" >&2; exit 1; }
export V470_RUN="$R" PYTHONDONTWRITEBYTECODE=1
HERE="$(cd "$(dirname "$0")" && pwd)"
P="${PY:-python3}"
mkdir -p "$R/var"
cd "$R/var"
"$P" "$HERE/matched.py" "$R/pit3" lag > matched_pit_lag.log 2>&1
"$P" "$HERE/matched.py" "$R/pit3" nolag > matched_pit_nolag.log 2>&1
"$P" "$HERE/matched.py" "$R/base3" lag > matched_fs_lag.log 2>&1
"$P" "$HERE/lagdiff.py" | grep -v Warn > lagdiff.log
echo ALLDONE
