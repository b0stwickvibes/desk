#!/bin/sh
# Data lives in V470_RUN (a private folder you own); code runs from the repo. Keys come from the environment.
set -eu
R="${V470_RUN:?set V470_RUN to a private work folder you own}"
{ [ -d "$R" ] && [ -O "$R" ]; } || { echo "V470_RUN must be an existing folder that you own" >&2; exit 1; }
[ -z "$(find "$R/" -maxdepth 0 \( -perm -020 -o -perm -002 \))" ] || { echo "V470_RUN must not be group- or world-writable" >&2; exit 1; }
export V470_RUN="$R" PYTHONDONTWRITEBYTECODE=1
HERE="$(cd "$(dirname "$0")" && pwd)"
P="${PY:-python3}"
PD="$HERE/.."
mkdir -p "$R/pit3/inputs" "$R/var"
cd "$R/var"
"$P" "$HERE/fetch4.py" > fetch4.log 2>&1
unset ALPACA_API_KEY ALPACA_SECRET_KEY   # only the fetch needs them
"$P" "$HERE/mkpit3.py" > mkpit3.log 2>&1
"$P" "$PD/port/port.py" "$R/var/liq_hist4.csv" > port_out4.log 2>&1
cd "$R/pit3"
"$P" "$PD/prep2.py" > prep2.log 2>&1
"$P" "$PD/b89.py" > b89.log 2>&1
"$P" "$PD/grid.py" 200 base > grid_base.log 2>&1 &
a=$!
"$P" "$PD/grid.py" 200 stress > grid_stress.log 2>&1 &
b=$!
"$P" "$PD/gridA.py" 200 base > gridA_base.log 2>&1 &
c=$!
wait $a
wait $b
wait $c
echo ALLDONE
