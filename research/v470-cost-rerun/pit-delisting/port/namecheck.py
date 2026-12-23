import re, collections, pandas as pd
D = "/private/tmp/claude-501/s/002369167423/scratchpad/v470run/"
src = open(D + "var/fetch3.py").read()
bad = re.compile(re.search(r'bad=re.compile\(r"(.*?)",re.I\)', src).group(1), re.I)
na = pd.read_csv(D + "nasdaqlisted.txt", sep="|"); na = na[~na["Symbol"].astype(str).str.startswith("File")]
ot = pd.read_csv(D + "otherlisted.txt", sep="|"); ot = ot[~ot["ACT Symbol"].astype(str).str.startswith("File")]
a = pd.concat([pd.DataFrame({"sym": na["Symbol"], "name": na["Security Name"], "etf": na["ETF"], "test": na["Test Issue"], "ex": "NASDAQ"}),
               pd.DataFrame({"sym": ot["ACT Symbol"], "name": ot["Security Name"], "etf": ot["ETF"], "test": ot["Test Issue"], "ex": ot["Exchange"]})])
a = a[(a.etf == "N") & (a.test == "N") & a.ex.isin(["NASDAQ", "N", "A", "P", "Z"])]
have = set(pd.read_csv(D + "var/liq_hist3.csv", header=None, usecols=[0])[0].unique())
print("in panel:", {s: s in have for s in ("UNH", "UPS", "UAL", "URI", "AAPL", "MSFT")})
hit = a[a["name"].astype(str).str.contains(bad)].copy()
whole = re.compile(r"\b(warrants?|rights?|units?|preferred|depositary|notes|debentures?|ETF|ETN|funds?|portfolio|index|ishares|proshares|direxion|spdr|wisdomtree|invesco|vaneck|leveraged|bull|bear)\b|% ", re.I)
wrong = hit[~hit["name"].astype(str).str.contains(whole)]
print("active names dropped:", len(hit), "| dropped only by substring or 'trust':", len(wrong))
words = collections.Counter(bad.search(n).group(0).lower() for n in wrong["name"])
print(words.most_common())
print(wrong[["sym", "name"]].head(12).to_string(index=False))
dep = hit[hit["name"].str.contains("depositary", case=False)]
print("depositary (ADR-type) names dropped:", len(dep))
