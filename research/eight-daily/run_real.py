"""Run ED-1 on saved Robinhood responses: run_real.py FOLDER check|a|b. 'check' prints counts and noise only. 'b' scores only rules that passed 'a'."""
import json, sys
from pathlib import Path
import recheck, rules as r
HERE = Path(__file__).parent
def main(folder, mode):
    won = [k for k, v in json.loads((HERE / "result_a.json").read_text())["rules"].items() if v["verdict"] == "PASS TO EXAM"] if mode == "b" else list(r.RULES)
    if not won: sys.exit("no rule passed; the exam stays closed")
    if mode != "check" and (HERE / f"result_{mode}.json").exists(): sys.exit("already scored once")
    lo, hi = r.P["data_b" if mode == "b" else "data_a"]; feeds = {}
    for f in sorted(Path(folder).glob("*.json")):
        kind = f.name.split("_")[0]
        for s in json.loads(f.read_text())["data"]["results"]:
            if (s["symbol"], kind) in feeds: sys.exit(f"two copies of {s['symbol']} {kind}")
            feeds[s["symbol"], kind] = dict(s, bars=[b for b in s["bars"] if lo <= b["begins_at"][:10] <= hi])
    days = sorted(r.bars(feeds["SPY", "split"], "SPY")); data, raw, out = {}, {}, {}
    for n in r.NAMES:
        try: pair = feeds[n, "split"], feeds[n, "all"]; data[n] = r.series(*pair, days, n); raw[n] = pair
        except (KeyError, r.Bad) as e: out[n] = f"{type(e).__name__}: {e}"
    res = dict(mode=mode, days=len(days), first=days[0], last=days[-1], funds=len(data), rejected=out)
    if mode == "check": res["funds_detail"] = {n: dict(first=days[int(r.np.flatnonzero(r.np.isfinite(c))[0])], missing=int(r.np.isnan(c[r.np.flatnonzero(r.np.isfinite(c))[0]:]).sum()), payouts=int((v > 0).sum()), blocked=int(r.np.isnan(v).sum())) for n, (o, c, v) in data.items()}
    M = r.Market(days, data); res["rules"] = {}; B = recheck.Book(raw, days) if mode != "check" else None
    for k in won:
        span = tuple(r.P["exam"]) if mode == "b" else (r.P["start"][k], r.P["end_a"]); x = r.judge(M, k, span, exam=mode == "b", blind=mode == "check")
        if "net_pct" in x: o = recheck.trades(B, k, span); m = sum(q[2] for q in o) / len(o) * 100; x["second_version"] = dict(trades=len(o), net_pct=m, agree=len(o) == x["traded"] and abs(m - x["net_pct"]) < 1e-9)
        res["rules"][k] = x
    text = json.dumps(res, indent=1, default=lambda v: v.item()); print(text)
    if mode != "check": (HERE / f"result_{mode}.json").write_text(text + "\n")
if __name__ == "__main__": main(*sys.argv[1:])
