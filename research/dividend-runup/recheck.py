"""Second implementation in plain Python from PROTOCOL.md: events and net returns straight from the raw feed."""
import json
from datetime import date, timedelta
from pathlib import Path
P = json.loads((Path(__file__).parent / "protocol.json").read_text())
def load(pair):
    s = {b["begins_at"][:10]: b for b in pair[0]["bars"] if not b.get("interpolated")}; a = {b["begins_at"][:10]: b for b in pair[1]["bars"] if not b.get("interpolated")}
    px, cash, last = {}, {}, None
    for d in sorted(set(s) & set(a)):
        px[d] = float(s[d]["open_price"]), float(s[d]["close_price"]); gap = px[d][1] - float(a[d]["close_price"])
        if last is not None and last - gap > .011: cash[d] = last - gap
        last = gap
    return px, cash
def trades(raw, days, span):
    pos = {d: i for i, d in enumerate(days)}; SPY = load(raw["SPY"]); out = []
    def gain(x, i, j):
        px, cash = x
        if i < 0 or j >= len(days) or days[i] not in px: return None
        if days[j] not in px: return -.10
        return (px[days[j]][1] - px[days[i]][0] + sum(v for d, v in cash.items() if days[i] < d <= days[j])) / px[days[i]][0]
    for sym in raw:
        if sym == "SPY": continue
        x = load(raw[sym]); px, cash = x; known = sorted(px); reg = []
        for d in sorted(cash):
            i = pos[d]; ref = px[days[i - 1]][1] if days[i - 1] in px else px[d][1]
            if cash[d] <= .03 * ref: reg.append(d)
        prior = None
        for d in reg:
            t = date.fromisoformat(d); count = len([e for e in reg if t <= date.fromisoformat(e) <= t + timedelta(days=340)]); want = (t + timedelta(days=364)).isoformat()
            if count < 3 or count > 5 or want < span[0] or want > span[1]: continue
            later = [e for e in days if e >= want]
            if not later or (prior and (date.fromisoformat(later[0]) - date.fromisoformat(prior)).days < 30): continue
            prior = later[0]; k = pos[prior]; a, b = gain(x, k - 10, k - 1), gain(SPY, k - 10, k - 1)
            if a is not None and b is not None: out.append((sym, prior, a - b - .0012))
    return out
