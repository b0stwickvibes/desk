"""Runs the gate on the two copies already in this repo. Expected: format parses, day REJECTED (no HTTP receipt)."""
import hashlib
from collections import Counter
from datetime import date
from pathlib import Path
import gate
D = Path(__file__).parents[1] / "v470-cost-rerun/pit-delisting/port"
files, rows = {n: (D / n).read_bytes() for n in gate.SPEC}, []
for n, b in files.items():
    r, stamp = gate.parse(n, b); rows += r
    print(f"{n}: {len(r)} rows, footer {stamp} (zone unproven), sha256 {hashlib.sha256(b).hexdigest()[:12]}")
try:
    gate.directory(files, {}, gate.seal({}), date(2026, 12, 17), {date(2026, 12, 17)}); print("GATE: ACCEPTED")
except gate.Reject as e:
    print("GATE: REJECTED -", e)
c = gate.classify(rows)
print("rows", len(rows), "states", dict(Counter(x["state"] for x in c)), "sum ok", len(c) == len(rows))
for k, v in Counter((x["state"], x["reason"]) for x in c).most_common(): print(f"  {v:5}  {k[0]:10} {k[1]}")
import random; random.seed(0)
for s in ("INCLUDED", "UNRESOLVED"):
    print(s, "sample:"); [print("   ", x["symbol"], "|", x["title"][:90]) for x in random.sample([x for x in c if x["state"] == s], 14)]
