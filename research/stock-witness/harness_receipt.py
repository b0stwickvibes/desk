"""Harness receipt, invented responses only."""
import json, shutil, tempfile
from pathlib import Path
import fixtures, harness, hcases, witness as w
wrong = 0
def go(d, **k): c = fixtures.FixtureClock(); t = fixtures.FixtureTransport(c, **k); return harness.capture(d, t, c), t
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp); r, t = go(tmp / "a"); shutil.copytree(tmp / "a", tmp / "b"); v = w.validate(tmp / "a", r["manifest_sha256"], tmp / "b"); wrong += v["verdict"] != "PASS"
    print("full synthetic run:", r["status"], r["requests"], "requests; separate validator:", v["verdict"], f"({len(v['cells'])} name-dates, SYNTHETIC)\nmanifest sha256", r["manifest_sha256"], "\n")
    for p in json.loads((tmp / "a/manifest.json").read_text())["pages"]:
        nxt = json.loads((tmp / "a" / p["body_file"]).read_bytes())["next_page_token"]; sent = p["url"].partition("&page_token=")[2].replace("%3A", ":") or "-"
        print(f"  {p['date']} p{p['page']} {p['request_id']} {p['body_bytes']:6} bytes {p['body_sha256'][:12]}  token sent {sent:30} got {nxt or 'END'}")
    print("\n[must stop]")
    for i, (name, (k, why, sent)) in enumerate(hcases.STOPS.items()):
        r, t = go(tmp / str(i), **k); v = w.validate(tmp / str(i), "0" * 64, tmp / "b"); ok = r["status"] == "STOPPED" and why in r["why"] and len(t.urls) == sent and v["verdict"] == "REJECTED"
        wrong += not ok; print(f"  {name:36} {r['status']} after {r['requests']:2} - {r['why']}{'' if ok else '   <-- WRONG'}")
print(f"\n{len(hcases.STOPS)} stop cases, {wrong} wrongly handled\nSW-1 gate: NOT PASSED. Still open: {'; '.join(harness.OPEN_GATES)}")
