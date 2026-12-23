import pandas as pd
R = "/private/tmp/claude-501/s/002369167423/scratchpad/v470run/"
df = pd.read_csv(R + "var/liq_hist4.csv", header=None, names=list("sdohlcv")).dropna(subset=["s"]).sort_values(["s", "d"])
ratio = df.c / df.groupby("s").c.shift(1)
bad = set(df.s[(ratio > 5) | (ratio < 0.2)])
df[~df.s.isin(bad)].to_csv(R + "pit3/inputs/liq_hist.csv", header=False, index=False)
open(R + "pit3/excluded_symbols.txt", "w").write("\n".join(sorted(bad)))
have = set(df.s)
print("symbols", len(have), "excluded", len(bad), {x: x in have for x in ("UNH", "UPS", "UAL", "URI")})
