"""Run DR-2 on saved Robinhood responses. Usage: run_real.py FOLDER a|b. Period b needs a passing result_a.json."""
import json, sys
from pathlib import Path
import recheck, runup as r
HERE = Path(__file__).parent

def main(folder, period):
    if period == "b" and json.loads((HERE / "result_a.json").read_text())["verdict"] != "PASS TO EXAM": sys.exit("period A did not pass; the exam stays closed")
    cfg = r.P["period_" + period]; feeds = {}
    for f in sorted(Path(folder).glob("*.json")):
        x = json.loads(f.read_text()); kind = f.name.split("_")[0]
        for s in x["data"]["results"]:
            key = (s["symbol"], kind)
            if key in feeds: sys.exit(f"two copies of {key}")
            feeds[key] = s
    keep = lambda s: dict(s, bars=[b for b in s["bars"] if cfg["data"][0] <= b["begins_at"][:10] <= cfg["data"][1]])
    pair = lambda n: (keep(feeds[n, "split"]), keep(feeds[n, "all"]))
    days = sorted(r.bars(pair("SPY")[0], "SPY")); spy = r.series(*pair("SPY"), days, "SPY", True); data, raw, out = {}, {"SPY": pair("SPY")}, {}
    for n in r.P["names"].split():
        try: data[n] = r.series(*pair(n), days, n); raw[n] = pair(n)
        except (KeyError, r.Bad) as e: out[n] = f"{type(e).__name__}: {e}"
    res = r.run(data, spy, days, cfg["events"], r.P["placebo_draws"], exam=period == "b"); res.update(days=len(days), first=days[0], last=days[-1], rejected=out)
    if "net_pct" in res:
        o = recheck.trades(raw, days, cfg["events"]); res["second_version"] = dict(trades=len(o), net_pct=sum(x[2] for x in o) / len(o) * 100)
        res["agree"] = len(o) == res["traded"] and abs(res["second_version"]["net_pct"] - res["net_pct"]) < 1e-9
    text = json.dumps(res, indent=1, default=lambda v: v.item()); (HERE / f"result_{period}.json").write_text(text + "\n"); print(text)
if __name__ == "__main__": main(*sys.argv[1:])
