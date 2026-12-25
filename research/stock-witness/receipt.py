"""Receipt on invented responses only."""
import json, tempfile
from pathlib import Path
import cases, witness as w
wrong = 0
with tempfile.TemporaryDirectory() as t:
    r = w.validate(*cases.capture(Path(t) / "ok")); print("complete synthetic capture:", r["verdict"], f"({len(r['cells'])} name-dates, SYNTHETIC)"); wrong += r["verdict"] != "PASS"
    name = "last page lost, looks finished"; a, h, b = cases.capture(Path(t) / "lost", name); m = json.loads((a / "manifest.json").read_text())
    print("\nAUTHENTIC-LOOKING BUT INCOMPLETE: 2021-11-05, final page lost in transit")
    for p in m["pages"]:
        if p["date"] == "2021-11-05": x = json.loads((a / p["body_file"]).read_text()); print(f"  page {p['page']}: status {p['status']}, {p['request_id']}, hash ok, {sum(map(len, x['bars'].values()))} bars, next_page_token {x['next_page_token']}")
    r = w.validate(a, h, b); print("  validator:", r["verdict"], "-", r["why"])
    for c in r["cells"]:
        if c["date"] == "2021-11-05": print(f"    {c['symbol']:5} {c['have']:3}/{c['want']} {c['state']}{' - ' + c['why'] if c['why'] else ''}")
    i = 0
    for title, g in (("incomplete", cases.INCOMPLETE), ("bad content", cases.CONTENT), ("bad provenance", cases.PROVENANCE)):
        print(f"\n[{title}]")
        for name in g:
            i += 1; r = w.validate(*cases.capture(Path(t) / str(i), name)); wrong += r["verdict"] == "PASS"; print(f"  {name:40} {r['verdict']} - {r['why']}")
print(f"\n{i} bad captures, {wrong} wrongly handled")
