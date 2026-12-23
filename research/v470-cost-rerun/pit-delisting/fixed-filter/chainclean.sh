#!/bin/sh
# Data lives in V470_RUN (a private folder you own); code runs from the repo. Keys come from the environment.
set -eu
R="${V470_RUN:?set V470_RUN to a private work folder you own}"
{ [ -d "$R" ] && [ -O "$R" ]; } || { echo "V470_RUN must be an existing folder that you own" >&2; exit 1; }
[ -z "$(find "$R/" -maxdepth 0 \( -perm -020 -o -perm -002 \))" ] || { echo "V470_RUN must not be group- or world-writable" >&2; exit 1; }
export V470_RUN="$R" PYTHONDONTWRITEBYTECODE=1
HERE="$(cd "$(dirname "$0")" && pwd)"
P="${PY:-python3}"
unset ALPACA_API_KEY ALPACA_SECRET_KEY
V="$HERE/../.."
"$P" "$HERE/dropg.py"
cd "$R/base3"
"$P" "$V/prep2.py" > prep2.log 2>&1
"$P" "$V/b89.py" > b89.log 2>&1
"$P" "$V/grid.py" 200 base > grid.log 2>&1 &
a=$!
"$P" "$V/gridA.py" 200 base > gridA.log 2>&1 &
c=$!
wait $a
wait $c
cd "$R/var"
"$P" "$HERE/../variants/variants.py" "$R/base3" fs > out_fs3.log 2>&1
echo ALLDONE
