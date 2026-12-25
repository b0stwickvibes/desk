"""Second implementation from PROTOCOL.md, pandas only, sharing no code with run.py. Reads the saved bars."""
import json, datetime as dt
from pathlib import Path
import pandas as pd
H = Path(__file__).parent
want = json.loads((H / "result.json").read_text())
df = pd.read_csv(H / "data/daily.csv", parse_dates=["date"])
for s in ("SPY", "QQQ"):
    c = df[df.symbol == s].set_index("date").close
    r = c.pct_change()
    w = (0.15 / (r.rolling(22).std().shift(1) * 252 ** .5)).clip(upper=1)
    x = pd.DataFrame({"w": w, "f": r.shift(-1)}).loc["2021-12-23":].dropna()
    def score(wt):
        n = wt * x.f - 0.0001 * wt.diff().abs().fillna(0)
        return n, n.mean() / n.std() * 252 ** .5
    strat, a = score(x.w); ctl, b = score(pd.Series(x.w.mean(), x.index))
    dd = lambda q: (1 - (1 + q).cumprod() / (1 + q).cumprod().cummax().clip(lower=1)).max()
    pl = [score(pd.Series(list(x.w[-k:]) + list(x.w[:-k]), x.index))[1] - b for k in range(22, len(x) - 21)]
    got = dict(n=len(x), sharpe_diff=a - b, maxdd=dd(strat), maxdd_control=dd(ctl), placebo_p95=pd.Series(pl).quantile(.95))
    bad = {k: (v, want[s][k]) for k, v in got.items() if abs(v - want[s][k]) > 1e-9}
    print(s, "MATCH" if not bad else f"MISMATCH {bad}", f"placebo shifts={len(pl)}")
