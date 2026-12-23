import pandas as pd
R = "/private/tmp/claude-501/s/002369167423/scratchpad/v470run/"
df = pd.read_csv(R + "var/liq_hist4.csv", header=None, names=list("sdohlcv"), parse_dates=["d"]).dropna(subset=["s"]).sort_values(["s", "d"])
w = df[df.d >= "2023-06-01"]
g = w.assign(dv=w.c * w.v).groupby("s").agg(n=("c", "size"), mdv=("dv", "mean"), last=("d", "max"))
keep = set(g.index[(g.n >= 300) & (g.mdv > 20e6) & (g["last"] >= "2026-12-01")])
out = df[df.s.isin(keep)]
out.to_csv(R + "base3/inputs/liq_hist.csv", header=False, index=False, date_format="%Y-%m-%d")
print("screened names", len(keep), {x: x in keep for x in ("UNH", "UPS", "UAL", "URI")})
